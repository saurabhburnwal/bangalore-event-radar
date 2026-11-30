"""Luma: the Bengaluru discover feed plus any community calendars listed in config."""
from __future__ import annotations

from urllib.parse import quote, urlencode

from ..corrections import confirmed_cancellation
from ..http import SourceError
from ..models import Event
from ..util import next_data, parse_dt
from .batch import ListingBatch, listing_rows

DISCOVER = "https://api.lu.ma/discover/get-paginated-events?discover_place_api_id={place}&pagination_limit=50"
CATEGORY = "https://luma.com/discover/bengaluru/"
CALENDAR = "https://api.lu.ma/calendar/get-items?calendar_api_id={cal}&period=future&pagination_limit=50"


def parse(data: dict) -> list[Event]:
    out = []
    for e in listing_rows(data, "entries"):
        ev = e.get("event") or {}
        if not ev.get("url") or not ev.get("name"):
            continue
        ti = e.get("ticket_info") or {}
        geo = ev.get("geo_address_info") or {}
        cal = e.get("calendar") or {}
        hosts = [h.get("name") for h in e.get("hosts") or [] if h.get("name")]
        cal_name = "" if cal.get("is_personal") else (cal.get("name") or "")
        org = ", ".join(([cal_name] if cal_name else []) + hosts)
        mode = str(ev.get("location_type") or "").strip().lower()
        if mode in ("virtual", "remote"):
            mode = "online"
        out.append(Event(
            cancelled=confirmed_cancellation(ev),
            source="luma",
            native_id=ev.get("api_id") or ev["url"],
            title=ev["name"].strip(),
            url=f"https://luma.com/{ev['url']}",
            start=parse_dt(ev.get("start_at")),
            end=parse_dt(ev.get("end_at")),
            city=geo.get("city") or "",
            venue=geo.get("address") or geo.get("sublocality") or "",
            mode=mode if mode in ("online", "hybrid") else "offline",
            host=cal_name or (hosts[0] if hosts else ""),
            org=org,
            spots_left=ti.get("spots_remaining"),
            near_capacity=bool(ti.get("is_near_capacity")),
            sold_out=bool(ti.get("is_sold_out")) or e.get("registration_availability") in ("sold-out", "waitlist"),
            extra={"guests": e.get("guest_count")},
        ))
    return out


def _read_pages(http, batch: ListingBatch, label: str, url: str, max_pages: int) -> None:
    cursor = ""
    seen = set()
    for page in range(1, max_pages + 1):
        page_url = url + "&" + urlencode({"pagination_cursor": cursor}) if cursor else url
        next_cursor = ""
        with batch.page(f"{label} page {page}"):
            payload = http.json(page_url)
            batch.extend(parse(payload))
            if payload.get("has_more") is True and page < max_pages:
                value = payload.get("next_cursor")
                if not isinstance(value, str) or not value or len(value) > 1024 or value in seen:
                    raise SourceError("missing or repeated pagination cursor")
                next_cursor = value
        if not next_cursor:
            break
        seen.add(next_cursor)
        cursor = next_cursor


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    batch = ListingBatch()
    limit = max(1, cfg.get("max_pages", 5))
    place = cfg.get("place_id", "discplace-G0tGUVYwl7T17Sb")
    _read_pages(http, batch, "discover", DISCOVER.format(place=place), limit)
    for index, category in enumerate(cfg.get("bengaluru_categories") or [], 1):
        with batch.page(f"category {index}"):
            html = http.text(CATEGORY + quote(category, safe=""))
            page = next_data(html)["props"]["pageProps"]
            batch.extend(parse({"entries": page["initialEvents"]}))
    for index, calendar in enumerate(cfg.get("calendars") or [], 1):
        _read_pages(http, batch, f"calendar {index}", CALENDAR.format(cal=calendar), limit)
    batch.deduplicate()
    return batch
