from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from backend.auth import get_optional_user, require_admin
from backend.db import db_session, execute_read_batch, utc_now
from backend.parser import normalize_test_payload, strip_answers_for_exam
from backend.security import read_limited_upload, sanitize_filename
from backend.store import (
    ACCENT_PALETTE,
    get_exam_descendant_ids,
    get_global_counts_cached,
    get_user_bundle_cached,
    get_user_store,
    invalidate_catalog_cache,
    invalidate_stats_cache,
    list_exams_cached,
    list_tests_base_cached,
    load_test_with_exam_cached,
    slugify,
    unique_exam_slug,
    upsert_test_record,
)

router = APIRouter(prefix="/api", tags=["exams-and-tests"])


class CreateExamBody(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: str = Field(default="", max_length=300)
    accent_color: Optional[str] = None
    parent_id: Optional[str] = None


class UpdateExamBody(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=300)
    accent_color: Optional[str] = None
    parent_id: Optional[str] = None


def _lookup_exam_in_parent(conn, clean_name: str, parent_id: Optional[str]):
    if parent_id:
        return conn.execute(
            "SELECT * FROM exams WHERE parent_id = ? AND LOWER(name) = LOWER(?)",
            (parent_id, clean_name),
        ).fetchone()
    return conn.execute(
        "SELECT * FROM exams WHERE parent_id IS NULL AND LOWER(name) = LOWER(?)",
        (clean_name,),
    ).fetchone()


@router.get("/exams")
def list_exams():
    return {"exams": list_exams_cached()}


@router.post("/exams")
def create_exam(body: CreateExamBody, _: dict = Depends(require_admin)):
    clean_name = body.name.strip()
    parent_id = (body.parent_id or "").strip() or None
    now = utc_now()
    exam_id = str(uuid.uuid4())

    if parent_id:
        all_exams = list_exams_cached()
        parent_obj = next((e for e in all_exams if e["id"] == parent_id), None)
        if not parent_obj:
            raise HTTPException(status_code=404, detail="Parent folder not found.")
        if int(parent_obj.get("depth", 0)) >= 8:
            raise HTTPException(status_code=400, detail="Maximum folder nesting depth (9 levels) reached.")

    with db_session() as conn:
        if parent_id:
            parent_db = conn.execute("SELECT id, accent_color FROM exams WHERE id = ?", (parent_id,)).fetchone()
            if not parent_db:
                raise HTTPException(status_code=404, detail="Parent folder not found.")
        else:
            parent_db = None

        existing = _lookup_exam_in_parent(conn, clean_name, parent_id)
        if existing:
            ex_dict = dict(existing)
            return {"exam": ex_dict, "created": False}

        slug = unique_exam_slug(conn, clean_name)
        color = (
            body.accent_color
            or (parent_db["accent_color"] if parent_db and parent_db["accent_color"] else None)
            or ACCENT_PALETTE[abs(hash(clean_name)) % len(ACCENT_PALETTE)]
        )
        conn.execute(
            """
            INSERT INTO exams (id, name, slug, parent_id, description, icon, accent_color, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'layers', ?, 'admin', ?, ?)
            """,
            (exam_id, clean_name, slug, parent_id, body.description.strip(), color, now, now),
        )

    invalidate_catalog_cache()
    enriched = next((e for e in list_exams_cached() if e["id"] == exam_id), None)
    if not enriched:
        with db_session(read_only=True) as conn:
            enriched = dict(conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone())
    return {"exam": enriched, "created": True}


@router.patch("/exams/{exam_id}")
def update_exam(exam_id: str, body: UpdateExamBody, _: dict = Depends(require_admin)):
    all_exams = list_exams_cached()
    descendants = set(get_exam_descendant_ids(all_exams, exam_id))

    with db_session() as conn:
        existing = conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Exam folder not found.")

        parent_id = existing["parent_id"]
        if body.parent_id is not None:
            cand_parent = body.parent_id.strip() or None
            if cand_parent and cand_parent in descendants:
                raise HTTPException(status_code=400, detail="Cannot move a folder inside itself or its subfolder.")
            if cand_parent and not conn.execute("SELECT id FROM exams WHERE id = ?", (cand_parent,)).fetchone():
                raise HTTPException(status_code=404, detail="Target parent folder not found.")
            parent_id = cand_parent

        name = body.name.strip() if body.name is not None else existing["name"]
        desc = body.description.strip() if body.description is not None else existing["description"]
        color = body.accent_color or existing["accent_color"]
        slug = unique_exam_slug(conn, name, exclude_id=exam_id)
        conn.execute(
            "UPDATE exams SET name = ?, slug = ?, parent_id = ?, description = ?, accent_color = ?, updated_at = ? WHERE id = ?",
            (name, slug, parent_id, desc, color, utc_now(), exam_id),
        )
    invalidate_catalog_cache()
    updated = next((e for e in list_exams_cached() if e["id"] == exam_id), None)
    return {"exam": updated}


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: str, _: dict = Depends(require_admin)):
    descendant_ids = get_exam_descendant_ids(list_exams_cached(), exam_id)
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM exams WHERE id = ?", (exam_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Exam folder not found.")
        placeholders = ",".join("?" for _ in descendant_ids)
        test_ids = [
            r["id"]
            for r in conn.execute(
                f"SELECT id FROM tests WHERE exam_id IN ({placeholders})",
                tuple(descendant_ids),
            ).fetchall()
        ]
        for fid in reversed(descendant_ids):
            conn.execute("DELETE FROM tests WHERE exam_id = ?", (fid,))
            conn.execute("DELETE FROM exams WHERE id = ?", (fid,))

    if test_ids:
        get_user_store().delete_attempts_for_test_ids(test_ids)
    invalidate_catalog_cache()
    invalidate_stats_cache()
    return {"ok": True}


