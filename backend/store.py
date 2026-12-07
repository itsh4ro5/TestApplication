from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from backend import config as cfg
from backend.auth import hash_password
from backend.cache import cached_call, invalidate_prefix
from backend.db import db_session, execute_read_batch, is_turso_configured, utc_days_ago, utc_now
from backend.firebase_db import (
    get_firestore_client,
    is_firestore_configured,
    mirror_user_to_firestore,
)
from backend.mongo_db import get_mongo_db, is_mongo_configured

ACCENT_PALETTE = [
    "#6366f1",
    "#06b6d4",
    "#8b5cf6",
    "#ec4899",
    "#10b981",
    "#f59e0b",
    "#3b82f6",
]

USER_PUBLIC_FIELDS = (
    "id",
    "username",
    "display_name",
    "role",
    "avatar_color",
    "email",
    "target_exam_id",
    "target_exam_name",
    "needs_onboarding",
    "warnings_count",
    "last_warning_reason",
    "is_banned",
    "ban_reason",
    "token_version",
    "created_at",
)

_CLEANUP_LOCK = threading.Lock()
_LAST_MISTAKE_CLEANUP_TS = 0.0
_CLEANUP_INTERVAL_SECONDS = 3600.0


def invalidate_catalog_cache() -> None:
    invalidate_prefix("catalog:")


def invalidate_user_cache(user_id: Optional[str] = None) -> None:
    if user_id:
        invalidate_prefix(f"user:{user_id}")
        invalidate_prefix(f"ubundle:{user_id}")
    else:
        invalidate_prefix("user:")
        invalidate_prefix("ubundle:")
    invalidate_prefix("counts:")
    invalidate_prefix("admin_users:")
    invalidate_prefix("lb:")


def invalidate_stats_cache(user_id: Optional[str] = None) -> None:
    if user_id:
        invalidate_prefix(f"ubundle:{user_id}")
    else:
        invalidate_prefix("ubundle:")
    invalidate_prefix("counts:")
    invalidate_prefix("admin_users:")
    invalidate_prefix("lb:")


def slugify(text: str, fallback: str = "exam") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return cleaned[:60] or fallback


def unique_exam_slug(conn, desired_name: str, exclude_id: Optional[str] = None) -> str:
    base = slugify(desired_name, "exam")
    candidate = base
    counter = 2
    while True:
        row = conn.execute(
            "SELECT id FROM exams WHERE slug = ? AND (? IS NULL OR id != ?)",
            (candidate, exclude_id, exclude_id),
        ).fetchone()
        if not row:
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def upsert_test_record(
    conn,
    exam_id: str,
    normalized: dict[str, Any],
    raw_json_str: str,
    file_name: Optional[str] = None,
    difficulty: str = "Standard",
    created_by: Optional[str] = None,
    test_id: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now()
    sections_json = json.dumps(normalized.get("sections", []), ensure_ascii=False)
    questions_json = json.dumps(normalized["questions"], ensure_ascii=False)
    q_count = len(normalized["questions"])

    if test_id:
        existing = conn.execute("SELECT id FROM tests WHERE id = ?", (test_id,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE tests
                SET exam_id = ?, title = ?, description = ?, difficulty = ?, duration_minutes = ?,
                    positive_marks = ?, negative_marks = ?, question_count = ?,
                    sections_json = ?, questions_json = ?, raw_json = ?,
                    file_name = COALESCE(?, file_name), updated_at = ?
                WHERE id = ?
                """,
                (
                    exam_id,
                    normalized["title"],
                    normalized.get("description", ""),
                    difficulty,
                    normalized["duration_minutes"],
                    normalized["positive_marks"],
                    normalized["negative_marks"],
                    q_count,
                    sections_json,
                    questions_json,
                    raw_json_str,
                    file_name,
                    now,
                    test_id,
                ),
            )
            return dict(conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone())

    new_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO tests (
            id, exam_id, title, description, difficulty, duration_minutes,
            positive_marks, negative_marks, question_count,
            sections_json, questions_json, raw_json,
            file_name, created_by, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id,
            exam_id,
            normalized["title"],
            normalized.get("description", ""),
            difficulty,
            normalized["duration_minutes"],
            normalized["positive_marks"],
            normalized["negative_marks"],
            q_count,
            sections_json,
            questions_json,
            raw_json_str,
            file_name,
            created_by,
            now,
            now,
        ),
    )
    return dict(conn.execute("SELECT * FROM tests WHERE id = ?", (new_id,)).fetchone())


def _clean_doc(doc: Optional[dict[str, Any]], include_password: bool = False) -> Optional[dict[str, Any]]:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k != "_id"}
    if not include_password:
        out.pop("password_hash", None)
    out["email"] = out.get("email") or None
    out["target_exam_id"] = out.get("target_exam_id") or None
    out["target_exam_name"] = str(out.get("target_exam_name") or "")
    out["needs_onboarding"] = bool(out.get("needs_onboarding", False))
    out["warnings_count"] = int(out.get("warnings_count") or 0)
    out["last_warning_reason"] = str(out.get("last_warning_reason") or "")
    out["is_banned"] = bool(out.get("is_banned", False))
    out["ban_reason"] = str(out.get("ban_reason") or "")
    out["token_version"] = int(out.get("token_version") or 1)
    return out


def _attempt_sort_key(a: dict[str, Any]) -> tuple[str, str]:
    return (
        str(a.get("completed_at") or a.get("started_at") or ""),
        str(a.get("started_at") or ""),
    )


def _dedupe_user_attempts(attempts: list[dict[str, Any]], limit: int = 50) -> list[dict[str, Any]]:
    ordered = sorted(
        attempts,
        key=lambda a: (str(a.get("started_at") or ""), str(a.get("completed_at") or "")),
        reverse=True,
    )
    counts_by_test: dict[str, int] = defaultdict(int)
    latest_by_test: dict[str, dict[str, Any]] = {}
    ordered_test_ids: list[str] = []

    for a in ordered:
        tid = a["test_id"]
        counts_by_test[tid] += 1
        if tid not in latest_by_test:
            latest_by_test[tid] = dict(a)
            ordered_test_ids.append(tid)

    result: list[dict[str, Any]] = []
    for tid in ordered_test_ids[:limit]:
        item = latest_by_test[tid]
        item["attempt_number"] = counts_by_test[tid]
        result.append(item)
    return result


def _compute_user_summary_from_attempts(completed_attempts: list[dict[str, Any]]) -> dict[str, Any]:
    if not completed_attempts:
        return {
            "completed_tests": 0,
            "total_attempts": 0,
            "avg_accuracy": 0,
            "total_score": 0.0,
            "total_correct": 0,
        }
    ordered = sorted(completed_attempts, key=_attempt_sort_key, reverse=True)
    latest_by_test: dict[str, dict[str, Any]] = {}
    for a in ordered:
        tid = a["test_id"]
        if tid not in latest_by_test:
            latest_by_test[tid] = a

    unique_latest = list(latest_by_test.values())
    cnt = len(unique_latest)
    avg_acc = round(sum(float(d.get("accuracy", 0)) for d in unique_latest) / max(1, cnt), 1)
    tot_score = round(sum(float(d.get("score", 0)) for d in unique_latest), 2)
    tot_corr = sum(int(d.get("correct_count", 0)) for d in unique_latest)
    return {
        "completed_tests": cnt,
        "total_attempts": len(completed_attempts),
        "avg_accuracy": avg_acc,
        "total_score": tot_score,
        "total_correct": tot_corr,
    }


def _compute_user_test_best_from_attempts(completed_attempts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in completed_attempts:
        tid = d["test_id"]
        sc = float(d.get("score", 0))
        acc = float(d.get("accuracy", 0))
        prev = out.get(tid)
        if not prev:
            out[tid] = {"test_id": tid, "best_score": sc, "best_accuracy": acc, "my_attempts": 1}
        else:
            prev["best_score"] = max(prev["best_score"], sc)
            prev["best_accuracy"] = max(prev["best_accuracy"], acc)
            prev["my_attempts"] += 1
    return out


def enrich_exam_hierarchy(raw_exams: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute parent/child folder paths, depths, direct counts, and recursive subtree rollups."""
    by_id: dict[str, dict[str, Any]] = {}
    children_map: dict[str, list[str]] = {}
    for raw in raw_exams:
        item = dict(raw)
        item["parent_id"] = item.get("parent_id") or None
        item["direct_test_count"] = int(item.get("test_count") or 0)
        item["direct_questions"] = int(item.get("total_questions") or 0)
        by_id[item["id"]] = item
        pid = item["parent_id"]
        if pid:
            children_map.setdefault(pid, []).append(item["id"])

    def _collect_descendants(root_id: str) -> list[str]:
        visited: set[str] = set()
        order: list[str] = []
        stack = [root_id]
        while stack:
            cur = stack.pop()
            if cur in visited or cur not in by_id:
                continue
            visited.add(cur)
            order.append(cur)
            for cid in children_map.get(cur, []):
                if cid not in visited:
                    stack.append(cid)
        return order

    enriched: list[dict[str, Any]] = []
    for raw in raw_exams:
        item = dict(by_id[raw["id"]])
        path_parts: list[str] = []
        cur_id: Optional[str] = item["id"]
        seen: set[str] = set()
        while cur_id and cur_id not in seen and cur_id in by_id:
            seen.add(cur_id)
            path_parts.append(str(by_id[cur_id]["name"]))
            cur_id = by_id[cur_id].get("parent_id")
        path_parts.reverse()

        descendants = _collect_descendants(item["id"])
        item["depth"] = max(0, len(path_parts) - 1)
        item["full_path"] = " › ".join(path_parts)
        item["subfolder_count"] = len(children_map.get(item["id"], []))
        item["descendant_ids"] = descendants
        item["test_count"] = sum(by_id[did]["direct_test_count"] for did in descendants)
        item["total_questions"] = sum(by_id[did]["direct_questions"] for did in descendants)
        enriched.append(item)

    enriched.sort(key=lambda e: e["depth"])
    return enriched


def get_exam_descendant_ids(exams: list[dict[str, Any]], root_id: str) -> list[str]:
    match = next((e for e in exams if e["id"] == root_id), None)
    if match and isinstance(match.get("descendant_ids"), list):
        return list(match["descendant_ids"])
    return [root_id]


def list_exams_cached() -> list[dict[str, Any]]:
    def _load() -> list[dict[str, Any]]:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        """
                        SELECT
                            e.*,
                            COUNT(DISTINCT t.id) AS test_count,
                            COALESCE(SUM(t.question_count), 0) AS total_questions
                        FROM exams e
                        LEFT JOIN tests t ON t.exam_id = e.id
                        GROUP BY e.id
                        ORDER BY e.updated_at DESC
                        """,
                        (),
                    )
                ],
            )
            return enrich_exam_hierarchy([dict(r) for r in cur.fetchall()])

    return cached_call("catalog:exams", 120.0, _load)


