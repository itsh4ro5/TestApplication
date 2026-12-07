from __future__ import annotations

import json
import re
import uuid
from typing import Any, Optional

import backend.config as cfg
from backend.cache import cached_call, invalidate_prefix
from backend.db import db_session, utc_now
import backend.mongo_db as mongo_db
from backend.security import sanitize_http_url

UPDATE_CATEGORIES = ("latest_job", "admit_card", "result", "answer_key")
MATERIAL_TYPES = ("Notes", "PYQ", "Current_Affairs")
UPDATE_STATUSES = ("published", "draft")


def _slugify_text(text: str, fallback: str = "item") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return (cleaned[:90] or fallback).strip("-") or fallback


def _use_mongo_portal() -> bool:
    return cfg.USER_DB_BACKEND != "sql" and mongo_db.is_mongo_configured()


def _parse_json_field(val: Any, default: Any) -> Any:
    if isinstance(val, type(default)):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, type(default)):
                return parsed
        except Exception:
            pass
    return default


def normalize_update_payload(payload: dict[str, Any], existing_id: Optional[str] = None) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()[:240]
    if not title:
        raise ValueError("Update title is required.")

    raw_cat = str(payload.get("category") or "latest_job").strip().lower()
    category = raw_cat if raw_cat in UPDATE_CATEGORIES else "latest_job"

    raw_status = str(payload.get("status") or "published").strip().lower()
    status = raw_status if raw_status in UPDATE_STATUSES else "published"

    raw_qual = payload.get("qualification")
    if isinstance(raw_qual, str):
        qualifications = [q.strip()[:80] for q in raw_qual.split(",") if q.strip()]
    elif isinstance(raw_qual, list):
        qualifications = [str(q).strip()[:80] for q in raw_qual if str(q).strip()]
    else:
        qualifications = []

    raw_dates = payload.get("important_dates") if isinstance(payload.get("important_dates"), dict) else {}
    important_dates = {
        "apply_start": str(raw_dates.get("apply_start") or "").strip()[:80],
        "last_date": str(raw_dates.get("last_date") or "").strip()[:80],
        "fee_last_date": str(raw_dates.get("fee_last_date") or "").strip()[:80],
        "exam_date": str(raw_dates.get("exam_date") or "").strip()[:80],
        "declared_date": str(raw_dates.get("declared_date") or "").strip()[:80],
    }

    raw_fee = payload.get("application_fee") if isinstance(payload.get("application_fee"), dict) else {}
    application_fee = {
        "general_obc": str(raw_fee.get("general_obc") or "").strip()[:80],
        "sc_st_female": str(raw_fee.get("sc_st_female") or "").strip()[:80],
        "note": str(raw_fee.get("note") or "").strip()[:200],
    }

    raw_vac = payload.get("vacancies")
    vacancies: list[dict[str, str]] = []
    if isinstance(raw_vac, list):
        for item in raw_vac[:40]:
            if isinstance(item, dict) and str(item.get("post_name") or "").strip():
                vacancies.append(
                    {
                        "post_name": str(item.get("post_name") or "").strip()[:140],
                        "total_posts": str(item.get("total_posts") or "").strip()[:60],
                        "qualification": str(item.get("qualification") or "").strip()[:180],
                    }
                )

    raw_links = payload.get("links") if isinstance(payload.get("links"), dict) else {}
    links = {
        "apply_online": sanitize_http_url(raw_links.get("apply_online")),
        "notification_pdf": sanitize_http_url(raw_links.get("notification_pdf")),
        "official_website": sanitize_http_url(raw_links.get("official_website")),
    }

    slug_base = _slugify_text(str(payload.get("slug") or title), "update")
    item_id = existing_id or str(payload.get("id") or uuid.uuid4())
    now = utc_now()

    return {
        "id": item_id,
        "slug": slug_base,
        "title": title,
        "category": category,
        "state_or_board": str(payload.get("state_or_board") or "Central").strip()[:100] or "Central",
        "qualification": qualifications[:12],
        "short_info": str(payload.get("short_info") or "").strip()[:2000],
        "important_dates": important_dates,
        "application_fee": application_fee,
        "age_limit": str(payload.get("age_limit") or "").strip()[:140],
        "total_posts": str(payload.get("total_posts") or "").strip()[:80],
        "vacancies": vacancies,
        "links": links,
        "linked_quiz_category": str(payload.get("linked_quiz_category") or "").strip()[:120],
        "syllabus_summary": str(payload.get("syllabus_summary") or "").strip()[:3000],
        "is_featured_ticker": bool(payload.get("is_featured_ticker", False)),
        "source_url": sanitize_http_url(payload.get("source_url")),
        "status": status,
        "created_at": str(payload.get("created_at") or now),
        "updated_at": now,
    }


