"""Static catalog export, RSS feed, and web bundle builder for the discovery UI."""
from __future__ import annotations

import functools
import http.server
import json
import re
import shutil
import socketserver
import subprocess
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from . import config, jobs, messages
from . import state as st
from .food import food_drink
from .models import Event
from .score import CAT_HACK, CAT_NET, CAT_OFFICE, CAT_ONLINE, CAT_OTHER, CAT_VOLUNTEER, Scorer, _find
from .util import https_url, inr, parse_dt

WEB_SRC = config.ROOT / "web"
WEB_DIST = WEB_SRC / "dist"
_GENERIC_CITY = {"bangalore", "bengaluru", "blr"}
_AREA_TITLE = {"hsr layout": "HSR Layout", "jp nagar": "JP Nagar", "btm layout": "BTM Layout"}
_PRIVATE_COLLEGE_REASON = "open to your college only"
_PERSONAL_COLLEGE_REASON = "at your college"


def _clip(text: str, limit: int = 280) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"


def _fallback_where(loc: dict) -> str:
    ev = Event(source="", native_id="", title="", url="", city=loc.get("city", ""),
               venue=loc.get("venue", ""), mode=loc.get("mode", "offline"))
    return messages.where(ev)


def _area_matchers(cfg: dict) -> list[tuple[str, re.Pattern[str]]]:
    aliases = (cfg.get("location") or {}).get("aliases") or []
    out = []
    for raw in aliases:
        low = str(raw).strip().casefold()
        if not low or low in _GENERIC_CITY:
            continue
        label = _AREA_TITLE.get(low, low.title())
        out.append((label, re.compile(rf"(?<![\w]){re.escape(low)}(?![\w])", re.I)))
    return out


def _detect_area(loc: dict, matchers: list[tuple[str, re.Pattern[str]]]) -> str:
    if (loc.get("mode") or "") == "online":
        return ""
    hay = " ".join(x for x in (loc.get("venue"), loc.get("city")) if x)
    for label, pat in matchers:
        if pat.search(hay):
            return label
    return ""


def _cache_backfill(rid: str, listing_ids: list[str], cache: dict) -> dict:
    """Fill prize, team size, rounds, and summary for pre-migration records from cached detail payloads."""
    out: dict = {}
    for key in [rid, *listing_ids]:
        if ":" not in key:
            continue
        src, native_id = key.split(":", 1)
        bucket = cache.get(src) or {}
        if not isinstance(bucket, dict):
            continue
        detail = bucket.get(native_id)
        if detail is None and src == "gdg":
            suffix = f"/{native_id}"
            detail = next((v for url, v in bucket.items() if url.rstrip("/").endswith(suffix)), None)
        if not isinstance(detail, dict):
            continue
        for field in ("prize_inr", "team_min", "team_max", "rounds"):
            if not out.get(field) and detail.get(field):
                out[field] = detail[field]
        if not out.get("summary") and detail.get("desc"):
            out["summary"] = _clip(detail["desc"])
    return out


