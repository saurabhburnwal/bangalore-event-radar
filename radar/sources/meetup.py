"""Meetup: search result pages, read from the Apollo state in __NEXT_DATA__."""
from __future__ import annotations

from ..corrections import confirmed_cancellation
from ..models import Event
from .batch import ListingBatch
from ..util import format_fee, next_data, parse_dt, parse_int

DEFAULT_URLS = [
    "https://www.meetup.com/find/?location=in--Bengaluru&source=EVENTS&categoryId=546",
    "https://www.meetup.com/find/?keywords=hackathon&location=in--Bengaluru&source=EVENTS",
]
MODES = {"ONLINE": "online", "PHYSICAL": "offline", "HYBRID": "hybrid"}
# Search pages carry up to about 5,000 characters. Food and office details often sit near the end.
MAX_DESCRIPTION = 5000


def parse(page: str) -> list[Event]:
    state = next_data(page)["props"]["pageProps"]["__APOLLO_STATE__"]

    def ref(x):
        return state.get(x["__ref"], x) if isinstance(x, dict) and "__ref" in x else (x or {})

    out = []
    for key, e in state.items():
        if not key.startswith("Event:") or not e.get("title") or not e.get("eventUrl"):
            continue
        group = ref(e.get("group"))
        venue = ref(e.get("venue"))
        fee = e.get("feeSettings")
        going = parse_int((e.get("rsvps") or {}).get("totalCount"))
        cap = parse_int(e.get("maxTickets")) or 0
        spots = max(cap - going, 0) if cap and going is not None else None
        venue_name = venue.get("name") or ""
        if venue_name.lower() == "online event":
            venue_name = ""
        out.append(Event(
            cancelled=confirmed_cancellation(e),
            source="meetup",
            native_id=str(e["id"]),
            title=e["title"].replace("​", "").strip(),
            url=e["eventUrl"],
            start=parse_dt(e.get("dateTime")),
            city=venue.get("city") or "",
            venue=", ".join(x for x in [venue_name, venue.get("address") or ""] if x),
            mode=MODES.get(e.get("eventType", ""), "offline"),
            host=group.get("name") or "",
            description=(e.get("description") or "")[:MAX_DESCRIPTION],
            fee=format_fee(fee.get("amount"), fee.get("currency")) if isinstance(fee, dict) else "",
            spots_left=spots,
            sold_out=spots == 0,
            extra={"going": going, "capacity": cap or None},
        ))
    return out


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    batch = ListingBatch()
    for index, url in enumerate(cfg.get("urls") or DEFAULT_URLS, 1):
        with batch.page(f"search {index}"):
            batch.extend(parse(http.text(url)))
    batch.deduplicate()
    return batch
