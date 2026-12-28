"""Google Developer Groups: upcoming events of the configured chapters, with venue from each event page (cached)."""
from __future__ import annotations

from ..corrections import confirmed_cancellation
from ..fees import text_fee
from ..models import Event
from .batch import ListingBatch, listing_rows
from ..util import https_url, next_data, parse_dt, plain_lines
from .details import cached_detail

BASE = "https://gdg.community.dev"


def parse_chapter(page: str) -> tuple[dict, list[dict]]:
    pp = next_data(page)["props"]["pageProps"]
    chapter = pp.get("chapterData") or {}
    upcoming = listing_rows((pp.get("prerenderData") or {}).get("upcomingEvents"), "results")
    return chapter, upcoming


def parse_detail(page: str) -> dict:
    """Pull venue fields out of an event page. They sit at different depths, so search the tree."""
    data = next_data(page)
    found: dict = {}

    def walk(o):
        if isinstance(o, dict):
            for k in ("venue_name", "venue_address", "venue_city", "description"):
                v = o.get(k)
                if isinstance(v, str) and v and k not in found:
                    found[k] = v
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    full = plain_lines(found.get("description"), 20000)
    fee, note = text_fee(full)
    return {
        "venue": ", ".join(dict.fromkeys(x for x in [found.get("venue_name"), found.get("venue_address")] if x)),
        "city": found.get("venue_city", ""),
        "desc": full[:1200],
        "fee": fee, "fee_note": note,
    }


def build(chapter: dict, e: dict, detail: dict) -> Event:
    url = e.get("url") or ""
    if url.startswith("/"):
        url = BASE + url
    etype = (e.get("event_type_title") or "").lower()
    mode = "offline"
    if "hybrid" in etype:
        mode = "hybrid"
    elif "virtual" in etype or "online" in etype:
        mode = "online"
    return Event(
        cancelled=confirmed_cancellation(e),
        source="gdg",
        native_id=url.rstrip("/").rsplit("/", 1)[-1],
        title=(e.get("title") or "").strip(),
        url=url,
        start=parse_dt(e.get("start_date")),
        city=detail.get("city") or e.get("venue_city") or "",
        venue=detail.get("venue", ""),
        mode=mode,
        host=chapter.get("title") or "GDG",
        description=detail.get("desc") or plain_lines(e.get("description_short"), 1500),
        fee=detail.get("fee", ""), fee_note=detail.get("fee_note", ""),
        tech_source=True,
    )


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    events, live = ListingBatch(), set()
    for slug in cfg.get("chapters") or ["gdg-bangalore", "gdg-cloud-bengaluru"]:
        with events.page(slug):
            chapter, upcoming = parse_chapter(http.text(f"{BASE}/{slug}/"))
            for e in upcoming:
                url = e.get("url") or ""
                if not isinstance(url, str) or not url:
                    continue
                full = BASE + url if url.startswith("/") else url
                if not https_url(full, "gdg"):
                    continue
                live.add(full)
                detail = cached_detail(cache, full, 1, lambda: parse_detail(http.text(full)))
                events.append(build(chapter, e, detail))
    if not events.failures:
        for k in cache.keys() - live:
            del cache[k]
    events.deduplicate()
    return events