def _row_to_update(row: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in row.items() if k != "_id"}
    if "qualification_json" in out:
        out["qualification"] = _parse_json_field(out.pop("qualification_json", "[]"), [])
    if "important_dates_json" in out:
        out["important_dates"] = _parse_json_field(out.pop("important_dates_json", "{}"), {})
    if "application_fee_json" in out:
        out["application_fee"] = _parse_json_field(out.pop("application_fee_json", "{}"), {})
    if "vacancies_json" in out:
        out["vacancies"] = _parse_json_field(out.pop("vacancies_json", "[]"), [])
    if "links_json" in out:
        out["links"] = _parse_json_field(out.pop("links_json", "{}"), {})

    links = out.get("links") if isinstance(out.get("links"), dict) else {}
    out["links"] = {
        "apply_online": sanitize_http_url(links.get("apply_online")),
        "notification_pdf": sanitize_http_url(links.get("notification_pdf")),
        "official_website": sanitize_http_url(links.get("official_website")),
    }
    out["source_url"] = sanitize_http_url(out.get("source_url"))
    out["is_featured_ticker"] = bool(out.get("is_featured_ticker", False))
    out["qualification"] = list(out.get("qualification") or [])
    out["important_dates"] = dict(out.get("important_dates") or {})
    out["application_fee"] = dict(out.get("application_fee") or {})
    out["vacancies"] = list(out.get("vacancies") or [])
    return out


def normalize_material_payload(payload: dict[str, Any], existing_id: Optional[str] = None) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()[:240]
    if not title:
        raise ValueError("Study material title is required.")

    raw_type = str(payload.get("type") or "Notes").strip()
    mtype = raw_type if raw_type in MATERIAL_TYPES else "Notes"

    raw_status = str(payload.get("status") or "published").strip().lower()
    status = raw_status if raw_status in UPDATE_STATUSES else "published"

    now = utc_now()
    return {
        "id": existing_id or str(payload.get("id") or uuid.uuid4()),
        "slug": _slugify_text(str(payload.get("slug") or title), "material"),
        "title": title,
        "exam_category": str(payload.get("exam_category") or "General").strip()[:120] or "General",
        "type": mtype,
        "language": str(payload.get("language") or "Bilingual (Hindi + English)").strip()[:80],
        "pdf_url": sanitize_http_url(payload.get("pdf_url")),
        "description": str(payload.get("description") or "").strip()[:1000],
        "status": status,
        "created_at": str(payload.get("created_at") or now),
        "updated_at": now,
    }


def _row_to_material(row: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in row.items() if k != "_id"}
    out["pdf_url"] = sanitize_http_url(out.get("pdf_url"))
    return out


def _ensure_unique_slug_sql(conn, table: str, base_slug: str, exclude_id: Optional[str] = None) -> str:
    candidate = base_slug
    idx = 2
    while True:
        if exclude_id:
            row = conn.execute(
                f"SELECT id FROM {table} WHERE slug = ? AND id != ?",
                (candidate, exclude_id),
            ).fetchone()
        else:
            row = conn.execute(f"SELECT id FROM {table} WHERE slug = ?", (candidate,)).fetchone()
        if not row:
            return candidate
        candidate = f"{base_slug[:80]}-{idx}"
        idx += 1


def _ensure_unique_slug_mongo(col, base_slug: str, exclude_id: Optional[str] = None) -> str:
    candidate = base_slug
    idx = 2
    while True:
        existing = col.find_one({"slug": candidate})
        if not existing or (exclude_id and existing.get("id") == exclude_id):
            return candidate
        candidate = f"{base_slug[:80]}-{idx}"
        idx += 1


