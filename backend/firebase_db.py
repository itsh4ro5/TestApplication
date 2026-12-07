from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

import firebase_admin
from firebase_admin import auth as fb_auth
from firebase_admin import credentials, firestore
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

import backend.config as cfg

logger = logging.getLogger(__name__)

_LOCK = threading.RLock()
_FB_APP: Optional[firebase_admin.App] = None
_FIRESTORE_CLIENT = None
_GOOGLE_REQ = google_requests.Request()
_MIRROR_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="fb-mirror")


def get_firebase_web_config() -> dict[str, Any]:
    web_cfg = dict(cfg.FIREBASE_WEB_CONFIG)
    if web_cfg.get("apiKey") and web_cfg.get("projectId"):
        return web_cfg
    return {}


def is_firebase_auth_configured() -> bool:
    return bool(get_firebase_web_config() or is_firestore_configured())


def _resolve_service_account_info() -> Optional[dict[str, Any] | str]:
    raw_json = cfg.FIREBASE_SERVICE_ACCOUNT_JSON.strip()
    if raw_json:
        cleaned = raw_json.strip().strip("'").strip('"')
        return json.loads(cleaned)

    cred_path = cfg.FIREBASE_CREDENTIALS_PATH.strip()
    if cred_path:
        p = Path(cred_path)
        if not p.is_absolute():
            p = cfg.BASE_DIR / p
        if p.exists():
            return str(p)
    return None


def is_firestore_configured() -> bool:
    try:
        return _resolve_service_account_info() is not None
    except Exception:
        return False


def get_firebase_app() -> Optional[firebase_admin.App]:
    global _FB_APP
    with _LOCK:
        if _FB_APP is not None:
            return _FB_APP
        if firebase_admin._apps:
            _FB_APP = firebase_admin.get_app()
            return _FB_APP

        sa = _resolve_service_account_info()
        if sa is None:
            return None

        cred = credentials.Certificate(sa)
        opts = {"projectId": cfg.FIREBASE_PROJECT_ID} if cfg.FIREBASE_PROJECT_ID else None
        _FB_APP = firebase_admin.initialize_app(cred, options=opts)
        return _FB_APP


def get_firestore_client():
    global _FIRESTORE_CLIENT
    with _LOCK:
        if _FIRESTORE_CLIENT is not None:
            return _FIRESTORE_CLIENT
        app = get_firebase_app()
        if app is None:
            raise RuntimeError(
                "Firestore credentials missing. Set FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_PATH."
            )
        _FIRESTORE_CLIENT = firestore.client(app=app)
        return _FIRESTORE_CLIENT


def verify_firebase_id_token(token: str) -> dict[str, Any]:
    """Verify a Firebase ID token via Admin SDK (if initialized) or Google public certs."""
    app = get_firebase_app()
    if app is not None:
        return fb_auth.verify_id_token(token, app=app)

    project_id = cfg.FIREBASE_PROJECT_ID or str(cfg.FIREBASE_WEB_CONFIG.get("projectId") or "").strip()
    if not project_id:
        raise RuntimeError("FIREBASE_PROJECT_ID (or FIREBASE_WEB_CONFIG) is required to verify Firebase login.")

    decoded = google_id_token.verify_firebase_token(token, _GOOGLE_REQ, audience=project_id)
    if not decoded:
        raise ValueError("Invalid Firebase ID token.")
    return decoded


def check_firestore_status() -> dict[str, Any]:
    web_cfg = get_firebase_web_config()
    if not is_firestore_configured():
        return {
            "configured": False,
            "auth_ready": bool(web_cfg),
            "connected": False,
            "project_id": cfg.FIREBASE_PROJECT_ID or None,
        }

    start = time.perf_counter()
    try:
        db = get_firestore_client()
        list(db.collection("users").limit(1).stream())
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "configured": True,
            "auth_ready": bool(web_cfg),
            "connected": True,
            "engine": "firestore",
            "latency_ms": latency_ms,
            "project_id": cfg.FIREBASE_PROJECT_ID or getattr(db, "project", None),
        }
    except Exception as exc:
        return {
            "configured": True,
            "auth_ready": bool(web_cfg),
            "connected": False,
            "engine": "firestore",
            "project_id": cfg.FIREBASE_PROJECT_ID or None,
            "error": str(exc),
        }


def _mirror_user_sync(user_doc: dict[str, Any]) -> None:
    try:
        db = get_firestore_client()
        safe = {k: v for k, v in user_doc.items() if k not in ("password_hash", "_id")}
        db.collection("users").document(user_doc["id"]).set(safe, merge=True)
    except Exception as exc:
        logger.debug("Firestore user mirror skipped: %s", exc)


def mirror_user_to_firestore(user_doc: dict[str, Any]) -> None:
    if not is_firestore_configured():
        return
    _MIRROR_POOL.submit(_mirror_user_sync, dict(user_doc))


def _mirror_leaderboard_sync(test_id: str, top_entries: list[dict[str, Any]]) -> None:
    try:
        db = get_firestore_client()
        db.collection("leaderboards").document(test_id).set(
            {"test_id": test_id, "top_entries": top_entries}
        )
    except Exception as exc:
        logger.debug("Firestore leaderboard mirror skipped: %s", exc)


def mirror_leaderboard_to_firestore(test_id: str, entries: list[dict[str, Any]]) -> None:
    if not is_firestore_configured():
        return
    _MIRROR_POOL.submit(_mirror_leaderboard_sync, test_id, list(entries[:25]))
