"""The two jobs: poll (every 30 minutes) and digest (daily)."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from itertools import chain

from . import corrections, health, messages, missing
from . import state as st
from .models import Event
from .score import DIGEST, HIGH, IGNORE, Scorer, Verdict
from .sources import SOURCES, googlealerts
from .util import IST, event_url, parse_dt, to_iso


@dataclass
class PollReport:
    scored: list[tuple[Event, Verdict]] = field(default_factory=list)
    alerted: list[str] = field(default_factory=list)
    corrected: list[str] = field(default_factory=list)
    filling: list[str] = field(default_factory=list)
    queued: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    first_run: bool = False
    usable: bool = False


def _entry(ev: Event, v: Verdict, rid: str) -> dict:
    return {
        "id": rid, "title": ev.title, "url": ev.url, "source": ev.source,
        "when": to_iso(ev.when), "reg_deadline": to_iso(ev.reg_deadline),
        "when_label": messages.when_label(ev), "where": messages.where(ev), "reasons": v.reasons,
        "category": v.category, "score": round(v.score, 1),
    }


def _send(notifier, report: PollReport, text: str, url: str | None = None) -> bool:
    try:
        notifier.send(text, url)
        return True
    except Exception as e:  # noqa: BLE001 - record and keep going; unsent alerts retry next run
        report.errors.append(str(e))
        return False


def _health(results: dict, state: dict, cfg: dict, notifier, report: PollReport) -> None:
    limit = (cfg.get("alerts") or {}).get("source_fail_runs", 6)
    failed = 0
    for name, res in results.items():
        h = state["sources"].setdefault(name, {"fails": 0, "warned": False})
        status, err = health.source_status(name, res)
        if status == "partial":
            h["fails"] = 0
            continue
        if status == "complete":
            still_warned = h.get("warned", False) and not _send(notifier, report, messages.source_up(name))
            state["sources"][name] = {"fails": 0, "warned": still_warned}
            continue
        failed += 1
        h["fails"] = h.get("fails", 0) + 1
        h["last_error"] = err[:300]
        if h["fails"] >= limit and not h.get("warned"):
            if _send(notifier, report, messages.source_down(name, h["fails"], err)):
                h["warned"] = True
    if failed == len(results):
        report.errors.append("all enabled event sources failed")


def _merge(results: dict, state: dict) -> list[Event]:
    """Flatten results in source order, dropping repeats of the same event across sites."""
    out: list[Event] = []
    ids: set[str] = set()
    by_fp: dict[tuple[str, bool], Event] = {}
    by_record: dict[tuple[str, bool], Event] = {}
    listings = {listing: rid for rid, rec in state["events"].items()
                for listing in (rid, *rec.get("listing_ids", []))}
    for name in SOURCES:
        res = results.get(name)
        if not isinstance(res, list):
            continue
        for listing in res:
            if listing.id in ids:
                continue
            ev = replace(listing, extra={**listing.extra, "listing_ids": list(listing.extra.get("listing_ids", []))})
            ids.add(ev.id)
            online = ev.mode == "online"
            fp = (st.fingerprint(ev), online)
            rid = listings.get(ev.id)
            twin = by_record.get((rid, online)) if rid else None
            exact = by_fp.get(fp) if ev.when else None
            if twin is None and exact and _different_listing_source(ev, exact.id, exact.extra.get("listing_ids", [])):
                twin = exact
            twin = twin or next((k for k in out if _same_format(ev, k.mode)
                                 and _different_listing_source(ev, k.id, k.extra.get("listing_ids", []))
                                 and st.same_event(ev, k.title, k.source, k.when)), None)
            if rid:
                by_record[rid, online] = twin or ev
            if twin:
                st.absorb(twin, ev)
                continue
            by_fp[fp] = ev
            out.append(ev)
    return out


def _same_format(ev: Event, mode: str) -> bool:
    # Offline and hybrid listings can describe the same physical event.
    return (ev.mode == "online") == (mode == "online")


def _different_listing_source(ev: Event, rid: str, aliases: list[str]) -> bool:
    prefix = ev.source + ":"
    return not any(key.startswith(prefix) for key in (rid, *aliases))


def _known(state: dict, ev: Event, fp: str, scorer: Scorer) -> str:
    """Keep exact listing IDs and only match similar titles across eligible listings of the same format."""
    if ev.id in state["events"]:
        return ev.id
    ids = {ev.id, *ev.extra.get("listing_ids", [])}
    for rid, rec in state["events"].items():
        if rid in ids or ids.intersection(rec.get("listing_ids", [])):
            return rid
    if not scorer.location_allowed(ev):
        return ev.id

    def compatible(rec: dict) -> bool:
        loc = rec.get("location")
        return not loc or (scorer.matches_location(**loc) and _same_format(ev, loc["mode"]))

    rid = state["fps"].get(fp)
    if (ev.when and (rec := state["events"].get(rid)) and compatible(rec)
            and _different_listing_source(ev, rid, rec.get("listing_ids", []))):
        return rid
    for rid, rec in state["events"].items():
        if not compatible(rec):
            continue
        if (_different_listing_source(ev, rid, rec.get("listing_ids", []))
                and st.same_event(ev, rec["title"], rec["source"], parse_dt(rec.get("start") or rec.get("end")))):
            return rid
    return ev.id


def _prune(state: dict, now: datetime, past_days: int = 90) -> None:
    cutoff = now - timedelta(days=7)
    past_cutoff = now - timedelta(days=max(7, past_days))
    stale_day = (now.astimezone(IST).date() - timedelta(days=30)).isoformat()
    past = state.setdefault("past", {})
    for eid in list(state["events"]):
        rec = state["events"][eid]
        when = parse_dt(rec.get("end") or rec.get("start"))
        if (when and when < cutoff) or (not when and rec.get("last_seen", "") < stale_day):
            if when and when >= past_cutoff and not rec.get("dropped") and not rec.get("cancelled"):
                past[eid] = {
                    k: rec[k] for k in (
                        "title", "url", "source", "listing_ids", "start", "end", "reg_deadline",
                        "location", "host", "org", "kind", "category", "tier", "score",
                        "reasons", "topics", "prize_inr", "ppi", "perks", "fee", "team_min", "team_max",
                        "entrants", "entrants_at", "fee_note",
                        "rounds", "summary", "food_drink", "office", "first_seen", "last_seen",
                    ) if k in rec
                }
            del state["events"][eid]
    for eid in list(past):
        rec = past[eid]
        when = parse_dt(rec.get("end") or rec.get("start"))
        if (when and when < past_cutoff) or (not when and rec.get("last_seen", "") < stale_day):
            del past[eid]
    state["fps"] = {fp: eid for fp, eid in state["fps"].items() if eid in state["events"]}


def _expired(now: datetime, *dates: datetime | None) -> bool:
    return any(dt is not None and dt <= now for dt in dates)


def _send_last_calls(events: dict, scorer: Scorer, notifier, report: PollReport, now: datetime) -> None:
    due = []
    cutoff = now + timedelta(hours=24)
    for rec in events.values():
        if rec.get("fee") or not (rec.get("office") or rec.get("ppi")):
            continue
        # An extended deadline earns a new last call once the announced one has passed.
        if (announced := parse_dt(rec.get("last_call_sent"))) and announced > now:
            continue
        if rec.get("dropped") or rec.get("cancelled") or rec.get("sold_out"):
            continue
        if not scorer.matches_location(**rec.get("location", {})):
            continue
        deadline = parse_dt(rec.get("reg_deadline"))
        when = parse_dt(rec.get("end") or rec.get("start"))
        if deadline and deadline <= cutoff and not _expired(now, deadline, when):
            due.append((deadline, rec))
    if due and _send(notifier, report, messages.last_call(due)):
        for _, rec in due:
            rec["last_call_sent"] = rec["reg_deadline"]
            report.alerted.append(rec["title"])


def _send_alert_leads(leads: list[Event], state: dict, cfg: dict, notifier, report: PollReport,
                      now: datetime, checkpoint) -> None:
    cache = state["cache"].setdefault("googlealerts", {})
    cutoff = (now.date() - timedelta(days=90)).isoformat()
    delivered = {key: seen for key, seen in cache.items() if seen >= cutoff}
    state["cache"]["googlealerts"] = delivered
    max_team = (cfg.get("scoring") or {}).get("my_team_size", 4)
    gigs = state.get("gigs", {}).copy()
    today = now.astimezone(IST).date().isoformat()
    pending = []
    for lead in leads:
        reasons = googlealerts.evidence(lead, max_team)
        if not reasons:
            continue
        if lead.kind in ("volunteer", "job"):
            gigs[lead.native_id] = {
                "title": lead.title[:140], "url": lead.url, "pay": reasons[1],
                "first_seen": gigs.get(lead.native_id, {}).get("first_seen", today),
            }
        if lead.native_id not in delivered:
            pending.append((lead, reasons))
    gigs = st.recent_gigs(gigs, now)
    if gigs != state.get("gigs"):
        state["gigs"] = gigs
        if checkpoint:
            checkpoint()
    if not pending:
        return
    titles = {lead.native_id: lead.title for lead, _ in pending}
    if (cfg.get("alerts") or {}).get("mode") == "quiet":
        delivered.update(dict.fromkeys(titles, now.date().isoformat()))
        return
    for page in messages.alert_leads(pending):
        if not _send(notifier, report, page.text):
            break
        delivered.update(dict.fromkeys(page.keys, now.date().isoformat()))
        report.alerted.extend(titles[key] for key in page.keys)
        if checkpoint:
            checkpoint()


def poll(results: dict, state: dict, cfg: dict, notifier, now: datetime, checkpoint=None, *,
         dry_run: bool = False) -> PollReport:
    report = PollReport(first_run=not state.get("initialized"))
    scorer = Scorer(cfg)
    today = now.astimezone(IST).date().isoformat()
    alerts = cfg.get("alerts") or {}
    quiet = alerts.get("mode") == "quiet"
    max_instant = alerts.get("max_instant_per_run", 8)

    report.usable = health.record(state.setdefault("health", {}), results, now)
    _health(results, state, cfg, notifier, report)
    pending = {q["id"]: q for q in state["queue"]}

    new_high: list[tuple[Event, Verdict, str]] = []
    newly_filling: list[tuple[Event, str]] = []
    original = {e.id: e for name, batch in results.items() if name != "googlealerts" and isinstance(batch, list)
                for e in batch}

    def listings(ev):
        return [original[key] for key in (ev.id, *ev.extra.get("listing_ids", [])) if key in original]

    eligible = {}
    excluded_locations = []
    for ev in original.values():
        if scorer.location_allowed(ev):
            eligible.setdefault(ev.source, []).append(ev)
        else:
            excluded_locations.append(ev)

    eligible_records = set()
    for ev in chain(_merge(eligible, state), excluded_locations):
        fp = st.fingerprint(ev)
        rid = _known(state, ev, fp, scorer)
        rec = state["events"].get(rid)
        if rec is not None:
            missing.restore(rec)
            rec.pop("missing_checked", None)
        v = scorer(ev)
        if not scorer.location_allowed(ev):
            report.scored.append((ev, v))
            if rec is not None and rid not in eligible_records:
                st.refresh(rec, ev, today, seen_at=now)
                rec.pop("office", None)
                rec.pop("pending_correction", None)
                if pending.pop(rid, None):
                    rec["queued"] = False
            continue

        if rid in eligible_records:
            continue
        eligible_records.add(rid)
        for listing in (ev.id, *ev.extra.get("listing_ids", [])):
            if listing != rid and listing in pending:
                pending.setdefault(rid, {**pending.pop(listing), "id": rid})
        expired = _expired(now, ev.end or ev.start, ev.reg_deadline)
        observed = listings(ev)
        if rec and rec["alerted"]:
            if "location" not in rec:
                rec.pop("pending_correction", None)
            corrections.observe(rec, observed)
        cancelled = bool(rec and rec.get("cancelled"))
        if not rec or not rec["alerted"]:
            cancelled = cancelled or observed[0].cancelled
        if cancelled:
            v = Verdict(IGNORE, ["organizer cancelled event"])
            if rec:
                rec["cancelled"] = True
        excluded = v.tier == IGNORE
        if expired and not excluded:
            v = Verdict(IGNORE, ["event ended or registration closed"])
        report.scored.append((ev, v))
        if v.tier == IGNORE:
            withdrawn = pending.pop(rid, None)
            if rec is not None:
                st.refresh(rec, ev, today, seen_at=now)
                if withdrawn:
                    rec["queued"] = False
                if excluded:
                    rec["dropped"] = True
                    rec.pop("office", None)
            continue
        if rec is None:
            rec = state["events"][rid] = st.new_record(ev, today, v, seen_at=now)
            state["fps"][fp] = rid
        else:
            st.refresh(rec, ev, today, v, seen_at=now)
            state["fps"].setdefault(fp, rid)
            rec.pop("dropped", None)
        state.get("past", {}).pop(rid, None)
        if v.office:
            # A venue revealed later can turn a silently handled event into an office visit.
            if quiet and not rec.get("office") and not rec.get("office_alerted"):
                rec["alerted"] = False
            rec["office"] = {"why": v.reasons[0], "where": messages.where(ev), "when_label": messages.when_label(ev)}
        else:
            rec.pop("office", None)

        if v.tier == HIGH and not rec["alerted"]:
            new_high.append((ev, v, rid))
        elif rec["alerted"] and v.filling and not rec["filling_alerted"]:
            newly_filling.append((ev, rid))
        elif v.tier == DIGEST and not rec["queued"] and not rec["alerted"]:
            rec["queued"] = True
            if not quiet:
                pending[rid] = _entry(ev, v, rid)
                report.queued.append(ev.title)
        elif v.tier == DIGEST and rid in pending:
            pending[rid] = _entry(ev, v, rid)

    if not dry_run:
        missing.recheck(state, pending, now)
    for rid in list(pending):
        rec = state["events"].get(rid, {})
        if not scorer.matches_location(**rec.get("location", {})):
            pending.pop(rid)
            if rec:
                rec["queued"] = False
    state["queue"] = list(pending.values())
    new_high.sort(key=lambda x: (x[0].mode == "online", -x[1].score))

    def mark_alerted(ev, verdict, rid, silent=False):
        rec = state["events"][rid]
        rec.update(alerted=True, filling_alerted=verdict.filling)
        corrections.observe(rec, listings(ev))
        pending.pop(rid, None)
        if silent:
            return
        report.alerted.append(ev.title)
        if quiet:
            rec["office_alerted"] = True
            deadline = parse_dt(rec.get("reg_deadline"))
            if deadline and deadline <= now + timedelta(hours=24):
                rec["last_call_sent"] = rec["reg_deadline"]  # This alert already shows the deadline.

    def save_deliveries():
        state["queue"] = list(pending.values())
        if checkpoint:
            checkpoint()

    if quiet:
        visits = [] if report.first_run else [item for item in new_high if item[1].office]
        for item in new_high:
            if item not in visits:
                mark_alerted(*item, silent=True)
        new_high = visits
        state["initialized"] = True
        pending.clear()  # Leave queued flags set, as after a completed digest.
    if (report.first_run and not report.errors and not quiet) or len(new_high) > max_instant:
        by_id = {ev.id: (ev, v, rid) for ev, v, rid in new_high}
        if report.first_run:
            available = (f"{len(new_high)} high-priority events are open right now:" if new_high
                         else "Nothing high-priority is open right now.")
            header = f"📡 <b>Event radar is live.</b> {available}"
        else:
            header = f"🔥 <b>{len(new_high)} new high-priority events</b>"
        pages = messages.bundle([(ev, v) for ev, v, _ in new_high], header)
        for index, page in enumerate(pages):
            if not _send(notifier, report, page.text):
                break
            for key in page.keys:
                mark_alerted(*by_id[key])
            if index == len(pages) - 1:
                state["initialized"] = True
            save_deliveries()
    else:
        for ev, v, rid in new_high:
            if _send(notifier, report, messages.alert(ev, v), event_url(ev.url, ev.source)):
                mark_alerted(ev, v, rid)
                save_deliveries()

    for rec in state["events"].values():
        if not scorer.matches_location(**rec.get("location", {})):
            rec.pop("pending_correction", None)
        if rec.get("pending_correction") and rec.get("alerted"):
            if quiet or _send(notifier, report, messages.correction(rec), event_url(rec["url"], rec["source"])):
                corrections.delivered(rec)
                if not quiet:
                    report.corrected.append(rec["title"])
                    save_deliveries()

    for ev, rid in newly_filling:
        if quiet or _send(notifier, report, messages.filling(ev), event_url(ev.url, ev.source)):
            state["events"][rid]["filling_alerted"] = True
            if not quiet:
                report.filling.append(ev.title)
                save_deliveries()

    state["queue"] = [q for rid, q in pending.items()
                      if not state["events"].get(rid, {}).get("alerted") and not state["events"].get(rid, {}).get("dropped")]
    past_days = (cfg.get("web") or {}).get("past_retention_days", 90)
    _prune(state, now, past_days=past_days)
    leads = results.get("googlealerts")
    if isinstance(leads, list) or state.get("gigs"):
        _send_alert_leads(leads if isinstance(leads, list) else [], state, cfg, notifier, report, now, checkpoint)
    if quiet:
        if not report.first_run:
            _send_last_calls(state["events"], scorer, notifier, report, now)
        if checkpoint:
            checkpoint()
    return report


def _next_open(month: int, day: int, today: date) -> date | None:
    for year in range(today.year, min(today.year + 9, 10000)):
        try:
            opens = date(year, month, day)
        except ValueError:
            if (month, day) != (2, 29):
                return None
            continue
        if opens >= today:
            return opens
    return None


def _due_reminders(cfg: dict, state: dict, today: date, scorer: Scorer) -> tuple[list[tuple[str, dict, date, int]], dict[str, list[str]]]:
    due, keys = [], {}
    for p in cfg.get("annual_programs") or []:
        if not scorer.matches_location(city=p.get("city", ""), venue=p.get("venue", ""), mode=p.get("mode", "offline")):
            continue
        try:
            mm, dd = (int(x) for x in str(p["opens"]).split("-"))
            name = p["name"]
        except (KeyError, TypeError, ValueError):
            continue
        opens = _next_open(mm, dd, today)
        if opens is None:
            continue
        days = (opens - today).days
        pending = [f"{name}|{opens.year}|{t}" for t in (14, 3) if days <= t]
        pending = [k for k in pending if k not in state["reminders"]]
        if pending:
            key = f"reminder:{name}|{opens.isoformat()}"
            due.append((key, p, opens, days))
            keys[key] = pending
    return due, keys


def _upcoming_offices(events: dict, now: datetime) -> list[dict]:
    """Office-visit events already alerted that haven't started yet, soonest first, for the top of every digest."""
    out = []
    for rid, rec in events.items():
        when = parse_dt(rec.get("start") or rec.get("end"))
        if not rec.get("dropped") and rec.get("office") and rec.get("alerted") and (when is None or when > now):
            out.append({"id": rid, "title": rec["title"], "url": rec["url"], "source": rec["source"], "when": to_iso(when),
                        **rec["office"]})
    return sorted(out, key=lambda o: parse_dt(o["when"]) or datetime.max.replace(tzinfo=IST))


