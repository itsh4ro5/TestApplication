from __future__ import annotations

import base64
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Generator, Iterable, Optional

import httpx

import backend.config as cfg

_INIT_LOCK = threading.RLock()
_SQLITE_LOCK = threading.RLock()
_INITIALIZED_TARGETS: set[str] = set()
_SHARED_HTTP_CLIENT: Optional[httpx.Client] = None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _get_http_client() -> httpx.Client:
    global _SHARED_HTTP_CLIENT
    with _INIT_LOCK:
        if _SHARED_HTTP_CLIENT is None or _SHARED_HTTP_CLIENT.is_closed:
            _SHARED_HTTP_CLIENT = httpx.Client(timeout=25.0)
        return _SHARED_HTTP_CLIENT


def is_turso_configured() -> bool:
    return bool(cfg.TURSO_DATABASE_URL.strip() and cfg.TURSO_AUTH_TOKEN.strip())


def _normalize_turso_http_url(raw_url: str) -> str:
    url = raw_url.strip().rstrip("/")
    for prefix in ("libsql://", "turso://", "turso//", "libsql//"):
        if url.lower().startswith(prefix):
            url = "https://" + url[len(prefix) :]
            break
    else:
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
    return url


class HybridRow(dict):
    """Row mapping supporting both dict key lookup (`row['id']`) and positional index (`row[0]`), plus `dict(row)`."""

    def __init__(self, columns: list[str], values: list[Any]):
        super().__init__(zip(columns, values))
        self._values = values
        self._columns = columns

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _encode_hrana_arg(val: Any) -> dict[str, Any]:
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    if isinstance(val, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(bytes(val)).decode("ascii")}
    return {"type": "text", "value": str(val)}


def _decode_hrana_cell(cell: dict[str, Any]) -> Any:
    ctype = cell.get("type")
    if ctype == "null" or ctype is None:
        return None
    if ctype == "integer":
        return int(cell["value"])
    if ctype == "float":
        return float(cell["value"])
    if ctype == "blob":
        b64 = cell.get("base64") or cell.get("value") or ""
        return base64.b64decode(b64)
    return cell.get("value", "")


class TursoCursor:
    def __init__(self, rows: list[HybridRow], rowcount: int = 0, lastrowid: Optional[int] = None):
        self._rows = rows
        self._pos = 0
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self) -> Optional[HybridRow]:
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self) -> list[HybridRow]:
        rem = self._rows[self._pos :]
        self._pos = len(self._rows)
        return rem


