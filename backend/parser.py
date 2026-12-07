from __future__ import annotations

import json
import re
from typing import Any, Optional

from backend.security import sanitize_image_url

MAX_QUESTIONS_PER_TEST = 500
MAX_OPTIONS_PER_QUESTION = 8
MAX_TEXT_FIELD_LEN = 20_000
MAX_RAW_TEXT_BYTES = 5 * 1024 * 1024


_LETTER_MAP = {ch: idx for idx, ch in enumerate("abcdef")}
_OPTION_LINE_RE = re.compile(r"^\s*([A-Fa-f])\s*[\)\.\:]\s*(.+)$")
_QUESTION_PREFIX_RE = re.compile(r"^\s*(?:Q(?:uestion)?\s*\d*|\d+)\s*[\)\.\:]\s*(.+)$", re.IGNORECASE)


def _clean_text(val: Any) -> str:
    if val is None:
        return ""
    return str(val).replace("\x00", "").strip()[:MAX_TEXT_FIELD_LEN]


def _extract_bilingual_text(val: Any) -> tuple[str, str]:
    if isinstance(val, dict):
        primary = _clean_text(
            val.get("en") or val.get("primary") or val.get("value") or val.get("text") or ""
        )
        secondary = _clean_text(
            val.get("hi") or val.get("secondary") or val.get("textHi") or val.get("hindi") or ""
        )
        if not primary and secondary:
            return secondary, ""
        return primary, secondary
    return _clean_text(val), ""


def _parse_options(raw_q: dict[str, Any]) -> tuple[list[str], list[str], Optional[int]]:
    options: list[str] = []
    options_hi: list[str] = []
    marked_correct: Optional[int] = None

    raw_opts = raw_q.get("options") or raw_q.get("choices") or raw_q.get("opts")
    raw_opts_hi = raw_q.get("options_hi") or raw_q.get("optionsHi") or []

    if isinstance(raw_opts, list) and raw_opts:
        for idx, opt in enumerate(raw_opts):
            if isinstance(opt, dict):
                txt = _clean_text(
                    opt.get("text") or opt.get("en") or opt.get("value") or opt.get("label") or ""
                )
                txt_hi = _clean_text(
                    opt.get("textHi") or opt.get("hi") or opt.get("hindi") or ""
                )
                if not txt and txt_hi:
                    txt, txt_hi = txt_hi, ""
                options.append(txt or f"Option {idx + 1}")
                if txt_hi:
                    options_hi.append(txt_hi)
                if opt.get("is_correct") or opt.get("isCorrect") or opt.get("correct"):
                    if marked_correct is None:
                        marked_correct = idx
            else:
                options.append(_clean_text(opt))
    else:
        for key in ("option_a", "option_b", "option_c", "option_d", "option_e", "option_f", "a", "b", "c", "d"):
            if key in raw_q and raw_q[key] not in (None, ""):
                txt, txt_hi = _extract_bilingual_text(raw_q[key])
                options.append(txt)
                if txt_hi:
                    options_hi.append(txt_hi)

    if not options_hi and isinstance(raw_opts_hi, list) and raw_opts_hi:
        options_hi = [_clean_text(item) for item in raw_opts_hi]

    if options_hi and len(options_hi) < len(options):
        options_hi.extend([""] * (len(options) - len(options_hi)))

    return options, options_hi, marked_correct


