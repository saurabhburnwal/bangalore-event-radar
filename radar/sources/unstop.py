"""Unstop hackathons with cached round and fee details."""
from __future__ import annotations

import re

from ..eligibility import Round, has_screening, round_sentences, summary
from ..corrections import confirmed_cancellation
from ..fees import text_fee
from ..models import Event
from .batch import ListingBatch, listing_rows
from ..util import format_fee, html_to_text, parse_dt, parse_int, plain_lines

SEARCH = "https://unstop.com/api/public/opportunity/search-result?opportunity={kind}&oppstatus=open&per_page=30&page={page}"
API = SEARCH.format(kind="hackathons", page="{page}")
DETAIL = "https://unstop.com/api/public/competition/{id}"
DETAIL_CACHE_VERSION = 3
_PHYSICAL = r"(?:offline|in[- ]person|on[- ](?:campus|site|ground))"
_REQUIRED_ATTENDANCE = re.compile(
    rf"\b(?:must|are required to)\s+(?:attend|participate in)\s+(?:the |an? )?{_PHYSICAL}\s+(?:round|final|hackathon)\b"
    rf"|\b(?:round \d+|the final round|the finale)\s+will (?:take place|be (?:held|conducted))\s+{_PHYSICAL}\b", re.I)


def _prize(prizes: list, usd_inr: float) -> tuple[int, bool, str]:
    total, ppi, perks = 0, False, []
    for p in prizes or []:
        if not isinstance(p, dict):
            continue
        raw_cash = p.get("cash")
        cash = parse_int(raw_cash)
        if cash is not None and isinstance(raw_cash, float):
            cash = raw_cash
        if cash is not None and cash > 0:
            rate = usd_inr if "dollar" in str(p.get("currency") or "").lower() else 1
            total += int(cash * rate)
        if p.get("pre_placement_internship") or p.get("pre_placement_opportunity"):
            ppi = True
        if p.get("others"):
            perks.append(str(p["others"]).strip())
    return total, ppi, " / ".join(dict.fromkeys(perks))


def _fee(item: dict) -> str:
    services = item.get("payment_services")
    if services is None or services == []:
        return "paid" if item.get("isPaid") is True else ""
    if not isinstance(services, list):
        return ""
    amounts = set()
    for service in services:
        if isinstance(service, dict) and service.get("required") in (1, "1", "true"):
            amount = parse_int(service.get("amount"))
            if amount and amount > 0:
                amounts.add(amount)
    return format_fee(min(amounts), "INR", starting_at=len(amounts) > 1) if amounts else ""


def parse(data: dict, usd_inr: float = 88) -> tuple[list[Event], int]:
    """Return (events, last_page)."""
    d = data["data"]
    out = []
    for o in listing_rows(d, "data"):
        addr = o.get("address_with_country_logo") or {}
        regn = o.get("regnRequirements") or {}
        prize, ppi, perks = _prize(o.get("prizes"), usd_inr)
        region = str(o.get("region") or "").strip().lower()
        if region in ("remote", "virtual"):
            region = "online"
        full = html_to_text(o.get("details"), 20000)
        if region == "online" and _REQUIRED_ATTENDANCE.search(full):
            region = "hybrid"
        out.append(Event(
            cancelled=confirmed_cancellation(o),
            source="unstop",
            native_id=str(o["id"]),
            title=(o.get("title") or "").strip(),
            url=o.get("seo_url") or f"https://unstop.com/{o.get('public_url', '')}",
            end=parse_dt(o.get("end_date")),
            city=addr.get("city") or "",
            venue=addr.get("address") or "",
            mode=region if region in ("online", "offline", "hybrid") else "",
            host=(o.get("organisation") or {}).get("name") or "",
            org=(o.get("organisation") or {}).get("name") or "",
            description=full[:1500],
            rounds=round_sentences(full),  # the round plan in prose; replaced by the real round list when there is one
            kind="hackathon",
            tech_source=True,
            prize_inr=prize,
            ppi=ppi,
            prize_data=True,
            perks=perks[:400],
            fee=_fee(o),
            reg_deadline=parse_dt(regn.get("end_regn_dt")),
            team_min=parse_int(regn.get("min_team_size")),
            team_max=parse_int(regn.get("max_team_size")),
            open_to=tuple(f["name"] for f in o.get("filters") or []
                          if isinstance(f, dict) and f.get("type") == "eligible" and f.get("name")),
            extra={"registered": o.get("registerCount"), "updated": o.get("updated_at")},
        ))
        out[-1].consider_fee(*text_fee(plain_lines(o.get("details")), plain_lines(perks)))
    return out, int(d.get("last_page") or 1)


