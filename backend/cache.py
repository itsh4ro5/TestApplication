from __future__ import annotations

import threading
import time
from typing import Any, Callable, TypeVar

import backend.config as cfg

T = TypeVar("T")

_LOCK = threading.RLock()
_STORE: dict[str, tuple[float, Any]] = {}


def cache_namespace() -> str:
    """Scope cache keys to the active DB config so dynamic config switches/tests never collide."""
    return "|".join(
        [
            str(cfg.DATABASE_PATH),
            cfg.TURSO_DATABASE_URL.strip(),
            cfg.MONGODB_URI.strip(),
            cfg.MONGODB_DB_NAME.strip(),
            cfg.USER_DB_BACKEND.strip(),
            cfg.FIREBASE_PROJECT_ID.strip(),
        ]
    )


def get_cached(key: str) -> tuple[bool, Any]:
    now = time.monotonic()
    scoped = f"{cache_namespace()}::{key}"
    with _LOCK:
        item = _STORE.get(scoped)
        if not item:
            return False, None
        expires_at, val = item
        if expires_at < now:
            _STORE.pop(scoped, None)
            return False, None
        return True, val


def set_cached(key: str, val: Any, ttl_seconds: float) -> Any:
    scoped = f"{cache_namespace()}::{key}"
    expires_at = time.monotonic() + max(0.5, ttl_seconds)
    with _LOCK:
        _STORE[scoped] = (expires_at, val)
    return val


def cached_call(key: str, ttl_seconds: float, loader: Callable[[], T]) -> T:
    hit, val = get_cached(key)
    if hit:
        return val  # type: ignore[return-value]
    result = loader()
    return set_cached(key, result, ttl_seconds)  # type: ignore[return-value]


def invalidate_prefix(prefix: str) -> None:
    ns_prefix = f"{cache_namespace()}::{prefix}"
    with _LOCK:
        doomed = [k for k in _STORE if k.startswith(ns_prefix)]
        for k in doomed:
            _STORE.pop(k, None)


def clear_all_caches() -> None:
    with _LOCK:
        _STORE.clear()
