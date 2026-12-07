from __future__ import annotations

import json
import uuid

from backend.auth import hash_password
from backend.config import BASE_DIR
from backend.db import db_session, utc_now
from backend.parser import normalize_test_payload
from backend.portal_store import count_portal_records, create_study_material, create_update
from backend.store import get_user_store, upsert_test_record

FALLBACK_SAMPLE_TEST = {
    "title": "SSC CGL Tier-1 Demo Mock Test",
    "description": "Free bilingual practice mock test covering Quant, Reasoning, GA, and English.",
    "duration_minutes": 10,
    "positive_marks": 2.0,
    "negative_marks": 0.5,
    "questions": [
        {
            "id": "demo_1",
            "section": "General Awareness",
            "question": "Which river is traditionally known as the **Sorrow of Bihar**?",
            "question_hi": "किस नदी को पारंपरिक रूप से **बिहार का शोक** कहा जाता है?",
            "options": ["Ganga", "Kosi", "Son", "Gandak"],
            "options_hi": ["गंगा", "कोसी", "सोन", "गंडक"],
            "correct_index": 1,
            "explanation": "The **Kosi River** frequently changes course and causes floods in Bihar.",
            "explanation_hi": "**कोसी नदी** बार-बार अपना मार्ग बदलती है।",
            "tag": "Geography",
        },
        {
            "id": "demo_2",
            "section": "Quantitative Aptitude",
            "question": "If $x + \\frac{1}{x} = 4$, what is the value of $x^2 + \\frac{1}{x^2}$?",
            "question_hi": "यदि $x + \\frac{1}{x} = 4$ है, तो $x^2 + \\frac{1}{x^2}$ का मान क्या होगा?",
            "options": ["12", "14", "16", "18"],
            "options_hi": ["12", "14", "16", "18"],
            "correct_index": 1,
            "explanation": "$(x + \\frac{1}{x})^2 - 2 = 16 - 2 = 14$.",
            "explanation_hi": "$(x + \\frac{1}{x})^2 - 2 = 16 - 2 = 14$।",
            "tag": "Algebra",
        },
    ],
}


def ensure_seed_data() -> None:
    _seed_core_exam_and_demo_users()
    ensure_portal_seed_data()


def _seed_core_exam_and_demo_users() -> None:
    with db_session() as conn:
        exam_count = conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
        if exam_count > 0:
            return

        now = utc_now()
        exam_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO exams (id, name, slug, description, icon, accent_color, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exam_id,
                "SSC CGL",
                "ssc-cgl",
                "Combined Graduate Level Tier-1 & Tier-2 free mock tests for all aspirants.",
                "sparkles",
                "#6366f1",
                "seed",
                now,
                now,
            ),
        )

        demo_file = BASE_DIR / "demo_tests" / "ssc_cgl_demo_mock.json"
        if demo_file.exists():
            raw_text = demo_file.read_text(encoding="utf-8")
            raw_obj = json.loads(raw_text)
        else:
            raw_obj = FALLBACK_SAMPLE_TEST
            raw_text = json.dumps(raw_obj, ensure_ascii=False, indent=2)

        normalized = normalize_test_payload(raw_obj)
        test_row = upsert_test_record(
            conn,
            exam_id=exam_id,
            normalized=normalized,
            raw_json_str=raw_text,
            file_name="ssc_cgl_demo_mock.json",
            difficulty="Standard",
            created_by="seed",
        )

    user_store = get_user_store()
    if user_store.count_users() > 0:
        return

    now = utc_now()
    max_sc = float(normalized["positive_marks"]) * len(normalized["questions"])
    demo_users = [
        ("aarav", "Aarav Sharma", "#06b6d4", 17.5, 9, 1, 0, 290),
        ("priya", "Priya Verma", "#ec4899", 15.0, 8, 2, 0, 325),
    ]
    for uname, dname, color, score, corr, wrong, skip, secs in demo_users:
        created = user_store.create_user(
            username=uname,
            display_name=dname,
            password_hash=hash_password("DemoPass#123"),
            role="member",
            avatar_color=color,
            created_at=now,
        )
        user_store.create_attempt(
            {
                "id": str(uuid.uuid4()),
                "user_id": created["id"],
                "test_id": test_row["id"],
                "mode": "exam",
                "status": "completed",
                "answers_json": "{}",
                "marked_json": "[]",
                "timings_json": "{}",
                "score": min(score, max_sc),
                "max_score": max_sc,
                "correct_count": min(corr, len(normalized["questions"])),
                "wrong_count": wrong,
                "skipped_count": skip,
                "accuracy": round((corr / max(1, corr + wrong)) * 100, 1),
                "time_taken_seconds": secs,
                "started_at": now,
                "completed_at": now,
            }
        )


