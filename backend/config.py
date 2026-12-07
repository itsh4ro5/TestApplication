from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_database_path() -> Path:
    raw = os.environ.get("DATABASE_PATH", "").strip()
    if not raw:
        return DATA_DIR / "testapp.db"
    p = Path(raw)
    return p if p.is_absolute() else (BASE_DIR / p)


def _resolve_secret_key() -> str:
    env_key = os.environ.get("APP_SECRET_KEY", "").strip()
    if env_key and env_key != "change-this-to-a-long-random-secret":
        return env_key
    secret_file = DATA_DIR / ".secret_key"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def _parse_firebase_web_config() -> dict[str, Any]:
    raw = (
        os.environ.get("FIREBASE_WEB_CONFIG", "").strip()
        or os.environ.get("FIREBASE_CONFIG", "").strip()
    )
    parsed: dict[str, Any] = {}
    if raw:
        try:
            cleaned = raw.strip().strip("'").strip('"')
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                parsed.update(obj)
        except json.JSONDecodeError:
            pass

    for env_name, key_name in (
        ("FIREBASE_API_KEY", "apiKey"),
        ("FIREBASE_AUTH_DOMAIN", "authDomain"),
        ("FIREBASE_PROJECT_ID", "projectId"),
        ("FIREBASE_APP_ID", "appId"),
        ("FIREBASE_STORAGE_BUCKET", "storageBucket"),
        ("FIREBASE_MESSAGING_SENDER_ID", "messagingSenderId"),
    ):
        val = os.environ.get(env_name, "").strip()
        if val:
            parsed[key_name] = val

    if parsed.get("projectId") and not parsed.get("authDomain"):
        parsed["authDomain"] = f"{parsed['projectId']}.firebaseapp.com"
    return parsed


DATABASE_PATH: Path = _resolve_database_path()
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

TURSO_DATABASE_URL: str = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN: str = os.environ.get("TURSO_AUTH_TOKEN", "").strip()

MONGODB_URI: str = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DB_NAME: str = os.environ.get("MONGODB_DB_NAME", "testflow").strip() or "testflow"

FIREBASE_WEB_CONFIG: dict[str, Any] = _parse_firebase_web_config()
FIREBASE_PROJECT_ID: str = str(
    os.environ.get("FIREBASE_PROJECT_ID", "").strip() or FIREBASE_WEB_CONFIG.get("projectId", "")
).strip()
FIREBASE_SERVICE_ACCOUNT_JSON: str = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
FIREBASE_CREDENTIALS_PATH: str = (
    os.environ.get("FIREBASE_CREDENTIALS_PATH", "").strip()
    or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
)
USER_DB_BACKEND: str = (os.environ.get("USER_DB_BACKEND", "auto").strip().lower() or "auto")

APP_SECRET_KEY: str = _resolve_secret_key()
ADMIN_USERNAME: str = os.environ.get("ADMIN_USERNAME", "").strip().lower()
ALLOWED_ORIGINS: list[str] = [
    o.strip().rstrip("/")
    for o in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]
ENABLE_API_DOCS: bool = os.environ.get("ENABLE_API_DOCS", "false").strip().lower() in ("1", "true", "yes")

# Part 4: Auto-Updater (Gemini AI + WhatsApp Draft Alerts)
GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
WHATSAPP_PROVIDER: str = (os.environ.get("WHATSAPP_PROVIDER", "none").strip().lower() or "none")
WHATSAPP_PHONE: str = os.environ.get("WHATSAPP_PHONE", "").strip()
CALLMEBOT_APIKEY: str = os.environ.get("CALLMEBOT_APIKEY", "").strip()
WHATSAPP_CLOUD_TOKEN: str = os.environ.get("WHATSAPP_CLOUD_TOKEN", "").strip()
WHATSAPP_PHONE_NUMBER_ID: str = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
WHATSAPP_WEBHOOK_URL: str = os.environ.get("WHATSAPP_WEBHOOK_URL", "").strip()
AUTO_FETCH_ENABLED: bool = os.environ.get("AUTO_FETCH_ENABLED", "false").strip().lower() in ("1", "true", "yes")
AUTO_FETCH_INTERVAL_MINUTES: int = max(15, int(os.environ.get("AUTO_FETCH_INTERVAL_MINUTES", "60")))
AUTO_FETCH_FEEDS: list[str] = [
    u.strip()
    for u in os.environ.get("AUTO_FETCH_FEEDS", "").split(",")
    if u.strip()
]

HOST: str = os.environ.get("HOST", "0.0.0.0")
PORT: int = int(os.environ.get("PORT", "8000"))

FRONTEND_DIST_DIR: Path = BASE_DIR / "frontend" / "dist"