def list_updates(
    *,
    category: Optional[str] = None,
    state_or_board: Optional[str] = None,
    qualification: Optional[str] = None,
    q: Optional[str] = None,
    include_drafts: bool = False,
    limit: int = 100,
) -> list[dict[str, Any]]:
    all_items = _load_all_updates_cached()
    q_low = (q or "").strip().lower()
    state_low = (state_or_board or "").strip().lower()
    qual_low = (qualification or "").strip().lower()

    out: list[dict[str, Any]] = []
    for item in all_items:
        if not include_drafts and item.get("status") != "published":
            continue
        if category and category != "all" and item.get("category") != category:
            continue
        if state_low and state_low != "all":
            sb = str(item.get("state_or_board") or "").lower()
            if state_low == "central":
                if not any(k in sb for k in ("central", "ssc", "rrb", "upsc", "ibps", "rbi", "nta", "india")):
                    continue
            elif state_low == "state":
                if any(k in sb for k in ("central", "all india")) and not any(
                    st in sb for st in ("bihar", "up", "mp", "rajasthan", "delhi", "state", "haryana", "wb", "maharashtra")
                ):
                    continue
            elif state_low not in sb:
                continue
        if qual_low and qual_low != "all":
            q_list = " ".join(str(x).lower() for x in (item.get("qualification") or []))
            if qual_low not in q_list:
                continue
        if q_low:
            hay = " ".join(
                [
                    str(item.get("title") or ""),
                    str(item.get("state_or_board") or ""),
                    str(item.get("short_info") or ""),
                    str(item.get("linked_quiz_category") or ""),
                ]
            ).lower()
            if q_low not in hay:
                continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _load_all_updates_cached() -> list[dict[str, Any]]:
    def _load() -> list[dict[str, Any]]:
        if _use_mongo_portal():
            col = mongo_db.get_mongo_db().updates
            return [_row_to_update(d) for d in col.find({}).sort("created_at", -1).limit(500)]
        with db_session(read_only=True) as conn:
            rows = conn.execute("SELECT * FROM updates ORDER BY created_at DESC LIMIT 500").fetchall()
            return [_row_to_update(dict(r)) for r in rows]

    return cached_call("portal:updates_all", 60.0, _load)


def get_update_by_id_or_slug(id_or_slug: str, include_drafts: bool = False) -> Optional[dict[str, Any]]:
    target = (id_or_slug or "").strip()
    if not target:
        return None
    for item in _load_all_updates_cached():
        if item.get("id") == target or item.get("slug") == target:
            if not include_drafts and item.get("status") != "published":
                return None
            return item
    return None


def find_duplicate_update(title: str, source_url: str = "", notification_pdf: str = "") -> bool:
    norm_title = re.sub(r"\s+", " ", (title or "").strip().lower())
    clean_source = sanitize_http_url(source_url)
    clean_pdf = sanitize_http_url(notification_pdf)
    for item in _load_all_updates_cached():
        if norm_title and re.sub(r"\s+", " ", str(item.get("title") or "").strip().lower()) == norm_title:
            return True
        if clean_source and item.get("source_url") == clean_source:
            return True
        if clean_pdf and (item.get("links") or {}).get("notification_pdf") == clean_pdf:
            return True
    return False


