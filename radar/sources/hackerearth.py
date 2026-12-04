"""HackerEarth: public challenges JSON feed."""
from __future__ import annotations

from ..models import Event
from ..util import html_to_text, https_url, parse_dt
from .batch import listing_rows

FEED = "https://www.hackerearth.com/chrome-extension/events/"


def parse(data: dict) -> list[Event]:
    out = []
    for item in listing_rows(data, "response"):
        if not isinstance(item, dict):
            continue
        url = https_url(item.get("url") or "", "hackerearth")
        title = (item.get("title") or "").strip()
        if not url or not title:
            continue
        status = (item.get("status") or "").upper()
        if status and status not in ("ONGOING", "UPCOMING"):
            continue
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        is_hack = "/challenges/hackathon/" in url or "hackathon" in title.lower()
        desc = html_to_text(item.get("description"), 1500)
        start = parse_dt(item.get("start_utc_tz") or item.get("start_tz"))
        end = parse_dt(item.get("end_utc_tz") or item.get("end_tz"))
        out.append(Event(
            source="hackerearth",
            native_id=slug,
            title=title,
            url=url,
            start=start,
            end=end,
            reg_deadline=end,
            mode="online",
            description=desc,
            kind="hackathon" if is_hack else "",
            tech_source=True,
            extra={"challenge_type": item.get("challenge_type") or "", "college": bool(item.get("college"))},
        ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    return parse(http.json(FEED))
