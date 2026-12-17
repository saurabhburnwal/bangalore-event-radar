"""Hack2skill: public event list API (flagshipEvents and communityEvents)."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from ..corrections import confirmed_cancellation
from ..http import SourceError
from ..models import Event
from ..util import https_url, parse_dt, parse_int
from .batch import listing_rows

API = "https://hack2skill.com/api/v1/innovator/public/event/list?page=1&records=100"
MODES = {"VIRTUAL": "online", "IN_PERSON": "offline", "HYBRID": "hybrid"}
_BLR = re.compile(r"\b(?:bengaluru|bangalore)\b", re.I)


def parse(payload: dict, now: datetime | None = None) -> list[Event]:
    now = now or datetime.now(timezone.utc)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise SourceError("missing or invalid listing field data")
    rows = listing_rows(data, "flagshipEvents") + listing_rows(data, "communityEvents")

    out: list[Event] = []
    seen: set[str] = set()
    for e in rows:
        if not isinstance(e, dict):
            continue
        event_url = str(e.get("eventUrl") or "").strip().strip("/")
        title = (e.get("title") or "").strip() if isinstance(e.get("title"), str) else ""
        reg_end = parse_dt(e.get("registrationEnd"))
        if not event_url or not title or reg_end is None or reg_end <= now or event_url in seen:
            continue
        url = https_url(f"https://hack2skill.com/event/{event_url}", "hack2skill")
        if not url:
            continue
        seen.add(event_url)

        tags = e.get("tags") if isinstance(e.get("tags"), dict) else {}
        mode_tag = tags.get("mode") if isinstance(tags.get("mode"), dict) else {}
        mode = MODES.get(str(mode_tag.get("value") or "").strip().upper(), "")

        team = tags.get("teamSize") if isinstance(tags.get("teamSize"), dict) else {}
        if not team.get("isHidden"):
            team_min = parse_int(team.get("min"))
            team_max = parse_int(team.get("max"))
        else:
            team_min = team_max = None

        city = "Bengaluru" if _BLR.search(title) else ""
        out.append(Event(
            cancelled=confirmed_cancellation(e),
            source="hack2skill",
            native_id=event_url,
            title=title,
            url=url,
            city=city,
            mode=mode,
            kind="hackathon",
            tech_source=True,
            reg_deadline=reg_end,
            team_min=team_min,
            team_max=team_max,
        ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    return parse(http.json(API))