def create_update(payload: dict[str, Any]) -> dict[str, Any]:
    doc = normalize_update_payload(payload)
    if _use_mongo_portal():
        col = mongo_db.get_mongo_db().updates
        doc["slug"] = _ensure_unique_slug_mongo(col, doc["slug"])
        col.insert_one(dict(doc))
    else:
        with db_session() as conn:
            doc["slug"] = _ensure_unique_slug_sql(conn, "updates", doc["slug"])
            conn.execute(
                """
                INSERT INTO updates (
                    id, slug, title, category, state_or_board, qualification_json,
                    short_info, important_dates_json, application_fee_json, age_limit,
                    total_posts, vacancies_json, links_json, linked_quiz_category,
                    syllabus_summary, is_featured_ticker, source_url, status,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["id"],
                    doc["slug"],
                    doc["title"],
                    doc["category"],
                    doc["state_or_board"],
                    json.dumps(doc["qualification"], ensure_ascii=False),
                    doc["short_info"],
                    json.dumps(doc["important_dates"], ensure_ascii=False),
                    json.dumps(doc["application_fee"], ensure_ascii=False),
                    doc["age_limit"],
                    doc["total_posts"],
                    json.dumps(doc["vacancies"], ensure_ascii=False),
                    json.dumps(doc["links"], ensure_ascii=False),
                    doc["linked_quiz_category"],
                    doc["syllabus_summary"],
                    1 if doc["is_featured_ticker"] else 0,
                    doc["source_url"],
                    doc["status"],
                    doc["created_at"],
                    doc["updated_at"],
                ),
            )
    invalidate_prefix("portal:")
    return doc


def update_existing_update(update_id: str, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    existing = get_update_by_id_or_slug(update_id, include_drafts=True)
    if not existing:
        return None
    merged = {**existing, **payload}
    for nested_key in ("important_dates", "application_fee", "links"):
        if isinstance(existing.get(nested_key), dict) and isinstance(payload.get(nested_key), dict):
            merged[nested_key] = {**existing[nested_key], **payload[nested_key]}
    doc = normalize_update_payload(merged, existing_id=existing["id"])
    doc["created_at"] = existing["created_at"]

    if _use_mongo_portal():
        col = mongo_db.get_mongo_db().updates
        doc["slug"] = _ensure_unique_slug_mongo(col, doc["slug"], exclude_id=doc["id"])
        col.update_one({"id": doc["id"]}, {"$set": doc})
    else:
        with db_session() as conn:
            doc["slug"] = _ensure_unique_slug_sql(conn, "updates", doc["slug"], exclude_id=doc["id"])
            conn.execute(
                """
                UPDATE updates
                SET slug = ?, title = ?, category = ?, state_or_board = ?, qualification_json = ?,
                    short_info = ?, important_dates_json = ?, application_fee_json = ?, age_limit = ?,
                    total_posts = ?, vacancies_json = ?, links_json = ?, linked_quiz_category = ?,
                    syllabus_summary = ?, is_featured_ticker = ?, source_url = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    doc["slug"],
                    doc["title"],
                    doc["category"],
                    doc["state_or_board"],
                    json.dumps(doc["qualification"], ensure_ascii=False),
                    doc["short_info"],
                    json.dumps(doc["important_dates"], ensure_ascii=False),
                    json.dumps(doc["application_fee"], ensure_ascii=False),
                    doc["age_limit"],
                    doc["total_posts"],
                    json.dumps(doc["vacancies"], ensure_ascii=False),
                    json.dumps(doc["links"], ensure_ascii=False),
                    doc["linked_quiz_category"],
                    doc["syllabus_summary"],
                    1 if doc["is_featured_ticker"] else 0,
                    doc["source_url"],
                    doc["status"],
                    doc["updated_at"],
                    doc["id"],
                ),
            )
    invalidate_prefix("portal:")
    return doc


def delete_update(update_id: str) -> bool:
    existing = get_update_by_id_or_slug(update_id, include_drafts=True)
    if not existing:
        return False
    if _use_mongo_portal():
        mongo_db.get_mongo_db().updates.delete_one({"id": existing["id"]})
    else:
        with db_session() as conn:
            conn.execute("DELETE FROM updates WHERE id = ?", (existing["id"],))
    invalidate_prefix("portal:")
    return True


def _load_all_materials_cached() -> list[dict[str, Any]]:
    def _load() -> list[dict[str, Any]]:
        if _use_mongo_portal():
            col = mongo_db.get_mongo_db().study_materials
            return [_row_to_material(d) for d in col.find({}).sort("created_at", -1).limit(500)]
        with db_session(read_only=True) as conn:
            rows = conn.execute("SELECT * FROM study_materials ORDER BY created_at DESC LIMIT 500").fetchall()
            return [_row_to_material(dict(r)) for r in rows]

    return cached_call("portal:materials_all", 60.0, _load)


