"""MLH: season schedule page, read from Inertia data-page JSON."""
from __future__ import annotations

import json
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..corrections import confirmed_cancellation
from ..http import SourceError
from ..models import Event
from ..util import https_url, parse_dt
from .batch import listing_rows

URL = "https://mlh.io/events"
BASE = "https://www.mlh.com"
_MODES = {
    "digital": "online",
    "online": "online",
    "virtual": "online",
    "hybrid": "hybrid",
    "hybrid_physical": "hybrid",
    "hybrid_digital": "hybrid",
    "physical": "offline",
    "in_person": "offline",
    "in-person": "offline",
}


def parse(page: str) -> list[Event]:
    soup = BeautifulSoup(page, "html.parser")
    tag = soup.select_one('script[data-page="app"]')
    if not tag:
        raise SourceError("missing MLH data-page app block")
    try:
        data = json.loads(tag.string or tag.get_text() or "")
    except (ValueError, TypeError) as exc:
        raise SourceError("invalid MLH page JSON") from exc
    props = data.get("props") if isinstance(data, dict) else None
    rows = listing_rows(props, "upcomingEvents")

    out: list[Event] = []
    for e in rows:
        if not isinstance(e, dict):
            continue
        title = (e.get("name") or "").strip() if isinstance(e.get("name"), str) else ""
        native_id = str(e.get("slug") or e.get("id") or "").strip()
        website = e.get("websiteUrl") if isinstance(e.get("websiteUrl"), str) else ""
        event_path = e.get("url") if isinstance(e.get("url"), str) else ""
        website_url = https_url(website.strip()) if website.strip() else ""
        mlh_url = https_url(urljoin(BASE, event_path.strip()), "mlh") if event_path.strip() else ""
        url = website_url or mlh_url
        if not title or not native_id or not url:
            continue

        fmt = (e.get("formatType") or "").strip().lower()
        mode = _MODES.get(fmt, "hybrid" if "hybrid" in fmt else "offline")
        addr = e.get("venueAddress") if isinstance(e.get("venueAddress"), dict) else {}
        if mode != "online" and (addr.get("country") or "").strip().upper() != "IN":
            continue

        if mode == "online":
            city = venue = ""
        else:
            city = (addr.get("city") or "").strip() if isinstance(addr.get("city"), str) else ""
            venue_parts = []
            for key in ("venue", "name", "street", "address", "address1", "line1"):
                val = addr.get(key)
                if isinstance(val, str) and val.strip():
                    venue_parts.append(val.strip())
            venue = ", ".join(dict.fromkeys(venue_parts))
            if not city and not venue and isinstance(e.get("location"), str):
                venue = e["location"].strip()

        raw_org = e.get("organizationName")
        org = (raw_org.get("name") or "") if isinstance(raw_org, dict) else (raw_org if isinstance(raw_org, str) else "")
        org = org.strip()

        cf = e.get("customFields") if isinstance(e.get("customFields"), dict) else {}
        focus = [x.strip() for x in (cf.get("hackathon_focus") or []) if isinstance(x, str) and x.strip()]
        audience = [x.strip() for x in (cf.get("underserved_types") or []) if isinstance(x, str) and x.strip()]
        desc_parts = []
        if focus:
            desc_parts.append("Focus: " + ", ".join(focus))
        if audience:
            desc_parts.append("Audience: " + ", ".join(audience))

        out.append(Event(
            cancelled=confirmed_cancellation(e),
            source="mlh",
            native_id=native_id,
            title=title,
            url=url,
            start=parse_dt(e.get("startsAt")),
            end=parse_dt(e.get("endsAt")),
            city=city,
            venue=venue,
            mode=mode,
            host=org,
            org=org,
            description=" ".join(desc_parts),
            kind="hackathon",
            tech_source=True,
            extra={"themes": focus} if focus else {},
        ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    return parse(http.text(URL))
