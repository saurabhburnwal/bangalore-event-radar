from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock, call

import pytest

from radar import missing, runner, state
from radar.http import Http, SourceError
from radar.models import Event
from radar.sources import unstop
from radar.sources.batch import ListingBatch

NOW = datetime(2026, 11, 11, 6, tzinfo=timezone.utc)
EVENT = Event("meetup", "1", "Rust Systems Night", "https://meetup.com/rust/events/1",
              start=NOW + timedelta(days=10), city="Bengaluru", tech_source=True)
OTHER = Event("meetup", "2", "Other", "https://meetup.com/rust/events/2", city="Delhi")


@pytest.fixture
def http(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(missing, "Http", Mock(return_value=session))
    return session.__enter__.return_value


@pytest.mark.parametrize("status", [404, 410, 429, 503])
def test_http_error_retains_status(monkeypatch, status):
    response = MagicMock()
    response.__enter__.return_value = Mock(is_redirect=False, status_code=status)
    with Http("meetup", retries=0) as client:
        monkeypatch.setattr(client.s, "get", Mock(return_value=response))
        with pytest.raises(SourceError) as err:
            client.text(EVENT.url)
    assert err.value.status_code == status


@pytest.mark.parametrize("source", ["luma", "meetup", "devfolio"])
@pytest.mark.parametrize("reply, expected", [
    (SourceError("missing", 404), True), (SourceError("gone", 410), True),
    ("<title>Event</title>", False), ("<script src=recaptcha></script>", False),
    (SourceError("HTTP 404"), None), (SourceError("blocked", 403), None),
    (SourceError("limited", 429), None), (SourceError("down", 503), None),
    (TimeoutError(), None), (ConnectionError(), None),
])
def test_page(http, source, reply, expected):
    http.text.side_effect = [reply]
    assert missing.check(f"{source}:1", {"source": source, "url": EVENT.url}) is expected
    http.text.assert_called_once_with(EVENT.url)


@pytest.mark.parametrize("reply, expected", [
    ({"data": {"competition": None, "status_code": 404}}, True),
    ({"data": {"competition": {}}}, False),
    ({"data": {"competition": None}}, None), ({"data": {"status_code": 404}}, None),
    (SourceError("missing", 404), None),
])
def test_unstop_uses_native_listing_id(http, reply, expected):
    http.json.side_effect = [reply]
    rec = {"source": "unstop", "listing_ids": ["luma:10", "unstop:42"]}
    assert missing.check("luma:10", rec) is expected
    http.json.assert_called_once_with(unstop.DETAIL.format(id="42"))


DEVPOST = {"source": "devpost", "title": "Hack: A+B_2", "url": "https://hack-blr.devpost.com/"}
MISS = {"hackathons": [{"url": "https://other.devpost.com"}]}
EMPTY = {"hackathons": []}


def test_devpost_three_queries_and_page_limit(http):
    http.json.side_effect = [MISS, MISS, MISS, EMPTY, MISS, EMPTY]
    assert missing.check("devpost:1", DEVPOST) is True
    assert http.json.call_args_list == [
        call(f"https://devpost.com/api/hackathons?search={query}&page={page}")
        for query, pages in [("Hack%3A+A%2BB_2", 3), ("Hack+A+B+2", 1), ("hack-blr", 2)]
        for page in range(1, pages + 1)
    ]
    http.text.assert_not_called()


@pytest.mark.parametrize("reply, expected", [
    ({"hackathons": [{"url": "https://hack-blr.devpost.com"}]}, False),
    ({"hackathons": [{}]}, None), ({"hackathons": {}}, None), ({}, None), (TimeoutError(), None),
])
def test_devpost_later_match_or_inconclusive(http, reply, expected):
    http.json.side_effect = [EMPTY, EMPTY, MISS, reply]
    assert missing.check("devpost:1", DEVPOST) is expected
    assert http.json.call_count == 4


@pytest.fixture
def saved():
    saved = state.empty()
    saved["initialized"] = True
    rec = state.new_record(EVENT, "2026-11-09")
    rec["queued"] = True
    saved["events"][EVENT.id] = rec
    saved["queue"] = [{"id": EVENT.id}]
    return saved


def test_two_checks_then_daily_restore(cfg, http, saved):
    rec = saved["events"][EVENT.id]
    notifier = Mock()
    http.text.side_effect = [SourceError("gone", 404), TimeoutError(), SourceError("gone", 410), "back"]

    def poll(hours):
        report = runner.poll({"meetup": [OTHER]}, saved, cfg, notifier, NOW + timedelta(hours=hours))
        assert not report.errors and report.usable
        assert saved["health"]["sources"]["meetup"]["outcome"] == "complete"
        assert saved["sources"]["meetup"]["fails"] == 0
        notifier.send.assert_not_called()

    poll(0)
    poll(5.99)
    assert http.text.call_count == 1 and rec["missing_count"] == 1
    poll(6)
    poll(11)
    assert http.text.call_count == 2 and rec["missing_count"] == 1
    assert rec["queued"] and saved["queue"] and not rec.get("dropped")
    poll(12)
    assert rec["gone"] and rec["dropped"] and not rec["queued"] and not saved["queue"]
    poll(35)
    assert http.text.call_count == 3
    poll(36)
    assert not {"gone", "dropped", "missing_count"}.intersection(rec)
    poll(37)
    assert http.text.call_count == 4


def test_success_resets_count_and_listing_resets_everything(cfg, http, saved):
    rec = saved["events"][EVENT.id]
    http.text.side_effect = [SourceError("gone", 404), "live", SourceError("gone", 404), SourceError("gone", 404)]
    for hours in (0, 6, 12):
        runner.poll({"meetup": [OTHER]}, saved, cfg, Mock(), NOW + timedelta(hours=hours))
    assert rec["missing_count"] == 1 and not rec.get("dropped")
    runner.poll({"meetup": [OTHER]}, saved, cfg, Mock(), NOW + timedelta(hours=18))
    assert rec["gone"]
    runner.poll({"meetup": [EVENT]}, saved, cfg, Mock(), NOW + timedelta(hours=19))
    assert not {"missing_checked", "missing_count", "gone", "dropped"}.intersection(rec)
    assert rec["queued"] and saved["queue"][0]["id"] == EVENT.id


def test_skips_incomplete_sources_and_dry_runs(cfg, http, saved):
    partial = ListingBatch()
    partial.append(OTHER)
    partial.failures.append("page 2 failed")
    for result in (partial, TimeoutError(), []):
        runner.poll({"meetup": result}, saved, cfg, Mock(), NOW)
    runner.poll({"meetup": [OTHER]}, saved, cfg, Mock(), NOW, dry_run=True)
    http.text.assert_not_called()
    assert "missing_checked" not in saved["events"][EVENT.id]


def test_candidates_and_order(cfg, http, saved):
    events = saved["events"]
    for i, flags in enumerate([
        {"cancelled": True}, {"dropped": True}, {"last_seen": "2026-11-10"},
        {"end": NOW.isoformat()}, {"source": "gdg"}, {"source": "luma"},
        *({"missing_checked": (NOW - timedelta(hours=h)).isoformat()} for h in (6, 7, 8, 9, 10)),
        {},
    ]):
        events[f"meetup:other{i}"] = dict(events[EVENT.id], url=f"https://meetup.com/{i}", **flags)
    http.text.return_value = "live"
    runner.poll({"meetup": [OTHER], "gdg": []}, saved, cfg, Mock(), NOW)
    assert http.text.call_args_list == [call(EVENT.url)] + [call(f"https://meetup.com/{i}") for i in (11, 10, 9, 8)]


def test_devpost_match_by_id_after_the_address_changes(http):
    http.json.side_effect = [{"hackathons": [{"id": 7, "url": "https://renamed.devpost.com/"}]}]
    assert missing.check("devpost:7", {**DEVPOST, "listing_ids": ["devpost:7"]}) is False
