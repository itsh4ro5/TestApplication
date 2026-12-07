from __future__ import annotations

import logging
import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from backend import config as cfg
from backend.auth import (
    TOKEN_COOKIE_NAME,
    TOKEN_TTL_SECONDS,
    assert_not_banned,
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
    verify_password,
)
from backend.firebase_db import get_firebase_web_config, verify_firebase_id_token
from backend.security import LIMITER, client_ip
from backend.store import (
    get_global_counts_cached,
    get_user_bundle_cached,
    get_user_store,
    invalidate_user_cache,
    resolve_exam_name,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

AVATAR_COLORS = ["#6366f1", "#06b6d4", "#ec4899", "#8b5cf6", "#10b981", "#f59e0b"]
_WINDOW_SECONDS = 300


class RegisterBody(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    display_name: Optional[str] = Field(default=None, max_length=50)
    password: str = Field(..., min_length=4, max_length=128)
    target_exam_id: Optional[str] = None


class LoginBody(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class ProfileBody(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=50)
    username: Optional[str] = Field(default=None, max_length=32)
    password: Optional[str] = Field(default=None, max_length=128)
    target_exam_id: Optional[str] = None
    complete_onboarding: Optional[bool] = None


class FirebaseLoginBody(BaseModel):
    id_token: str = Field(..., min_length=20)


def _set_auth_cookie(request: Request, response: Response, token: str) -> None:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        key=TOKEN_COOKIE_NAME,
        value=token,
        max_age=TOKEN_TTL_SECONDS,
        httponly=True,
        secure=(proto == "https"),
        samesite="lax",
        path="/",
    )


@router.post("/register")
def register(body: RegisterBody, request: Request, response: Response):
    ip = client_ip(request)
    LIMITER.hit(
        f"register:{ip}",
        max_hits=20,
        window_seconds=600,
        detail="Too many registrations from this network. Please try again shortly.",
    )
    clean_username = body.username.strip().lower()
    if not clean_username.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(
            status_code=400,
            detail="Username may only contain letters, numbers, underscores, and hyphens.",
        )
    if "\x00" in body.password or not body.password.strip():
        raise HTTPException(status_code=400, detail="Password cannot be blank.")

    store = get_user_store()
    if store.get_user_by_username(clean_username):
        raise HTTPException(status_code=409, detail="Username is already taken.")

    try:
        target_exam_id, target_exam_name = resolve_exam_name(body.target_exam_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    display_name = (body.display_name or body.username).strip() or clean_username
    is_configured_admin = bool(cfg.ADMIN_USERNAME and clean_username == cfg.ADMIN_USERNAME)
    role = "admin" if (not store.has_admin() or is_configured_admin) else "member"
    color = AVATAR_COLORS[abs(hash(clean_username)) % len(AVATAR_COLORS)]

    user = store.create_user(
        username=clean_username,
        display_name=display_name,
        password_hash=hash_password(body.password),
        role=role,
        avatar_color=color,
        target_exam_id=target_exam_id,
        target_exam_name=target_exam_name,
        needs_onboarding=False,
    )
    invalidate_user_cache(user["id"])
    token = create_access_token(
        user["id"], user["username"], user["role"], token_version=user.get("token_version", 1)
    )
    _set_auth_cookie(request, response, token)
    return {"user": user, "token": token}


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response):
    clean_username = body.username.strip().lower()
    ip = client_ip(request)
    rate_key = f"login_user:{ip}:{clean_username}"
    ip_key = f"login_ip:{ip}"
    LIMITER.check(
        rate_key,
        max_hits=10,
        window_seconds=_WINDOW_SECONDS,
        detail="Too many failed login attempts. Please wait 5 minutes and try again.",
    )
    LIMITER.check(
        ip_key,
        max_hits=25,
        window_seconds=_WINDOW_SECONDS,
        detail="Too many failed login attempts from this network. Please wait 5 minutes.",
    )

    store = get_user_store()
    row = store.get_user_by_username(clean_username, include_password=True)
    if not row or not verify_password(body.password, row["password_hash"]):
        LIMITER.record(rate_key, _WINDOW_SECONDS)
        LIMITER.record(ip_key, _WINDOW_SECONDS)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    assert_not_banned(row)
    LIMITER.clear(rate_key)
    user = {k: v for k, v in row.items() if k != "password_hash"}

    token = create_access_token(
        user["id"], user["username"], user["role"], token_version=user.get("token_version", 1)
    )
    _set_auth_cookie(request, response, token)
    return {"user": user, "token": token}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(key=TOKEN_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: Optional[dict] = Depends(get_optional_user)):
    has_admin = get_global_counts_cached([]).get("has_admin", False)
    if not user:
        return {"user": None, "stats": None, "has_admin": has_admin}

    bundle = get_user_bundle_cached(user["id"])
    return {
        "user": user,
        "has_admin": has_admin,
        "stats": {
            **bundle["summary"],
            "bookmarks": bundle["bookmarks"],
        },
    }


@router.patch("/profile")
def update_profile(
    body: ProfileBody,
    request: Request,
    response: Response,
    user: dict = Depends(get_current_user),
):
    LIMITER.hit(
        f"profile:{user['id']}",
        max_hits=20,
        window_seconds=600,
        detail="Too many profile updates. Please wait a few minutes.",
    )
    store = get_user_store()
    updates: dict[str, object] = {}

    if body.display_name is not None:
        dn = body.display_name.strip()
        if len(dn) < 2:
            raise HTTPException(status_code=400, detail="Display name must be at least 2 characters.")
        updates["display_name"] = dn[:50]

    if body.username is not None:
        clean_uname = body.username.strip().lower()
        if len(clean_uname) < 2 or not clean_uname.replace("_", "").replace("-", "").isalnum():
            raise HTTPException(
                status_code=400,
                detail="Username must be 2-32 chars and only contain letters, numbers, underscores, or hyphens.",
            )
        if clean_uname != user["username"]:
            existing = store.get_user_by_username(clean_uname)
            if existing and existing["id"] != user["id"]:
                raise HTTPException(status_code=409, detail="Username is already taken.")
            updates["username"] = clean_uname

    if body.password is not None and body.password != "":
        if "\x00" in body.password or len(body.password) < 4:
            raise HTTPException(status_code=400, detail="Password must be at least 4 characters.")
        updates["password_hash"] = hash_password(body.password)

    if body.target_exam_id is not None:
        try:
            eid, ename = resolve_exam_name(body.target_exam_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        updates["target_exam_id"] = eid
        updates["target_exam_name"] = ename

    if body.complete_onboarding is True:
        updates["needs_onboarding"] = False

    updated = store.update_profile(user["id"], updates)
    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    invalidate_user_cache(updated["id"])

    token = create_access_token(
        updated["id"], updated["username"], updated["role"], token_version=updated.get("token_version", 1)
    )
    _set_auth_cookie(request, response, token)
    return {"user": updated, "token": token}


@router.get("/firebase-config")
def firebase_web_config():
    web_cfg = get_firebase_web_config()
    return {"enabled": bool(web_cfg), "config": web_cfg}


@router.post("/firebase")
def login_with_firebase(body: FirebaseLoginBody, request: Request, response: Response):
    LIMITER.hit(
        f"fb_login:{client_ip(request)}",
        max_hits=30,
        window_seconds=600,
        detail="Too many authentication attempts. Please try again shortly.",
    )
    try:
        decoded = verify_firebase_id_token(body.id_token)
    except Exception as exc:
        logger.warning("Firebase ID token rejected: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google/Firebase sign-in token.",
        )

    fb_uid = str(decoded.get("uid") or decoded.get("user_id") or decoded.get("sub") or "").strip()
    if not fb_uid:
        raise HTTPException(status_code=401, detail="Firebase token missing uid.")

    email = str(decoded.get("email") or "").strip().lower() or None
    raw_name = str(decoded.get("name") or "").strip()
    store = get_user_store()
    is_new_user = False
    linked_existing = False

    user = store.get_user_by_firebase_uid(fb_uid)
    if not user:
        base_uname = re.sub(
            r"[^a-z0-9_-]",
            "_",
            (email.split("@")[0] if email else raw_name or f"user_{fb_uid[:8]}").lower(),
        ).strip("_")[:24] or f"user_{fb_uid[:8]}"

        existing_by_uname = store.get_user_by_username(base_uname)
        if existing_by_uname and email and existing_by_uname.get("email") == email:
            store.link_firebase_uid(existing_by_uname["id"], fb_uid, email=email)
            user = store.get_user_by_id(existing_by_uname["id"])
            linked_existing = True
        else:
            candidate = base_uname
            suffix = 2
            while store.get_user_by_username(candidate):
                candidate = f"{base_uname[:20]}_{suffix}"
                suffix += 1
            is_configured_admin = bool(cfg.ADMIN_USERNAME and candidate == cfg.ADMIN_USERNAME)
            role = "admin" if (not store.has_admin() or is_configured_admin) else "member"
            color = AVATAR_COLORS[abs(hash(fb_uid)) % len(AVATAR_COLORS)]
            display_name = raw_name or (email.split("@")[0] if email else candidate)
            user = store.create_user(
                username=candidate,
                display_name=display_name[:50],
                password_hash=hash_password(uuid.uuid4().hex),
                role=role,
                avatar_color=color,
                firebase_uid=fb_uid,
                email=email,
                needs_onboarding=True,
            )
            is_new_user = True

    assert user is not None
    assert_not_banned(user)
    if is_new_user or linked_existing:
        invalidate_user_cache(user["id"])
    token = create_access_token(
        user["id"], user["username"], user["role"], token_version=user.get("token_version", 1)
    )
    _set_auth_cookie(request, response, token)
    return {"user": user, "token": token, "is_new_user": is_new_user}