def _round(r: dict) -> Round | None:
    if (r.get("subtype") or "").lower() == "screening":
        return None  # Unstop's "Application Screening": the organiser reviews profiles, no work is submitted
    d = r.get("details")
    d = (d[0] if d else {}) if isinstance(d, list) else (d or {})
    if not isinstance(d, dict):
        return None
    kind = r.get("entity_type") or ""
    seo = ((d.get("seo_data") or {}).get("description") or "").lower()
    if "OfflineRound" in kind or seo.startswith("offline"):
        online = False
    elif kind.endswith(("\\Rounds", "AssessmentRound")):
        online = True  # a submission or a test taken on Unstop
    else:
        online = None
    return Round(title=d.get("title") or "", online=online, eliminator=bool(r.get("eliminator_round")))


def _round_texts(raw: list):
    for row in raw:
        details = row.get("details") or []
        for part in [row, *(details if isinstance(details, list) else [details])]:
            if isinstance(part, dict):
                for key in ("title", "description", "details", "instructions", "brief", "round_description"):
                    if isinstance(part.get(key), str):
                        yield plain_lines(part[key])


def parse_detail(data: dict) -> dict:
    """Keep only the round summary and payment evidence from the full text."""
    c = data["data"]["competition"]
    raw = sorted(c.get("rounds") or [], key=lambda r: r.get("round_order") or 0)
    rounds = [x for x in map(_round, raw) if x and x.title]
    hybrid = (c.get("region") or "").lower() == "hybrid"
    detail = {"screen": has_screening(rounds, hybrid) if raw else None, "rounds": summary(rounds)}
    fee = _fee(c)
    amount, note = text_fee(plain_lines(c.get("details")), *_round_texts(raw),
                            plain_lines(_prize(c.get("prizes"), 1)[2]))
    if fee and fee != "paid":
        detail.update(fee=fee)
    elif amount or fee:
        detail.update(fee=amount or fee, fee_note=note)
    return detail


def fetch(http, cfg: dict, cache: dict) -> list[Event]:
    usd = cfg.get("usd_inr", 88)
    events = ListingBatch()
    last = max(1, cfg.get("max_pages", 10))
    for page in range(1, last + 1):
        if page > last:
            break
        with events.page(f"page {page}"):
            rows, reported = parse(http.json(API.format(page=page)), usd)
            last = min(last, reported)
            events.extend(rows)
    events.deduplicate()

    # Reuse successful detail reads until the event changes. Cap requests per run so a cold cache
    # or a detail endpoint outage doesn't send a request for every in-person event at once.
    live = {e.native_id for e in events}
    if not events.failures:
        for k in cache.keys() - live:
            del cache[k]
    budget = cfg.get("details_per_run", 40)
    online_budget = cfg.get("online_details_per_run", 5)
    for e in events:
        online = e.mode == "online"
        if not online and e.mode not in ("offline", "hybrid"):
            continue
        updated = e.extra.get("updated")
        hit = cache.get(e.native_id)
        if not hit or hit.get("version") != DETAIL_CACHE_VERSION or hit.get("u") != updated:
            if budget > 0 and (not online or online_budget > 0):
                budget -= 1
                if online:
                    online_budget -= 1
                try:
                    detail = parse_detail(http.json(DETAIL.format(id=e.native_id)))
                except Exception:
                    pass  # Retry later. Don't lose an earlier fee when a detail read fails.
                else:
                    hit = {"version": DETAIL_CACHE_VERSION, "u": updated, **detail}
                    cache[e.native_id] = hit
            if not hit or hit.get("version") not in (1, 2, DETAIL_CACHE_VERSION):
                continue
        e.consider_fee(hit.get("fee", ""), hit.get("fee_note", ""))
        if not online:
            e.screening = hit["screen"]
            e.rounds = hit["rounds"] or e.rounds
    return events
