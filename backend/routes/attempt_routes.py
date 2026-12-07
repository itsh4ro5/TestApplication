from __future__ import annotations

import json
import uuid
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from backend.auth import (
    TOKEN_COOKIE_NAME,
    TOKEN_TTL_SECONDS,
    assert_not_banned,
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
)
from backend.db import utc_now
from backend.firebase_db import is_firestore_configured, mirror_leaderboard_to_firestore
from backend.parser import strip_answers_for_exam
from backend.security import LIMITER, client_ip
from backend.store import (
    active_user_db_engine,
    get_user_bundle_cached,
    get_user_store,
    invalidate_stats_cache,
    invalidate_user_cache,
    list_tests_base_cached,
    load_test_with_exam_cached,
    maybe_cleanup_expired_mistakes,
)

router = APIRouter(prefix="/api", tags=["attempts-and-bookmarks"])


class StartAttemptBody(BaseModel):
    test_id: str
    mode: Literal["exam", "practice"] = "exam"


class SaveAnswerBody(BaseModel):
    question_id: str
    selected_index: Optional[int] = None
    marked: Optional[bool] = None
    time_spent_seconds: Optional[int] = None


class SubmitAttemptBody(BaseModel):
    answers: dict[str, int] = {}
    marked: list[str] = []
    timings: dict[str, int] = {}
    time_taken_seconds: int = 0


class BookmarkToggleBody(BaseModel):
    test_id: str
    question_id: str
    note: Optional[str] = None


def _ensure_user_or_guest(
    user: Optional[dict], request: Request, response: Response
) -> tuple[dict[str, Any], Optional[str]]:
    if user:
        assert_not_banned(user)
        return user, None
    if request.headers.get("Authorization", "").startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Session expired or revoked. Please sign in again.")
    LIMITER.hit(
        f"guest:{client_ip(request)}",
        max_hits=30,
        window_seconds=600,
        detail="Too many guest sessions created from this network. Please sign in to continue.",
    )
    store = get_user_store()
    guest_uname = f"aspirant_{uuid.uuid4().hex[:6]}"
    created = store.create_user(
        username=guest_uname,
        display_name=f"Aspirant {guest_uname[-4:].upper()}",
        password_hash=hash_password(uuid.uuid4().hex),
        role="member",
        avatar_color="#06b6d4",
    )
    token = create_access_token(created["id"], created["username"], created["role"], token_version=1)
    invalidate_user_cache(created["id"])
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        key=TOKEN_COOKIE_NAME,
        value=token,
        max_age=TOKEN_TTL_SECONDS,
        httponly=True,
        secure=(proto == "https"),
        samesite="lax",
        path="/",
    )
    return created, token


def _load_test_with_exam(test_id: str) -> Optional[dict[str, Any]]:
    return load_test_with_exam_cached(test_id)


@router.post("/attempts/start")
def start_attempt(
    body: StartAttemptBody,
    request: Request,
    response: Response,
    user: Optional[dict] = Depends(get_optional_user),
):
    test_row = _load_test_with_exam(body.test_id)
    if not test_row:
        raise HTTPException(status_code=404, detail="Test not found.")

    active_user, guest_token = _ensure_user_or_guest(user, request, response)
    questions = json.loads(test_row["questions_json"] or "[]")
    sections = json.loads(test_row["sections_json"] or "[]")
    attempt_id = str(uuid.uuid4())
    now = utc_now()
    max_score = sum(float(q.get("marks", test_row["positive_marks"])) for q in questions)

    get_user_store().create_attempt(
        {
            "id": attempt_id,
            "user_id": active_user["id"],
            "test_id": body.test_id,
            "mode": body.mode,
            "status": "in_progress",
            "answers_json": "{}",
            "marked_json": "[]",
            "timings_json": "{}",
            "score": 0.0,
            "max_score": round(max_score, 2),
            "correct_count": 0,
            "wrong_count": 0,
            "skipped_count": len(questions),
            "accuracy": 0.0,
            "time_taken_seconds": 0,
            "started_at": now,
            "completed_at": None,
        }
    )
    invalidate_stats_cache(active_user["id"])

    return {
        "attempt_id": attempt_id,
        "mode": body.mode,
        "user": active_user,
        **({"token": guest_token} if guest_token else {}),
        "test": {
            "id": test_row["id"],
            "exam_id": test_row["exam_id"],
            "exam_name": test_row["exam_name"],
            "exam_color": test_row["exam_color"],
            "title": test_row["title"],
            "description": test_row["description"],
            "difficulty": test_row.get("difficulty", "Standard"),
            "duration_minutes": test_row["duration_minutes"],
            "positive_marks": test_row["positive_marks"],
            "negative_marks": test_row["negative_marks"],
            "question_count": len(questions),
            "sections": sections,
            "questions": strip_answers_for_exam(questions),
        },
        "answers": {},
        "marked": [],
    }