def list_tests_base_cached() -> list[dict[str, Any]]:
    def _load() -> list[dict[str, Any]]:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        """
                        SELECT
                            t.id, t.exam_id, t.title, t.description, t.difficulty, t.duration_minutes,
                            t.positive_marks, t.negative_marks, t.question_count,
                            t.sections_json, t.file_name, t.created_by, t.created_at, t.updated_at,
                            e.name AS exam_name, e.accent_color AS exam_color
                        FROM tests t
                        JOIN exams e ON e.id = t.exam_id
                        ORDER BY t.updated_at DESC
                        """,
                        (),
                    )
                ],
            )
            rows = [dict(r) for r in cur.fetchall()]
        for r in rows:
            try:
                r["sections"] = json.loads(r.pop("sections_json", "[]") or "[]")
            except Exception:
                r["sections"] = []
        return rows

    return cached_call("catalog:tests_base", 120.0, _load)


def load_test_with_exam_cached(test_id: str) -> Optional[dict[str, Any]]:
    def _load() -> Optional[dict[str, Any]]:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        """
                        SELECT t.*, e.name AS exam_name, e.accent_color AS exam_color
                        FROM tests t
                        JOIN exams e ON e.id = t.exam_id
                        WHERE t.id = ?
                        """,
                        (test_id,),
                    )
                ],
            )
            row = cur.fetchone()
            return dict(row) if row else None

    return cached_call(f"catalog:test:{test_id}", 120.0, _load)


def get_global_counts_cached(test_ids: list[str]) -> dict[str, Any]:
    key = f"counts:global:{len(test_ids)}"

    def _load() -> dict[str, Any]:
        store = get_user_store()
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_admin = pool.submit(store.has_admin)
            f_users = pool.submit(store.count_users)
            f_attempts = pool.submit(store.count_completed_attempts)
            f_per_test = pool.submit(store.get_test_completed_counts, test_ids)
            return {
                "has_admin": f_admin.result(),
                "aspirants": f_users.result(),
                "completed_attempts": f_attempts.result(),
                "test_counts": f_per_test.result(),
            }

    return cached_call(key, 20.0, _load)


def get_user_bundle_cached(user_id: str) -> dict[str, Any]:
    def _load() -> dict[str, Any]:
        store = get_user_store()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_attempts = pool.submit(store.get_user_attempts, user_id, 500, False)
            f_bm = pool.submit(store.count_bookmarks, user_id)
            all_attempts = f_attempts.result()
            bookmarks = f_bm.result()
        completed = [a for a in all_attempts if a.get("status") == "completed"]
        summary = _compute_user_summary_from_attempts(completed)
        best_map = _compute_user_test_best_from_attempts(completed)
        deduped_attempts = _dedupe_user_attempts(all_attempts, limit=50)
        return {
            "summary": summary,
            "best_map": best_map,
            "bookmarks": bookmarks,
            "attempts_deduped": deduped_attempts,
        }

    return cached_call(f"ubundle:{user_id}", 20.0, _load)