def _resolve_correct_index(
    raw_q: dict[str, Any], options: list[str], marked_correct: Optional[int]
) -> int:
    if marked_correct is not None and 0 <= marked_correct < len(options):
        return marked_correct

    if "correct_index" in raw_q and raw_q["correct_index"] is not None:
        try:
            idx = int(raw_q["correct_index"])
            if 0 <= idx < len(options):
                return idx
        except (TypeError, ValueError):
            pass

    if "correct_option_id" in raw_q and raw_q["correct_option_id"] is not None:
        val = raw_q["correct_option_id"]
        if isinstance(val, list) and val:
            val = val[0]
        try:
            idx = int(val)
            if 0 <= idx < len(options):
                return idx
        except (TypeError, ValueError):
            pass

    if "correct_indices" in raw_q and isinstance(raw_q["correct_indices"], list) and raw_q["correct_indices"]:
        try:
            idx = int(raw_q["correct_indices"][0])
            if 0 <= idx < len(options):
                return idx
        except (TypeError, ValueError):
            pass

    for key, one_based_hint in (
        ("correctOption", True),
        ("correct_option", False),
        ("answer", False),
        ("ans", False),
        ("correct", False),
    ):
        if key not in raw_q or raw_q[key] is None:
            continue
        val = raw_q[key]
        if isinstance(val, list) and val:
            val = val[0]
        if isinstance(val, str):
            s = val.strip()
            low = s.lower()
            if low in _LETTER_MAP:
                idx = _LETTER_MAP[low]
                if 0 <= idx < len(options):
                    return idx
            for opt_idx, opt_txt in enumerate(options):
                if opt_txt.strip().lower() == low:
                    return opt_idx
            if s.isdigit():
                num = int(s)
                if one_based_hint or num == len(options):
                    idx = num - 1
                else:
                    idx = num - 1 if (num >= 1 and num <= len(options) and "0" not in str(val)) else num
                if 0 <= idx < len(options):
                    return idx
        elif isinstance(val, (int, float)):
            num = int(val)
            idx = num - 1 if (one_based_hint and num >= 1) else num
            if 0 <= idx < len(options):
                return idx

    return 0


def parse_bulk_text_to_test(text: str, title: str = "Imported Mock Test") -> dict[str, Any]:
    """Parse plain-text/Markdown question blocks (`Q1) ... A) ... Ans: B`) into canonical dict."""
    lines = text.replace("\r\n", "\n").split("\n")
    blocks: list[list[str]] = []
    current: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped == "---":
            if current:
                blocks.append(current)
                current = []
            continue
        if _QUESTION_PREFIX_RE.match(stripped) and any(_OPTION_LINE_RE.match(l) for l in current):
            blocks.append(current)
            current = [line]
            continue
        if stripped or current:
            current.append(line)

    if current:
        blocks.append(current)

    questions: list[dict[str, Any]] = []
    for block in blocks:
        q_lines: list[str] = []
        hi_lines: list[str] = []
        options: list[str] = []
        options_hi: list[str] = []
        correct_idx: Optional[int] = None
        ans_token: Optional[str] = None
        sol_lines: list[str] = []
        sol_hi_lines: list[str] = []
        tag = ""
        section = "General"
        mode = "q"

        for raw_line in block:
            s = raw_line.strip()
            if not s:
                continue

            if re.match(r"^(?:HI|Hindi)\s*[\)\:\-]\s*", s, re.IGNORECASE):
                hi_lines.append(re.sub(r"^(?:HI|Hindi)\s*[\)\:\-]\s*", "", s, flags=re.IGNORECASE))
                mode = "hi"
                continue

            opt_match = _OPTION_LINE_RE.match(s)
            if opt_match:
                opt_text = opt_match.group(2).strip()
                if any(mark in opt_text for mark in ("✅", "✔", "✓")):
                    opt_text = opt_text.replace("✅", "").replace("✔", "").replace("✓", "").strip()
                    correct_idx = len(options)
                options.append(opt_text)
                mode = "opt"
                continue

            if re.match(r"^(?:Ans|Answer|Correct)\s*[\:\-]\s*", s, re.IGNORECASE):
                ans_token = re.sub(r"^(?:Ans|Answer|Correct)\s*[\:\-]\s*", "", s, flags=re.IGNORECASE).strip()
                mode = "meta"
                continue

            if re.match(r"^(?:SolHi|SolutionHi|ExHi)\s*[\:\-]\s*", s, re.IGNORECASE):
                sol_hi_lines.append(re.sub(r"^(?:SolHi|SolutionHi|ExHi)\s*[\:\-]\s*", "", s, flags=re.IGNORECASE))
                mode = "sol_hi"
                continue

            if re.match(r"^(?:Sol|Solution|Ex|Explanation)\s*[\:\-]\s*", s, re.IGNORECASE):
                sol_lines.append(re.sub(r"^(?:Sol|Solution|Ex|Explanation)\s*[\:\-]\s*", "", s, flags=re.IGNORECASE))
                mode = "sol"
                continue

            if re.match(r"^(?:Tag|Topic|Subject)\s*[\:\-]\s*", s, re.IGNORECASE):
                tag = re.sub(r"^(?:Tag|Topic|Subject)\s*[\:\-]\s*", "", s, flags=re.IGNORECASE).strip()
                mode = "meta"
                continue

            if re.match(r"^Section\s*[\:\-]\s*", s, re.IGNORECASE):
                section = re.sub(r"^Section\s*[\:\-]\s*", "", s, flags=re.IGNORECASE).strip() or "General"
                mode = "meta"
                continue

            if mode == "q":
                q_prefix = _QUESTION_PREFIX_RE.match(s) if not q_lines else None
                q_lines.append(q_prefix.group(1).strip() if q_prefix else s)
            elif mode == "hi":
                hi_lines.append(s)
            elif mode == "sol":
                sol_lines.append(s)
            elif mode == "sol_hi":
                sol_hi_lines.append(s)

        if not q_lines or len(options) < 2:
            continue

        if correct_idx is None and ans_token:
            low = ans_token.lower()
            if low in _LETTER_MAP:
                idx = _LETTER_MAP[low]
                if 0 <= idx < len(options):
                    correct_idx = idx
            elif ans_token.isdigit():
                idx = int(ans_token) - 1
                if 0 <= idx < len(options):
                    correct_idx = idx
            else:
                for idx, opt in enumerate(options):
                    if opt.lower() == low:
                        correct_idx = idx
                        break

        questions.append(
            {
                "id": f"q_{len(questions) + 1}",
                "section": section,
                "question": "\n".join(q_lines).strip(),
                "question_hi": "\n".join(hi_lines).strip(),
                "options": options,
                "options_hi": options_hi,
                "correct_index": correct_idx if correct_idx is not None else 0,
                "explanation": "\n".join(sol_lines).strip(),
                "explanation_hi": "\n".join(sol_hi_lines).strip(),
                "tag": tag,
            }
        )

    if not questions:
        raise ValueError("Could not parse any valid questions from the provided text.")

    return {
        "title": title,
        "description": f"Imported {len(questions)} questions from text",
        "duration_minutes": max(5, len(questions)),
        "positive_marks": 2.0,
        "negative_marks": 0.5,
        "questions": questions,
    }