@router.post("/attempts/{attempt_id}/answer")
def save_answer(
    attempt_id: str,
    body: SaveAnswerBody,
    user: dict = Depends(get_current_user),
):
    store = get_user_store()
    att = store.get_attempt(attempt_id)
    if not att:
        raise HTTPException(status_code=404, detail="Attempt not found.")
    if att["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this attempt.")
    if att["status"] != "in_progress":
        raise HTTPException(status_code=400, detail="Attempt is already completed.")

    answers = json.loads(att.get("answers_json") or "{}")
    marked = set(json.loads(att.get("marked_json") or "[]"))
    timings = json.loads(att.get("timings_json") or "{}")

    if body.selected_index is None:
        answers.pop(body.question_id, None)
    else:
        idx_val = int(body.selected_index)
        if idx_val < 0 or idx_val > 10:
            raise HTTPException(status_code=400, detail="Invalid option index.")
        answers[body.question_id] = idx_val

    if body.marked is True:
        marked.add(body.question_id)
    elif body.marked is False:
        marked.discard(body.question_id)

    if body.time_spent_seconds is not None:
        timings[body.question_id] = max(0, min(86400, int(body.time_spent_seconds)))

    store.update_in_progress_attempt(attempt_id, answers, sorted(marked), timings)

    feedback = None
    if att["mode"] == "practice" and body.selected_index is not None:
        test_row = _load_test_with_exam(att["test_id"])
        if test_row:
            for q in json.loads(test_row["questions_json"] or "[]"):
                if q["id"] == body.question_id:
                    correct_idx = int(q["correct_index"])
                    feedback = {
                        "is_correct": int(body.selected_index) == correct_idx,
                        "correct_index": correct_idx,
                        "explanation": q.get("explanation", ""),
                        "explanation_hi": q.get("explanation_hi", ""),
                    }
                    break

    return {"ok": True, "answers": answers, "marked": sorted(marked), "feedback": feedback}


