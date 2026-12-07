from __future__ import annotations

import html
from html.parser import HTMLParser
import json
import logging
import re
import threading
from typing import Any, Callable, Optional
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

import httpx

from backend.db import utc_now
from backend.portal_store import (
    create_update,
    find_duplicate_update,
    get_auto_updater_settings,
    save_auto_updater_settings,
)
from backend.security import sanitize_http_url, validate_public_fetch_url

logger = logging.getLogger("testapp.auto_updater")

_STOP_EVENT = threading.Event()
_WORKER_THREAD: Optional[threading.Thread] = None
_CYCLE_LOCK = threading.Lock()


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict[str, str]] = []
        self._in_a = False
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag.lower() == "a":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            self._href = attr_map.get("href", "").strip()
            self._in_a = bool(self._href)
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a:
            text = re.sub(r"\s+", " ", html.unescape("".join(self._buf))).strip()
            if len(text) >= 12 and not self._href.startswith("#"):
                self.links.append({"title": text[:220], "url": self._href})
            self._in_a = False
            self._href = ""
            self._buf = []


def _strip_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def _extract_google_alert_real_url(raw_url: str) -> str:
    cleaned = sanitize_http_url(raw_url)
    if not cleaned:
        return ""
    if "google.com/url?" in cleaned:
        m = re.search(r"[?&](?:url|q)=([^&]+)", cleaned)
        if m:
            from urllib.parse import unquote

            candidate = sanitize_http_url(unquote(m.group(1)))
            if candidate:
                return candidate
    return cleaned


def parse_feed_entries(content: str, source_url: str, max_items: int = 12) -> list[dict[str, str]]:
    text = (content or "").strip()
    if not text:
        return []

    lower_head = text[:500].lower()
    entries: list[dict[str, str]] = []

    is_xml = ("<rss" in lower_head or "<feed" in lower_head or text.startswith("<?xml"))
    if is_xml and "<!entity" not in text[:4000].lower() and "<!doctype" not in text[:4000].lower():
        try:
            root = ET.fromstring(text)
            # RSS 2.0 <channel><item>
            for item in root.findall(".//item")[:max_items]:
                title = _strip_html(item.findtext("title") or "")
                link = _extract_google_alert_real_url(item.findtext("link") or "")
                desc = _strip_html(item.findtext("description") or "")
                if title and link:
                    entries.append({"title": title[:220], "url": link, "summary": desc[:800], "feed": source_url})
            if entries:
                return entries

            # Atom / Google Alerts <entry>
            for entry in root.findall(".//{*}entry")[:max_items]:
                title = _strip_html(entry.findtext("{*}title") or "")
                link_el = entry.find("{*}link")
                raw_href = link_el.attrib.get("href", "") if link_el is not None else ""
                link = _extract_google_alert_real_url(raw_href)
                summary = _strip_html(
                    entry.findtext("{*}content") or entry.findtext("{*}summary") or ""
                )
                if title and link:
                    entries.append({"title": title[:220], "url": link, "summary": summary[:800], "feed": source_url})
            if entries:
                return entries
        except ET.ParseError:
            pass

    # Fallback HTML official notice link scraping
    parser = _AnchorParser()
    try:
        parser.feed(text[:400_000])
    except Exception:
        return []

    notice_keywords = (
        "recruit",
        "notification",
        "admit",
        "result",
        "answer key",
        "vacancy",
        "exam",
        "cgl",
        "chsl",
        "mts",
        "constable",
        "bpsc",
        "rrb",
        "ibps",
        "form",
        ".pdf",
    )
    seen_urls: set[str] = set()
    for link_item in parser.links:
        abs_url = sanitize_http_url(urljoin(source_url, link_item["url"]))
        if not abs_url or abs_url in seen_urls:
            continue
        low_t = link_item["title"].lower()
        low_u = abs_url.lower()
        if any(k in low_t or k in low_u for k in notice_keywords):
            seen_urls.add(abs_url)
            entries.append({"title": link_item["title"], "url": abs_url, "summary": "", "feed": source_url})
            if len(entries) >= max_items:
                break
    return entries


