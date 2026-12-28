"""Devpost: public JSON API for Bengaluru and online hackathons, with cached JSON-LD details for in-person venues."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from ..corrections import confirmed_cancellation
from ..fees import text_fee
from ..models import Event
from ..util import IST, html_to_text, https_url, parse_dt, parse_int, plain_lines
from .batch import ListingBatch, listing_rows
from .details import cached_detail

API = "https://devpost.com/api/hackathons"
CACHE_VERSION = 1

_MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
_PART = re.compile(r"([A-Z][a-z]{2})\s+(\d{1,2})(?:,\s*(\d{4}))?")
_DAY_ONLY = re.compile(r"(\d{1,2}),\s*(\d{4})")
_NUM = re.compile(r"([\d,]+)")


def parse_period(label: str) -> tuple[datetime | None, datetime | None]:
    """Parse Devpost 'submission_period_dates' like 'Oct 30 - Dec 04, 2026' or 'Nov 11, 2026 - Jan 11, 2027'."""
    if not isinstance(label, str) or not label.strip():
        return None, None
    parts = [p.strip() for p in re.split(r"\s*[–-]\s*", label.strip(), maxsplit=1)]
    if len(parts) == 1:
        m = _PART.match(parts[0])
        if not m or not m.group(3):
            return None, None
        try:
            d = datetime(int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2)), tzinfo=IST)
            return d, d + timedelta(hours=23, minutes=59)
        except (KeyError, ValueError):
            return None, None

    left, right = parts
    m_start = _PART.match(left)
    if not m_start:
        return None, None
    m_end = _PART.match(right)
    if m_end and m_end.group(3):
        end_year = int(m_end.group(3))
        end_month = _MONTHS.get(m_end.group(1))
        end_day = int(m_end.group(2))
    else:
        d_only = _DAY_ONLY.match(right)
        if not d_only:
            return None, None
        end_year = int(d_only.group(2))
        end_month = _MONTHS.get(m_start.group(1))
        end_day = int(d_only.group(1))
    start_month = _MONTHS.get(m_start.group(1))
    if not start_month or not end_month:
        return None, None
    start_year = int(m_start.group(3)) if m_start.group(3) else end_year - (start_month > end_month)
    try:
        start = datetime(start_year, start_month, int(m_start.group(2)), tzinfo=IST)
        end = datetime(end_year, end_month, end_day, 23, 59, tzinfo=IST)
        return (start, end) if start <= end else (None, None)
    except ValueError:
        return None, None


def parse_prize(raw: str | None, usd_inr: float = 88) -> int:
    text = html_to_text(raw, 200)
    m = _NUM.search(text)
    if not m:
        return 0
    amount = parse_int(m.group(1).replace(",", "")) or 0
    if amount <= 0:
        return 0
    if "₹" in text or "INR" in text.upper() or "RS" in text.upper():
        return amount
    if "€" in text or "EUR" in text.upper():
        return int(amount * usd_inr * 1.08)
    if "CAD" in text.upper():
        return int(amount * usd_inr * 0.72)
    return int(amount * usd_inr)


def parse_detail(page: str) -> dict:
    """Extract JSON-LD venue, city, dates and description from a Devpost hackathon page."""
    soup = BeautifulSoup(page, "html.parser")
    detail: dict = {"city": "", "venue": "", "desc": "", "start": "", "end": ""}
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict) or item.get("@type") != "Event":
                continue
            loc = item.get("location") if isinstance(item.get("location"), dict) else {}
            addr = loc.get("address") if isinstance(loc.get("address"), dict) else {}
            city = addr.get("addressLocality") or ""
            street = addr.get("streetAddress") or ""
            place = loc.get("name") or ""
            venue = ", ".join(dict.fromkeys(x for x in (place, street) if x))
            detail["city"] = city
            detail["venue"] = venue
            detail["desc"] = plain_lines(item.get("description"), 20000)
            detail["start"] = item.get("startDate") or ""
            detail["end"] = item.get("endDate") or ""
            break
    if not detail["desc"]:
        desc_el = soup.select_one("#challenge-description")
        if desc_el:
            detail["desc"] = plain_lines(str(desc_el), 20000)
    detail["fee"], detail["fee_note"] = text_fee(detail["desc"])
    detail["desc"] = detail["desc"][:1200]
    return detail


def build(h: dict, detail: dict | None = None, usd_inr: float = 88) -> Event:
    detail = detail or {}
    loc_obj = h.get("displayed_location") or {}
    loc_text = (loc_obj.get("location") or "").strip()
    is_online = loc_obj.get("icon") == "globe" or loc_text.casefold() == "online"
    themes = [t.get("name", "").strip() for t in h.get("themes") or [] if isinstance(t, dict) and t.get("name")]
    start, end = parse_period(h.get("submission_period_dates") or "")
    start = parse_dt(detail.get("start")) or start
    end = parse_dt(detail.get("end")) or end
    venue = detail.get("venue") or ("" if is_online else loc_text)
    city = detail.get("city") or ("" if is_online else loc_text)
    org = (h.get("organization_name") or "").strip()
    invite_note = (h.get("eligibility_requirement_invite_only_description") or "").strip()
    desc_parts = [detail.get("desc", ""), invite_note]
    if themes:
        desc_parts.append("Themes: " + ", ".join(themes))
    description = " ".join(p for p in desc_parts if p)
    return Event(
        cancelled=confirmed_cancellation(h),
        source="devpost",
        native_id=str(h["id"]),
        title=(h.get("title") or "").strip(),
        url=https_url(h.get("url") or "", "devpost") or f"https://devpost.com/hackathons",
        start=start,
        end=end,
        reg_deadline=end,
        city="" if is_online else city,
        venue="" if is_online else venue,
        mode="online" if is_online else "offline",
        host=org,
        org=org,
        description=description,
        fee=detail.get("fee", ""), fee_note=detail.get("fee_note", ""),
        kind="hackathon",
        tech_source=True,
        prize_inr=parse_prize(h.get("prize_amount"), usd_inr),
        extra={"participants": parse_int(h.get("registrations_count")), "themes": themes},
    )


def _fetch_query(http, batch: ListingBatch, label: str, params: dict, max_pages: int) -> list[dict]:
    items: list[dict] = []
    for page in range(1, max_pages + 1):
        with batch.page(f"{label} page {page}"):
            query = urlencode({**params, "page": page}, doseq=True)
            payload = http.json(f"{API}?{query}")
            rows = listing_rows(payload, "hackathons")
            items.extend(r for r in rows if isinstance(r, dict) and r.get("id") and r.get("url"))
            meta = payload.get("meta") or {}
            total = parse_int(meta.get("total_count")) or 0
            per_page = parse_int(meta.get("per_page")) or len(rows) or 9
            if not rows or page * per_page >= total:
                break
    return items


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    usd = cfg.get("usd_inr", 88)
    batch = ListingBatch()
    local_pages = max(1, cfg.get("local_pages", 2))
    online_pages = max(1, cfg.get("online_pages", 3))

    raw: dict[str, dict] = {}
    queries = [
        ("bengaluru", {"search": "bengaluru", "status[]": ["upcoming", "open"]}, local_pages),
        ("bangalore", {"search": "bangalore", "status[]": ["upcoming", "open"]}, local_pages),
        ("online", {"challenge_type[]": ["online"], "open_to[]": ["public"],
                    "status[]": ["upcoming", "open"], "order_by": "recently-added"}, online_pages),
    ]
    for label, params, pages in queries:
        for h in _fetch_query(http, batch, label, params, pages):
            raw.setdefault(str(h["id"]), h)

    live = set(raw)
    if not batch.failures:
        for key in list(cache):
            if key not in live:
                del cache[key]

    for hid, h in raw.items():
        if h.get("invite_only"):
            continue
        url = https_url(h.get("url") or "", "devpost")
        if not url:
            continue
        loc_obj = h.get("displayed_location") or {}
        is_online = loc_obj.get("icon") == "globe" or (loc_obj.get("location") or "").casefold() == "online"
        detail = {}
        if not is_online:
            detail = cached_detail(cache, hid, CACHE_VERSION, lambda u=url: parse_detail(http.text(u)))
        batch.append(build(h, detail, usd))

    batch.deduplicate()
    return batch
