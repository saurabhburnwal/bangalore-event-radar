"""Tests for topic tagging, past-event retention, static catalog export, and web bundle build."""
import json
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

from radar import __main__ as cli
from radar import runner, state as st, web
from radar.models import Event
from radar.score import Scorer

NOW = datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc)


class Spy:
    def __init__(self):
        self.sent = []

    def send(self, text, button_url=None, button_text="Register →"):
        self.sent.append(text)


def test_topic_extraction_from_themes_and_text(cfg):
    scorer = Scorer(cfg)
    ev = Event(
        source="devpost",
        native_id="1",
        title="Bengaluru MCP Agent Buildathon",
        url="https://x.devpost.com/",
        start=NOW + timedelta(days=3),
        city="Bengaluru",
        mode="offline",
        description="Build cybersecurity and agentic workflows with Kubernetes.",
        kind="hackathon",
        tech_source=True,
        extra={"themes": ["Machine Learning/AI", "Open Ended"]},
    )
    verdict = scorer(ev)
    assert "AI & Agents" in verdict.topics
    assert "Cybersecurity" in verdict.topics
    assert "Cloud & DevOps" in verdict.topics


def test_past_events_archive_and_prune(cfg):
    state = st.empty()
    runner.poll({}, state, cfg, Spy(), NOW)
    ev = Event(
        source="gdg",
        native_id="devfest-past",
        title="DevFest Bengaluru 2026",
        url="https://gdg.community.dev/e/devfest/",
        start=NOW + timedelta(days=2),
        end=NOW + timedelta(days=2, hours=6),
        city="Bengaluru",
        venue="Google Ananta",
        tech_source=True,
    )
    runner.poll({"gdg": [ev]}, state, cfg, Spy(), NOW)
    assert "gdg:devfest-past" in state["events"]

    # After 10 days, event leaves events[] and moves into past[]
    runner.poll({}, state, cfg, Spy(), NOW + timedelta(days=10))
    assert "gdg:devfest-past" not in state["events"]
    assert "gdg:devfest-past" in state["past"]

    # After >90 days, event is pruned from past[] too
    runner.poll({}, state, cfg, Spy(), NOW + timedelta(days=100))
    assert "gdg:devfest-past" not in state["past"]


def test_build_catalog_handles_legacy_and_enriched_records(cfg):
    state = st.empty()
    state["events"] = {
        "devfolio:legacy": {
            "title": "Legacy AI Hackathon",
            "url": "https://legacy.devfolio.co/",
            "source": "devfolio",
            "start": (NOW + timedelta(days=2)).isoformat(),
            "end": (NOW + timedelta(days=3)).isoformat(),
            "location": {"city": "Bengaluru", "venue": "Indiranagar", "mode": "offline"},
            "listing_ids": ["devfolio:legacy"],
            "alerted": True,
        },
        "meetup:dropped": {
            "title": "Yoga in Cubbon Park",
            "url": "https://meetup.com/yoga",
            "source": "meetup",
            "location": {"city": "Bengaluru", "venue": "Cubbon Park", "mode": "offline"},
            "dropped": True,
        },
    }
    state["past"] = {
        "gdg:old": {
            "title": "Old Cloud Meetup",
            "url": "https://gdg.community.dev/old",
            "source": "gdg",
            "start": (NOW - timedelta(days=15)).isoformat(),
            "end": (NOW - timedelta(days=15)).isoformat(),
            "location": {"city": "Bengaluru", "venue": "Koramangala", "mode": "offline"},
            "category": "Big-tech & networking",
            "topics": ["Cloud & DevOps"],
        }
    }
    catalog = web.build_catalog(state, cfg, NOW)
    ids = {e["id"] for e in catalog["events"]}
    assert "devfolio:legacy" in ids
    assert "gdg:old" in ids
    assert "meetup:dropped" not in ids
    legacy = next(e for e in catalog["events"] if e["id"] == "devfolio:legacy")
    assert legacy["kind"] == "hackathon"
    assert "AI & Agents" in legacy["topics"]
    assert catalog["stats"]["active_events"] == 1
    assert catalog["stats"]["hackathons"] == 1


def test_cli_web_builds_static_bundle(tmp_path):
    state_path = tmp_path / "seen.json"
    out_dir = tmp_path / "_site"
    state = st.empty()
    state["events"] = {
        "luma:e1": {
            "title": "Bengaluru AI Agents Hack",
            "url": "https://luma.com/e1",
            "source": "luma",
            "start": (NOW + timedelta(days=1)).isoformat(),
            "location": {"city": "Bengaluru", "venue": "HSR Layout", "mode": "offline"},
            "kind": "hackathon",
            "topics": ["AI & Agents"],
            "prize_inr": 50000,
        }
    }
    st.save(state_path, state)
    rc = cli.main(["--state", str(state_path), "web", "--out", str(out_dir)])
    assert rc == 0
    for name in ("index.html", "feed.xml", "data/catalog.json", "data/status.json"):
        assert (out_dir / name).exists()
    assets = list((out_dir / "assets").glob("*"))
    assert any(p.suffix == ".js" for p in assets) and any(p.suffix == ".css" for p in assets)
    catalog = json.loads((out_dir / "data/catalog.json").read_text(encoding="utf-8"))
    assert len(catalog["events"]) == 1
    assert catalog["events"][0]["area"] == "HSR Layout"
    assert (tmp_path / "catalog.json").exists()
    rss = ET.fromstring((out_dir / "feed.xml").read_text(encoding="utf-8"))
    assert rss.tag == "rss" and rss.find("./channel/item/title").text == "Bengaluru AI Agents Hack"


def test_build_catalog_strips_college_tags_and_backfills_cache(cfg):
    state = st.empty()
    state["cache"] = {
        "devfolio": {
            "legacy": {"prize_inr": 250000, "team_min": 2, "team_max": 4, "desc": "Build AI tools at Indiranagar."}
        },
        "unstop": {
            "99": {"rounds": "Online Quiz → Offline Finale"}
        },
    }
    state["events"] = {
        "devfolio:legacy": {
            "title": "Open Campus Hack",
            "url": "https://legacy.devfolio.co/",
            "source": "devfolio",
            "start": (NOW + timedelta(days=2)).isoformat(),
            "location": {"city": "Bengaluru", "venue": "Indiranagar", "mode": "offline"},
            "listing_ids": ["devfolio:legacy", "unstop:99"],
            "reasons": ["tech event in Bangalore", "at your college"],
        },
        "meetup:private": {
            "title": "Private College Only Hack",
            "url": "https://meetup.com/private",
            "source": "meetup",
            "start": (NOW + timedelta(days=3)).isoformat(),
            "location": {"city": "Bengaluru", "venue": "Campus", "mode": "offline"},
            "reasons": ["open to your college only"],
        },
    }
    catalog = web.build_catalog(state, cfg, NOW)
    assert [e["id"] for e in catalog["events"]] == ["devfolio:legacy"]
    ev = catalog["events"][0]
    assert ev["reasons"] == ["tech event in Bangalore"]
    assert ev["prize_inr"] == 250000
    assert ev["team_min"] == 2 and ev["team_max"] == 4
    assert ev["rounds"] == "Online Quiz → Offline Finale"
    assert "Build AI tools" in ev["summary"]
    assert ev["area"] == "Indiranagar"
    assert "Indiranagar" in catalog["areas"]
