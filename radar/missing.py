"""Check stale listings directly before hiding them. Only confirmed answers count."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from urllib.parse import urlencode, urlsplit

from .http import Http, SourceError
from .sources import devpost, unstop
from .sources.batch import listing_rows
from .util import IST, https_url, parse_dt

SOURCES = {"luma", "meetup", "devfolio", "unstop", "devpost"}
def _page(http, url: str) -> bool | None:
    # A bot challenge answers 403, which is inconclusive. A page that loads means the event is there.
    try:
        http.text(url)
    except SourceError as exc:
        return True if exc.status_code in (404, 410) else None
    return False


def _unstop(http, rid: str, rec: dict) -> bool | None:
    # A merged event may have another site's record ID.
    ids = (rid, *rec.get("listing_ids", []))
    native = next(key.removeprefix("unstop:") for key in ids if key.startswith("unstop:"))
    data = http.json(unstop.DETAIL.format(id=native))["data"]
    if isinstance(data["competition"], dict):
        return False
    if data["competition"] is None and data.get("status_code") == 404:
        return True
    return None


def _devpost(http, rec: dict) -> bool | None:
    url = rec["url"].rstrip("/")
    host = urlsplit(url).hostname
    title = rec["title"]
    words = " ".join(re.findall(r"[^\W_]+", title))
    if not words or not host or not host.endswith(".devpost.com"):
        return None
    ids = {key.removeprefix("devpost:") for key in rec.get("listing_ids", []) if key.startswith("devpost:")}
    for search in (title, words, host.removesuffix(".devpost.com")):
        for page in range(1, 4):
            query = urlencode({"search": search, "page": page})
            rows = listing_rows(http.json(f"{devpost.API}?{query}"), "hackathons")
            if not rows:
                break
            for row in rows:
                # The same hackathon may have moved to a new address, so its ID counts too.
                if str(row.get("id")) in ids:
                    return False
                link = https_url(row.get("url"), "devpost")
                if not link:
                    return None
                if link.rstrip("/") == url:
                    return False
    return True


def check(rid: str, rec: dict) -> bool | None:
    """True means gone, False means present, None means inconclusive."""
    source = rec.get("source")
    if source not in SOURCES:
        return None
    try:
        with Http(source, retries=0, budget=30) as http:
            if source == "devpost":
                return _devpost(http, rec)
            if source == "unstop":
                return _unstop(http, rid, rec)
            return _page(http, rec["url"])
    except Exception:  # Transport failures and unexpected payloads are not evidence of deletion.
        return None


def restore(rec: dict) -> None:
    rec.pop("missing_count", None)
    if rec.pop("gone", False):
        rec.pop("dropped", None)


def recheck(state: dict, pending: dict, now: datetime) -> None:
    complete = {name for name, row in state["health"]["sources"].items()
                if name in SOURCES and row["outcome"] == "complete"}
    cutoff = now.astimezone(IST).date() - timedelta(days=2)
    due = []
    for rid, rec in state["events"].items():
        if rec.get("source") not in complete:
            continue
        if rec.get("cancelled") or (rec.get("dropped") and not rec.get("gone")):
            continue
        seen = parse_dt(rec.get("last_seen"))
        end = parse_dt(rec.get("end") or rec.get("start"))
        if not seen or seen.date() > cutoff or (end and end <= now):
            continue
        checked = parse_dt(rec.get("missing_checked"))
        interval = timedelta(hours=24 if rec.get("gone") else 6)
        if not checked or now - checked >= interval:
            due.append((checked, rid))

    due.sort(key=lambda item: item[0] or datetime.min.replace(tzinfo=IST))
    for _, rid in due[:5]:
        rec = state["events"][rid]
        rec["missing_checked"] = now.isoformat()
        gone = check(rid, rec)
        if gone is False:
            restore(rec)
        elif gone is True and not rec.get("gone"):
            if rec.get("missing_count") != 1:
                rec["missing_count"] = 1
                continue
            rec.update(missing_count=2, dropped=True, gone=True, queued=False)
            pending.pop(rid, None)
            rec.pop("pending_correction", None)