def get_leaderboard_cached(
    test_id: Optional[str] = None,
    exam_test_ids: Optional[list[str]] = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    scope = test_id or (f"exam:{','.join(sorted(exam_test_ids))}" if exam_test_ids is not None else "global")
    key = f"lb:{scope}:{limit}"
    return cached_call(
        key,
        20.0,
        lambda: get_user_store().get_leaderboard(test_id=test_id, exam_test_ids=exam_test_ids, limit=limit),
    )


def _summarize_users_attempts(
    users: list[dict[str, Any]], completed_attempts: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in completed_attempts:
        uid = a.get("user_id")
        if uid:
            by_user[uid].append(a)

    result: list[dict[str, Any]] = []
    for u in users:
        summary = _compute_user_summary_from_attempts(by_user.get(u["id"], []))
        u["completed_tests"] = summary["completed_tests"]
        u["total_attempts"] = summary["total_attempts"]
        u["avg_accuracy"] = summary["avg_accuracy"]
        u["total_score"] = summary["total_score"]
        result.append(u)
    result.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return result[:200]


def resolve_exam_name(exam_id: Optional[str]) -> tuple[Optional[str], str]:
    clean_id = (exam_id or "").strip()
    if not clean_id:
        return None, ""
    with db_session(read_only=True) as conn:
        (cur,) = execute_read_batch(conn, [("SELECT id, name FROM exams WHERE id = ?", (clean_id,))])
        row = cur.fetchone()
    if not row:
        raise ValueError("Selected exam category was not found.")
    return str(row["id"]), str(row["name"])


def _compute_leaderboard_from_attempts(
    attempts: list[dict[str, Any]],
    users_by_id: dict[str, dict[str, Any]],
    test_id: Optional[str],
    limit: int,
) -> list[dict[str, Any]]:
    # Group by (user_id, test_id) to get each user's best score per test
    best_per_user_test: dict[tuple[str, str], dict[str, Any]] = {}
    for a in attempts:
        uid = a["user_id"]
        tid = a["test_id"]
        key = (uid, tid)
        sc = float(a.get("score", 0))
        acc = float(a.get("accuracy", 0))
        tm = int(a.get("time_taken_seconds", 0))
        max_sc = float(a.get("max_score", 0))
        completed_at = a.get("completed_at") or a.get("started_at") or ""

        prev = best_per_user_test.get(key)
        if not prev or (sc, acc, -tm) > (prev["score"], prev["accuracy"], -prev["time"]):
            best_per_user_test[key] = {
                "score": sc,
                "max_score": max_sc,
                "accuracy": acc,
                "time": tm,
                "last_at": completed_at,
                "attempts": (prev["attempts"] + 1) if prev else 1,
            }
        else:
            prev["attempts"] += 1

    # Aggregate across tests per user
    user_agg: dict[str, dict[str, Any]] = {}
    for (uid, _tid), stats in best_per_user_test.items():
        if uid not in users_by_id or users_by_id[uid].get("is_banned"):
            continue
        agg = user_agg.setdefault(
            uid,
            {
                "score": 0.0,
                "max_score": 0.0,
                "acc_sum": 0.0,
                "test_count": 0,
                "time": 0,
                "attempts_count": 0,
                "last_at": "",
            },
        )
        agg["score"] += stats["score"]
        agg["max_score"] += stats["max_score"]
        agg["acc_sum"] += stats["accuracy"]
        agg["test_count"] += 1
        agg["time"] += stats["time"]
        agg["attempts_count"] += stats["attempts"] if test_id else 1
        if stats["last_at"] > agg["last_at"]:
            agg["last_at"] = stats["last_at"]

    rows = []
    for uid, agg in user_agg.items():
        u = users_by_id[uid]
        avg_acc = round(agg["acc_sum"] / max(1, agg["test_count"]), 1)
        rows.append(
            {
                "user_id": uid,
                "username": u["username"],
                "display_name": u["display_name"],
                "avatar_color": u.get("avatar_color", "#6366f1"),
                "score": round(agg["score"], 2),
                "max_score": round(agg["max_score"], 2),
                "accuracy": avg_acc,
                "time_taken_seconds": agg["time"],
                "attempts_count": agg["attempts_count"],
                "last_attempt_at": agg["last_at"],
            }
        )

    rows.sort(key=lambda r: (-r["score"], -r["accuracy"], r["time_taken_seconds"]))
    return rows[:limit]


class SqlUserStore:
    """User/Attempt/Bookmark store backed by Turso or local SQLite."""

    def get_user_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(conn, [(f"SELECT {cols} FROM users WHERE id = ?", (user_id,))])
            row = cur.fetchone()
            return _clean_doc(dict(row), include_password=False) if row else None

    def get_user_by_username(self, username: str, include_password: bool = False) -> Optional[dict[str, Any]]:
        cols = "*" if include_password else ", ".join(USER_PUBLIC_FIELDS)
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(conn, [(f"SELECT {cols} FROM users WHERE username = ?", (username,))])
            row = cur.fetchone()
            return _clean_doc(dict(row), include_password=include_password) if row else None

    def get_user_by_firebase_uid(self, firebase_uid: str) -> Optional[dict[str, Any]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn, [(f"SELECT {cols} FROM users WHERE firebase_uid = ?", (firebase_uid,))]
            )
            row = cur.fetchone()
            return _clean_doc(dict(row), include_password=False) if row else None

    def link_firebase_uid(self, user_id: str, firebase_uid: str, email: Optional[str] = None) -> None:
        with db_session() as conn:
            conn.execute(
                "UPDATE users SET firebase_uid = ?, email = COALESCE(?, email) WHERE id = ?",
                (firebase_uid, email, user_id),
            )

    def has_admin(self) -> bool:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(conn, [("SELECT COUNT(*) FROM users WHERE role = 'admin'", ())])
            return cur.fetchone()[0] > 0

    def count_users(self) -> int:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(conn, [("SELECT COUNT(*) FROM users", ())])
            return cur.fetchone()[0]

    def create_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
        role: str,
        avatar_color: str,
        user_id: Optional[str] = None,
        created_at: Optional[str] = None,
        firebase_uid: Optional[str] = None,
        email: Optional[str] = None,
        target_exam_id: Optional[str] = None,
        target_exam_name: str = "",
        needs_onboarding: bool = False,
    ) -> dict[str, Any]:
        uid = user_id or str(uuid.uuid4())
        now = created_at or utc_now()
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO users (
                    id, username, display_name, password_hash, role, avatar_color,
                    firebase_uid, email, target_exam_id, target_exam_name, needs_onboarding, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    username,
                    display_name,
                    password_hash,
                    role,
                    avatar_color,
                    firebase_uid,
                    email,
                    target_exam_id,
                    target_exam_name,
                    int(bool(needs_onboarding)),
                    now,
                ),
            )
            row = conn.execute(f"SELECT {cols} FROM users WHERE id = ?", (uid,)).fetchone()
            created = _clean_doc(dict(row), include_password=False)  # type: ignore[arg-type]
        if created:
            mirror_user_to_firestore(created)
        return created  # type: ignore[return-value]

    def update_profile(self, user_id: str, fields: dict[str, Any]) -> Optional[dict[str, Any]]:
        allowed = {
            "display_name",
            "username",
            "password_hash",
            "target_exam_id",
            "target_exam_name",
            "needs_onboarding",
        }
        updates: list[tuple[str, Any]] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            updates.append((k, int(bool(v)) if k == "needs_onboarding" else v))
        if not updates:
            return self.get_user_by_id(user_id)

        set_parts = [f"{col} = ?" for col, _ in updates]
        params = [val for _, val in updates]
        if "password_hash" in fields:
            set_parts.append("token_version = COALESCE(token_version, 1) + 1")
        params.append(user_id)
        set_clause = ", ".join(set_parts)
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session() as conn:
            conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", params)
            row = conn.execute(f"SELECT {cols} FROM users WHERE id = ?", (user_id,)).fetchone()
            updated = _clean_doc(dict(row), include_password=False) if row else None
        if updated:
            mirror_user_to_firestore(updated)
        return updated

    def update_display_name(self, user_id: str, display_name: str) -> Optional[dict[str, Any]]:
        return self.update_profile(user_id, {"display_name": display_name})

    def update_role(self, user_id: str, role: str) -> bool:
        with db_session() as conn:
            existing = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
            if not existing:
                return False
            conn.execute(
                "UPDATE users SET role = ?, token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
                (role, user_id),
            )
            return True

    def warn_user(self, user_id: str, reason: str) -> Optional[dict[str, Any]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session() as conn:
            existing = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
            if not existing:
                return None
            conn.execute(
                "UPDATE users SET warnings_count = COALESCE(warnings_count, 0) + 1, last_warning_reason = ? WHERE id = ?",
                (reason, user_id),
            )
            row = conn.execute(f"SELECT {cols} FROM users WHERE id = ?", (user_id,)).fetchone()
            return _clean_doc(dict(row), include_password=False) if row else None

    def set_user_ban(self, user_id: str, banned: bool, reason: str = "") -> Optional[dict[str, Any]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session() as conn:
            existing = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
            if not existing:
                return None
            conn.execute(
                "UPDATE users SET is_banned = ?, ban_reason = ? WHERE id = ?",
                (int(bool(banned)), reason if banned else "", user_id),
            )
            row = conn.execute(f"SELECT {cols} FROM users WHERE id = ?", (user_id,)).fetchone()
            return _clean_doc(dict(row), include_password=False) if row else None

    def list_users_with_stats(self) -> list[dict[str, Any]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session(read_only=True) as conn:
            u_cur, a_cur = execute_read_batch(
                conn,
                [
                    (f"SELECT {cols} FROM users ORDER BY created_at DESC LIMIT 200", ()),
                    (
                        "SELECT id, user_id, test_id, score, accuracy, correct_count, started_at, completed_at FROM attempts WHERE status = 'completed'",
                        (),
                    ),
                ],
            )
            users = [_clean_doc(dict(r)) for r in u_cur.fetchall()]
            attempts = [dict(r) for r in a_cur.fetchall()]
        return _summarize_users_attempts([u for u in users if u], attempts)

    def create_attempt(self, doc: dict[str, Any]) -> dict[str, Any]:
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO attempts (
                    id, user_id, test_id, mode, status, answers_json, marked_json, timings_json,
                    score, max_score, correct_count, wrong_count, skipped_count, accuracy,
                    time_taken_seconds, started_at, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["id"],
                    doc["user_id"],
                    doc["test_id"],
                    doc["mode"],
                    doc["status"],
                    doc.get("answers_json", "{}"),
                    doc.get("marked_json", "[]"),
                    doc.get("timings_json", "{}"),
                    doc.get("score", 0),
                    doc.get("max_score", 0),
                    doc.get("correct_count", 0),
                    doc.get("wrong_count", 0),
                    doc.get("skipped_count", 0),
                    doc.get("accuracy", 0),
                    doc.get("time_taken_seconds", 0),
                    doc["started_at"],
                    doc.get("completed_at"),
                ),
            )
        return doc

    def get_attempt(self, attempt_id: str) -> Optional[dict[str, Any]]:
        with db_session() as conn:
            row = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
            return dict(row) if row else None

    def update_in_progress_attempt(
        self, attempt_id: str, answers: dict[str, int], marked: list[str], timings: dict[str, int]
    ) -> None:
        with db_session() as conn:
            conn.execute(
                "UPDATE attempts SET answers_json = ?, marked_json = ?, timings_json = ? WHERE id = ?",
                (json.dumps(answers), json.dumps(marked), json.dumps(timings), attempt_id),
            )

    def complete_attempt(self, attempt_id: str, fields: dict[str, Any]) -> None:
        with db_session() as conn:
            conn.execute(
                """
                UPDATE attempts
                SET status = 'completed', answers_json = ?, marked_json = ?, timings_json = ?,
                    score = ?, max_score = ?, correct_count = ?, wrong_count = ?, skipped_count = ?,
                    accuracy = ?, time_taken_seconds = ?, completed_at = ?
                WHERE id = ?
                """,
                (
                    fields["answers_json"],
                    fields["marked_json"],
                    fields["timings_json"],
                    fields["score"],
                    fields["max_score"],
                    fields["correct_count"],
                    fields["wrong_count"],
                    fields["skipped_count"],
                    fields["accuracy"],
                    fields["time_taken_seconds"],
                    fields["completed_at"],
                    attempt_id,
                ),
            )

    def get_user_attempts(self, user_id: str, limit: int = 50, dedupe: bool = False) -> list[dict[str, Any]]:
        fetch_limit = max(limit, 500) if dedupe else limit
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        "SELECT * FROM attempts WHERE user_id = ? ORDER BY started_at DESC LIMIT ?",
                        (user_id, fetch_limit),
                    )
                ],
            )
            rows = [dict(r) for r in cur.fetchall()]
        return _dedupe_user_attempts(rows, limit=limit) if dedupe else rows

    def get_user_completed_summary(self, user_id: str) -> dict[str, Any]:
        with db_session(read_only=True) as conn:
            (cur,) = execute_read_batch(
                conn,
                [
                    (
                        "SELECT id, test_id, score, accuracy, correct_count, started_at, completed_at FROM attempts WHERE user_id = ? AND status = 'completed'",
                        (user_id,),
                    )
                ],
            )
            docs = [dict(r) for r in cur.fetchall()]
        return _compute_user_summary_from_attempts(docs)

    def get_user_test_best_map(self, user_id: str) -> dict[str, dict[str, Any]]:
        with db_session() as conn:
            rows = conn.execute(
                """
                SELECT test_id, MAX(score) AS best_score, MAX(accuracy) AS best_accuracy, COUNT(*) AS my_attempts
                FROM attempts
                WHERE user_id = ? AND status = 'completed'
                GROUP BY test_id
                """,
                (user_id,),
            ).fetchall()
            return {r["test_id"]: dict(r) for r in rows}

    def get_test_completed_counts(self, test_ids: list[str]) -> dict[str, int]:
        if not test_ids:
            return {}
        with db_session() as conn:
            rows = conn.execute(
                "SELECT test_id, COUNT(*) AS cnt FROM attempts WHERE status = 'completed' GROUP BY test_id"
            ).fetchall()
            return {r["test_id"]: int(r["cnt"]) for r in rows}

    def count_completed_attempts(self) -> int:
        with db_session() as conn:
            return conn.execute("SELECT COUNT(*) FROM attempts WHERE status = 'completed'").fetchone()[0]

    def get_test_rank(self, test_id: str, user_id: str) -> tuple[int, int]:
        entries = self.get_leaderboard(test_id=test_id, limit=500)
        for idx, e in enumerate(entries, start=1):
            if e["user_id"] == user_id:
                return idx, len(entries)
        return 1, max(1, len(entries))

    def get_leaderboard(
        self, test_id: Optional[str] = None, exam_test_ids: Optional[list[str]] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with db_session(read_only=True) as conn:
            u_sql = "SELECT id, username, display_name, avatar_color, is_banned FROM users"
            a_sql = (
                "SELECT * FROM attempts WHERE test_id = ? AND status = 'completed'"
                if test_id
                else "SELECT * FROM attempts WHERE status = 'completed'"
            )
            a_params = (test_id,) if test_id else ()
            u_cur, a_cur = execute_read_batch(conn, [(u_sql, ()), (a_sql, a_params)])
            users = {r["id"]: dict(r) for r in u_cur.fetchall()}
            attempts = [dict(r) for r in a_cur.fetchall()]
        if exam_test_ids is not None:
            allowed = set(exam_test_ids)
            attempts = [a for a in attempts if a["test_id"] in allowed]
        return _compute_leaderboard_from_attempts(attempts, users, test_id, limit)

    def upsert_mistake(self, user_id: str, test_id: str, question_id: str) -> None:
        now = utc_now()
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO bookmarks (id, user_id, test_id, question_id, note, is_mistake, created_at)
                VALUES (?, ?, ?, ?, '', 1, ?)
                ON CONFLICT(user_id, test_id, question_id) DO UPDATE SET is_mistake = 1, created_at = excluded.created_at
                """,
                (str(uuid.uuid4()), user_id, test_id, question_id, now),
            )

    def cleanup_expired_mistakes(self, days: int = 7) -> int:
        cutoff = utc_days_ago(days)
        with db_session() as conn:
            cur = conn.execute(
                "DELETE FROM bookmarks WHERE is_mistake = 1 AND created_at < ?",
                (cutoff,),
            )
            return int(cur.rowcount or 0)

    def toggle_bookmark(self, user_id: str, test_id: str, question_id: str, note: str = "") -> bool:
        with db_session() as conn:
            existing = conn.execute(
                "SELECT id FROM bookmarks WHERE user_id = ? AND test_id = ? AND question_id = ?",
                (user_id, test_id, question_id),
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
                return False
            conn.execute(
                """
                INSERT INTO bookmarks (id, user_id, test_id, question_id, note, is_mistake, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (str(uuid.uuid4()), user_id, test_id, question_id, note, utc_now()),
            )
            return True

    def list_bookmarks(self, user_id: str, mistakes_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        with db_session() as conn:
            sql = "SELECT * FROM bookmarks WHERE user_id = ?"
            if mistakes_only:
                sql += " AND is_mistake = 1"
            sql += " ORDER BY created_at DESC LIMIT ?"
            return [dict(r) for r in conn.execute(sql, (user_id, limit)).fetchall()]

    def count_bookmarks(self, user_id: str) -> int:
        with db_session() as conn:
            return conn.execute("SELECT COUNT(*) FROM bookmarks WHERE user_id = ?", (user_id,)).fetchone()[0]

    def delete_attempts_for_test_ids(self, test_ids: list[str]) -> None:
        # Handled automatically via SQLite FOREIGN KEY ON DELETE CASCADE
        return

    def export_all_user_data(self) -> dict[str, list[dict[str, Any]]]:
        cols = ", ".join(USER_PUBLIC_FIELDS)
        with db_session(read_only=True) as conn:
            u_cur, a_cur, b_cur = execute_read_batch(
                conn,
                [
                    (f"SELECT {cols} FROM users ORDER BY created_at ASC", ()),
                    ("SELECT * FROM attempts ORDER BY started_at ASC", ()),
                    ("SELECT * FROM bookmarks ORDER BY created_at ASC", ()),
                ],
            )
            users = [_clean_doc(dict(r)) for r in u_cur.fetchall()]
            attempts = [dict(r) for r in a_cur.fetchall()]
            bookmarks = [dict(r) for r in b_cur.fetchall()]
        return {"users": [u for u in users if u], "attempts": attempts, "bookmarks": bookmarks}

    def restore_user_data(
        self, users: list[dict[str, Any]], attempts: list[dict[str, Any]], bookmarks: list[dict[str, Any]]
    ) -> dict[str, int]:
        restored_attempts = 0
        with db_session() as conn:
            for u in users:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO users (id, username, display_name, password_hash, role, avatar_color, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        u["id"],
                        u["username"],
                        u.get("display_name", u["username"]),
                        hash_password("Restored#TempPass"),
                        u.get("role") if u.get("role") in ("admin", "member") else "member",
                        u.get("avatar_color", "#6366f1"),
                        u.get("created_at", utc_now()),
                    ),
                )
            for a in attempts:
                if not a.get("user_id") or not a.get("test_id"):
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO attempts (
                        id, user_id, test_id, mode, status, answers_json, marked_json, timings_json,
                        score, max_score, correct_count, wrong_count, skipped_count, accuracy,
                        time_taken_seconds, started_at, completed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        a["id"],
                        a["user_id"],
                        a["test_id"],
                        a.get("mode", "exam"),
                        a.get("status", "completed"),
                        a.get("answers_json", "{}"),
                        a.get("marked_json", "[]"),
                        a.get("timings_json", "{}"),
                        a.get("score", 0),
                        a.get("max_score", 0),
                        a.get("correct_count", 0),
                        a.get("wrong_count", 0),
                        a.get("skipped_count", 0),
                        a.get("accuracy", 0),
                        a.get("time_taken_seconds", 0),
                        a.get("started_at", utc_now()),
                        a.get("completed_at"),
                    ),
                )
                restored_attempts += 1
            for b in bookmarks:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO bookmarks (id, user_id, test_id, question_id, note, is_mistake, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        b["id"],
                        b["user_id"],
                        b["test_id"],
                        b["question_id"],
                        b.get("note", ""),
                        int(bool(b.get("is_mistake", False))),
                        b.get("created_at", utc_now()),
                    ),
                )
        return {"restored_attempts": restored_attempts}