class TursoConnection:
    """Synchronous DB connection speaking Turso Hrana `/v2/pipeline` HTTP protocol."""

    def __init__(self, db_url: str, auth_token: str):
        self.base_http_url = _normalize_turso_http_url(db_url)
        self.auth_token = auth_token.strip()
        self._active_base_url = self.base_http_url
        self._baton: Optional[str] = None
        self._in_tx = False

    def _pipeline(self, requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"requests": requests}
        if self._baton:
            payload["baton"] = self._baton

        endpoint = f"{self._active_base_url}/v2/pipeline"
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Content-Type": "application/json",
        }
        client = _get_http_client()
        resp = client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

        self._baton = data.get("baton")
        if data.get("base_url"):
            self._active_base_url = str(data["base_url"]).rstrip("/")

        results = data.get("results", [])
        for item in results:
            if item.get("type") == "error":
                err = item.get("error") or {}
                raise RuntimeError(f"Turso SQL Error: {err.get('message', err)}")
        return results

    def begin(self) -> None:
        if not self._in_tx:
            self._pipeline(
                [
                    {"type": "execute", "stmt": {"sql": "PRAGMA foreign_keys = ON"}},
                    {"type": "execute", "stmt": {"sql": "BEGIN"}},
                ]
            )
            self._in_tx = True

    def _decode_result(self, item: dict[str, Any]) -> TursoCursor:
        res = item.get("response", {}).get("result", {})
        cols = [c.get("name", f"col_{i}") for i, c in enumerate(res.get("cols", []))]
        parsed_rows = [
            HybridRow(cols, [_decode_hrana_cell(cell) for cell in r]) for r in res.get("rows", [])
        ]
        last_id = res.get("last_insert_rowid")
        return TursoCursor(
            rows=parsed_rows,
            rowcount=int(res.get("affected_row_count", 0) or 0),
            lastrowid=int(last_id) if last_id is not None else None,
        )

    def execute(self, sql: str, params: Iterable[Any] = ()) -> TursoCursor:
        args = [_encode_hrana_arg(p) for p in params]
        results = self._pipeline([{"type": "execute", "stmt": {"sql": sql, "args": args}}])
        return self._decode_result(results[0])

    def execute_batch(self, statements: list[tuple[str, Iterable[Any]]]) -> list[TursoCursor]:
        reqs: list[dict[str, Any]] = [
            {
                "type": "execute",
                "stmt": {"sql": sql, "args": [_encode_hrana_arg(p) for p in params]},
            }
            for sql, params in statements
        ]
        close_inline = not self._in_tx
        if close_inline:
            reqs.append({"type": "close"})
        results = self._pipeline(reqs)
        if close_inline:
            self._baton = None
        return [self._decode_result(results[i]) for i in range(len(statements))]

    def executescript(self, statements: list[str]) -> None:
        reqs = [{"type": "execute", "stmt": {"sql": s}} for s in statements if s.strip()]
        if not reqs:
            return
        reqs.append({"type": "close"})
        self._pipeline(reqs)
        self._baton = None
        self._in_tx = False

    def commit(self) -> None:
        if self._in_tx and self._baton:
            self._pipeline([{"type": "execute", "stmt": {"sql": "COMMIT"}}, {"type": "close"}])
            self._baton = None
            self._in_tx = False

    def rollback(self) -> None:
        if self._in_tx and self._baton:
            try:
                self._pipeline([{"type": "execute", "stmt": {"sql": "ROLLBACK"}}, {"type": "close"}])
            finally:
                self._baton = None
                self._in_tx = False

    def close(self) -> None:
        if self._baton:
            try:
                self._pipeline([{"type": "close"}])
            except Exception:
                pass
            finally:
                self._baton = None
                self._in_tx = False


