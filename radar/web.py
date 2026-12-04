"""Static catalog export and web bundle builder for the GitHub Pages discovery UI."""
from __future__ import annotations

import functools
import http.server
import json
import shutil
import socketserver
from datetime import datetime, timezone
from pathlib import Path

from . import config, messages
from . import state as st
from .models import Event
from .score import CAT_HACK, CAT_NET, CAT_OFFICE, CAT_ONLINE, CAT_OTHER, CAT_VOLUNTEER, Scorer, _find
from .util import IST, parse_dt

WEB_SRC = config.ROOT / "web"


def _fallback_where(loc: dict) -> str:
    ev = Event(source="", native_id="", title="", url="", city=loc.get("city", ""),
               venue=loc.get("venue", ""), mode=loc.get("mode", "offline"))
    return messages.where(ev)


def _normalize_record(rid: str, rec: dict, scorer: Scorer, archived: bool = False) -> dict | None:
    if rec.get("dropped") or rec.get("cancelled"):
        return None
    loc = rec.get("location") or {}
    if not scorer.matches_location(city=loc.get("city", ""), venue=loc.get("venue", ""), mode=loc.get("mode", "")):
        return None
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

    topics = rec.get("topics")
    if not topics:
        topics = scorer.extract_topics(" ".join(x for x in (title, host, org, rec.get("perks", "")) if x))

    return {
        "id": rid,
        "title": title,
        "url": rec.get("url") or "",
        "source": rec.get("source") or "",
        "sources": sorted({key.split(":", 1)[0] for key in rec.get("listing_ids", []) if ":" in key} or {rec.get("source", "")}),
        "start": rec.get("start"),
        "end": rec.get("end"),
        "reg_deadline": rec.get("reg_deadline"),
        "mode": mode,
        "city": loc.get("city") or "",
        "venue": loc.get("venue") or "",
        "where": _fallback_where(loc),
        "host": host,
        "org": org,
        "kind": kind,
        "category": category,
        "tier": rec.get("tier") or ("HIGH" if office else "DIGEST"),
        "score": rec.get("score") or 0.0,
        "reasons": rec.get("reasons") or ([office["why"]] if office.get("why") else []),
        "topics": topics,
        "prize_inr": rec.get("prize_inr") or 0,
        "ppi": bool(rec.get("ppi")),
        "perks": rec.get("perks") or "",
        "team_min": rec.get("team_min"),
        "team_max": rec.get("team_max"),
        "rounds": rec.get("rounds") or "",
        "office": bool(office),
        "sold_out": bool(rec.get("sold_out")),
        "filling": bool(rec.get("filling")),
        "first_seen": rec.get("first_seen") or "",
        "archived": archived,
    }


def build_catalog(state: dict, cfg: dict, now: datetime | None = None) -> dict:
    """Build the clean JSON catalog consumed by the static discovery web UI."""
    scorer = Scorer(cfg)
    now = now or datetime.now(timezone.utc)
    seen: dict[str, dict] = {}
    for archived, bucket in ((False, state.get("events") or {}), (True, state.get("past") or {})):
        for rid, rec in bucket.items():
            if rid in seen:
                continue
            item = _normalize_record(rid, rec, scorer, archived=archived)
            if item is not None:
                seen[rid] = item

    def sort_key(item: dict):
        dt = parse_dt(item.get("start") or item.get("reg_deadline") or item.get("end"))
        return (0 if dt else 1, dt.timestamp() if dt else float("inf"), -item.get("score", 0))

    items = sorted(seen.values(), key=sort_key)
    active = [it for it in items if (dt := parse_dt(it.get("end") or it.get("start"))) is None or dt >= now]
    prizes = [it["prize_inr"] for it in active if it["prize_inr"] > 0]
    orgs = {it["host"] or it["org"] for it in active if it["host"] or it["org"]}
    return {
        "version": 1,
        "usd_inr": (cfg.get("scoring") or {}).get("usd_inr", 88),
        "closing_soon_hours": (cfg.get("scoring") or {}).get("closing_soon_hours", 72),
        "last_usable": (state.get("health") or {}).get("last_usable"),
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
        "annual_programs": cfg.get("annual_programs") or [],
    }


def write_catalog(path: Path, state: dict, cfg: dict) -> bool:
    return st.save(path, build_catalog(state, cfg))


def build_site(out_dir: Path, state: dict, cfg: dict) -> Path:
    """Copy static web assets and write catalog.json + status.json into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for asset in ("index.html", "styles.css", "app.js"):
        src = WEB_SRC / asset
        if src.exists():
            shutil.copy2(src, out_dir / asset)
    metrics_src = config.ROOT / "status" / "metrics.mjs"
    if metrics_src.exists():
        shutil.copy2(metrics_src, out_dir / "metrics.mjs")
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    write_catalog(data_dir / "catalog.json", state, cfg)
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
