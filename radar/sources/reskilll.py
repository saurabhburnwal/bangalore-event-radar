"""Reskilll: allhacks page, read from CollectionPage JSON-LD."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from ..corrections import confirmed_cancellation
from ..http import SourceError
from ..models import Event
from ..util import IST, https_url, parse_dt
from .batch import listing_rows

URL = "https://reskilll.com/allhacks"
_BLR = re.compile(r"bengaluru|bangalore", re.I)


def _parse_date(value: object, *, end: bool = False) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip()
    if len(s) == 10:
        try:
            d = date.fromisoformat(s)
        except ValueError:
            return None
        dt = datetime(d.year, d.month, d.day, tzinfo=IST)
        return dt + timedelta(days=1) if end else dt
    return parse_dt(s)


def _find_collection(soup: BeautifulSoup) -> dict:
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text() or "")
        except (ValueError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for obj in items:
            if isinstance(obj, dict) and obj.get("@type") == "CollectionPage":
                return obj
    raise SourceError("missing Reskilll CollectionPage JSON-LD")


def parse(page: str) -> list[Event]:
    soup = BeautifulSoup(page, "html.parser")
    collection = _find_collection(soup)
    main = collection.get("mainEntity")
    rows = listing_rows(main if isinstance(main, dict) else None, "itemListElement")

    out: list[Event] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or "").strip() if isinstance(item.get("name"), str) else ""
        raw_url = (item.get("url") or "").strip() if isinstance(item.get("url"), str) else ""
        url = https_url(urljoin(URL, raw_url)) if raw_url else ""
        if not name or not url:
            continue
        if not (_BLR.search(name) or _BLR.search(url)):
            continue
        parts = urlsplit(url)
        native_id = f"{parts.hostname or ''}{parts.path.rstrip('/')}"
        if parts.query:
            native_id += f"?{parts.query}"
        if not native_id or native_id in seen:
            continue
        seen.add(native_id)
        org_obj = item.get("organizer")
        org = (org_obj.get("name") or "").strip() if isinstance(org_obj, dict) and isinstance(org_obj.get("name"), str) else ""
        start = _parse_date(item.get("startDate"))
        end = _parse_date(item.get("endDate"), end=True)
        if start and end and start > end:
            end = None
        out.append(Event(
            cancelled=confirmed_cancellation(item),
            source="reskilll",
            native_id=native_id,
            title=name,
            url=url,
            start=start,
            end=end,
            city="Bengaluru",
            mode="offline",
            host=org,
            org=org,
            kind="hackathon",
            tech_source=True,
        ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    return parse(http.text(URL))