def ensure_portal_seed_data() -> None:
    with db_session(read_only=True) as conn:
        marker = conn.execute("SELECT value FROM settings WHERE key = ?", ("portal_seeded",)).fetchone()
        if marker:
            return

    u_cnt, m_cnt = count_portal_records()
    if u_cnt == 0:
        sample_updates = [
            {
                "title": "SSC CGL 2026 Online Form",
                "category": "latest_job",
                "state_or_board": "Central / SSC",
                "qualification": ["Graduate"],
                "short_info": "Staff Selection Commission (SSC) Combined Graduate Level Examination 2026 recruitment for Group B & C posts across ministries.",
                "important_dates": {
                    "apply_start": "2026-12-01",
                    "last_date": "2026-12-30",
                    "fee_last_date": "2026-12-31",
                    "exam_date": "Feb 2027",
                },
                "application_fee": {
                    "general_obc": "₹100/-",
                    "sc_st_female": "₹0/-",
                    "note": "Pay online via UPI, Debit Card, or NetBanking.",
                },
                "age_limit": "18 - 30 Years (post-wise relaxation as per rules)",
                "total_posts": "14,500+",
                "vacancies": [
                    {"post_name": "Assistant Audit / Accounts Officer", "total_posts": "1,400+", "qualification": "Bachelor Degree in any stream"},
                    {"post_name": "Inspector (CGST / Income Tax / Preventive)", "total_posts": "5,200+", "qualification": "Bachelor Degree from recognized university"},
                    {"post_name": "Junior Statistical Officer / Tax Assistant", "total_posts": "7,900+", "qualification": "Bachelor Degree (Math/Stats for JSO)"},
                ],
                "links": {
                    "apply_online": "https://ssc.gov.in",
                    "notification_pdf": "https://ssc.gov.in",
                    "official_website": "https://ssc.gov.in",
                },
                "linked_quiz_category": "SSC CGL",
                "syllabus_summary": "Tier-1: General Intelligence & Reasoning (25 Q), General Awareness (25 Q), Quantitative Aptitude (25 Q), English Comprehension (25 Q) — 60 Minutes, +2 / -0.5.",
                "is_featured_ticker": True,
                "status": "published",
            },
            {
                "title": "RRB NTPC & Graduate Level Recruitment 2026",
                "category": "latest_job",
                "state_or_board": "Central / RRB",
                "qualification": ["12th Pass", "Graduate"],
                "short_info": "Railway Recruitment Boards (RRB) Non-Technical Popular Categories (Station Master, Goods Train Manager, Clerk) online applications.",
                "important_dates": {
                    "apply_start": "2026-11-25",
                    "last_date": "2026-12-28",
                    "fee_last_date": "2026-12-29",
                    "exam_date": "Mar 2027",
                },
                "application_fee": {
                    "general_obc": "₹500/- (₹400 refundable after CBT-1)",
                    "sc_st_female": "₹250/- (Refundable)",
                    "note": "EBC & Ex-Servicemen fee refund applicable after appearing in CBT-1.",
                },
                "age_limit": "18 - 33 Years",
                "total_posts": "11,550+",
                "vacancies": [
                    {"post_name": "Station Master & Goods Train Manager", "total_posts": "6,400+", "qualification": "Graduation from recognized university"},
                    {"post_name": "Commercial Cum Ticket Clerk", "total_posts": "5,150+", "qualification": "10+2 (12th Pass) or equivalent"},
                ],
                "links": {
                    "apply_online": "https://www.rrbapply.gov.in",
                    "notification_pdf": "https://www.rrbapply.gov.in",
                    "official_website": "https://indianrailways.gov.in",
                },
                "linked_quiz_category": "SSC CGL",
                "syllabus_summary": "CBT-1: Mathematics (30 Q), General Intelligence & Reasoning (30 Q), General Awareness (40 Q) — 90 Minutes, 1/3 Negative Marking.",
                "is_featured_ticker": True,
                "status": "published",
            },
            {
                "title": "BPSC 71st Integrated CCE Notification 2026",
                "category": "latest_job",
                "state_or_board": "Bihar / BPSC",
                "qualification": ["Graduate"],
                "short_info": "Bihar Public Service Commission (BPSC) Combined Competitive Exam for SDM, DSP, and State Administrative Services.",
                "important_dates": {
                    "apply_start": "2026-12-03",
                    "last_date": "2027-01-05",
                    "fee_last_date": "2027-01-05",
                    "exam_date": "Apr 2027",
                },
                "application_fee": {
                    "general_obc": "₹600/-",
                    "sc_st_female": "₹150/-",
                    "note": "Bihar domicile SC/ST/Female concession applicable.",
                },
                "age_limit": "20 - 37 Years (Male) / 40 Years (Female)",
                "total_posts": "1,950+",
                "vacancies": [
                    {"post_name": "Bihar Administrative & Police Services", "total_posts": "1,950+", "qualification": "Graduation in any discipline"},
                ],
                "links": {
                    "apply_online": "https://www.bpsc.bih.nic.in",
                    "notification_pdf": "https://www.bpsc.bih.nic.in",
                    "official_website": "https://www.bpsc.bih.nic.in",
                },
                "linked_quiz_category": "SSC CGL",
                "syllabus_summary": "Prelims General Studies (150 MCQs, Bihar History, Geography, Polity, Economy, Current Affairs) — 2 Hours.",
                "is_featured_ticker": False,
                "status": "published",
            },
            {
                "title": "Bihar Police Constable Admit Card 2026 Out",
                "category": "admit_card",
                "state_or_board": "Bihar / CSBC",
                "qualification": ["12th Pass"],
                "short_info": "Central Selection Board of Constable (CSBC) has released e-Admit Cards and exam city slips for Constable CBT/OMR examination.",
                "important_dates": {
                    "apply_start": "2026-09-10",
                    "last_date": "2026-10-15",
                    "exam_date": "28 Dec 2026",
                },
                "application_fee": {"general_obc": "₹675/-", "sc_st_female": "₹180/-"},
                "age_limit": "18 - 25 Years",
                "total_posts": "21,391",
                "links": {
                    "apply_online": "https://csbc.bihar.gov.in",
                    "official_website": "https://csbc.bihar.gov.in",
                },
                "linked_quiz_category": "SSC CGL",
                "syllabus_summary": "Hindi, English, Mathematics, Social Science, Science & General Awareness (Class 10th Standard — 100 Questions).",
                "is_featured_ticker": True,
                "status": "published",
            },
            {
                "title": "SSC CHSL Tier-1 Result & Cutoff Marks 2026",
                "category": "result",
                "state_or_board": "Central / SSC",
                "qualification": ["12th Pass"],
                "short_info": "SSC Combined Higher Secondary Level (CHSL) Tier-1 normalized result list and category-wise cutoff marks declared.",
                "important_dates": {
                    "exam_date": "Oct 2026",
                    "declared_date": "04 Dec 2026",
                },
                "links": {
                    "apply_online": "https://ssc.gov.in",
                    "notification_pdf": "https://ssc.gov.in",
                    "official_website": "https://ssc.gov.in",
                },
                "linked_quiz_category": "SSC CGL",
                "syllabus_summary": "Tier-2 Preparation: Maths, Reasoning, English, General Awareness & Computer Knowledge.",
                "is_featured_ticker": True,
                "status": "published",
            },
            {
                "title": "IBPS PO Prelims Answer Key & Response Sheet 2026",
                "category": "answer_key",
                "state_or_board": "Central / IBPS",
                "qualification": ["Graduate"],
                "short_info": "Institute of Banking Personnel Selection (IBPS) Probationary Officer response key & objection window notice.",
                "important_dates": {
                    "exam_date": "Nov 2026",
                    "declared_date": "02 Dec 2026",
                },
                "links": {
                    "official_website": "https://www.ibps.in",
                    "notification_pdf": "https://www.ibps.in",
                },
                "linked_quiz_category": "SSC CGL",
                "status": "published",
            },
        ]
        for u in sample_updates:
            create_update(u)

    if m_cnt == 0:
        sample_materials = [
            {
                "title": "SSC CGL Tier-1 Bilingual PYQ Compilation (All Shifts)",
                "exam_category": "SSC CGL",
                "type": "PYQ",
                "language": "Bilingual (Hindi + English)",
                "pdf_url": "https://ssc.gov.in",
                "description": "Solved shift-wise previous year question bank covering Quant, Reasoning, GA, and English.",
                "status": "published",
            },
            {
                "title": "Quantitative Aptitude & Algebra Short Formula Notes",
                "exam_category": "SSC CGL",
                "type": "Notes",
                "language": "Bilingual (Hindi + English)",
                "pdf_url": "https://ssc.gov.in",
                "description": "Quick revision formulas, trigonometry identities, and percentage shortcut tricks.",
                "status": "published",
            },
            {
                "title": "Monthly National & State Current Affairs Digest",
                "exam_category": "General",
                "type": "Current_Affairs",
                "language": "Bilingual (Hindi + English)",
                "pdf_url": "https://pib.gov.in",
                "description": "Important appointments, awards, government schemes, budgets, and defence news one-liners.",
                "status": "published",
            },
        ]
        for m in sample_materials:
            create_study_material(m)

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            ("portal_seeded", "1", utc_now()),
        )
