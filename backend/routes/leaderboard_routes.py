from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends

from backend.auth import get_current_user, get_optional_user
from backend.db import is_turso_configured
from backend.firebase_db import get_firebase_web_config, is_firestore_configured
from backend.portal_store import get_portal_summary_cached
from backend.store import (
    active_user_db_engine,
    get_exam_descendant_ids,
    get_global_counts_cached,
    get_leaderboard_cached,
    get_user_bundle_cached,
    list_exams_cached,
    list_tests_base_cached,
)

router = APIRouter(prefix="/api", tags=["leaderboard-and-dashboard"])


def _build_dashboard_and_catalog(user: Optional[dict[str, Any]]) -> dict[str, Any]:
    exams = list_exams_cached()
    base_tests = list_tests_base_cached()
    test_ids = [t["id"] for t in base_tests]
    global_counts = get_global_counts_cached(test_ids)

    question_count = sum(int(r.get("question_count") or 0) for r in base_tests)
    attempt_counts = global_counts.get("test_counts", {})
    all_tests_map = {r["id"]: r for r in base_tests}

    my_stats = None
    user_stats_full = None
    recent_attempts: list[dict[str, Any]] = []
    user_best: dict[str, Any] = {}

    if user:
        bundle = get_user_bundle_cached(user["id"])
        my_stats = bundle["summary"]
        user_stats_full = {**bundle["summary"], "bookmarks": bundle["bookmarks"]}
        user_best = bundle["best_map"]
        for a in bundle["attempts_deduped"][:6]:
            tmeta = all_tests_map.get(a["test_id"])
            if not tmeta:
                continue
            recent_attempts.append(
                {
                    "id": a["id"],
                    "test_id": a["test_id"],
                    "mode": a["mode"],
                    "status": a["status"],
                    "score": a["score"],
                    "max_score": a["max_score"],
                    "accuracy": a["accuracy"],
                    "correct_count": a["correct_count"],
                    "wrong_count": a["wrong_count"],
                    "time_taken_seconds": a["time_taken_seconds"],
                    "started_at": a["started_at"],
                    "completed_at": a.get("completed_at"),
                    "attempt_number": a.get("attempt_number", 1),
                    "test_title": tmeta["title"],
                    "exam_name": tmeta["exam_name"],
                    "exam_color": tmeta["exam_color"],
                }
            )

    tests_enriched = [
        {
            **r,
            "total_attempts": attempt_counts.get(r["id"], 0),
            "my_stats": user_best.get(r["id"]),
        }
        for r in base_tests
    ]

    test_db = "turso" if is_turso_configured() else "sqlite"
    user_db = active_user_db_engine()
    web_cfg = get_firebase_web_config()
    portal_summary = get_portal_summary_cached()

    return {
        "user": user,
        "has_admin": bool(global_counts.get("has_admin", False)),
        "stats": user_stats_full,
        "counts": {
            "exams": len(exams),
            "tests": len(base_tests),
            "questions": question_count,
            "completed_attempts": int(global_counts.get("completed_attempts", 0)),
            "aspirants": int(global_counts.get("aspirants", 0)),
            "active_jobs": int((portal_summary.get("counts") or {}).get("active_jobs", 0)),
        },
        "portal": portal_summary,
        "recent_tests": tests_enriched[:6],
        "my_stats": my_stats,
        "recent_attempts": recent_attempts,
        "exams": exams,
        "tests": tests_enriched,
        "db_engine": test_db,
        "test_db_engine": test_db,
        "user_db_engine": user_db,
        "firebase_auth_ready": bool(web_cfg),
        "firestore_connected": is_firestore_configured(),
        "firebase_config": {"enabled": bool(web_cfg), "config": web_cfg},
    }


@router.get("/dashboard")
def get_dashboard(user: Optional[dict] = Depends(get_optional_user)):
    full = _build_dashboard_and_catalog(user)
    return {
        "counts": full["counts"],
        "recent_tests": full["recent_tests"],
        "my_stats": full["my_stats"],
        "recent_attempts": full["recent_attempts"],
        "db_engine": full["db_engine"],
        "test_db_engine": full["test_db_engine"],
        "user_db_engine": full["user_db_engine"],
        "firebase_auth_ready": full["firebase_auth_ready"],
        "firestore_connected": full["firestore_connected"],
    }


@router.get("/bootstrap")
def get_bootstrap(user: Optional[dict] = Depends(get_optional_user)):
    """Single-roundtrip initial app state combining auth/me, dashboard, exams, tests, and firebase config."""
    return _build_dashboard_and_catalog(user)


@router.get("/leaderboard")
def get_leaderboard(
    test_id: Optional[str] = None,
    exam_id: Optional[str] = None,
    limit: int = 50,
    user: dict = Depends(get_current_user),
):
    safe_limit = max(5, min(100, limit))
    exam_test_ids: Optional[list[str]] = None
    if not test_id and exam_id:
        allowed_exams = set(get_exam_descendant_ids(list_exams_cached(), exam_id))
        exam_test_ids = [t["id"] for t in list_tests_base_cached() if t["exam_id"] in allowed_exams]

    raw_entries = get_leaderboard_cached(
        test_id=test_id,
        exam_test_ids=exam_test_ids,
        limit=safe_limit,
    )

    entries = []
    my_rank = None
    for idx, item in enumerate(raw_entries, start=1):
        entry = {
            **item,
            "rank": idx,
            "is_me": bool(user and item["user_id"] == user["id"]),
        }
        if entry["is_me"]:
            my_rank = entry
        entries.append(entry)

    return {"entries": entries, "my_rank": my_rank}