def list_study_materials(
    *,
    mtype: Optional[str] = None,
    exam_category: Optional[str] = None,
    q: Optional[str] = None,
    include_drafts: bool = False,
    limit: int = 100,
) -> list[dict[str, Any]]:
    items = _load_all_materials_cached()
    t_low = (mtype or "").strip().lower()
    ex_low = (exam_category or "").strip().lower()
    q_low = (q or "").strip().lower()

    out: list[dict[str, Any]] = []
    for item in items:
        if not include_drafts and item.get("status") != "published":
            continue
        if t_low and t_low != "all" and str(item.get("type") or "").lower() != t_low:
            continue
        if ex_low and ex_low != "all" and ex_low not in str(item.get("exam_category") or "").lower():
            continue
        if q_low:
            hay = " ".join(
                [
                    str(item.get("title") or ""),
                    str(item.get("exam_category") or ""),
                    str(item.get("description") or ""),
                ]
            ).lower()
            if q_low not in hay:
                continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def create_study_material(payload: dict[str, Any]) -> dict[str, Any]:
    doc = normalize_material_payload(payload)
    if _use_mongo_portal():
        col = mongo_db.get_mongo_db().study_materials
        doc["slug"] = _ensure_unique_slug_mongo(col, doc["slug"])
        col.insert_one(dict(doc))
    else:
        with db_session() as conn:
            doc["slug"] = _ensure_unique_slug_sql(conn, "study_materials", doc["slug"])
            conn.execute(
                """
                INSERT INTO study_materials (
                    id, slug, title, exam_category, type, language, pdf_url,
                    description, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["id"],
                    doc["slug"],
                    doc["title"],
                    doc["exam_category"],
                    doc["type"],
                    doc["language"],
                    doc["pdf_url"],
                    doc["description"],
                    doc["status"],
                    doc["created_at"],
                    doc["updated_at"],
                ),
            )
    invalidate_prefix("portal:")
    return doc


def delete_study_material(material_id: str) -> bool:
    items = _load_all_materials_cached()
    match = next((x for x in items if x["id"] == material_id), None)
    if not match:
        return False
    if _use_mongo_portal():
        mongo_db.get_mongo_db().study_materials.delete_one({"id": match["id"]})
    else:
        with db_session() as conn:
            conn.execute("DELETE FROM study_materials WHERE id = ?", (match["id"],))
    invalidate_prefix("portal:")
    return True


def count_portal_records() -> tuple[int, int]:
    return len(_load_all_updates_cached()), len(_load_all_materials_cached())


def get_portal_summary_cached() -> dict[str, Any]:
    def _build() -> dict[str, Any]:
        published_updates = [u for u in _load_all_updates_cached() if u.get("status") == "published"]
        published_materials = [m for m in _load_all_materials_cached() if m.get("status") == "published"]

        featured = [u for u in published_updates if u.get("is_featured_ticker")]
        ticker = (featured or published_updates)[:6]
        latest_jobs = [u for u in published_updates if u.get("category") == "latest_job"][:8]
        admit_cards = [u for u in published_updates if u.get("category") == "admit_card"][:8]
        results_and_keys = [
            u for u in published_updates if u.get("category") in ("result", "answer_key")
        ][:8]

        return {
            "ticker": [
                {
                    "id": u["id"],
                    "slug": u["slug"],
                    "title": u["title"],
                    "category": u["category"],
                    "state_or_board": u["state_or_board"],
                }
                for u in ticker
            ],
            "latest_jobs": latest_jobs,
            "admit_cards": admit_cards,
            "results_and_keys": results_and_keys,
            "recent_materials": published_materials[:6],
            "counts": {
                "active_jobs": sum(1 for u in published_updates if u.get("category") == "latest_job"),
                "admit_cards": sum(1 for u in published_updates if u.get("category") == "admit_card"),
                "results": sum(
                    1 for u in published_updates if u.get("category") in ("result", "answer_key")
                ),
                "study_materials": len(published_materials),
            },
        }

    return cached_call("portal:summary", 60.0, _build)


def get_auto_updater_settings() -> dict[str, Any]:
    stored: dict[str, Any] = {}
    try:
        with db_session(read_only=True) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", ("auto_updater_config",)).fetchone()
            if row and row["value"]:
                parsed = json.loads(row["value"])
                if isinstance(parsed, dict):
                    stored = parsed
    except Exception:
        stored = {}

    feeds = stored.get("feeds")
    if not isinstance(feeds, list):
        feeds = list(cfg.AUTO_FETCH_FEEDS)

    return {
        "enabled": bool(stored.get("enabled", cfg.AUTO_FETCH_ENABLED)),
        "interval_minutes": max(15, int(stored.get("interval_minutes", cfg.AUTO_FETCH_INTERVAL_MINUTES) or 60)),
        "feeds": [str(f).strip() for f in feeds if str(f).strip()],
        "gemini_api_key": str(stored.get("gemini_api_key") or cfg.GEMINI_API_KEY).strip(),
        "gemini_model": str(stored.get("gemini_model") or cfg.GEMINI_MODEL).strip() or "gemini-2.5-flash",
        "whatsapp_provider": str(stored.get("whatsapp_provider") or cfg.WHATSAPP_PROVIDER or "none").strip().lower(),
        "whatsapp_phone": str(stored.get("whatsapp_phone") or cfg.WHATSAPP_PHONE).strip(),
        "callmebot_apikey": str(stored.get("callmebot_apikey") or cfg.CALLMEBOT_APIKEY).strip(),
        "whatsapp_cloud_token": str(stored.get("whatsapp_cloud_token") or cfg.WHATSAPP_CLOUD_TOKEN).strip(),
        "whatsapp_phone_number_id": str(stored.get("whatsapp_phone_number_id") or cfg.WHATSAPP_PHONE_NUMBER_ID).strip(),
        "whatsapp_webhook_url": str(stored.get("whatsapp_webhook_url") or cfg.WHATSAPP_WEBHOOK_URL).strip(),
        "last_run_at": str(stored.get("last_run_at") or ""),
        "last_run_summary": str(stored.get("last_run_summary") or ""),
    }


def get_public_safe_auto_updater_settings() -> dict[str, Any]:
    raw = get_auto_updater_settings()
    return {
        "enabled": raw["enabled"],
        "interval_minutes": raw["interval_minutes"],
        "feeds": raw["feeds"],
        "gemini_configured": bool(raw["gemini_api_key"]),
        "gemini_model": raw["gemini_model"],
        "whatsapp_provider": raw["whatsapp_provider"],
        "whatsapp_phone_masked": (
            f"***{raw['whatsapp_phone'][-4:]}" if len(raw["whatsapp_phone"]) >= 4 else ("set" if raw["whatsapp_phone"] else "")
        ),
        "whatsapp_configured": bool(
            (raw["whatsapp_provider"] == "callmebot" and raw["whatsapp_phone"] and raw["callmebot_apikey"])
            or (
                raw["whatsapp_provider"] == "meta_cloud"
                and raw["whatsapp_phone"]
                and raw["whatsapp_cloud_token"]
                and raw["whatsapp_phone_number_id"]
            )
            or (raw["whatsapp_provider"] == "webhook" and raw["whatsapp_webhook_url"])
        ),
        "last_run_at": raw["last_run_at"],
        "last_run_summary": raw["last_run_summary"],
    }


def save_auto_updater_settings(updates: dict[str, Any]) -> dict[str, Any]:
    current = get_auto_updater_settings()
    merged = dict(current)

    if "enabled" in updates:
        merged["enabled"] = bool(updates["enabled"])
    if "interval_minutes" in updates:
        merged["interval_minutes"] = max(15, min(1440, int(updates["interval_minutes"] or 60)))
    if "feeds" in updates and isinstance(updates["feeds"], list):
        merged["feeds"] = [str(f).strip() for f in updates["feeds"] if str(f).strip()][:25]
    if "gemini_model" in updates and str(updates["gemini_model"]).strip():
        merged["gemini_model"] = str(updates["gemini_model"]).strip()[:80]
    if "whatsapp_provider" in updates:
        prov = str(updates["whatsapp_provider"] or "none").strip().lower()
        merged["whatsapp_provider"] = prov if prov in ("none", "callmebot", "meta_cloud", "webhook") else "none"

    for secret_key in (
        "gemini_api_key",
        "whatsapp_phone",
        "callmebot_apikey",
        "whatsapp_cloud_token",
        "whatsapp_phone_number_id",
        "whatsapp_webhook_url",
        "last_run_at",
        "last_run_summary",
    ):
        if secret_key in updates and updates[secret_key] is not None:
            val = str(updates[secret_key]).strip()
            if val or secret_key in ("last_run_at", "last_run_summary", "whatsapp_webhook_url"):
                merged[secret_key] = val

    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            ("auto_updater_config", json.dumps(merged, ensure_ascii=False), now),
        )
    return get_public_safe_auto_updater_settings()
