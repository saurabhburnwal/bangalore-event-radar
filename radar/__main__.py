"""Command line: python -m radar {setup,run,digest,test-notify,telegram-chat-id} [--dry-run]"""
from __future__ import annotations

import argparse
import getpass
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import config, health, jobs, messages, runner, sources, web
from . import state as st
from .models import Event
from .notify import Console, Telegram
from .score import HIGH, Verdict
from .util import IST, parse_dt


def telegram() -> Telegram:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        sys.exit("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set (or use --dry-run).")
    return Telegram(token, chat)


def print_scored(results: dict, scored: list[tuple[Event, Verdict]], verbose: bool) -> None:
    print("Sources:")
    for name, res in results.items():
        status, detail = health.source_status(name, res)
        count = 0 if isinstance(res, Exception) else len(res)
        print(f"  {name:11} {status:8} {count:3} events  {detail}")
    tiers = Counter(v.tier for _, v in scored)
    print(f"\nScored {len(scored)} unique events: {tiers.get('HIGH', 0)} instant, "
          f"{tiers.get('DIGEST', 0)} digest, {tiers.get('IGNORE', 0)} ignored\n")
    for tier in ("HIGH", "DIGEST") + (("IGNORE",) if verbose else ()):
        rows = sorted([x for x in scored if x[1].tier == tier], key=lambda x: -x[1].score)
        if rows:
            print(f"── {tier} ──")
        for ev, v in rows:
            when = ev.when.strftime("%d %b") if ev.when else "      "
            mark = "🏢" if v.office else "  "
            print(f"  {when} {mark} [{ev.source:10}] {ev.title[:60]:60}  {'; '.join(v.reasons)}")
        if rows:
            print()


def cmd_run(args) -> int:
    cfg = config.load(args.config)
    state = st.load(args.state)
    notifier = Console() if args.dry_run else telegram()
    trigger = getattr(args, "trigger", None)
    now = datetime.now(timezone.utc)
    telemetry = state.setdefault("health", {})
    if trigger and "last_digest_day" not in state:
        legacy = parse_dt(os.environ.get("RADAR_PREVIOUS_DIGEST"))
        state["last_digest_day"] = legacy.astimezone(IST).date().isoformat() if legacy else None

    def checkpoint() -> None:
        if not args.dry_run:
            st.save(args.state, state)

    errors = []
    usable = not health.poll_due(telemetry, now)
    poll_due = trigger != "digest" or not usable
    if poll_due:
        results = sources.collect(cfg, state["cache"])
        now = datetime.now(timezone.utc)
        report = runner.poll(results, state, cfg, notifier, now, checkpoint, dry_run=args.dry_run)
        errors.extend(report.errors)
        usable = report.usable
        if args.dry_run:
            print_scored(results, report.scored, args.verbose)
        print(f"alerted={len(report.alerted)} corrected={len(report.corrected)} filling={len(report.filling)} queued={len(report.queued)}")

    else:
        print("Latest usable poll is under 60 minutes old.")

    local = now.astimezone(IST)
    if trigger and local.hour >= 9 and state.get("last_digest_day") != local.date().isoformat():
        try:
            sent = runner.digest(state, cfg, notifier, now, checkpoint)
            if sent or usable:
                state["last_digest_day"] = local.date().isoformat()
            print(f"digest_pages={len(sent)}")
        except RuntimeError as exc:
            errors.append(str(exc))
    elif trigger:
        print("Daily digest already completed." if state.get("last_digest_day") == local.date().isoformat()
              else "Daily digest is due at 09:00 IST.")
    checkpoint()
    if args.dry_run:
        print("Dry run complete. State was not written.")
    print(f"errors={len(errors)}")
    if not args.dry_run and trigger:
        st.save(args.state.with_name("status.json"), telemetry)
    if not args.dry_run:
        catalog_path = args.state.with_name("catalog.json")
        web.write_catalog(catalog_path, state, cfg)
        # Events and delivery checkpoints are already published if the jobs budget runs out.
        if poll_due and cfg.get("jobs"):
            try:
                if jobs.refresh(state, cfg, datetime.now(timezone.utc)):
                    checkpoint()
                    web.write_catalog(catalog_path, state, cfg)
            except Exception as exc:
                print(f"jobs refresh failed: {type(exc).__name__}", file=sys.stderr)
    for error in errors:
        print("error:", error, file=sys.stderr)
    return int(bool(errors))


def cmd_digest(args) -> int:
    cfg = config.load(args.config)
    state = st.load(args.state)
    notifier = Console() if args.dry_run else telegram()
    now = datetime.now(timezone.utc)

    def checkpoint() -> None:
        if not args.dry_run:
            st.save(args.state, state)

    try:
        sent = runner.digest(state, cfg, notifier, now, checkpoint)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if sent or not health.poll_due(state.get("health", {}), now):
        state["last_digest_day"] = now.astimezone(IST).date().isoformat()
    if not sent:
        print("Nothing to send today.")
    checkpoint()
    return 0