@router.get("/tests")
def list_tests(
    exam_id: Optional[str] = None,
    include_subfolders: bool = True,
    q: Optional[str] = None,
    user: Optional[dict] = Depends(get_optional_user),
):
    base_rows = list_tests_base_cached()
    allowed_exam_ids: Optional[set[str]] = None
    if exam_id:
        if include_subfolders:
            allowed_exam_ids = set(get_exam_descendant_ids(list_exams_cached(), exam_id))
        else:
            allowed_exam_ids = {exam_id}

    all_test_ids = [r["id"] for r in base_rows]
    global_counts = get_global_counts_cached(all_test_ids)
    attempt_counts = global_counts.get("test_counts", {})
    user_best = get_user_bundle_cached(user["id"])["best_map"] if user else {}

    needle = q.strip().lower() if q else ""
    out = []
    for r in base_rows:
        if allowed_exam_ids is not None and r["exam_id"] not in allowed_exam_ids:
            continue
        if needle and not (
            needle in r["title"].lower()
            or needle in r["exam_name"].lower()
            or needle in (r.get("description") or "").lower()
        ):
            continue
        out.append(
            {
                **r,
                "total_attempts": attempt_counts.get(r["id"], 0),
                "my_stats": user_best.get(r["id"]),
            }
        )
    return {"tests": out}


@router.get("/tests/{test_id}")
def get_test_detail(
    test_id: str,
    include_answers: bool = False,
    user: Optional[dict] = Depends(get_optional_user),
):
    row = load_test_with_exam_cached(test_id)
    if not row:
        raise HTTPException(status_code=404, detail="Test not found.")
    data = dict(row)

    questions = json.loads(data.pop("questions_json", "[]") or "[]")
    sections = json.loads(data.pop("sections_json", "[]") or "[]")
    data.pop("raw_json", None)
    data["sections"] = sections
    allow_answers = bool(include_answers and user and user.get("role") == "admin")
    data["questions"] = questions if allow_answers else strip_answers_for_exam(questions)
    return {"test": data}