def _heuristic_extract_update(raw_item: dict[str, str]) -> dict[str, Any]:
    title = raw_item.get("title") or "New Govt Update"
    url = sanitize_http_url(raw_item.get("url"))
    summary = raw_item.get("summary") or f"Official notice fetched from {urlparse(url).netloc}."
    low = f"{title} {summary}".lower()

    if "admit card" in low or "hall ticket" in low or "call letter" in low:
        category = "admit_card"
    elif "answer key" in low or "response sheet" in low:
        category = "answer_key"
    elif "result" in low or "merit list" in low or "cut off" in low or "score card" in low:
        category = "result"
    else:
        category = "latest_job"

    board = "Central"
    quiz_cat = ""
    board_hints = [
        ("ssc", "Central / SSC", "SSC CGL"),
        ("bpsc", "Bihar / BPSC", "BPSC"),
        ("rrb", "Central / RRB", "RRB NTPC"),
        ("ibps", "Central / IBPS", "IBPS PO"),
        ("upsc", "Central / UPSC", "UPSC"),
        ("csbc", "Bihar / CSBC", "Bihar Police"),
        ("uppsc", "Uttar Pradesh / UPPSC", "UPPSC"),
    ]
    for token, board_label, quiz_label in board_hints:
        if token in low or token in url.lower():
            board = board_label
            quiz_cat = quiz_label
            break

    quals: list[str] = []
    for q_tok, q_label in (("10th", "10th Pass"), ("12th", "12th Pass"), ("graduat", "Graduate")):
        if q_tok in low:
            quals.append(q_label)

    parsed_url = urlparse(url)
    official_site = f"{parsed_url.scheme}://{parsed_url.netloc}" if parsed_url.scheme and parsed_url.netloc else ""
    is_pdf = url.lower().endswith(".pdf")

    return {
        "title": title,
        "category": category,
        "state_or_board": board,
        "qualification": quals or ["Check Notification"],
        "short_info": summary,
        "important_dates": {
            "apply_start": "",
            "last_date": "",
            "fee_last_date": "",
            "exam_date": "",
            "declared_date": "",
        },
        "application_fee": {"general_obc": "", "sc_st_female": "", "note": "Refer official PDF"},
        "age_limit": "",
        "total_posts": "",
        "vacancies": [],
        "links": {
            "apply_online": "" if is_pdf else url,
            "notification_pdf": url if is_pdf else "",
            "official_website": official_site,
        },
        "linked_quiz_category": quiz_cat,
        "syllabus_summary": "",
        "is_featured_ticker": False,
        "source_url": url,
        "status": "draft",
    }


