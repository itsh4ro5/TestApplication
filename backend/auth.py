from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, status

from backend.config import APP_SECRET_KEY

TOKEN_COOKIE_NAME = "testapp_session"
TOKEN_TTL_SECONDS = 90 * 24 * 60 * 60  # 90-day persistent multi-device login


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = 200_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iter_str, salt_b64, hash_b64 = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(hash_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iter_str))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(
    user_id: str,
    username: str,
    role: str,
    token_version: int = 1,
    ttl_seconds: int = TOKEN_TTL_SECONDS,
) -> str:
    payload = {
        "uid": user_id,
        "usr": username,
        "role": role,
        "ver": int(token_version or 1),
        "exp": int(time.time()) + ttl_seconds,
    }
    encoded_payload = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(APP_SECRET_KEY.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded_payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    try:
        encoded_payload, encoded_sig = token.split(".", 1)
        expected_sig = hmac.new(
            APP_SECRET_KEY.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(encoded_sig)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64url_decode(encoded_payload).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(TOKEN_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_optional_user(request: Request) -> Optional[dict[str, Any]]:
    from backend.cache import cached_call
    from backend.store import get_user_store

    token = _extract_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    uid = payload.get("uid")
    if not uid:
        return None
    user = cached_call(f"user:{uid}", 20.0, lambda: get_user_store().get_user_by_id(uid))
    if not user:
        return None
    if int(payload.get("ver", 1)) != int(user.get("token_version") or 1):
        return None
    return user


def assert_not_banned(user: Optional[dict[str, Any]]) -> None:
    if user and user.get("is_banned"):
        reason = str(user.get("ban_reason") or "").strip()
        msg = f"Your account has been banned by an admin{': ' + reason if reason else '.'}"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)


def get_current_user(user: Optional[dict[str, Any]] = Depends(get_optional_user)) -> dict[str, Any]:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in to continue.",
        )
    assert_not_banned(user)
    return user


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this action.",
        )
    return user
