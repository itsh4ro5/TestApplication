from __future__ import annotations

from contextlib import asynccontextmanager
import threading
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend import config as cfg
from backend.config import FRONTEND_DIST_DIR
from backend.db import init_db, is_turso_configured
from backend.firebase_db import (
    get_firebase_app,
    is_firebase_auth_configured,
    is_firestore_configured,
)
from backend.mongo_db import get_mongo_db, is_mongo_configured
from backend.auto_updater import start_auto_updater_worker, stop_auto_updater_worker
from backend.portal_store import get_portal_summary_cached
from backend.routes import (
    admin_routes,
    attempt_routes,
    auth_routes,
    exam_routes,
    leaderboard_routes,
    portal_routes,
)
from backend.seed import ensure_seed_data
from backend.store import (
    active_user_db_engine,
    get_global_counts_cached,
    list_exams_cached,
    list_tests_base_cached,
    maybe_cleanup_expired_mistakes,
)


def _prewarm_connections_and_caches() -> None:
    try:
        if is_mongo_configured():
            get_mongo_db().command("ping")
        if is_firestore_configured():
            get_firebase_app()
        exams = list_exams_cached()
        tests = list_tests_base_cached()
        get_global_counts_cached([t["id"] for t in tests])
        get_portal_summary_cached()
        _ = exams
    except Exception:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    ensure_seed_data()
    maybe_cleanup_expired_mistakes(days=7, force=True)
    threading.Thread(target=_prewarm_connections_and_caches, daemon=True).start()
    start_auto_updater_worker()
    try:
        yield
    finally:
        stop_auto_updater_worker()


app = FastAPI(
    title="TestApp — Open Exam Practice & Leaderboard Platform",
    version="2.2.0",
    lifespan=lifespan,
    docs_url="/docs" if cfg.ENABLE_API_DOCS else None,
    redoc_url="/redoc" if cfg.ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if cfg.ENABLE_API_DOCS else None,
)

_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' https://apis.google.com https://accounts.google.com https://www.gstatic.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "img-src 'self' data: https: http:; "
    "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com https://*.firebaseio.com https://*.firebaseapp.com https://apis.google.com https://accounts.google.com; "
    "frame-src https://accounts.google.com https://*.firebaseapp.com https://apis.google.com; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def _extract_origin_host(url_or_origin: str) -> str:
    try:
        parsed = urlparse(url_or_origin)
        return (parsed.netloc or "").lower()
    except Exception:
        return ""


@app.middleware("http")
async def security_and_csrf_middleware(request: Request, call_next):
    path = request.url.path
    # Block cross-site CSRF on state-changing API routes using cookie/browser Origin
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and path.startswith("/api/"):
        origin = request.headers.get("origin", "").strip()
        referer = request.headers.get("referer", "").strip()
        source_origin = origin or referer
        if source_origin:
            src_clean = source_origin.rstrip("/")
            src_host = _extract_origin_host(src_clean)
            expected_hosts = {
                h.lower()
                for h in (
                    request.headers.get("x-forwarded-host", ""),
                    request.headers.get("host", ""),
                )
                if h
            }
            allowed_origin_exact = src_clean in cfg.ALLOWED_ORIGINS
            same_host = bool(src_host and src_host in expected_hosts)
            if not (same_host or allowed_origin_exact):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-origin state-changing request blocked."},
                )

    response = await call_next(request)

    # Hardened browser security headers
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")

    content_type = response.headers.get("content-type", "")
    if "text/html" in content_type.lower():
        response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)

    if path.startswith(("/api/auth/", "/api/admin/", "/api/attempts/", "/api/bookmarks", "/api/leaderboard")):
        response.headers.setdefault("Cache-Control", "no-store")

    return response


app.add_middleware(GZipMiddleware, minimum_size=500)
if cfg.ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

app.include_router(auth_routes.router)
app.include_router(exam_routes.router)
app.include_router(attempt_routes.router)
app.include_router(leaderboard_routes.router)
app.include_router(portal_routes.router)
app.include_router(admin_routes.router)


@app.get("/api/health")
def health():
    test_db = "turso" if is_turso_configured() else "sqlite"
    user_db = active_user_db_engine()
    return {
        "status": "ok",
        "db_engine": test_db,
        "test_db": test_db,
        "user_db": user_db,
        "firebase_auth": is_firebase_auth_configured(),
        "firestore": is_firestore_configured(),
    }


class CachedStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope) -> Response:
        resp = await super().get_response(path, scope)
        if resp.status_code == 200:
            resp.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        return resp


if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", CachedStaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        clean_path = full_path.strip("/")
        if clean_path == "api" or clean_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if not cfg.ENABLE_API_DOCS and clean_path in ("docs", "redoc", "openapi.json"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST_DIR.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        index_file = FRONTEND_DIST_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file), headers={"Cache-Control": "no-cache"})
        raise HTTPException(status_code=404, detail="Frontend build not found")