@router.get("/tests/{test_id}/export-json")
def export_test_json(test_id: str, _: dict = Depends(require_admin)):
    row = load_test_with_exam_cached(test_id)
    if not row:
        raise HTTPException(status_code=404, detail="Test not found.")
    fname = sanitize_filename(row.get("file_name") or f"{slugify(row['title'], 'test')}.json", "test.json")
    content = row.get("raw_json") or "{}"
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/tests/upload")
async def upload_test(
    exam_id: Optional[str] = Form(default=None),
    exam_name: Optional[str] = Form(default=None),
    parent_exam_id: Optional[str] = Form(default=None),
    title: Optional[str] = Form(default=None),
    difficulty: str = Form(default="Standard"),
    raw_content: Optional[str] = Form(default=None),
    duration_minutes: Optional[int] = Form(default=None),
    positive_marks: Optional[float] = Form(default=None),
    negative_marks: Optional[float] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    admin_user: dict = Depends(require_admin),
):
    if file is None and not (raw_content and raw_content.strip()):
        raise HTTPException(status_code=400, detail="Provide a .json/.txt file or paste test content.")

    max_upload_bytes = 5 * 1024 * 1024
    file_name = "custom_test.json"
    if file is not None:
        raw_bytes = await read_limited_upload(file, max_upload_bytes, label="Test upload")
        file_name = sanitize_filename(file.filename, "uploaded_test.json")
        payload_text = raw_bytes.decode("utf-8-sig", errors="replace")
    else:
        payload_text = raw_content or ""
        if len(payload_text.encode("utf-8", errors="ignore")) > max_upload_bytes:
            raise HTTPException(status_code=413, detail="Test payload exceeds 5 MB safety limit.")

    fallback_title = (
        (title or "").strip()
        or Path(file_name).stem.replace("_", " ").replace("-", " ").strip()
        or "Custom Mock Test"
    )
    try:
        normalized = normalize_test_payload(payload_text, fallback_title=fallback_title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if title and title.strip():
        normalized["title"] = title.strip()
    if duration_minutes is not None and duration_minutes > 0:
        normalized["duration_minutes"] = int(duration_minutes)
    if positive_marks is not None and positive_marks > 0:
        normalized["positive_marks"] = float(positive_marks)
        for q in normalized["questions"]:
            q["marks"] = float(positive_marks)
    if negative_marks is not None and negative_marks >= 0:
        normalized["negative_marks"] = float(negative_marks)
        for q in normalized["questions"]:
            q["negative_marks"] = float(negative_marks)

    clean_json_str = json.dumps(normalized, ensure_ascii=False, indent=2)
    safe_filename = f"{slugify(normalized['title'], 'test')}.json"

    with db_session() as conn:
        exam_row = None
        if exam_id:
            r = conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
            if r:
                exam_row = dict(r)
        if not exam_row and exam_name and exam_name.strip():
            c_name = exam_name.strip()
            p_id = (parent_exam_id or "").strip() or None
            if p_id:
                p_row = conn.execute("SELECT id, accent_color FROM exams WHERE id = ?", (p_id,)).fetchone()
                if not p_row:
                    raise HTTPException(status_code=404, detail="Parent exam folder not found.")
            else:
                p_row = None

            r = _lookup_exam_in_parent(conn, c_name, p_id)
            if r:
                exam_row = dict(r)
            else:
                now = utc_now()
                new_eid = str(uuid.uuid4())
                slug = unique_exam_slug(conn, c_name)
                color = (
                    (p_row["accent_color"] if p_row and p_row["accent_color"] else None)
                    or ACCENT_PALETTE[abs(hash(c_name)) % len(ACCENT_PALETTE)]
                )
                conn.execute(
                    """
                    INSERT INTO exams (id, name, slug, parent_id, description, icon, accent_color, source, created_at, updated_at)
                    VALUES (?, ?, ?, ?, '', 'layers', ?, 'admin', ?, ?)
                    """,
                    (new_eid, c_name, slug, p_id, color, now, now),
                )
                exam_row = dict(conn.execute("SELECT * FROM exams WHERE id = ?", (new_eid,)).fetchone())

        if not exam_row:
            raise HTTPException(status_code=400, detail="Please select an Exam Category or enter a new Exam name.")

        test_row = upsert_test_record(
            conn,
            exam_id=exam_row["id"],
            normalized=normalized,
            raw_json_str=clean_json_str,
            file_name=safe_filename,
            difficulty=difficulty.strip() or "Standard",
            created_by=admin_user["username"],
        )
        conn.execute("UPDATE exams SET updated_at = ? WHERE id = ?", (utc_now(), exam_row["id"]))

    test_clean = dict(test_row)
    test_clean.pop("questions_json", None)
    test_clean.pop("raw_json", None)
    invalidate_catalog_cache()
    return {"test": test_clean}


@router.delete("/tests/{test_id}")
def delete_test(test_id: str, _: dict = Depends(require_admin)):
    with db_session() as conn:
        row = conn.execute("SELECT id FROM tests WHERE id = ?", (test_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Test not found.")
        conn.execute("DELETE FROM tests WHERE id = ?", (test_id,))
    get_user_store().delete_attempts_for_test_ids([test_id])
    invalidate_catalog_cache()
    invalidate_stats_cache()
    return {"ok": True}