def extract_structured_update(
    raw_item: dict[str, str],
    gemini_api_key: str = "",
    gemini_model: str = "gemini-2.5-flash",
    http_client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    base = _heuristic_extract_update(raw_item)
    api_key = (gemini_api_key or "").strip()
    if not api_key:
        return base

    prompt = (
        "Extract Indian government exam/job notification info strictly as a JSON object with keys: "
        'title (string), category (one of "latest_job", "admit_card", "result", "answer_key"), '
        "state_or_board (string), qualification (array of short strings like 10th Pass/12th Pass/Graduate), "
        "short_info (2 concise sentences string), last_date (string or empty), exam_date (string or empty), "
        "apply_start (string or empty), general_obc_fee (string or empty), sc_st_female_fee (string or empty), "
        "age_limit (string or empty), total_posts (string or empty), linked_quiz_category (string like SSC CGL/BPSC/RRB NTPC or empty).\n\n"
        f"Raw Title: {raw_item.get('title', '')}\n"
        f"Source URL: {raw_item.get('url', '')}\n"
        f"Summary: {raw_item.get('summary', '')}"
    )

    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }

    try:
        close_after = http_client is None
        client = http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(endpoint, params={"key": api_key}, json=body)
            resp.raise_for_status()
            data = resp.json()
        finally:
            if close_after:
                client.close()

        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            base["title"] = str(parsed.get("title") or base["title"]).strip()[:240]
            if parsed.get("category") in ("latest_job", "admit_card", "result", "answer_key"):
                base["category"] = parsed["category"]
            if parsed.get("state_or_board"):
                base["state_or_board"] = str(parsed["state_or_board"]).strip()[:100]
            if isinstance(parsed.get("qualification"), list) and parsed["qualification"]:
                base["qualification"] = [str(x).strip()[:60] for x in parsed["qualification"] if str(x).strip()]
            if parsed.get("short_info"):
                base["short_info"] = str(parsed["short_info"]).strip()[:1500]
            base["important_dates"]["last_date"] = str(parsed.get("last_date") or "").strip()[:80]
            base["important_dates"]["exam_date"] = str(parsed.get("exam_date") or "").strip()[:80]
            base["important_dates"]["apply_start"] = str(parsed.get("apply_start") or "").strip()[:80]
            base["application_fee"]["general_obc"] = str(parsed.get("general_obc_fee") or "").strip()[:80]
            base["application_fee"]["sc_st_female"] = str(parsed.get("sc_st_female_fee") or "").strip()[:80]
            base["age_limit"] = str(parsed.get("age_limit") or "").strip()[:140]
            base["total_posts"] = str(parsed.get("total_posts") or "").strip()[:80]
            if parsed.get("linked_quiz_category"):
                base["linked_quiz_category"] = str(parsed["linked_quiz_category"]).strip()[:120]
    except Exception as exc:
        logger.warning("Gemini extraction fallback used: %s", exc)
    return base


def send_whatsapp_alert(
    settings: dict[str, Any],
    message: str,
    http_client: Optional[httpx.Client] = None,
) -> tuple[bool, str]:
    provider = str(settings.get("whatsapp_provider") or "none").strip().lower()
    phone = re.sub(r"[^\d+]", "", str(settings.get("whatsapp_phone") or ""))
    if provider == "none":
        return False, "WhatsApp alerts disabled (provider=none)."

    close_after = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        if provider == "callmebot":
            apikey = str(settings.get("callmebot_apikey") or "").strip()
            if not phone or not apikey:
                return False, "Missing WhatsApp phone or CallMeBot API key."
            resp = client.get(
                "https://api.callmebot.com/whatsapp.php",
                params={"phone": phone, "text": message[:900], "apikey": apikey},
            )
            if resp.status_code >= 400:
                return False, f"CallMeBot HTTP {resp.status_code}"
            return True, "WhatsApp alert sent via CallMeBot."

        if provider == "meta_cloud":
            token = str(settings.get("whatsapp_cloud_token") or "").strip()
            phone_id = re.sub(r"[^0-9]", "", str(settings.get("whatsapp_phone_number_id") or ""))
            to_digits = phone.lstrip("+")
            if not to_digits or not token or not phone_id:
                return False, "Missing Meta Cloud Token, Phone Number ID, or recipient phone."
            resp = client.post(
                f"https://graph.facebook.com/v21.0/{phone_id}/messages",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "messaging_product": "whatsapp",
                    "to": to_digits,
                    "type": "text",
                    "text": {"preview_url": False, "body": message[:1500]},
                },
            )
            if resp.status_code >= 400:
                return False, f"Meta WhatsApp API HTTP {resp.status_code}"
            return True, "WhatsApp alert sent via Meta Cloud API."

        if provider == "webhook":
            hook_url = validate_public_fetch_url(settings.get("whatsapp_webhook_url") or "", check_dns=True)
            resp = client.post(hook_url, json={"text": message[:1500], "message": message[:1500]})
            if resp.status_code >= 400:
                return False, f"Webhook HTTP {resp.status_code}"
            return True, "WhatsApp alert delivered to custom webhook."

        return False, "Unsupported WhatsApp provider."
    except Exception as exc:
        return False, f"WhatsApp delivery failed: {exc}"
    finally:
        if close_after:
            client.close()


