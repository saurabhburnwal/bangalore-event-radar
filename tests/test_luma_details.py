import json

import pytest

from conftest import text
from radar import state
from radar.food import food_drink
from radar.http import SourceError
from radar.sources import luma

PAGE = text("luma_detail.html")


def detail(message):
    return luma.parse_detail(PAGE.replace('"Train a policy with PPO. Tickets cost ₹499."', json.dumps(message)), 80)


def test_detail_blocks_and_inline_text():
    assert luma.parse_detail(PAGE, 80) == {
        "text": "Robot relay\nTrain a policy with PPO.\nTickets cost ₹499.\nVenue: Example Labs campus\nWe provide lunch and chai.",
        "fee": "₹499", "fee_note": "Tickets cost ₹499.",
        "prize_inr": 0,
        "ppi": False,
    }


@pytest.mark.parametrize("data", [{}, {"description_mirror": None}, {"description_mirror": {"type": "doc"}}])
def test_missing_description(data):
    payload = {"props": {"pageProps": {"initialData": {"data": data}}}}
    page = f'<script id="__NEXT_DATA__">{json.dumps(payload)}</script>'
    assert luma.parse_detail(page, 80) == {"text": "", "prize_inr": 0, "ppi": False}


def test_excerpt_keeps_late_food_and_offers_over_filler():
    intro = "Watch the robots race. " * 120
    keywords = "Office tour for finalists.\n" * 60
    result = detail(intro + keywords + "Prizes worth $5,000. Internship opportunities!")
    excerpt = result["text"]
    assert len(excerpt) <= 2000
    assert "Office tour" in excerpt and "Prizes worth $5,000." in excerpt
    assert "Internship opportunities!" in excerpt and result["ppi"]
    assert "We provide lunch and chai." in excerpt and food_drink(excerpt) == "both"
    assert result["prize_inr"] == 400_000


@pytest.mark.parametrize("message, expected", [
    ("₹50,000 prize pool", 50_000),
    ("Prize pool of Rs. 1 lakh", 100_000),
    ("$2k in prizes", 160_000),
    ("Prizes worth USD 2.5k", 200_000),
    ("Cash prize: INR 10,000", 10_000),
    ("Tickets cost ₹499 and the prize pool is ₹1,00,000.", 100_000),
    ("Entry fee ₹500. Exciting prizes!", 0),
    ("Tickets cost ₹500 and prizes await.", 0),
    ("Prizes include $20k in funding", 0),
    ("Prize pool: $20k in seed funding", 0),
    ("Prize pool. ₹500 tickets.", 0),
])
def test_prize(message, expected):
    assert detail(message)["prize_inr"] == expected


@pytest.mark.parametrize("message, expected", [
    ("Study PPO in reinforcement learning", False),
    ("How to find an internship", False),
    ("No internship offers", False),
    ("PPO opportunities are not available", False),
    ("PPO opportunity", True),
    ("Pre-placement interviews", True),
    ("Internship offers", True),
])
def test_offers(message, expected):
    assert detail(message)["ppi"] is expected


class Feed:
    def __init__(self):
        self.reads = []
        self.pages = {}

    def json(self, url):
        if "calendar" in url:
            raise SourceError("unavailable")
        return {"entries": [{"event": {"api_id": f"id{i}", "name": "Relay", "url": str(i),
                                       "start_at": f"2027-01-0{i}T12:00:00Z"}} for i in (5, 4, 1, 3, 1, 2)]}

    def text(self, url):
        slug = url.rsplit("/", 1)[1]
        self.reads.append(slug)
        page = self.pages.get(slug, PAGE)
        if isinstance(page, Exception):
            raise page
        return page


def test_fetch_soonest_first_and_reuses_cache(monkeypatch):
    monkeypatch.setattr("radar.sources.details.time.time", lambda: 100)
    http = Feed()
    http.pages["1"] = PAGE.replace("Train a policy with PPO.", "PPO offers. $2k in prizes.")
    cache = {"gone": {}}
    cfg = {"details": True, "detail_reads_per_poll": 2, "usd_inr": 80}
    batch = luma.fetch(http, cfg, cache)
    assert len(batch) == 5 and http.reads == ["1", "2"]
    assert set(cache) == {"id1", "id2"}
    assert 100 + 86400 <= cache["id1"]["expires"] <= 100 + 108000
    assert cache["id1"]["expires"] != cache["id2"]["expires"]
    batch = luma.fetch(http, cfg, cache)
    assert http.reads == ["1", "2", "3", "4"]
    first = next(ev for ev in batch if ev.native_id == "id1")
    assert first.prize_inr == 160_000 and first.ppi and not first.description
    assert food_drink(first.detail_text) == "both"
    cache["id4"]["expires"] = 0
    batch = luma.fetch(http, dict(cfg, detail_reads_per_poll=0, calendars=["missing"]), cache)
    assert batch.failures and len(http.reads) == 4
    assert next(ev for ev in batch if ev.native_id == "id4").detail_text


def test_detail_failures_keep_stale_cache_and_stop_after_three():
    http = Feed()
    cache = {}
    luma.fetch(http, {"details": True}, cache)
    for entry in cache.values():
        entry["expires"] = 0
    http.reads.clear()
    http.pages = {"1": SourceError("timeout"), "2": "invalid", "3": RuntimeError("failed")}
    batch = luma.fetch(http, {"details": True}, cache)
    assert http.reads == ["1", "2", "3"]
    assert not batch.failures and all(ev.detail_text for ev in batch)
    cache["unlisted"] = {}
    batch = luma.fetch(http, {"details": True, "calendars": ["missing"]}, cache)
    assert batch.failures and "unlisted" in cache


def test_success_resets_failure_streak():
    http = Feed()
    http.pages = {"1": "invalid", "2": "invalid", "4": "invalid"}
    batch = luma.fetch(http, {"details": True}, {})
    assert http.reads == ["1", "2", "3", "4", "5"]
    assert not batch.failures and sum(bool(ev.detail_text) for ev in batch) == 2


def test_pages_that_keep_failing_do_not_block_the_others():
    http = Feed()
    http.pages = {slug: SourceError("HTTP 404") for slug in "123"}
    cache = {}
    luma.fetch(http, {"details": True}, cache)
    assert http.reads == ["1", "2", "3"]
    batch = luma.fetch(http, {"details": True}, cache)
    assert http.reads == ["1", "2", "3", "4", "5"]
    assert sum(bool(ev.detail_text) for ev in batch) == 2


def test_detail_text_tags_the_record_without_becoming_the_description():
    batch = luma.fetch(Feed(), {"details": True, "detail_reads_per_poll": 1}, {})
    ev = batch[-1] if batch[-1].detail_text else next(e for e in batch if e.detail_text)
    rec = state.new_record(ev, "2027-01-01")
    assert not ev.description and rec["food_drink"] == "both" and rec["summary"].startswith("Robot relay")