@router.post("/attempts/{attempt_id}/submit")
def submit_attempt(
    attempt_id: str,
    body: SubmitAttemptBody,
    user: dict = Depends(get_current_user),
):
    store = get_user_store()
    att = store.get_attempt(attempt_id)
    if not att:
        raise HTTPException(status_code=404, detail="Attempt not found.")
    if att["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this attempt.")
    if att["status"] != "in_progress":
        raise HTTPException(status_code=400, detail="Attempt is already completed.")

    test_row = _load_test_with_exam(att["test_id"])
    if not test_row:
        raise HTTPException(status_code=404, detail="Associated test not found.")

    questions = json.loads(test_row["questions_json"] or "[]")
    saved_answers = json.loads(att.get("answers_json") or "{}")
    final_answers = {
        **saved_answers,
        **{k: int(v) for k, v in body.answers.items() if v is not None and 0 <= int(v) <= 10},
    }
    saved_timings = json.loads(att.get("timings_json") or "{}")
    final_timings = {
        **saved_timings,
        **{k: max(0, min(86400, int(v))) for k, v in body.timings.items()},
    }

    correct_count = 0
    wrong_count = 0
    skipped_count = 0
    score = 0.0
    max_score = 0.0
    section_breakdown: dict[str, dict[str, Any]] = {}
    now = utc_now()

    review_questions = []
    for q in questions:
        qid = q["id"]
        sec = q.get("section", "General")
        pos = float(q.get("marks", test_row["positive_marks"]))
        neg = float(q.get("negative_marks", test_row["negative_marks"]))
        max_score += pos

        sec_stat = section_breakdown.setdefault(
            sec, {"section": sec, "correct": 0, "wrong": 0, "skipped": 0, "score": 0.0, "max_score": 0.0}
        )
        sec_stat["max_score"] += pos

        selected = final_answers.get(qid)
        correct_idx = int(q["correct_index"])

        if selected is None:
            skipped_count += 1
            sec_stat["skipped"] += 1
            status_label = "skipped"
        elif int(selected) == correct_idx:
            correct_count += 1
            score += pos
            sec_stat["correct"] += 1
            sec_stat["score"] += pos
            status_label = "correct"
        else:
            wrong_count += 1
            score -= neg
            sec_stat["wrong"] += 1
            sec_stat["score"] -= neg
            status_label = "wrong"
            store.upsert_mistake(att["user_id"], att["test_id"], qid)

        review_questions.append(
            {
                **q,
                "selected_index": selected,
                "status": status_label,
                "time_spent": int(final_timings.get(qid, 0)),
            }
        )

    attempted = correct_count + wrong_count
    accuracy = round((correct_count / attempted) * 100, 1) if attempted > 0 else 0.0
    rounded_score = round(score, 2)
    rounded_max = round(max_score, 2)

    store.complete_attempt(
        attempt_id,
        {
            "answers_json": json.dumps(final_answers),
            "marked_json": json.dumps(body.marked),
            "timings_json": json.dumps(final_timings),
            "score": rounded_score,
            "max_score": rounded_max,
            "correct_count": correct_count,
            "wrong_count": wrong_count,
            "skipped_count": skipped_count,
            "accuracy": accuracy,
            "time_taken_seconds": max(0, min(86400, int(body.time_taken_seconds))),
            "completed_at": now,
        },
    )

    invalidate_stats_cache(att["user_id"])
    rank, total_participants = store.get_test_rank(att["test_id"], att["user_id"])
    maybe_cleanup_expired_mistakes(days=7)
    if is_firestore_configured() and active_user_db_engine() != "firestore":
        top_lb = store.get_leaderboard(test_id=att["test_id"], limit=25)
        mirror_leaderboard_to_firestore(att["test_id"], top_lb)

    for s in section_breakdown.values():
        s["score"] = round(s["score"], 2)
        s["max_score"] = round(s["max_score"], 2)

    return {
        "attempt_id": attempt_id,
        "test_id": test_row["id"],
        "test_title": test_row["title"],
        "exam_name": test_row["exam_name"],
        "mode": att["mode"],
        "score": rounded_score,
        "max_score": rounded_max,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "skipped_count": skipped_count,
        "accuracy": accuracy,
        "time_taken_seconds": max(0, int(body.time_taken_seconds)),
        "rank": rank,
        "total_participants": total_participants,
        "sections": list(section_breakdown.values()),
        "review": review_questions,
    }