def run_auto_fetch_cycle(
    manual: bool = False,
    *,
    check_dns: bool = True,
    http_client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    if not _CYCLE_LOCK.acquire(blocking=False):
        return {"ok": False, "created_drafts": 0, "skipped_duplicates": 0, "errors": ["Fetch already running."]}

    try:
        settings = get_auto_updater_settings()
        feeds: list[str] = list(settings.get("feeds") or [])
        if not feeds:
            summary = "No RSS or notice feeds configured yet."
            if manual:
                save_auto_updater_settings({"last_run_at": utc_now(), "last_run_summary": summary})
            return {"ok": True, "created_drafts": 0, "skipped_duplicates": 0, "draft_titles": [], "errors": [summary]}

        created_titles: list[str] = []
        skipped_dups = 0
        errors: list[str] = []

        close_after = http_client is None
        client = http_client or httpx.Client(
            timeout=15.0,
            follow_redirects=False,
            headers={"User-Agent": "TestApp-UpdateBot/1.0 (+https://testapp.local)"},
        )
        try:
            for raw_feed in feeds[:20]:
                try:
                    safe_feed = validate_public_fetch_url(raw_feed, check_dns=check_dns)
                    resp = client.get(safe_feed)
                    if resp.status_code in (301, 302, 303, 307, 308):
                        redir = resp.headers.get("location", "")
                        safe_redir = validate_public_fetch_url(urljoin(safe_feed, redir), check_dns=check_dns)
                        resp = client.get(safe_redir)
                    resp.raise_for_status()
                    items = parse_feed_entries(resp.text[:1_500_000], safe_feed)
                except Exception as exc:
                    errors.append(f"{raw_feed}: {exc}")
                    continue

                for item in items:
                    if find_duplicate_update(item["title"], source_url=item["url"], notification_pdf=item["url"]):
                        skipped_dups += 1
                        continue
                    extracted = extract_structured_update(
                        item,
                        gemini_api_key=settings.get("gemini_api_key", ""),
                        gemini_model=settings.get("gemini_model", "gemini-2.5-flash"),
                        http_client=client,
                    )
                    extracted["status"] = "draft"
                    saved = create_update(extracted)
                    created_titles.append(saved["title"])
                    if len(created_titles) >= 15:
                        break
        finally:
            if close_after:
                client.close()

        whatsapp_status = "No new drafts."
        if created_titles:
            preview = "\n".join(f"- {t}" for t in created_titles[:5])
            extra = f"\n(+{len(created_titles) - 5} more)" if len(created_titles) > 5 else ""
            wa_msg = (
                f"TestApp Auto-Update ({len(created_titles)} New Drafts):\n"
                f"{preview}{extra}\n\n"
                "Admin Studio me jaakar verify aur Publish karein."
            )
            ok_wa, whatsapp_status = send_whatsapp_alert(settings, wa_msg, http_client=http_client)

        summary_str = f"Drafts added: {len(created_titles)}, duplicates skipped: {skipped_dups}. {whatsapp_status}"
        save_auto_updater_settings({"last_run_at": utc_now(), "last_run_summary": summary_str})
        return {
            "ok": True,
            "created_drafts": len(created_titles),
            "skipped_duplicates": skipped_dups,
            "draft_titles": created_titles,
            "whatsapp_status": whatsapp_status,
            "errors": errors,
        }
    finally:
        _CYCLE_LOCK.release()


def _worker_loop() -> None:
    while not _STOP_EVENT.is_set():
        settings = get_auto_updater_settings()
        interval_sec = max(900, int(settings.get("interval_minutes") or 60) * 60)
        if settings.get("enabled") and settings.get("feeds"):
            try:
                run_auto_fetch_cycle(manual=False)
            except Exception as exc:
                logger.warning("Auto-updater worker cycle error: %s", exc)
        if _STOP_EVENT.wait(timeout=interval_sec):
            break


def start_auto_updater_worker() -> None:
    global _WORKER_THREAD
    if _WORKER_THREAD is not None and _WORKER_THREAD.is_alive():
        return
    _STOP_EVENT.clear()
    _WORKER_THREAD = threading.Thread(target=_worker_loop, name="testapp-auto-updater", daemon=True)
    _WORKER_THREAD.start()


def stop_auto_updater_worker() -> None:
    _STOP_EVENT.set()