def normalize_test_payload(raw: Any, fallback_title: str = "Untitled Mock Test") -> dict[str, Any]:
    """Normalize JSON (or bulk text) into a canonical test dictionary."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8-sig", errors="replace")

    if isinstance(raw, str):
        if len(raw.encode("utf-8", errors="ignore")) > MAX_RAW_TEXT_BYTES:
            raise ValueError("Test payload exceeds 5 MB limit.")
        text = raw.strip()
        if not text:
            raise ValueError("Empty test payload.")
        try:
            raw = json.loads(text)
        except json.JSONDecodeError:
            raw = parse_bulk_text_to_test(text, title=fallback_title)

    if isinstance(raw, list):
        raw = {"title": fallback_title, "questions": raw}

    if not isinstance(raw, dict):
        raise ValueError("Test JSON must be an object or an array of questions.")

    raw_questions = raw.get("questions") or raw.get("items") or raw.get("data")
    if isinstance(raw_questions, dict) and isinstance(raw_questions.get("questions"), list):
        raw_questions = raw_questions["questions"]

    if not isinstance(raw_questions, list) or not raw_questions:
        raise ValueError("Test JSON must include a non-empty 'questions' array.")

    title = _clean_text(
        raw.get("title") or raw.get("quiz_name") or raw.get("name") or raw.get("test_name") or fallback_title
    ) or fallback_title

    description = _clean_text(raw.get("description") or raw.get("subtitle") or raw.get("summary") or "")

    pos_marks = max(0.25, min(100.0, float(raw.get("positive_marks") or raw.get("posMarks") or raw.get("marks_per_question") or 2.0)))
    neg_marks = max(0.0, min(100.0, float(raw.get("negative_marks") or raw.get("negMarks") or 0.5)))

    if raw.get("duration_minutes") is not None:
        duration_minutes = max(1, min(600, int(float(raw["duration_minutes"]))))
    elif raw.get("duration") is not None:
        duration_minutes = max(1, min(600, int(float(raw["duration"]))))
    elif raw.get("timer") is not None:
        # Quizbot stores per-question timer in seconds
        per_q_sec = max(5.0, min(600.0, float(raw["timer"])))
        duration_minutes = max(1, min(600, round((len(raw_questions) * per_q_sec) / 60)))
    else:
        duration_minutes = max(5, min(600, len(raw_questions)))

    normalized_questions: list[dict[str, Any]] = []
    section_names_seen: list[str] = []

    for idx, rq in enumerate(raw_questions[:MAX_QUESTIONS_PER_TEST]):
        if not isinstance(rq, dict):
            continue
        q_raw = rq.get("question") or rq.get("q") or rq.get("prompt") or rq.get("text")
        q_text, q_hi = _extract_bilingual_text(q_raw)
        if not q_hi:
            q_hi = _clean_text(rq.get("question_hi") or rq.get("questionHi") or rq.get("q_hi") or "")

        options, options_hi, marked_correct = _parse_options(rq)
        options = options[:MAX_OPTIONS_PER_QUESTION]
        options_hi = options_hi[:MAX_OPTIONS_PER_QUESTION]
        if not q_text or len(options) < 2:
            continue

        correct_index = _resolve_correct_index(rq, options, marked_correct)

        exp_raw = rq.get("explanation") or rq.get("solution") or rq.get("sol") or rq.get("e")
        exp_text, exp_hi = _extract_bilingual_text(exp_raw)
        if not exp_hi:
            exp_hi = _clean_text(rq.get("explanation_hi") or rq.get("explanationHi") or rq.get("sol_hi") or "")

        section = _clean_text(rq.get("section") or rq.get("subject") or rq.get("section_name") or "General") or "General"
        if section not in section_names_seen:
            section_names_seen.append(section)

        q_id = _clean_text(rq.get("id") or rq.get("_id")) or f"q_{len(normalized_questions) + 1}"
        q_marks = max(0.0, min(100.0, float(rq.get("marks") or rq.get("positive_marks") or pos_marks)))
        q_neg = max(0.0, min(100.0, float(rq.get("negative_marks") or rq.get("neg_marks") or neg_marks)))

        normalized_questions.append(
            {
                "id": q_id,
                "section": section,
                "question": q_text,
                "question_hi": q_hi,
                "options": options,
                "options_hi": options_hi,
                "correct_index": correct_index,
                "explanation": exp_text,
                "explanation_hi": exp_hi,
                "image": sanitize_image_url(rq.get("image") or rq.get("img")),
                "marks": q_marks,
                "negative_marks": q_neg,
                "tag": _clean_text(rq.get("tag") or rq.get("topic") or ""),
            }
        )

    if not normalized_questions:
        raise ValueError("No valid multiple-choice questions with >=2 options found in payload.")

    sections = []
    if isinstance(raw.get("sections"), list) and raw["sections"]:
        for s in raw["sections"]:
            if isinstance(s, dict):
                s_name = _clean_text(s.get("name") or s.get("title") or "General") or "General"
                sections.append({"name": s_name})
            elif isinstance(s, str):
                sections.append({"name": s.strip()})
    else:
        sections = [{"name": name} for name in section_names_seen]

    return {
        "title": title,
        "description": description,
        "duration_minutes": duration_minutes,
        "positive_marks": pos_marks,
        "negative_marks": neg_marks,
        "sections": sections,
        "questions": normalized_questions,
    }


def strip_answers_for_exam(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return questions safe to send to client during Exam Mode (no answers/explanations)."""
    sanitized = []
    for q in questions:
        sanitized.append(
            {
                "id": q["id"],
                "section": q.get("section", "General"),
                "question": q["question"],
                "question_hi": q.get("question_hi", ""),
                "options": q["options"],
                "options_hi": q.get("options_hi", []),
                "image": q.get("image"),
                "marks": q.get("marks", 2.0),
                "negative_marks": q.get("negative_marks", 0.5),
                "tag": q.get("tag", ""),
            }
        )
    return sanitized
