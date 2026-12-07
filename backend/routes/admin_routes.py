from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from backend.auth import require_admin
from backend.cache import cached_call
from backend.db import check_db_status, db_session, execute_read_batch
from backend.firebase_db import check_firestore_status
from backend.mongo_db import check_mongo_status, is_mongo_configured
from backend.security import LIMITER, read_limited_upload
from backend.store import (
    active_user_db_engine,
    build_backup_payload,
    get_user_store,
    invalidate_catalog_cache,
    invalidate_stats_cache,
    invalidate_user_cache,
    maybe_cleanup_expired_mistakes,
    restore_backup_payload,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UpdateRoleBody(BaseModel):
    role: Literal["admin", "member"]


class WarnUserBody(BaseModel):
    reason: str = Field(..., min_length=2, max_length=300)


class BanUserBody(BaseModel):
    banned: bool
    reason: str = Field(default="", max_length=300)


@router.get("/status")
def admin_db_status(_: dict = Depends(require_admin)):
    user_engine = active_user_db_engine()
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_test = pool.submit(check_db_status)
        f_fb = pool.submit(check_firestore_status)
        f_mongo = pool.submit(check_mongo_status) if user_engine == "mongodb" else None
        test_db = f_test.result()
        fb_status = f_fb.result()
        mongo_status = f_mongo.result() if f_mongo else None

    if user_engine == "mongodb":
        user_db = mongo_status
    elif user_engine == "firestore":
        user_db = {
            **fb_status,
            "engine": "firestore",
            "host": fb_status.get("project_id") or "firestore",
        }
    else:
        user_db = {
            "configured": False,
            "connected": test_db.get("connected", False),
            "engine": test_db.get("engine", "sqlite"),
            "latency_ms": test_db.get("latency_ms"),
            "host": test_db.get("url_host"),
        }
    return {
        **test_db,
        "test_db": test_db,
        "user_db": user_db,
        "firebase": fb_status,
    }


@router.get("/users")
def list_users(_: dict = Depends(require_admin)):
    return {"users": cached_call("admin_users:list", 15.0, get_user_store().list_users_with_stats)}


@router.get("/users/{user_id}")
def get_user_detail(user_id: str, _: dict = Depends(require_admin)):
    store = get_user_store()
    target_user = store.get_user_by_id(user_id)
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")

    summary = store.get_user_completed_summary(user_id)
    bookmark_count = store.count_bookmarks(user_id)
    attempts = store.get_user_attempts(user_id, limit=15, dedupe=True)

    tests_map: dict[str, dict] = {}
    if attempts:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        """
                        SELECT t.id, t.title, e.name AS exam_name, e.accent_color AS exam_color
                        FROM tests t
                        JOIN exams e ON e.id = t.exam_id
                        """,
                        (),
                    )
                ],
            )
            tests_map = {r["id"]: dict(r) for r in cur.fetchall()}

    recent_attempts = []
    for a in attempts:
        meta = tests_map.get(a["test_id"])
        if not meta:
            continue
        recent_attempts.append(
            {
                **a,
                "test_title": meta["title"],
                "exam_name": meta["exam_name"],
                "exam_color": meta["exam_color"],
            }
        )

    return {
        "user": target_user,
        "stats": {**summary, "bookmarks": bookmark_count},
        "recent_attempts": recent_attempts,
    }


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: str,
    body: UpdateRoleBody,
    admin_user: dict = Depends(require_admin),
):
    if user_id == admin_user["id"] and body.role != "admin":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin privileges.")
    updated = get_user_store().update_role(user_id, body.role)
    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    invalidate_user_cache(user_id)
    return {"ok": True, "role": body.role}


@router.post("/users/{user_id}/warn")
def warn_user(
    user_id: str,
    body: WarnUserBody,
    admin_user: dict = Depends(require_admin),
):
    if user_id == admin_user["id"]:
        raise HTTPException(status_code=400, detail="You cannot warn your own account.")
    updated = get_user_store().warn_user(user_id, body.reason.strip())
    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    invalidate_user_cache(user_id)
    return {"user": updated}


@router.patch("/users/{user_id}/ban")
def ban_or_unban_user(
    user_id: str,
    body: BanUserBody,
    admin_user: dict = Depends(require_admin),
):
    if user_id == admin_user["id"]:
        raise HTTPException(status_code=400, detail="You cannot ban your own account.")
    updated = get_user_store().set_user_ban(user_id, body.banned, body.reason.strip())
    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    invalidate_user_cache(user_id)
    return {"user": updated}


@router.post("/cleanup-mistakes")
def cleanup_expired_mistakes_endpoint(_: dict = Depends(require_admin)):
    removed = maybe_cleanup_expired_mistakes(days=7, force=True)
    invalidate_stats_cache()
    return {"ok": True, "removed": removed}


@router.get("/backup")
def download_backup(_: dict = Depends(require_admin)):
    payload = build_backup_payload()
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="testapp_backup_snapshot.json"'},
    )


@router.post("/restore")
async def restore_backup(
    file: UploadFile = File(...),
    admin_user: dict = Depends(require_admin),
):
    LIMITER.hit(
        f"restore:{admin_user['id']}",
        max_hits=10,
        window_seconds=600,
        detail="Too many restore attempts. Please wait a few minutes.",
    )
    raw = await read_limited_upload(file, 20 * 1024 * 1024, label="Backup file")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        result = restore_backup_payload(data)
        invalidate_catalog_cache()
        invalidate_user_cache()
        return {"ok": True, **result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or corrupted backup JSON file.")