DDL_STATEMENTS: list[str] = [
    "PRAGMA foreign_keys = ON",
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL UNIQUE,
        display_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        avatar_color TEXT NOT NULL DEFAULT '#6366f1',
        firebase_uid TEXT,
        email TEXT,
        target_exam_id TEXT,
        target_exam_name TEXT NOT NULL DEFAULT '',
        needs_onboarding INTEGER NOT NULL DEFAULT 0,
        warnings_count INTEGER NOT NULL DEFAULT 0,
        last_warning_reason TEXT NOT NULL DEFAULT '',
        is_banned INTEGER NOT NULL DEFAULT 0,
        ban_reason TEXT NOT NULL DEFAULT '',
        token_version INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS exams (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        slug TEXT NOT NULL UNIQUE,
        parent_id TEXT,
        description TEXT NOT NULL DEFAULT '',
        icon TEXT NOT NULL DEFAULT 'layers',
        accent_color TEXT NOT NULL DEFAULT '#6366f1',
        source TEXT NOT NULL DEFAULT 'server',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (parent_id) REFERENCES exams(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tests (
        id TEXT PRIMARY KEY,
        exam_id TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        difficulty TEXT NOT NULL DEFAULT 'Standard',
        duration_minutes INTEGER NOT NULL DEFAULT 30,
        positive_marks REAL NOT NULL DEFAULT 2.0,
        negative_marks REAL NOT NULL DEFAULT 0.5,
        question_count INTEGER NOT NULL DEFAULT 0,
        sections_json TEXT NOT NULL DEFAULT '[]',
        questions_json TEXT NOT NULL DEFAULT '[]',
        raw_json TEXT NOT NULL DEFAULT '{}',
        file_name TEXT,
        created_by TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_tests_exam ON tests(exam_id)",
    """
    CREATE TABLE IF NOT EXISTS attempts (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        test_id TEXT NOT NULL,
        mode TEXT NOT NULL DEFAULT 'exam',
        status TEXT NOT NULL DEFAULT 'in_progress',
        answers_json TEXT NOT NULL DEFAULT '{}',
        marked_json TEXT NOT NULL DEFAULT '[]',
        timings_json TEXT NOT NULL DEFAULT '{}',
        score REAL NOT NULL DEFAULT 0,
        max_score REAL NOT NULL DEFAULT 0,
        correct_count INTEGER NOT NULL DEFAULT 0,
        wrong_count INTEGER NOT NULL DEFAULT 0,
        skipped_count INTEGER NOT NULL DEFAULT 0,
        accuracy REAL NOT NULL DEFAULT 0,
        time_taken_seconds INTEGER NOT NULL DEFAULT 0,
        started_at TEXT NOT NULL,
        completed_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_attempts_test ON attempts(test_id, status, score DESC)",
    "CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id, started_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS bookmarks (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        test_id TEXT NOT NULL,
        question_id TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        is_mistake INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        UNIQUE(user_id, test_id, question_id),
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS updates (
        id TEXT PRIMARY KEY,
        slug TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'latest_job',
        state_or_board TEXT NOT NULL DEFAULT 'Central',
        qualification_json TEXT NOT NULL DEFAULT '[]',
        short_info TEXT NOT NULL DEFAULT '',
        important_dates_json TEXT NOT NULL DEFAULT '{}',
        application_fee_json TEXT NOT NULL DEFAULT '{}',
        age_limit TEXT NOT NULL DEFAULT '',
        total_posts TEXT NOT NULL DEFAULT '',
        vacancies_json TEXT NOT NULL DEFAULT '[]',
        links_json TEXT NOT NULL DEFAULT '{}',
        linked_quiz_category TEXT NOT NULL DEFAULT '',
        syllabus_summary TEXT NOT NULL DEFAULT '',
        is_featured_ticker INTEGER NOT NULL DEFAULT 0,
        source_url TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'published',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_updates_cat_status ON updates(category, status, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_updates_status_created ON updates(status, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS study_materials (
        id TEXT PRIMARY KEY,
        slug TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        exam_category TEXT NOT NULL DEFAULT 'General',
        type TEXT NOT NULL DEFAULT 'Notes',
        language TEXT NOT NULL DEFAULT 'Bilingual (Hindi + English)',
        pdf_url TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'published',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_materials_type_cat ON study_materials(status, type, exam_category, created_at DESC)",
]


def _target_key(db_path: Optional[Path] = None) -> str:
    if is_turso_configured():
        return f"turso:{_normalize_turso_http_url(cfg.TURSO_DATABASE_URL)}"
    return f"sqlite:{str(Path(db_path or cfg.DATABASE_PATH).resolve())}"


def _open_local_sqlite(db_path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(db_path or cfg.DATABASE_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _ensure_user_columns(conn: Any) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    migrations = [
        ("firebase_uid", "ALTER TABLE users ADD COLUMN firebase_uid TEXT"),
        ("email", "ALTER TABLE users ADD COLUMN email TEXT"),
        ("target_exam_id", "ALTER TABLE users ADD COLUMN target_exam_id TEXT"),
        ("target_exam_name", "ALTER TABLE users ADD COLUMN target_exam_name TEXT NOT NULL DEFAULT ''"),
        ("needs_onboarding", "ALTER TABLE users ADD COLUMN needs_onboarding INTEGER NOT NULL DEFAULT 0"),
        ("warnings_count", "ALTER TABLE users ADD COLUMN warnings_count INTEGER NOT NULL DEFAULT 0"),
        ("last_warning_reason", "ALTER TABLE users ADD COLUMN last_warning_reason TEXT NOT NULL DEFAULT ''"),
        ("is_banned", "ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0"),
        ("ban_reason", "ALTER TABLE users ADD COLUMN ban_reason TEXT NOT NULL DEFAULT ''"),
        ("token_version", "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"),
    ]
    for col_name, ddl in migrations:
        if col_name not in cols:
            conn.execute(ddl)


def _ensure_exam_columns(conn: Any) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(exams)").fetchall()}
    if "parent_id" not in cols:
        conn.execute("ALTER TABLE exams ADD COLUMN parent_id TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_exams_parent ON exams(parent_id)")


def init_db(db_path: Optional[Path] = None) -> None:
    key = _target_key(db_path)
    with _INIT_LOCK:
        if is_turso_configured():
            conn = TursoConnection(cfg.TURSO_DATABASE_URL, cfg.TURSO_AUTH_TOKEN)
            try:
                conn.executescript(DDL_STATEMENTS)
                _ensure_exam_columns(conn)
                _ensure_user_columns(conn)
            finally:
                conn.close()
        else:
            conn = _open_local_sqlite(db_path)
            try:
                for stmt in DDL_STATEMENTS:
                    conn.execute(stmt)
                _ensure_exam_columns(conn)
                _ensure_user_columns(conn)
                conn.commit()
            finally:
                conn.close()
        _INITIALIZED_TARGETS.add(key)


def execute_read_batch(conn: Any, statements: list[tuple[str, Iterable[Any]]]) -> list[Any]:
    """Execute multiple read queries cleanly (1 HTTP pipeline call on Turso, sequential on SQLite)."""
    if hasattr(conn, "execute_batch"):
        return conn.execute_batch(statements)
    return [conn.execute(sql, tuple(params)) for sql, params in statements]


@contextmanager
def db_session(db_path: Optional[Path] = None, read_only: bool = False) -> Generator[Any, None, None]:
    key = _target_key(db_path)
    if key not in _INITIALIZED_TARGETS:
        with _INIT_LOCK:
            if key not in _INITIALIZED_TARGETS:
                init_db(db_path)

    if is_turso_configured():
        conn = TursoConnection(cfg.TURSO_DATABASE_URL, cfg.TURSO_AUTH_TOKEN)
        try:
            if not read_only:
                conn.begin()
            yield conn
            if not read_only:
                conn.commit()
        except Exception:
            if not read_only:
                conn.rollback()
            raise
        finally:
            conn.close()
    else:
        with _SQLITE_LOCK:
            conn = _open_local_sqlite(db_path)
            try:
                yield conn
                if not read_only:
                    conn.commit()
            except Exception:
                if not read_only:
                    conn.rollback()
                raise
            finally:
                conn.close()


def check_db_status() -> dict[str, Any]:
    start = time.perf_counter()
    try:
        with db_session(read_only=True) as conn:
            c1, c2, c3 = execute_read_batch(
                conn,
                [
                    ("SELECT COUNT(*) FROM exams", ()),
                    ("SELECT COUNT(*) FROM tests", ()),
                    ("SELECT COUNT(*) FROM users", ()),
                ],
            )
            exams_count = c1.fetchone()[0]
            tests_count = c2.fetchone()[0]
            users_count = c3.fetchone()[0]
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "engine": "turso" if is_turso_configured() else "sqlite",
            "connected": True,
            "latency_ms": latency_ms,
            "url_host": (
                _normalize_turso_http_url(cfg.TURSO_DATABASE_URL).replace("https://", "")
                if is_turso_configured()
                else str(cfg.DATABASE_PATH.name)
            ),
            "counts": {
                "exams": exams_count,
                "tests": tests_count,
                "users": users_count,
            },
        }
    except Exception as exc:
        return {
            "engine": "turso" if is_turso_configured() else "sqlite",
            "connected": False,
            "error": str(exc),
        }