@router.get("/attempts/my/history")
def my_attempts(user: Optional[dict] = Depends(get_optional_user)):
    if not user:
        return {"attempts": []}
    attempts = get_user_bundle_cached(user["id"])["attempts_deduped"]
    if not attempts:
        return {"attempts": []}

    tests_map = {t["id"]: t for t in list_tests_base_cached()}

    enriched = []
    for a in attempts:
        meta = tests_map.get(a["test_id"])
        if not meta:
            continue
        enriched.append(
            {
                **a,
                "test_title": meta["title"],
                "question_count": meta["question_count"],
                "duration_minutes": meta["duration_minutes"],
                "exam_name": meta["exam_name"],
                "exam_color": meta["exam_color"],
            }
        )
    return {"attempts": enriched}


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: str, user: dict = Depends(get_current_user)):
    att = get_user_store().get_attempt(attempt_id)
    if not att:
        raise HTTPException(status_code=404, detail="Attempt not found.")
    if att["user_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access this attempt.")

    test_row = _load_test_with_exam(att["test_id"])
    if not test_row:
        raise HTTPException(status_code=404, detail="Test not found.")

    questions = json.loads(test_row["questions_json"] or "[]")
    answers = json.loads(att.get("answers_json") or "{}")
    marked = json.loads(att.get("marked_json") or "[]")
    timings = json.loads(att.get("timings_json") or "{}")

    if att["status"] != "completed":
        return {
            "attempt_id": att["id"],
            "status": "in_progress",
            "mode": att["mode"],
            "answers": answers,
            "marked": marked,
            "test": {
                "id": test_row["id"],
                "title": test_row["title"],
                "exam_name": test_row["exam_name"],
                "exam_color": test_row["exam_color"],
                "duration_minutes": test_row["duration_minutes"],
                "positive_marks": test_row["positive_marks"],
                "negative_marks": test_row["negative_marks"],
                "questions": strip_answers_for_exam(questions),
            },
        }

    review = []
    for q in questions:
        sel = answers.get(q["id"])
        cidx = int(q["correct_index"])
        st = "skipped" if sel is None else ("correct" if int(sel) == cidx else "wrong")
        review.append({**q, "selected_index": sel, "status": st, "time_spent": int(timings.get(q["id"], 0))})

    return {
        "attempt_id": att["id"],
        "status": "completed",
        "test_id": test_row["id"],
        "test_title": test_row["title"],
        "exam_name": test_row["exam_name"],
        "mode": att["mode"],
        "score": att["score"],
        "max_score": att["max_score"],
        "correct_count": att["correct_count"],
        "wrong_count": att["wrong_count"],
        "skipped_count": att["skipped_count"],
        "accuracy": att["accuracy"],
        "time_taken_seconds": att["time_taken_seconds"],
        "completed_at": att.get("completed_at"),
        "review": review,
    }


@router.get("/bookmarks")
def list_bookmarks(mistakes_only: bool = False, user: Optional[dict] = Depends(get_optional_user)):
    if not user:
        return {"bookmarks": []}
    maybe_cleanup_expired_mistakes(days=7)
    rows = get_user_store().list_bookmarks(user["id"], mistakes_only=mistakes_only, limit=100)
    if not rows:
        return {"bookmarks": []}

    tests_map: dict[str, dict[str, Any]] = {}
    for tid in {r["test_id"] for r in rows}:
        trow = load_test_with_exam_cached(tid)
        if trow:
            tests_map[tid] = trow

    items = []
    for r in rows:
        tmeta = tests_map.get(r["test_id"])
        if not tmeta:
            continue
        questions = json.loads(tmeta["questions_json"] or "[]")
        match = next((q for q in questions if q["id"] == r["question_id"]), None)
        if match:
            items.append(
                {
                    "id": r["id"],
                    "test_id": r["test_id"],
                    "test_title": tmeta["title"],
                    "exam_name": tmeta["exam_name"],
                    "question_id": r["question_id"],
                    "is_mistake": bool(r.get("is_mistake")),
                    "note": r.get("note", ""),
                    "question": match,
                }
            )
    return {"bookmarks": items}


@router.post("/bookmarks/toggle")
def toggle_bookmark(body: BookmarkToggleBody, user: Optional[dict] = Depends(get_optional_user)):
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to save bookmarks across devices.")
    assert_not_banned(user)
    bookmarked = get_user_store().toggle_bookmark(
        user["id"], body.test_id, body.question_id, note=(body.note or "").strip()
    )
    invalidate_stats_cache(user["id"])
    return {"bookmarked": bookmarked}