def _prune_reminders(state: dict, today) -> None:
    state["reminders"] = {k: v for k, v in state["reminders"].items()
                          if len(parts := k.rsplit("|", 2)) == 3 and parts[1] >= f"{today.year:04}"}


def digest(state: dict, cfg: dict, notifier, now: datetime, checkpoint=None) -> list[str]:
    """Send the daily digest. Returns the messages sent (empty when there was nothing to say)."""
    scorer = Scorer(cfg)
    today = now.astimezone(IST).date()
    day = today.isoformat()
    reminders, keys = _due_reminders(cfg, state, today, scorer)
    if (cfg.get("alerts") or {}).get("mode") == "quiet":
        state["queue"] = []
        state["last_digest_day"] = day
        for pending in keys.values():
            state["reminders"].update(dict.fromkeys(pending, day))
        _prune_reminders(state, today)
        if checkpoint:
            checkpoint()
        return []
    eligible_events = {rid: rec for rid, rec in state["events"].items()
                    if scorer.matches_location(**rec.get("location", {}))}
    window = timedelta(hours=(cfg.get("scoring") or {}).get("closing_soon_hours", 72))
    queue = {}
    for q in state["queue"]:
        rec = state["events"].get(q["id"], {})
        if q["id"] not in eligible_events:
            if rec:
                rec["queued"] = False
            continue
        if rec.get("dropped") or rec.get("alerted"):
            continue
        when = parse_dt(rec.get("end") or rec.get("start") or q.get("when"))
        deadline = parse_dt(rec.get("reg_deadline", q.get("reg_deadline")))
        if not _expired(now, when, deadline):
            queue[q["id"]] = q
        elif rec:
            rec["queued"] = False
    state["queue"] = list(queue.values())
    delivery = state.get("digest_delivery", {})
    delivered = set(delivery.get("keys", [])) if delivery.get("day") == day else set()
    closing = [
        {"id": rid, "title": r["title"], "url": r["url"], "source": r["source"], "reg_deadline": r["reg_deadline"]}
        for rid, r in eligible_events.items()
        if "closing:" + rid not in delivered and (r.get("alerted") or r.get("queued")) and not r.get("dropped")
        and not _expired(now, parse_dt(r.get("end") or r.get("start")))
        and (deadline := parse_dt(r.get("reg_deadline"))) is not None and now < deadline <= now + window
    ]
    offices = [o for o in _upcoming_offices(eligible_events, now) if "office:" + o["id"] not in delivered]
    if not (queue or closing or reminders or offices):
        return []
    sent = []
    pages = messages.digest(list(queue.values()), closing, reminders, now.astimezone(IST), offices)
    for index, page in enumerate(pages):
        notifier.send(page.text)
        sent.append(page.text)
        for key in page.keys:
            if key.startswith("queue:"):
                queue.pop(key.removeprefix("queue:"), None)
            elif key in keys:
                state["reminders"].update(dict.fromkeys(keys[key], day))
            else:
                delivered.add(key)
        state["queue"] = list(queue.values())
        state["digest_delivery"] = {"day": day, "keys": sorted(delivered)} if delivered else {}
        if index == len(pages) - 1:
            state["last_digest_day"] = day
        if checkpoint:
            checkpoint()
    _prune_reminders(state, today)
    return sent