class MongoUserStore:
    """User/Attempt/Bookmark store backed by MongoDB Atlas (zero daily read caps)."""

    def _db(self):
        return get_mongo_db()

    def get_user_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        doc = self._db().users.find_one({"id": user_id})
        return _clean_doc(doc, include_password=False)

    def get_user_by_username(self, username: str, include_password: bool = False) -> Optional[dict[str, Any]]:
        doc = self._db().users.find_one({"username": username})
        return _clean_doc(doc, include_password=include_password)

    def get_user_by_firebase_uid(self, firebase_uid: str) -> Optional[dict[str, Any]]:
        doc = self._db().users.find_one({"firebase_uid": firebase_uid})
        return _clean_doc(doc, include_password=False)

    def link_firebase_uid(self, user_id: str, firebase_uid: str, email: Optional[str] = None) -> None:
        update_fields: dict[str, Any] = {"firebase_uid": firebase_uid}
        if email:
            update_fields["email"] = email
        self._db().users.update_one({"id": user_id}, {"$set": update_fields})

    def has_admin(self) -> bool:
        return self._db().users.count_documents({"role": "admin"}, limit=1) > 0

    def count_users(self) -> int:
        return self._db().users.count_documents({})

    def create_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
        role: str,
        avatar_color: str,
        user_id: Optional[str] = None,
        created_at: Optional[str] = None,
        firebase_uid: Optional[str] = None,
        email: Optional[str] = None,
        target_exam_id: Optional[str] = None,
        target_exam_name: str = "",
        needs_onboarding: bool = False,
    ) -> dict[str, Any]:
        doc = {
            "id": user_id or str(uuid.uuid4()),
            "username": username,
            "display_name": display_name,
            "password_hash": password_hash,
            "role": role,
            "avatar_color": avatar_color,
            "firebase_uid": firebase_uid,
            "email": email,
            "target_exam_id": target_exam_id,
            "target_exam_name": target_exam_name,
            "needs_onboarding": bool(needs_onboarding),
            "warnings_count": 0,
            "last_warning_reason": "",
            "is_banned": False,
            "ban_reason": "",
            "created_at": created_at or utc_now(),
        }
        self._db().users.insert_one(doc)
        created = _clean_doc(doc, include_password=False)  # type: ignore[return-value]
        if created:
            mirror_user_to_firestore(created)
        return created  # type: ignore[return-value]

    def update_profile(self, user_id: str, fields: dict[str, Any]) -> Optional[dict[str, Any]]:
        allowed = {
            "display_name",
            "username",
            "password_hash",
            "target_exam_id",
            "target_exam_name",
            "needs_onboarding",
        }
        clean_fields = {k: v for k, v in fields.items() if k in allowed}
        if clean_fields:
            db = self._db()
            if "password_hash" in clean_fields:
                cur = db.users.find_one({"id": user_id}) or {}
                clean_fields["token_version"] = int(cur.get("token_version") or 1) + 1
            db.users.update_one({"id": user_id}, {"$set": clean_fields})
        updated = self.get_user_by_id(user_id)
        if updated:
            mirror_user_to_firestore(updated)
        return updated

    def update_display_name(self, user_id: str, display_name: str) -> Optional[dict[str, Any]]:
        return self.update_profile(user_id, {"display_name": display_name})

    def update_role(self, user_id: str, role: str) -> bool:
        db = self._db()
        cur = db.users.find_one({"id": user_id})
        if not cur:
            return False
        next_ver = int(cur.get("token_version") or 1) + 1
        res = db.users.update_one({"id": user_id}, {"$set": {"role": role, "token_version": next_ver}})
        return res.matched_count > 0

    def warn_user(self, user_id: str, reason: str) -> Optional[dict[str, Any]]:
        db = self._db()
        existing = db.users.find_one({"id": user_id})
        if not existing:
            return None
        next_count = int(existing.get("warnings_count") or 0) + 1
        db.users.update_one(
            {"id": user_id},
            {"$set": {"warnings_count": next_count, "last_warning_reason": reason}},
        )
        return self.get_user_by_id(user_id)

    def set_user_ban(self, user_id: str, banned: bool, reason: str = "") -> Optional[dict[str, Any]]:
        db = self._db()
        existing = db.users.find_one({"id": user_id})
        if not existing:
            return None
        updates: dict[str, Any] = {"is_banned": bool(banned), "ban_reason": reason if banned else ""}
        db.users.update_one({"id": user_id}, {"$set": updates})
        return self.get_user_by_id(user_id)

    def list_users_with_stats(self) -> list[dict[str, Any]]:
        db = self._db()
        users = [_clean_doc(u) for u in db.users.find({}).sort("created_at", -1).limit(200)]
        attempts = [
            _clean_doc(a)
            for a in db.attempts.find(
                {"status": "completed"},
                {"id": 1, "user_id": 1, "test_id": 1, "score": 1, "accuracy": 1, "correct_count": 1, "started_at": 1, "completed_at": 1},
            )
            if a
        ]
        return _summarize_users_attempts([u for u in users if u], [a for a in attempts if a])

    def create_attempt(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = dict(doc)
        self._db().attempts.insert_one(payload)
        return _clean_doc(payload)  # type: ignore[return-value]

    def get_attempt(self, attempt_id: str) -> Optional[dict[str, Any]]:
        return _clean_doc(self._db().attempts.find_one({"id": attempt_id}))

    def update_in_progress_attempt(
        self, attempt_id: str, answers: dict[str, int], marked: list[str], timings: dict[str, int]
    ) -> None:
        self._db().attempts.update_one(
            {"id": attempt_id},
            {
                "$set": {
                    "answers_json": json.dumps(answers),
                    "marked_json": json.dumps(marked),
                    "timings_json": json.dumps(timings),
                }
            },
        )

    def complete_attempt(self, attempt_id: str, fields: dict[str, Any]) -> None:
        self._db().attempts.update_one(
            {"id": attempt_id},
            {
                "$set": {
                    "status": "completed",
                    "answers_json": fields["answers_json"],
                    "marked_json": fields["marked_json"],
                    "timings_json": fields["timings_json"],
                    "score": fields["score"],
                    "max_score": fields["max_score"],
                    "correct_count": fields["correct_count"],
                    "wrong_count": fields["wrong_count"],
                    "skipped_count": fields["skipped_count"],
                    "accuracy": fields["accuracy"],
                    "time_taken_seconds": fields["time_taken_seconds"],
                    "completed_at": fields["completed_at"],
                }
            },
        )

    def get_user_attempts(self, user_id: str, limit: int = 50, dedupe: bool = False) -> list[dict[str, Any]]:
        fetch_limit = max(limit, 500) if dedupe else limit
        cursor = self._db().attempts.find({"user_id": user_id}).sort("started_at", -1).limit(fetch_limit)
        rows = [_clean_doc(d) for d in cursor if d]  # type: ignore[misc]
        clean_rows = [r for r in rows if r]
        return _dedupe_user_attempts(clean_rows, limit=limit) if dedupe else clean_rows

    def get_user_completed_summary(self, user_id: str) -> dict[str, Any]:
        docs = [dict(d) for d in self._db().attempts.find({"user_id": user_id, "status": "completed"}) if d]
        return _compute_user_summary_from_attempts(docs)

    def get_user_test_best_map(self, user_id: str) -> dict[str, dict[str, Any]]:
        docs = list(self._db().attempts.find({"user_id": user_id, "status": "completed"}))
        out: dict[str, dict[str, Any]] = {}
        for d in docs:
            tid = d["test_id"]
            sc = float(d.get("score", 0))
            acc = float(d.get("accuracy", 0))
            prev = out.get(tid)
            if not prev:
                out[tid] = {"test_id": tid, "best_score": sc, "best_accuracy": acc, "my_attempts": 1}
            else:
                prev["best_score"] = max(prev["best_score"], sc)
                prev["best_accuracy"] = max(prev["best_accuracy"], acc)
                prev["my_attempts"] += 1
        return out

    def get_test_completed_counts(self, test_ids: list[str]) -> dict[str, int]:
        if not test_ids:
            return {}
        counts: dict[str, int] = defaultdict(int)
        for d in self._db().attempts.find({"status": "completed", "test_id": {"$in": test_ids}}, {"test_id": 1}):
            counts[d["test_id"]] += 1
        return dict(counts)

    def count_completed_attempts(self) -> int:
        return self._db().attempts.count_documents({"status": "completed"})

    def get_test_rank(self, test_id: str, user_id: str) -> tuple[int, int]:
        entries = self.get_leaderboard(test_id=test_id, limit=500)
        for idx, e in enumerate(entries, start=1):
            if e["user_id"] == user_id:
                return idx, len(entries)
        return 1, max(1, len(entries))

    def get_leaderboard(
        self, test_id: Optional[str] = None, exam_test_ids: Optional[list[str]] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        db = self._db()
        users = {
            u["id"]: _clean_doc(u)  # type: ignore[misc]
            for u in db.users.find(
                {}, {"id": 1, "username": 1, "display_name": 1, "avatar_color": 1, "is_banned": 1}
            )
        }
        query: dict[str, Any] = {"status": "completed"}
        if test_id:
            query["test_id"] = test_id
        elif exam_test_ids is not None:
            query["test_id"] = {"$in": exam_test_ids}

        attempts = [_clean_doc(a) for a in db.attempts.find(query) if a]  # type: ignore[misc]
        return _compute_leaderboard_from_attempts(attempts, users, test_id, limit)  # type: ignore[arg-type]

    def upsert_mistake(self, user_id: str, test_id: str, question_id: str) -> None:
        now = utc_now()
        self._db().bookmarks.update_one(
            {"user_id": user_id, "test_id": test_id, "question_id": question_id},
            {
                "$set": {"is_mistake": 1, "created_at": now},
                "$setOnInsert": {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "test_id": test_id,
                    "question_id": question_id,
                    "note": "",
                },
            },
            upsert=True,
        )

    def cleanup_expired_mistakes(self, days: int = 7) -> int:
        cutoff = utc_days_ago(days)
        res = self._db().bookmarks.delete_many({"is_mistake": 1, "created_at": {"$lt": cutoff}})
        return int(getattr(res, "deleted_count", 0))

    def toggle_bookmark(self, user_id: str, test_id: str, question_id: str, note: str = "") -> bool:
        db = self._db()
        existing = db.bookmarks.find_one({"user_id": user_id, "test_id": test_id, "question_id": question_id})
        if existing:
            db.bookmarks.delete_one({"id": existing["id"]})
            return False
        db.bookmarks.insert_one(
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "test_id": test_id,
                "question_id": question_id,
                "note": note,
                "is_mistake": 0,
                "created_at": utc_now(),
            }
        )
        return True

    def list_bookmarks(self, user_id: str, mistakes_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"user_id": user_id}
        if mistakes_only:
            query["is_mistake"] = 1
        cursor = self._db().bookmarks.find(query).sort("created_at", -1).limit(limit)
        return [_clean_doc(d) for d in cursor if d]  # type: ignore[misc]

    def count_bookmarks(self, user_id: str) -> int:
        return self._db().bookmarks.count_documents({"user_id": user_id})

    def delete_attempts_for_test_ids(self, test_ids: list[str]) -> None:
        if not test_ids:
            return
        db = self._db()
        db.attempts.delete_many({"test_id": {"$in": test_ids}})
        db.bookmarks.delete_many({"test_id": {"$in": test_ids}})

    def export_all_user_data(self) -> dict[str, list[dict[str, Any]]]:
        db = self._db()
        users = [_clean_doc(u, include_password=False) for u in db.users.find({}).sort("created_at", 1)]
        attempts = [_clean_doc(a) for a in db.attempts.find({}).sort("started_at", 1)]
        bookmarks = [_clean_doc(b) for b in db.bookmarks.find({}).sort("created_at", 1)]
        return {
            "users": [u for u in users if u],
            "attempts": [a for a in attempts if a],
            "bookmarks": [b for b in bookmarks if b],
        }

    def restore_user_data(
        self, users: list[dict[str, Any]], attempts: list[dict[str, Any]], bookmarks: list[dict[str, Any]]
    ) -> dict[str, int]:
        db = self._db()
        restored_attempts = 0
        for u in users:
            if db.users.find_one({"id": u["id"]}):
                continue
            db.users.insert_one(
                {
                    "id": u["id"],
                    "username": u["username"],
                    "display_name": u.get("display_name", u["username"]),
                    "password_hash": hash_password("Restored#TempPass"),
                    "role": u.get("role", "member"),
                    "avatar_color": u.get("avatar_color", "#6366f1"),
                    "created_at": u.get("created_at", utc_now()),
                }
            )
        for a in attempts:
            if not a.get("user_id") or not a.get("test_id"):
                continue
            if db.attempts.find_one({"id": a["id"]}):
                continue
            db.attempts.insert_one(
                {
                    "id": a["id"],
                    "user_id": a["user_id"],
                    "test_id": a["test_id"],
                    "mode": a.get("mode", "exam"),
                    "status": a.get("status", "completed"),
                    "answers_json": a.get("answers_json", "{}"),
                    "marked_json": a.get("marked_json", "[]"),
                    "timings_json": a.get("timings_json", "{}"),
                    "score": a.get("score", 0),
                    "max_score": a.get("max_score", 0),
                    "correct_count": a.get("correct_count", 0),
                    "wrong_count": a.get("wrong_count", 0),
                    "skipped_count": a.get("skipped_count", 0),
                    "accuracy": a.get("accuracy", 0),
                    "time_taken_seconds": a.get("time_taken_seconds", 0),
                    "started_at": a.get("started_at", utc_now()),
                    "completed_at": a.get("completed_at"),
                }
            )
            restored_attempts += 1
        for b in bookmarks:
            if db.bookmarks.find_one({"id": b["id"]}):
                continue
            db.bookmarks.insert_one(
                {
                    "id": b["id"],
                    "user_id": b["user_id"],
                    "test_id": b["test_id"],
                    "question_id": b["question_id"],
                    "note": b.get("note", ""),
                    "is_mistake": int(bool(b.get("is_mistake", False))),
                    "created_at": b.get("created_at", utc_now()),
                }
            )
        return {"restored_attempts": restored_attempts}


class FirestoreUserStore:
    """User/Attempt/Bookmark store backed directly by Google Cloud Firestore."""

    def _db(self):
        return get_firestore_client()

    def get_user_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        snap = self._db().collection("users").document(user_id).get()
        if not snap.exists:
            return None
        return _clean_doc(snap.to_dict(), include_password=False)

    def get_user_by_username(self, username: str, include_password: bool = False) -> Optional[dict[str, Any]]:
        snaps = list(self._db().collection("users").where("username", "==", username).limit(1).stream())
        if not snaps:
            return None
        return _clean_doc(snaps[0].to_dict(), include_password=include_password)

    def get_user_by_firebase_uid(self, firebase_uid: str) -> Optional[dict[str, Any]]:
        snaps = list(
            self._db().collection("users").where("firebase_uid", "==", firebase_uid).limit(1).stream()
        )
        if not snaps:
            return None
        return _clean_doc(snaps[0].to_dict(), include_password=False)

    def link_firebase_uid(self, user_id: str, firebase_uid: str, email: Optional[str] = None) -> None:
        fields: dict[str, Any] = {"firebase_uid": firebase_uid}
        if email:
            fields["email"] = email
        self._db().collection("users").document(user_id).set(fields, merge=True)

    def has_admin(self) -> bool:
        snaps = list(self._db().collection("users").where("role", "==", "admin").limit(1).stream())
        return len(snaps) > 0

    def count_users(self) -> int:
        return sum(1 for _ in self._db().collection("users").stream())

    def create_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
        role: str,
        avatar_color: str,
        user_id: Optional[str] = None,
        created_at: Optional[str] = None,
        firebase_uid: Optional[str] = None,
        email: Optional[str] = None,
        target_exam_id: Optional[str] = None,
        target_exam_name: str = "",
        needs_onboarding: bool = False,
    ) -> dict[str, Any]:
        uid = user_id or str(uuid.uuid4())
        doc = {
            "id": uid,
            "username": username,
            "display_name": display_name,
            "password_hash": password_hash,
            "role": role,
            "avatar_color": avatar_color,
            "firebase_uid": firebase_uid,
            "email": email,
            "target_exam_id": target_exam_id,
            "target_exam_name": target_exam_name,
            "needs_onboarding": bool(needs_onboarding),
            "warnings_count": 0,
            "last_warning_reason": "",
            "is_banned": False,
            "ban_reason": "",
            "created_at": created_at or utc_now(),
        }
        self._db().collection("users").document(uid).set(doc)
        return _clean_doc(doc, include_password=False)  # type: ignore[return-value]

    def update_profile(self, user_id: str, fields: dict[str, Any]) -> Optional[dict[str, Any]]:
        allowed = {
            "display_name",
            "username",
            "password_hash",
            "target_exam_id",
            "target_exam_name",
            "needs_onboarding",
        }
        clean_fields = {k: v for k, v in fields.items() if k in allowed}
        if clean_fields:
            ref = self._db().collection("users").document(user_id)
            if "password_hash" in clean_fields:
                cur = (ref.get().to_dict() or {}) if ref.get().exists else {}
                clean_fields["token_version"] = int(cur.get("token_version") or 1) + 1
            ref.set(clean_fields, merge=True)
        return self.get_user_by_id(user_id)

    def update_display_name(self, user_id: str, display_name: str) -> Optional[dict[str, Any]]:
        return self.update_profile(user_id, {"display_name": display_name})

    def update_role(self, user_id: str, role: str) -> bool:
        ref = self._db().collection("users").document(user_id)
        snap = ref.get()
        if not snap.exists:
            return False
        cur = snap.to_dict() or {}
        ref.set({"role": role, "token_version": int(cur.get("token_version") or 1) + 1}, merge=True)
        return True

    def warn_user(self, user_id: str, reason: str) -> Optional[dict[str, Any]]:
        ref = self._db().collection("users").document(user_id)
        snap = ref.get()
        if not snap.exists:
            return None
        cur = snap.to_dict() or {}
        next_count = int(cur.get("warnings_count") or 0) + 1
        ref.set({"warnings_count": next_count, "last_warning_reason": reason}, merge=True)
        return self.get_user_by_id(user_id)

    def set_user_ban(self, user_id: str, banned: bool, reason: str = "") -> Optional[dict[str, Any]]:
        ref = self._db().collection("users").document(user_id)
        snap = ref.get()
        if not snap.exists:
            return None
        updates: dict[str, Any] = {"is_banned": bool(banned), "ban_reason": reason if banned else ""}
        ref.set(updates, merge=True)
        return self.get_user_by_id(user_id)

    def list_users_with_stats(self) -> list[dict[str, Any]]:
        db = self._db()
        users = [_clean_doc(s.to_dict()) for s in db.collection("users").stream()]
        attempts = [
            s.to_dict() or {}
            for s in db.collection("attempts").where("status", "==", "completed").stream()
        ]
        return _summarize_users_attempts([u for u in users if u], attempts)

    def create_attempt(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = dict(doc)
        self._db().collection("attempts").document(payload["id"]).set(payload)
        return payload

    def get_attempt(self, attempt_id: str) -> Optional[dict[str, Any]]:
        snap = self._db().collection("attempts").document(attempt_id).get()
        return snap.to_dict() if snap.exists else None

    def update_in_progress_attempt(
        self, attempt_id: str, answers: dict[str, int], marked: list[str], timings: dict[str, int]
    ) -> None:
        self._db().collection("attempts").document(attempt_id).set(
            {
                "answers_json": json.dumps(answers),
                "marked_json": json.dumps(marked),
                "timings_json": json.dumps(timings),
            },
            merge=True,
        )

    def complete_attempt(self, attempt_id: str, fields: dict[str, Any]) -> None:
        self._db().collection("attempts").document(attempt_id).set(
            {
                "status": "completed",
                "answers_json": fields["answers_json"],
                "marked_json": fields["marked_json"],
                "timings_json": fields["timings_json"],
                "score": fields["score"],
                "max_score": fields["max_score"],
                "correct_count": fields["correct_count"],
                "wrong_count": fields["wrong_count"],
                "skipped_count": fields["skipped_count"],
                "accuracy": fields["accuracy"],
                "time_taken_seconds": fields["time_taken_seconds"],
                "completed_at": fields["completed_at"],
            },
            merge=True,
        )

    def get_user_attempts(self, user_id: str, limit: int = 50, dedupe: bool = False) -> list[dict[str, Any]]:
        docs = [
            s.to_dict()
            for s in self._db().collection("attempts").where("user_id", "==", user_id).stream()
            if s.exists
        ]
        if dedupe:
            return _dedupe_user_attempts([d for d in docs if d], limit=limit)
        docs.sort(key=lambda d: str(d.get("started_at") or ""), reverse=True)
        return docs[:limit]

    def get_user_completed_summary(self, user_id: str) -> dict[str, Any]:
        docs = [
            s.to_dict() or {}
            for s in self._db()
            .collection("attempts")
            .where("user_id", "==", user_id)
            .where("status", "==", "completed")
            .stream()
        ]
        return _compute_user_summary_from_attempts(docs)

    def get_user_test_best_map(self, user_id: str) -> dict[str, dict[str, Any]]:
        docs = [
            s.to_dict()
            for s in self._db()
            .collection("attempts")
            .where("user_id", "==", user_id)
            .where("status", "==", "completed")
            .stream()
        ]
        out: dict[str, dict[str, Any]] = {}
        for d in docs:
            tid = d["test_id"]
            sc = float(d.get("score", 0))
            acc = float(d.get("accuracy", 0))
            prev = out.get(tid)
            if not prev:
                out[tid] = {"test_id": tid, "best_score": sc, "best_accuracy": acc, "my_attempts": 1}
            else:
                prev["best_score"] = max(prev["best_score"], sc)
                prev["best_accuracy"] = max(prev["best_accuracy"], acc)
                prev["my_attempts"] += 1
        return out

    def get_test_completed_counts(self, test_ids: list[str]) -> dict[str, int]:
        if not test_ids:
            return {}
        allowed = set(test_ids)
        counts: dict[str, int] = defaultdict(int)
        for snap in self._db().collection("attempts").where("status", "==", "completed").stream():
            d = snap.to_dict() or {}
            if d.get("test_id") in allowed:
                counts[d["test_id"]] += 1
        return dict(counts)

    def count_completed_attempts(self) -> int:
        return sum(1 for _ in self._db().collection("attempts").where("status", "==", "completed").stream())

    def get_test_rank(self, test_id: str, user_id: str) -> tuple[int, int]:
        entries = self.get_leaderboard(test_id=test_id, limit=500)
        for idx, e in enumerate(entries, start=1):
            if e["user_id"] == user_id:
                return idx, len(entries)
        return 1, max(1, len(entries))

    def get_leaderboard(
        self, test_id: Optional[str] = None, exam_test_ids: Optional[list[str]] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        db = self._db()
        users = {}
        for s in db.collection("users").stream():
            u = _clean_doc(s.to_dict())
            if u:
                users[u["id"]] = u

        q = db.collection("attempts").where("status", "==", "completed")
        if test_id:
            q = q.where("test_id", "==", test_id)
        attempts = [s.to_dict() for s in q.stream() if s.exists]
        if exam_test_ids is not None:
            allowed = set(exam_test_ids)
            attempts = [a for a in attempts if a.get("test_id") in allowed]
        return _compute_leaderboard_from_attempts(attempts, users, test_id, limit)

    def upsert_mistake(self, user_id: str, test_id: str, question_id: str) -> None:
        doc_id = f"{user_id}__{test_id}__{question_id}"
        now = utc_now()
        ref = self._db().collection("bookmarks").document(doc_id)
        snap = ref.get()
        if snap.exists:
            ref.set({"is_mistake": 1, "created_at": now}, merge=True)
        else:
            ref.set(
                {
                    "id": doc_id,
                    "user_id": user_id,
                    "test_id": test_id,
                    "question_id": question_id,
                    "note": "",
                    "is_mistake": 1,
                    "created_at": now,
                }
            )

    def cleanup_expired_mistakes(self, days: int = 7) -> int:
        cutoff = utc_days_ago(days)
        removed = 0
        for snap in self._db().collection("bookmarks").where("is_mistake", "==", 1).stream():
            data = snap.to_dict() or {}
            created = str(data.get("created_at") or "")
            if created and created < cutoff:
                snap.reference.delete()
                removed += 1
        return removed

    def toggle_bookmark(self, user_id: str, test_id: str, question_id: str, note: str = "") -> bool:
        doc_id = f"{user_id}__{test_id}__{question_id}"
        ref = self._db().collection("bookmarks").document(doc_id)
        if ref.get().exists:
            ref.delete()
            return False
        ref.set(
            {
                "id": doc_id,
                "user_id": user_id,
                "test_id": test_id,
                "question_id": question_id,
                "note": note,
                "is_mistake": 0,
                "created_at": utc_now(),
            }
        )
        return True

    def list_bookmarks(self, user_id: str, mistakes_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        q = self._db().collection("bookmarks").where("user_id", "==", user_id)
        if mistakes_only:
            q = q.where("is_mistake", "==", 1)
        docs = [s.to_dict() for s in q.stream() if s.exists]
        docs.sort(key=lambda d: str(d.get("created_at") or ""), reverse=True)
        return docs[:limit]

    def count_bookmarks(self, user_id: str) -> int:
        return sum(1 for _ in self._db().collection("bookmarks").where("user_id", "==", user_id).stream())

    def delete_attempts_for_test_ids(self, test_ids: list[str]) -> None:
        if not test_ids:
            return
        allowed = set(test_ids)
        db = self._db()
        for snap in db.collection("attempts").stream():
            if (snap.to_dict() or {}).get("test_id") in allowed:
                snap.reference.delete()
        for snap in db.collection("bookmarks").stream():
            if (snap.to_dict() or {}).get("test_id") in allowed:
                snap.reference.delete()

    def export_all_user_data(self) -> dict[str, list[dict[str, Any]]]:
        db = self._db()
        users = [_clean_doc(s.to_dict(), include_password=False) for s in db.collection("users").stream()]
        attempts = [s.to_dict() for s in db.collection("attempts").stream()]
        bookmarks = [s.to_dict() for s in db.collection("bookmarks").stream()]
        return {
            "users": [u for u in users if u],
            "attempts": [a for a in attempts if a],
            "bookmarks": [b for b in bookmarks if b],
        }

    def restore_user_data(
        self, users: list[dict[str, Any]], attempts: list[dict[str, Any]], bookmarks: list[dict[str, Any]]
    ) -> dict[str, int]:
        db = self._db()
        restored_attempts = 0
        for u in users:
            ref = db.collection("users").document(u["id"])
            if not ref.get().exists:
                ref.set(
                    {
                        "id": u["id"],
                        "username": u["username"],
                        "display_name": u.get("display_name", u["username"]),
                        "password_hash": hash_password("Restored#TempPass"),
                        "role": u.get("role", "member"),
                        "avatar_color": u.get("avatar_color", "#6366f1"),
                        "created_at": u.get("created_at", utc_now()),
                    }
                )
        for a in attempts:
            if not a.get("user_id") or not a.get("test_id"):
                continue
            ref = db.collection("attempts").document(a["id"])
            if not ref.get().exists:
                ref.set(a)
                restored_attempts += 1
        for b in bookmarks:
            ref = db.collection("bookmarks").document(b["id"])
            if not ref.get().exists:
                ref.set(b)
        return {"restored_attempts": restored_attempts}


_SQL_USER_STORE = SqlUserStore()
_MONGO_USER_STORE = MongoUserStore()
_FIRESTORE_USER_STORE = FirestoreUserStore()


def active_user_db_engine() -> str:
    pref = cfg.USER_DB_BACKEND
    if pref == "firestore" and is_firestore_configured():
        return "firestore"
    if pref == "mongodb" and is_mongo_configured():
        return "mongodb"
    if pref == "sql":
        return "turso" if is_turso_configured() else "sqlite"
    if is_mongo_configured():
        return "mongodb"
    if is_firestore_configured():
        return "firestore"
    return "turso" if is_turso_configured() else "sqlite"


def get_user_store() -> SqlUserStore | MongoUserStore | FirestoreUserStore:
    engine = active_user_db_engine()
    if engine == "mongodb":
        return _MONGO_USER_STORE
    if engine == "firestore":
        return _FIRESTORE_USER_STORE
    return _SQL_USER_STORE


def maybe_cleanup_expired_mistakes(days: int = 7, force: bool = False) -> int:
    global _LAST_MISTAKE_CLEANUP_TS
    now = time.time()
    with _CLEANUP_LOCK:
        if not force and (now - _LAST_MISTAKE_CLEANUP_TS) < _CLEANUP_INTERVAL_SECONDS:
            return 0
        _LAST_MISTAKE_CLEANUP_TS = now
    try:
        return get_user_store().cleanup_expired_mistakes(days=days)
    except Exception:
        return 0


def build_backup_payload() -> dict[str, Any]:
    with db_session() as conn:
        exams = [dict(r) for r in conn.execute("SELECT * FROM exams ORDER BY created_at ASC").fetchall()]
        tests = [dict(r) for r in conn.execute("SELECT * FROM tests ORDER BY created_at ASC").fetchall()]

    user_data = get_user_store().export_all_user_data()
    return {
        "schema": "testapplication_backup_v2",
        "exported_at": utc_now(),
        "exams": exams,
        "tests": tests,
        **user_data,
    }


def restore_backup_payload(data: dict[str, Any]) -> dict[str, int]:
    schema = data.get("schema")
    if schema not in ("testapplication_backup_v1", "testapplication_backup_v2"):
        raise ValueError("Unsupported backup file schema.")

    restored_exams = 0
    restored_tests = 0

    with db_session() as conn:
        raw_exams = list(data.get("exams", []))
        exam_by_id = {e["id"]: e for e in raw_exams if e.get("id")}
        inserted_exam_ids: set[str] = set()
        pending_exams = list(raw_exams)
        while pending_exams:
            progressed = False
            next_pending = []
            for e in pending_exams:
                pid = e.get("parent_id")
                if pid and pid in exam_by_id and pid not in inserted_exam_ids:
                    next_pending.append(e)
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO exams (id, name, slug, parent_id, description, icon, accent_color, source, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        e["id"],
                        e["name"],
                        e["slug"],
                        pid,
                        e.get("description", ""),
                        e.get("icon", "layers"),
                        e.get("accent_color", "#6366f1"),
                        e.get("source", "backup"),
                        e.get("created_at", utc_now()),
                        e.get("updated_at", utc_now()),
                    ),
                )
                inserted_exam_ids.add(e["id"])
                restored_exams += 1
                progressed = True
            if not progressed:
                for e in next_pending:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO exams (id, name, slug, parent_id, description, icon, accent_color, source, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            e["id"],
                            e["name"],
                            e["slug"],
                            None,
                            e.get("description", ""),
                            e.get("icon", "layers"),
                            e.get("accent_color", "#6366f1"),
                            e.get("source", "backup"),
                            e.get("created_at", utc_now()),
                            e.get("updated_at", utc_now()),
                        ),
                    )
                    restored_exams += 1
                break
            pending_exams = next_pending

        for t in data.get("tests", []):
            conn.execute(
                """
                INSERT OR IGNORE INTO tests (
                    id, exam_id, title, description, difficulty, duration_minutes, positive_marks,
                    negative_marks, question_count, sections_json, questions_json, raw_json,
                    file_name, created_by, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    t["id"],
                    t["exam_id"],
                    t["title"],
                    t.get("description", ""),
                    t.get("difficulty", "Standard"),
                    t.get("duration_minutes", 30),
                    t.get("positive_marks", 2.0),
                    t.get("negative_marks", 0.5),
                    t.get("question_count", 0),
                    t.get("sections_json", "[]"),
                    t.get("questions_json", "[]"),
                    t.get("raw_json", "{}"),
                    t.get("file_name"),
                    t.get("created_by"),
                    t.get("created_at", utc_now()),
                    t.get("updated_at", utc_now()),
                ),
            )
            restored_tests += 1

    user_res = get_user_store().restore_user_data(
        data.get("users", []),
        data.get("attempts", []),
        data.get("bookmarks", []),
    )
    return {
        "restored_exams": restored_exams,
        "restored_tests": restored_tests,
        "restored_attempts": user_res["restored_attempts"],
    }
