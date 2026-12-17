"""dev.events: Bengaluru hackathons and meetups pages (EducationEvent JSON-LD)."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..corrections import confirmed_cancellation
from ..models import Event
from ..util import IST, html_to_text, https_url
from .batch import ListingBatch

URLS = (
    "https://dev.events/hackathons/AS/IN/Bengaluru",
    "https://dev.events/meetups/AS/IN/Bengaluru",
)


def _parse_date(value: object) -> datetime | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        d = date.fromisoformat(value[:10])
    except ValueError:
        return None
    return datetime(d.year, d.month, d.day, tzinfo=IST)


def _attendance_mode(value: object) -> str:
    low = str(value or "").lower()
    if "online" in low:
        return "online"
    if "mixed" in low:
        return "hybrid"
    return "offline"


def _iter_education_events(data: object):
    stack = [data]
    while stack:
        cur = stack.pop(0)
        if isinstance(cur, list):
            stack[:0] = cur
        elif isinstance(cur, dict):
            kind = cur.get("@type")
            is_edu = kind == "EducationEvent" or (isinstance(kind, list) and "EducationEvent" in kind)
            if is_edu:
                yield cur
            if "@graph" in cur:
                stack.insert(0, cur["@graph"])


def parse(page: str) -> list[Event]:
    soup = BeautifulSoup(page, "html.parser")
    out: list[Event] = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text() or "")
        except (ValueError, TypeError):
            continue
        for item in _iter_education_events(data):
            title = (item.get("name") or "").strip() if isinstance(item.get("name"), str) else ""
            raw_url = (item.get("url") or "").strip() if isinstance(item.get("url"), str) else ""
            url = https_url(urljoin("https://dev.events", raw_url), "devevents") if raw_url else ""
            if not title or not url:
                continue
            mode = _attendance_mode(item.get("eventAttendanceMode"))
            if mode == "online":
                continue  # online items on the city pages are promoted courses, shown for every city
            start = _parse_date(item.get("startDate"))
            end = _parse_date(item.get("endDate"))
            if end is not None:
                end = end + timedelta(days=1)
            if start and end and start > end:
                end = None
            loc = item.get("location") if isinstance(item.get("location"), dict) else {}
            addr = loc.get("address") if isinstance(loc.get("address"), dict) else {}
            city = (addr.get("addressLocality") or "").strip() or "Bengaluru"
            place = (loc.get("name") or "").strip()
            street = (addr.get("streetAddress") or "").strip()
            if place.casefold() in {"", "bengaluru, india", "bangalore, india", city.casefold()}:
                place = ""
            venue = ", ".join(dict.fromkeys(x for x in (place, street) if x))
            description = html_to_text(item.get("description"))
            out.append(Event(
                cancelled=confirmed_cancellation(item),
                source="devevents",
                native_id=url.rstrip("/").rsplit("/", 1)[-1],
                title=title,
                url=url,
                start=start,
                end=end,
                city=city,
                venue=venue,
                mode=mode,
                description=description,
                # Described as "Tech hackathon in Bengaluru, India"; titles like "Inceptrix 3.0" don't say it.
                kind="hackathon" if re.search(r"\bhackathon\b", description, re.I) else "",
                tech_source=True,
            ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    batch = ListingBatch()
    for index, url in enumerate(cfg.get("urls") or URLS, 1):
        with batch.page(f"page {index}"):
            batch.extend(parse(http.text(url)))
    batch.deduplicate()
    # The site lists some events twice under different ids: keep the first of each title and day.
    seen: set[tuple[str, object]] = set()
    unique = []
    for event in batch:
        key = (" ".join(event.title.casefold().split()), event.start and event.start.date())
        if key not in seen:
            seen.add(key)
            unique.append(event)
    batch[:] = unique
    return batch
