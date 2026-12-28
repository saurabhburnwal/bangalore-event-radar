"""Luma: the Bengaluru discover feed plus any community calendars listed in config."""
from __future__ import annotations

import re
import time
from urllib.parse import quote, urlencode
from zlib import crc32

from ..corrections import confirmed_cancellation
from ..fees import text_fee
from ..http import SourceError
from ..models import Event
from ..util import format_fee, next_data, parse_dt, parse_int
from .batch import ListingBatch, listing_rows
from .details import cached_detail

DISCOVER = "https://api.lu.ma/discover/get-paginated-events?discover_place_api_id={place}&pagination_limit=50"
CATEGORY = "https://luma.com/discover/bengaluru/"
CALENDAR = "https://api.lu.ma/calendar/get-items?calendar_api_id={cal}&period=future&pagination_limit=50"
CACHE_VERSION = 1

_SENTENCES = re.compile(r"\n+|(?<!\bRs\.)(?<=[.!?])\s+", re.I)
_KEYWORDS = re.compile(
    r"\b(?:food|meals?|snacks?|pizzas?|biryani|catering|buffet|breakfast|brunch|lunch|dinner|refreshments?"
    r"|beverages?|drinks?|coke|pepsi|juices?|tea|coffee|chai|prizes?|internships?|ppo|pre[- ]placement"
    r"|offices?|venues?|campus|headquarters|hq|reactor)\b", re.I)
_OFFER = re.compile(r"\b(?:pre[- ]placement|(?:ppo|internship)\s+(?:offers?|opportunit(?:y|ies)))\b", re.I)
_NEGATED = re.compile(r"\b(?:no|not|never|without|none|cannot|\w+n['’]t)\b", re.I)
_MONEY = r"(₹|\$|\bRs\.?|\bINR|\bUSD)\s*(\d+(?:,\d+)*(?:\.\d+)?)(?:\s*(k|lakhs?))?\b"
_PRIZE_FIRST = re.compile(r"\bprizes?(?:\s+pool)?(?:\s+(?:of|worth|is))?\s*[:=-]?\s*" + _MONEY, re.I)
_AMOUNT_FIRST = re.compile(_MONEY + r"\s+(?:in\s+)?(?:cash\s+)?prizes?\b", re.I)
_OTHER_MONEY = re.compile(r"\b(?:tickets?|fees?|funding|investment|registration|entry|price|cost|millions?|crores?)\b", re.I)


def _plain(node: dict) -> str:
    kind = node.get("type")
    if kind == "text":
        return node.get("text", "")
    if kind in ("hard_break", "hardBreak"):
        return "\n"
    sep = "" if kind in ("paragraph", "heading", "code_block", "codeBlock") else "\n"
    return sep.join(_plain(child) for child in node.get("content") or [])


def _excerpt(lines: list[str]) -> str:
    # Reserve space for relevant sentences first, then fill in the introduction.
    keep = set()
    remaining = 2001  # charge one newline per sentence, including the last
    for i, line in enumerate(lines):
        if len(line) < remaining and _KEYWORDS.search(line):
            keep.add(i)
            remaining -= len(line) + 1
    offset = 0
    for i, line in enumerate(lines):
        if offset >= 600:
            break
        if i not in keep:
            if len(line) >= remaining:
                break
            keep.add(i)
            remaining -= len(line) + 1
        offset += len(line) + 1
    return "\n".join(lines[i] for i in sorted(keep))


def _prize(lines: list[str], usd_inr: float) -> int:
    for line in lines:
        if "prize" not in line.lower():
            continue
        for clause in re.split(r"[,;|](?!\d)|\b(?:and|but)\b", line, flags=re.I):
            if _OTHER_MONEY.search(clause) or _NEGATED.search(clause):
                continue
            m = _PRIZE_FIRST.search(clause) or _AMOUNT_FIRST.search(clause)
            if not m:
                continue
            currency, amount, unit = m.groups()
            scale = 1 if not unit else 1000 if unit.lower() == "k" else 100_000
            rate = usd_inr if currency.upper() in ("$", "USD") else 1
            return int(float(amount.replace(",", "")) * scale * rate)
    return 0


def parse_detail(page: str, usd_inr: float) -> dict:
    data = next_data(page)["props"]["pageProps"]["initialData"]["data"]
    full = _plain(data.get("description_mirror") or {})
    lines = [s.strip() for s in _SENTENCES.split(full) if s.strip()]
    fee, note = text_fee(full)
    return {
        **({"fee": fee, "fee_note": note} if fee else {}),
        "text": _excerpt(lines),
        "prize_inr": _prize(lines, usd_inr),
        "ppi": any(_OFFER.search(s) and not _NEGATED.search(s) for s in lines),
    }


def _fee(ticket: dict) -> str:
    if ticket.get("is_free") is not False:
        return ""
    price = ticket.get("price")
    if price is None:
        return "paid"
    if not isinstance(price, dict):
        return ""
    cents = parse_int(price.get("cents"))
    if not cents:
        return "paid"
    if cents < 0:
        return ""
    maximum = ticket.get("max_price")
    flexible = price.get("is_flexible", False)
    if not isinstance(flexible, bool):
        return ""
    if maximum is not None:
        high = parse_int(maximum.get("cents")) if isinstance(maximum, dict) else None
        if high is None or high < 0:
            return ""
        flexible = flexible or high != cents
    return format_fee(cents / 100, price.get("currency"), starting_at=flexible)


def parse(data: dict) -> list[Event]:
    out = []
    for e in listing_rows(data, "entries"):
        ev = e.get("event") or {}
        if not ev.get("url") or not ev.get("name"):
            continue
        ti = e.get("ticket_info")
        if not isinstance(ti, dict):
            ti = {}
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
            fee=_fee(ti),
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


def _details(http, cfg: dict, cache: dict, batch: ListingBatch) -> None:
    if not batch.failures:
        for key in cache.keys() - {ev.native_id for ev in batch}:
            del cache[key]

    remaining = cfg.get("detail_reads_per_poll", 15)
    failures = 0

    def read(key, url):
        nonlocal remaining, failures
        remaining -= 1
        try:
            detail = parse_detail(http.text(url), cfg.get("usd_inr", 88))
        except Exception as exc:  # optional details must never break a listing
            failures += 1
            # Wait an hour before retrying, so pages that always fail don't block the ones behind them.
            previous = cache.get(key) or {}
            kept = previous if previous.get("v") == CACHE_VERSION else {}
            cache[key] = {**kept, "v": CACHE_VERSION, "expires": int(time.time()) + 3600}
            raise SourceError("Luma detail unavailable") from exc
        failures = 0
        return detail

    for ev in sorted(batch, key=lambda e: (e.start is None, e.start)):
        key = ev.native_id
        if remaining > 0 and failures < 3:
            ttl = 24 * 3600 + crc32(key.encode()) % (6 * 3600)
            detail = cached_detail(cache, key, CACHE_VERSION, lambda: read(key, ev.url), ttl=ttl)
        else:
            detail = cache.get(key, {})
        if detail:
            ev.detail_text = detail.get("text", "")
            ev.consider_fee(detail.get("fee", ""), detail.get("fee_note", ""))
            ev.prize_inr = detail.get("prize_inr", 0)
            ev.ppi = detail.get("ppi", False)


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
    if cfg.get("details"):
        _details(http, cfg, cache, batch)
    return batch
