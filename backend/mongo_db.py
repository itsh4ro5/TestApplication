from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional
from urllib.parse import urlparse

from pymongo import ASCENDING, DESCENDING, MongoClient

import backend.config as cfg

_LOCK = threading.RLock()
_MONGO_CLIENT: Optional[MongoClient] = None
_MONGO_URI_KEY: str = ""
_INDEXES_INITIALIZED: set[str] = set()


def is_mongo_configured() -> bool:
    return bool(cfg.MONGODB_URI.strip())


def get_mongo_db():
    global _MONGO_CLIENT, _MONGO_URI_KEY
    uri = cfg.MONGODB_URI.strip()
    db_name = cfg.MONGODB_DB_NAME.strip() or "testflow"
    if not uri:
        raise RuntimeError("MONGODB_URI is not configured.")

    with _LOCK:
        if _MONGO_CLIENT is None or _MONGO_URI_KEY != uri:
            _MONGO_CLIENT = MongoClient(
                uri,
                serverSelectionTimeoutMS=8000,
                connectTimeoutMS=5000,
                socketTimeoutMS=10000,
                minPoolSize=1,
                maxPoolSize=24,
                retryWrites=True,
            )
            _MONGO_URI_KEY = uri
        db = _MONGO_CLIENT[db_name]
        key = f"{uri}::{db_name}"
        if key not in _INDEXES_INITIALIZED:
            _ensure_indexes(db)
            _INDEXES_INITIALIZED.add(key)
        return db


def _ensure_indexes(db) -> None:
    db.users.create_index([("id", ASCENDING)], unique=True)
    db.users.create_index([("username", ASCENDING)], unique=True)
    db.attempts.create_index([("id", ASCENDING)], unique=True)
    db.attempts.create_index([("test_id", ASCENDING), ("status", ASCENDING), ("score", DESCENDING)])
    db.attempts.create_index([("user_id", ASCENDING), ("started_at", DESCENDING)])
    db.bookmarks.create_index([("id", ASCENDING)], unique=True)
    db.bookmarks.create_index(
        [("user_id", ASCENDING), ("test_id", ASCENDING), ("question_id", ASCENDING)],
        unique=True,
    )
    db.updates.create_index([("id", ASCENDING)], unique=True)
    db.updates.create_index([("slug", ASCENDING)], unique=True)
    db.updates.create_index([("category", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)])
    db.updates.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    db.study_materials.create_index([("id", ASCENDING)], unique=True)
    db.study_materials.create_index([("slug", ASCENDING)], unique=True)
    db.study_materials.create_index([("status", ASCENDING), ("type", ASCENDING), ("exam_category", ASCENDING)])


def _safe_mongo_host(uri: str) -> str:
    try:
        parsed = urlparse(uri)
        return parsed.hostname or "mongodb-atlas"
    except Exception:
        return "mongodb"


def check_mongo_status() -> dict[str, Any]:
    if not is_mongo_configured():
        return {"configured": False, "connected": False, "engine": "sql_fallback"}
    try:
        db = get_mongo_db()
        ping_start = time.perf_counter()
        db.command("ping")
        ping_ms = round((time.perf_counter() - ping_start) * 1000, 1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_users = pool.submit(
                lambda: db.users.estimated_document_count()
                if hasattr(db.users, "estimated_document_count")
                else db.users.count_documents({})
            )
            f_attempts = pool.submit(lambda: db.attempts.count_documents({"status": "completed"}))
            users_count = int(f_users.result())
            attempts_count = int(f_attempts.result())
        return {
            "configured": True,
            "connected": True,
            "engine": "mongodb",
            "latency_ms": ping_ms,
            "host": _safe_mongo_host(cfg.MONGODB_URI),
            "db_name": cfg.MONGODB_DB_NAME,
            "counts": {
                "users": users_count,
                "completed_attempts": attempts_count,
            },
        }
    except Exception as exc:
        return {
            "configured": True,
            "connected": False,
            "engine": "mongodb",
            "host": _safe_mongo_host(cfg.MONGODB_URI),
            "error": str(exc),
        }
