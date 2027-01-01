"""Public board sweeps, using only in-memory responses and saved job state."""
import json
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from radar import jobs, state
from radar.http import Http, SourceError

NOW = datetime(2027, 1, 1, 6, tzinfo=timezone.utc)
POLL = timedelta(minutes=10)
HOUR = timedelta(hours=1)
ALPHA, BETA = (jobs.BOARDS["greenhouse"].format(board=name) for name in ("alpha", "beta"))
GAMMA = jobs.BOARDS["ashby"].format(board="gamma")
DETAIL = ALPHA + "/1?pay_transparency=true"


@pytest.fixture
def sweep(cfg, monkeypatch):
    boards = {"greenhouse": ["alpha", "beta"], "ashby": ["gamma"]}
    settings = {**cfg, "jobs": {"boards": boards}}
    saved = state.empty()
    calls = []
    pages = {
        ALPHA: {"jobs": [{"id": 1, "title": "Software Engineer I", "location": {"name": "Bengaluru"},
                          "absolute_url": "https://example.org/alpha", "updated_at": "v1"}]},
        BETA: {"jobs": []},
        DETAIL: {"content": "Build APIs."},
        GAMMA: {"jobs": [{"id": "g", "title": "Python Intern", "location": "Bangalore",
                          "jobUrl": "https://example.org/gamma", "descriptionPlain": "Write Python."}]},
    }

    def read(http, url):
        calls.append(url)
        if http.source == "unstop":
            return {"data": {"last_page": 1, "data": []}}
        if url not in pages:
            pytest.fail(f"Unexpected listing request {url}")
        value = pages[url]
        return value() if callable(value) else value

    monkeypatch.setattr(Http, "json", read)

    def poll(at=NOW):
        calls.clear()
        saved["jobs"] = json.loads(json.dumps(saved["jobs"]))
        jobs.refresh(saved, settings, at)
        return {row["id"] for row in jobs.catalog(saved["jobs"], at)}

    return poll, pages, calls, saved, boards


def test_board_cap_resumes_fifo_and_only_publishes_completed_details(sweep, monkeypatch):
    poll, _, calls, saved, boards = sweep
    boards["greenhouse"] += ["alpha", "../invalid"]
    monkeypatch.setattr(jobs, "BOARD_REQUESTS", 1)
    assert poll() == {"ashby:gamma:g"}
    assert len(calls) == 4 and ALPHA in calls and GAMMA in calls
    assert poll(NOW + POLL) == {"ashby:gamma:g"}
    assert calls == [BETA]
    assert poll(NOW + 2 * POLL) == {"ashby:gamma:g", "greenhouse:alpha:1"}
    assert calls == [DETAIL] and not saved["jobs"]["pending"]
    poll(NOW + 3 * POLL)
    assert not calls
    # Other providers' schedules do not wait for the slowest board to finish.
    poll(NOW + HOUR)
    assert len(calls) == 3 and GAMMA in calls and ALPHA not in calls
    poll(NOW + HOUR + 2 * POLL)
    assert calls == [ALPHA]


@pytest.mark.parametrize("failure", ["deadline", "throttled"])
def test_interruption_keeps_other_providers_and_rotates_to_next_employer(sweep, monkeypatch, failure):
    poll, pages, calls, saved, _ = sweep
    clock = [0]
    monkeypatch.setattr(jobs, "monotonic", lambda: clock[0])

    def interrupt():
        if failure == "deadline":
            clock[0] += jobs.BUDGET
            raise SourceError("time limit reached")
        raise SourceError("rate limited", 429)

    first = pages[ALPHA]
    pages[ALPHA] = interrupt
    assert poll() == {"ashby:gamma:g"}
    assert calls.count(ALPHA) == 1 and BETA not in calls
    assert not saved["jobs"]["missing"]
    pages[ALPHA] = first
    assert poll(NOW + POLL) == {"greenhouse:alpha:1", "ashby:gamma:g"}
    assert calls == [BETA, ALPHA, DETAIL]


def test_second_throttle_ends_the_sweep_without_removing_known_jobs(sweep):
    poll, pages, calls, saved, boards = sweep
    boards["greenhouse"] = {"alpha": "Alpha Technologies", "beta": "Beta"}
    live = poll()
    assert saved["jobs"]["items"]["greenhouse:alpha:1"]["company"] == "Alpha Technologies"

    def blocked():
        raise SourceError("rate limited", 429)

    pages[ALPHA] = blocked
    assert poll(NOW + HOUR) == live
    assert poll(NOW + HOUR + POLL) == live
    assert calls == [BETA, ALPHA]
    assert not saved["jobs"]["pending"] and not saved["jobs"]["missing"]
    assert poll(NOW + HOUR + 2 * POLL) == live
    assert not calls
    pages[ALPHA] = {"jobs": []}
    assert poll(NOW + 2 * HOUR + POLL) == live
    assert BETA in calls and ALPHA in calls
    assert set(saved["jobs"]["missing"]) == {"greenhouse:alpha:1"}


def test_large_sweeps_overlap_providers_but_preserve_order_within_each(sweep):
    poll, pages, calls, _, boards = sweep
    for n in range(6):
        boards["greenhouse"].append(f"extra{n}")
        pages[jobs.BOARDS["greenhouse"].format(board=f"extra{n}")] = {"jobs": []}
    together = Barrier(2, timeout=5)

    def meet(payload):
        together.wait()
        return payload

    first, other = pages[ALPHA], pages[GAMMA]
    pages[ALPHA] = lambda: meet(first)
    pages[GAMMA] = lambda: meet(other)
    assert poll() == {"greenhouse:alpha:1", "ashby:gamma:g"}
    assert calls.index(ALPHA) < calls.index(BETA) < calls.index(DETAIL)
    assert calls.index(GAMMA) < calls.index(BETA)


def test_legacy_checkpoint_finishes_queued_work_without_replaying_completed_boards(sweep):
    poll, _, calls, saved, _ = sweep
    saved["jobs"] = {"completed": NOW.isoformat(), "pending": [
        {"feed": "greenhouse:removed", "page": 1}, {"feed": "greenhouse:alpha", "page": 1}]}
    assert poll(NOW + POLL) == {"greenhouse:alpha:1"}
    assert calls == [ALPHA, DETAIL]
    assert set(saved["jobs"]["provider_completed"]) == {"unstop", "greenhouse", "ashby"}
    assert not saved["jobs"]["pending"]


def test_large_provider_publishes_a_matching_detail_during_first_poll(sweep, monkeypatch):
    poll, pages, calls, _, boards = sweep
    for n in range(10):
        boards["greenhouse"].append(f"more{n}")
        pages[jobs.BOARDS["greenhouse"].format(board=f"more{n}")] = {"jobs": []}
    monkeypatch.setattr(jobs, "BOARD_REQUESTS", 4)
    assert "greenhouse:alpha:1" in poll()
    assert DETAIL in calls