def cmd_test_notify(args) -> int:
    ev = Event(source="gdg", native_id="test", title="Sample: GSoC Meetup @Google Ananta",
               url="https://gdg.community.dev/gdg-bangalore/", start=datetime.now(timezone.utc),
               city="Bengaluru", venue="Google Ananta", host="GDG Bangalore")
    v = Verdict(HIGH, ["at Google office", "filling fast (18 spots left)"], office="Google")
    text = "🧪 <i>Test alert from your event radar</i>\n\n" + messages.alert(ev, v)
    (Console() if args.dry_run else telegram()).send(text, ev.url)
    print("Sent." if not args.dry_run else "")
    return 0


def cmd_chat_id(args) -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Set TELEGRAM_BOT_TOKEN first.")
    chats = {}
    for u in Telegram(token, "").updates():
        msg = u.get("message") or u.get("my_chat_member") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            chats[chat["id"]] = chat.get("username") or chat.get("title") or chat.get("first_name") or ""
    if not chats:
        print("No messages yet. Open your bot in Telegram, press Start (or send it any message), then run this again.")
        return 1
    for cid, name in chats.items():
        print(f"chat id: {cid}   ({name})")
    return 0


def cmd_setup(args) -> int:
    """Connect Telegram: ask for the bot token (hidden), find your chat, store both as GitHub repo secrets."""
    if not shutil.which("gh"):
        sys.exit("This needs the GitHub CLI (gh), logged in.")
    token = getpass.getpass("Paste the bot token from @BotFather (input is hidden): ").strip()
    if not re.fullmatch(r"\d+:[\w-]{30,}", token):
        sys.exit("That doesn't look like a bot token (it looks like 123456789:AAH...). Nothing was saved.")
    bot = Telegram(token, "")
    try:
        me = bot._call("getMe", {})["result"]
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Telegram rejected the token ({e}). Nothing was saved.")
    print(f"\nBot found: @{me['username']}")
    code = secrets.token_urlsafe(12)
    print(f"Open https://t.me/{me['username']} in Telegram and send this pairing code in a private message:")
    print(code)
    print("Waiting for your pairing code", end="", flush=True)
    chat = None
    offset = None
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        for update in bot.updates(offset):
            offset = update["update_id"] + 1
            message = update.get("message") or {}
            c = message.get("chat") or {}
            if c.get("type") == "private" and c.get("id") and message.get("text") == code:
                chat = c
                break
        if chat:
            break
        print(".", end="", flush=True)
        time.sleep(2)
    print()
    if not chat:
        sys.exit("No matching pairing code arrived. Run setup again and send the new code to your bot.")
    print("Private chat verified.")
    for name, value in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", str(chat["id"]))):
        r = subprocess.run(["gh", "secret", "set", name], input=value, text=True,
                           capture_output=True, cwd=config.ROOT)
        if r.returncode:
            sys.exit(f"Couldn't save {name} as a repo secret: {r.stderr.strip()}")
    print("Saved TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID as GitHub repo secrets.")
    Telegram(token, str(chat["id"])).send("✅ <b>Event radar connected.</b> Alerts will arrive in this chat.")
    print("Sent a confirmation message to your Telegram. Done!")
    return 0


def cmd_web(args) -> int:
    cfg = config.load(args.config)
    state = st.load(args.state)
    web.write_catalog(args.state.with_name("catalog.json"), state, cfg)
    out = web.build_site(args.out, state, cfg)
    print(f"Built web bundle in {out}")
    if args.serve:
        web.serve_site(out, args.port)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="radar", description="Bangalore tech-event radar")
    p.add_argument("--config", default=config.DEFAULT_CONFIG)
    p.add_argument("--state", default=config.DEFAULT_STATE, type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="connect Telegram and store the secrets in the GitHub repo")
    r = sub.add_parser("run", help="check every source; alert on new high-priority events")
    r.add_argument("--dry-run", action="store_true", help="print instead of sending; don't write state")
    r.add_argument("-v", "--verbose", action="store_true", help="with --dry-run, also list ignored events")
    cycle = sub.add_parser("cycle", help="run a scheduled check and catch up overdue work")
    cycle.add_argument("trigger", choices=("poll", "digest"))
    cycle.add_argument("--dry-run", action="store_true")
    cycle.add_argument("-v", "--verbose", action="store_true")
    d = sub.add_parser("digest", help="send the daily digest")
    d.add_argument("--dry-run", action="store_true")
    t = sub.add_parser("test-notify", help="send a sample alert to Telegram")
    t.add_argument("--dry-run", action="store_true")
    sub.add_parser("telegram-chat-id", help="print the chat id of whoever messaged your bot")
    w = sub.add_parser("web", help="build the discovery website from state (and optionally serve locally)")
    w.add_argument("--out", default=config.ROOT / "_site", type=Path, help="output directory for static site")
    w.add_argument("--serve", action="store_true", help="start a local preview HTTP server")
    w.add_argument("--port", default=8080, type=int, help="port for --serve")
    args = p.parse_args(argv)
    return {"setup": cmd_setup, "run": cmd_run, "cycle": cmd_run, "digest": cmd_digest, "test-notify": cmd_test_notify,
            "telegram-chat-id": cmd_chat_id, "web": cmd_web}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