def _normalize_record(
    rid: str,
    rec: dict,
    scorer: Scorer,
    cache: dict,
    area_matchers: list[tuple[str, re.Pattern[str]]],
    archived: bool = False,
) -> dict | None:
    if rec.get("dropped") or rec.get("cancelled"):
        return None
    raw_reasons = list(rec.get("reasons") or [])
    if _PRIVATE_COLLEGE_REASON in raw_reasons:
        return None
    loc = rec.get("location") or {}
    if not scorer.matches_location(city=loc.get("city", ""), venue=loc.get("venue", ""), mode=loc.get("mode", "")):
        return None

    listing_ids = list(rec.get("listing_ids") or [])
    cached = _cache_backfill(rid, listing_ids, cache)
    title = rec.get("title") or ""
    host = rec.get("host") or ""
    org = rec.get("org") or ""
    mode = loc.get("mode") or "offline"
    office = rec.get("office") or {}
    kind = rec.get("kind") or ""
    if not kind:
        if rec.get("category") == CAT_HACK or _find(scorer.hack, title):
            kind = "hackathon"
        elif rec.get("category") == CAT_VOLUNTEER:
            kind = "volunteer"
        else:
            kind = "event"

    category = rec.get("category") or ""
    if not category:
        if mode == "online":
            category = CAT_ONLINE
        elif office:
            category = CAT_OFFICE
        elif kind == "hackathon":
            category = CAT_HACK
        elif _find(scorer.net, f"{title} {host} {org}") or _find(scorer.high_title, title):
            category = CAT_NET
        else:
            category = CAT_OTHER

    summary = rec.get("summary") or cached.get("summary") or ""
    topics = rec.get("topics")
    if not topics:
        topics = scorer.extract_topics(" ".join(x for x in (title, host, org, rec.get("perks", ""), summary) if x))

    reasons = [r for r in (raw_reasons or ([office["why"]] if office.get("why") else [])) if r != _PERSONAL_COLLEGE_REASON]

    return {
        "id": rid,
        "title": title,
        "url": rec.get("url") or "",
        "source": rec.get("source") or "",
        "sources": sorted({key.split(":", 1)[0] for key in listing_ids if ":" in key} or {rec.get("source", "")}),
        "start": rec.get("start"),
        "end": rec.get("end"),
        "reg_deadline": rec.get("reg_deadline"),
        "mode": mode,
        "city": loc.get("city") or "",
        "venue": loc.get("venue") or "",
        "where": _fallback_where(loc),
        "area": _detect_area(loc, area_matchers),
        "host": host,
        "org": org,
        "kind": kind,
        "category": category,
        "tier": rec.get("tier") or ("HIGH" if office else "DIGEST"),
        "score": rec.get("score") or 0.0,
        "reasons": reasons,
        "topics": topics,
        "prize_inr": rec.get("prize_inr") or cached.get("prize_inr") or 0,
        "ppi": bool(rec.get("ppi")),
        "perks": rec.get("perks") or "",
        "fee": rec.get("fee") or "",
        "fee_note": rec.get("fee_note") or "",
        "entrants": rec.get("entrants") or None,
        "entrants_at": rec.get("entrants_at"),
        # "food", "drinks", "both" or "". Records saved before this existed fall back to the short summary and perks.
        "food_drink": rec["food_drink"] if "food_drink" in rec else food_drink(summary, perks=rec.get("perks") or ""),
        "team_min": rec.get("team_min") if rec.get("team_min") is not None else cached.get("team_min"),
        "team_max": rec.get("team_max") if rec.get("team_max") is not None else cached.get("team_max"),
        "rounds": rec.get("rounds") or cached.get("rounds") or "",
        "summary": summary,
        "office": bool(office),
        "sold_out": bool(rec.get("sold_out")),
        "filling": bool(rec.get("filling")),
        "first_seen": rec.get("first_seen") or "",
        "archived": archived,
    }


def build_catalog(state: dict, cfg: dict, now: datetime | None = None) -> dict:
    """Build the clean JSON catalog consumed by the static discovery web UI."""
    scorer = Scorer(cfg)
    cache = state.get("cache") or {}
    area_matchers = _area_matchers(cfg)
    now = now or datetime.now(timezone.utc)
    seen: dict[str, dict] = {}
    for archived, bucket in ((False, state.get("events") or {}), (True, state.get("past") or {})):
        for rid, rec in bucket.items():
            if rid in seen:
                continue
            item = _normalize_record(rid, rec, scorer, cache, area_matchers, archived=archived)
            if item is not None:
                seen[rid] = item

    def sort_key(item: dict):
        dt = parse_dt(item.get("start") or item.get("reg_deadline") or item.get("end"))
        return (0 if dt else 1, dt.timestamp() if dt else float("inf"), -item.get("score", 0))

    items = sorted(seen.values(), key=sort_key)
    active = [it for it in items if (dt := parse_dt(it.get("end") or it.get("start"))) is None or dt >= now]
    prizes = [it["prize_inr"] for it in active if it["prize_inr"] > 0]
    orgs = {it["host"] or it["org"] for it in active if it["host"] or it["org"]}
    areas = sorted({it["area"] for it in items if it.get("area")})
    gigs = st.recent_gigs(state.get("gigs", {}), now)
    return {
        "version": 1,
        "usd_inr": (cfg.get("scoring") or {}).get("usd_inr", 88),
        "closing_soon_hours": (cfg.get("scoring") or {}).get("closing_soon_hours", 72),
        "last_usable": (state.get("health") or {}).get("last_usable"),
        "areas": areas,
        "stats": {
            "active_events": len(active),
            "total_events": len(items),
            "hackathons": sum(1 for it in active if it["kind"] == "hackathon"),
            "office_visits": sum(1 for it in active if it["office"]),
            "total_prize_inr": sum(prizes),
            "avg_prize_inr": int(sum(prizes) / len(prizes)) if prizes else 0,
            "organizers": len(orgs),
        },
        "events": items,
        "jobs": jobs.catalog(state.get("jobs") or {}, now),
        "gigs": [
            {key: gig[key] for key in ("title", "url", "pay", "first_seen")}
            for gig in sorted(gigs.values(), key=lambda g: g["first_seen"], reverse=True)
        ],
        "annual_programs": cfg.get("annual_programs") or [],
    }


