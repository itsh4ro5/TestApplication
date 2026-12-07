from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from backend.auth import get_optional_user, require_admin
from backend.auto_updater import run_auto_fetch_cycle, send_whatsapp_alert
from backend.portal_store import (
    create_study_material,
    create_update,
    delete_study_material,
    delete_update,
    get_auto_updater_settings,
    get_portal_summary_cached,
    get_public_safe_auto_updater_settings,
    get_update_by_id_or_slug,
    list_study_materials,
    list_updates,
    save_auto_updater_settings,
    update_existing_update,
)
from backend.security import LIMITER, client_ip, validate_public_fetch_url

router = APIRouter(prefix="/api", tags=["jobs-and-study-portal"])


@router.get("/portal/summary")
def portal_summary():
    return get_portal_summary_cached()


@router.get("/updates")
def api_list_updates(
    category: Optional[str] = None,
    state_or_board: Optional[str] = None,
    qualification: Optional[str] = None,
    q: Optional[str] = None,
    include_drafts: bool = False,
    limit: int = Query(default=100, ge=1, le=200),
    user: Optional[dict] = Depends(get_optional_user),
):
    allow_drafts = bool(include_drafts and user and user.get("role") == "admin")
    items = list_updates(
        category=category,
        state_or_board=state_or_board,
        qualification=qualification,
        q=q,
        include_drafts=allow_drafts,
        limit=limit,
    )
    return {"updates": items}


@router.get("/updates/{id_or_slug}")
def api_get_update(
    id_or_slug: str,
    user: Optional[dict] = Depends(get_optional_user),
):
    allow_drafts = bool(user and user.get("role") == "admin")
    item = get_update_by_id_or_slug(id_or_slug, include_drafts=allow_drafts)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Update post not found")
    return {"update": item}


@router.get("/study-materials")
def api_list_study_materials(
    type: Optional[str] = None,
    exam_category: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=200),
    user: Optional[dict] = Depends(get_optional_user),
):
    allow_drafts = bool(user and user.get("role") == "admin")
    items = list_study_materials(
        mtype=type,
        exam_category=exam_category,
        q=q,
        include_drafts=allow_drafts,
        limit=limit,
    )
    return {"materials": items}


@router.post("/admin/updates")
def api_create_update(
    payload: dict[str, Any],
    request: Request,
    _: dict = Depends(require_admin),
):
    LIMITER.hit(f"admin_portal:{client_ip(request)}", 60, 60, "Too many update changes. Slow down.")
    try:
        item = create_update(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"update": item}


@router.patch("/admin/updates/{update_id}")
def api_patch_update(
    update_id: str,
    payload: dict[str, Any],
    _: dict = Depends(require_admin),
):
    try:
        item = update_existing_update(update_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Update post not found")
    return {"update": item}


@router.post("/admin/updates/{update_id}/publish")
def api_publish_update(update_id: str, _: dict = Depends(require_admin)):
    item = update_existing_update(update_id, {"status": "published"})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Update post not found")
    return {"update": item}


@router.delete("/admin/updates/{update_id}")
def api_delete_update(update_id: str, _: dict = Depends(require_admin)):
    if not delete_update(update_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Update post not found")
    return {"ok": True}


@router.post("/admin/study-materials")
def api_create_study_material(
    payload: dict[str, Any],
    request: Request,
    _: dict = Depends(require_admin),
):
    LIMITER.hit(f"admin_portal:{client_ip(request)}", 60, 60, "Too many material updates. Slow down.")
    try:
        item = create_study_material(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"material": item}


@router.delete("/admin/study-materials/{material_id}")
def api_delete_study_material(material_id: str, _: dict = Depends(require_admin)):
    if not delete_study_material(material_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study material not found")
    return {"ok": True}


@router.get("/admin/auto-fetch/config")
def api_get_auto_fetch_config(_: dict = Depends(require_admin)):
    return {"config": get_public_safe_auto_updater_settings()}


@router.patch("/admin/auto-fetch/config")
def api_patch_auto_fetch_config(payload: dict[str, Any], _: dict = Depends(require_admin)):
    if "feeds" in payload:
        if not isinstance(payload["feeds"], list):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="feeds must be a list of URLs.")
        clean_feeds: list[str] = []
        for raw_url in payload["feeds"]:
            try:
                clean_feeds.append(validate_public_fetch_url(raw_url, check_dns=False))
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        payload["feeds"] = clean_feeds

    if payload.get("whatsapp_webhook_url"):
        try:
            payload["whatsapp_webhook_url"] = validate_public_fetch_url(
                payload["whatsapp_webhook_url"], check_dns=False
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {"config": save_auto_updater_settings(payload)}


@router.post("/admin/auto-fetch/run")
def api_run_auto_fetch_now(request: Request, _: dict = Depends(require_admin)):
    LIMITER.hit(f"auto_fetch_run:{client_ip(request)}", 6, 300, "Wait a moment before running auto-fetch again.")
    result = run_auto_fetch_cycle(manual=True)
    return {
        "result": result,
        "config": get_public_safe_auto_updater_settings(),
    }


@router.post("/admin/auto-fetch/test-whatsapp")
def api_test_whatsapp_alert(request: Request, _: dict = Depends(require_admin)):
    LIMITER.hit(f"test_whatsapp:{client_ip(request)}", 5, 300, "Too many WhatsApp test requests.")
    settings = get_auto_updater_settings()
    ok, msg = send_whatsapp_alert(
        settings,
        "TestApp Admin Alert: WhatsApp auto-update notifications are connected cleanly!",
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    return {"ok": True, "detail": msg}
