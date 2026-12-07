from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from collections import defaultdict
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import HTTPException, Request, UploadFile, status

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_SAFE_DATA_IMAGE_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|gif|webp);base64,[A-Za-z0-9+/=]+$", re.IGNORECASE)


class SlidingWindowLimiter:
    """Thread-safe in-memory rate limiter with automatic stale-bucket pruning."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = defaultdict(list)

    def _prune_stale_unlocked(self, now: float, max_window: float) -> None:
        if len(self._hits) < 1500:
            return
        empty_keys = [
            k for k, vals in self._hits.items() if not vals or (now - vals[-1]) >= max_window
        ]
        for k in empty_keys:
            self._hits.pop(k, None)

    def check(self, key: str, max_hits: int, window_seconds: int, detail: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune_stale_unlocked(now, window_seconds)
            recent = [ts for ts in self._hits[key] if (now - ts) < window_seconds]
            self._hits[key] = recent
            if len(recent) >= max_hits:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)

    def hit(self, key: str, max_hits: int, window_seconds: int, detail: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune_stale_unlocked(now, window_seconds)
            recent = [ts for ts in self._hits[key] if (now - ts) < window_seconds]
            if len(recent) >= max_hits:
                self._hits[key] = recent
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)
            recent.append(now)
            self._hits[key] = recent

    def record(self, key: str, window_seconds: int = 300) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune_stale_unlocked(now, window_seconds)
            recent = [ts for ts in self._hits[key] if (now - ts) < window_seconds]
            recent.append(now)
            self._hits[key] = recent

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


LIMITER = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    cf_ip = request.headers.get("cf-connecting-ip", "").strip()
    if cf_ip and len(cf_ip) <= 64:
        return cf_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def sanitize_filename(name: Optional[str], fallback: str = "download.json") -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", (name or "").strip()).strip("._")
    if not cleaned:
        return fallback
    return cleaned[:100]


def sanitize_image_url(raw_url: Any) -> Optional[str]:
    if raw_url is None:
        return None
    val = str(raw_url).strip()
    if not val or len(val) > 200_000:
        return None
    low = val.lower()
    if low.startswith("data:"):
        return val if _SAFE_DATA_IMAGE_RE.match(val) else None
    parsed = urlparse(val)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return val
    return None


def sanitize_http_url(raw_url: Any, max_len: int = 2000) -> str:
    """Allow strictly http/https external URLs (rejects javascript:, data:, file:, control chars)."""
    if raw_url is None:
        return ""
    val = str(raw_url).strip()
    if not val or len(val) > max_len:
        return ""
    if any(ch in val for ch in ("\r", "\n", "\x00")):
        return ""
    parsed = urlparse(val)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return val
    return ""


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_fetch_url(raw_url: Any, check_dns: bool = False) -> str:
    """Validate an outbound fetch URL and block loopback/private/metadata SSRF targets."""
    cleaned = sanitize_http_url(raw_url)
    if not cleaned:
        raise ValueError("Feed URL must start with http:// or https://")

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("Feed URL is missing a valid hostname.")

    blocked_hosts = {
        "localhost",
        "metadata.google.internal",
        "metadata",
        "169.254.169.254",
    }
    if host in blocked_hosts or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Private or local feed hosts are not permitted.")

    if _is_blocked_ip(host):
        raise ValueError("Private, loopback, or reserved IP addresses are not permitted.")

    if check_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve host '{host}'.") from exc
        for info in infos:
            addr = info[4][0]
            if _is_blocked_ip(addr):
                raise ValueError(f"Host '{host}' resolved to a blocked private IP.")

    return cleaned


async def read_limited_upload(file: UploadFile, max_bytes: int, label: str = "File") -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(min(256 * 1024, max_bytes + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            mb = round(max_bytes / (1024 * 1024), 1)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"{label} exceeds the {mb} MB safety limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)