def build_rss(catalog: dict, now: datetime | None = None, site_url: str = "") -> str:
    """Render an RSS 2.0 feed of active and upcoming events from the catalog."""
    now = now or datetime.now(timezone.utc)
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Bangalore Event Radar"
    ET.SubElement(channel, "link").text = site_url or "https://github.com/saurabhburnwal/bangalore-event-radar"
    ET.SubElement(channel, "description").text = "Active and upcoming hackathons, big-tech office visits, and tech events in Bangalore."
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(now.astimezone(timezone.utc))

    active = [
        ev for ev in catalog.get("events") or []
        if not ev.get("archived") and ((dt := parse_dt(ev.get("end") or ev.get("start"))) is None or dt >= now)
    ]
    recent = sorted(active, key=lambda e: (e.get("first_seen") or "", e.get("start") or ""), reverse=True)[:50]
    for ev in recent:
        link = https_url(ev.get("url") or "")
        if not link:
            continue
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = ev.get("title") or ""
        ET.SubElement(item, "link").text = link
        ET.SubElement(item, "guid", isPermaLink="false").text = ev.get("id") or link
        pub = parse_dt(ev.get("first_seen")) or parse_dt(ev.get("start")) or now
        ET.SubElement(item, "pubDate").text = format_datetime(pub.astimezone(timezone.utc))
        parts = [
            ev.get("where") or ("Online" if ev.get("mode") == "online" else "Bengaluru"),
            f"Prize: {inr(ev['prize_inr'])}" if ev.get("prize_inr") else "",
            ev.get("summary") or "",
        ]
        ET.SubElement(item, "description").text = " · ".join(p for p in parts if p)
        for topic in ev.get("topics") or []:
            ET.SubElement(item, "category").text = topic

    ET.indent(rss, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"


def write_catalog(path: Path, state: dict, cfg: dict) -> bool:
    return st.save(path, build_catalog(state, cfg))


def build_site(out_dir: Path, state: dict, cfg: dict) -> Path:
    """Copy the built React/Vite bundle and write catalog.json, status.json, and feed.xml into out_dir."""
    if not (WEB_DIST / "index.html").exists():
        if shutil.which("npm") and (WEB_SRC / "node_modules").exists():
            subprocess.run(["npm", "--prefix", str(WEB_SRC), "run", "build"], check=True)
        else:
            raise RuntimeError("Frontend bundle not built. Run: npm --prefix web ci && npm --prefix web run build")
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(WEB_DIST, out_dir, dirs_exist_ok=True)
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    catalog = build_catalog(state, cfg)
    st.save(data_dir / "catalog.json", catalog)
    (out_dir / "feed.xml").write_text(build_rss(catalog), encoding="utf-8")
    health_path = config.ROOT / "state" / "status.json"
    health = state.get("health") or (json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else {})
    st.save(data_dir / "status.json", health)
    return out_dir


def serve_site(out_dir: Path, port: int = 8080) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out_dir))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Serving Bangalore Event Radar at http://127.0.0.1:{port}/ (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
