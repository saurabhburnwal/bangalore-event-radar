"""Quiet delivery still advances normal alert state and publishes the same Desk catalog."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from radar import config, runner, state as st, web
from radar.models import Event

NOW = datetime(2026, 11, 11, 18, 30, tzinfo=timezone.utc)  # midnight on the 12th in India
DAY = timedelta(days=1)


@pytest.fixture
def quiet(cfg):
    return {**cfg, "alerts": {**cfg["alerts"], "mode": "quiet"}}


def event(key, **kwargs):
    return Event("gdg", key, f"Tech night {key}", f"https://gdg.community.dev/{key}",
                 city="Bengaluru", tech_source=True, **kwargs)


def gig():
    return Event("googlealerts", "g", "Staff in Bengaluru", "https://myeventmitra.co.in/events/EVT1",
                 description="Daily Pay: ₹750", kind="volunteer")


def test_mode_config(tmp_path):
    path = tmp_path / "config.yaml"
    for body in ("{}", "alerts:", "alerts: {}", "alerts: {mode: normal}", "alerts: {mode: quiet}"):
        path.write_text(body)
        assert config.load(path)["alerts"]["mode"] == ("quiet" if "quiet" in body else "normal")
    for mode in ("silent", "Quiet", "false", "null", "[]"):
        path.write_text(f"alerts: {{mode: {mode}}}")
        with pytest.raises(ValueError, match=r"alerts\.mode.*normal.*quiet"):
            config.load(path)


def test_silent_start_and_switch_back_without_replay(cfg, quiet):
    state, bot = st.empty(), Mock()
    high = event("prize", kind="hackathon", prize_inr=200000, venue="First Hall")
    results = {"gdg": [high, event("ordinary")], "googlealerts": [gig()]}
    runner.poll(results, state, quiet, bot, NOW)
    assert state["initialized"] and state["events"][high.id]["alerted"]
    assert not state["queue"] and "g" in state["cache"]["googlealerts"]

    high.spots_left = 3
    high.venue = "Second Hall"
    runner.poll(results, state, quiet, bot, NOW + timedelta(minutes=30))
    rec = state["events"][high.id]
    assert rec["filling_alerted"] and "pending_correction" not in rec
    assert rec["correction_baseline"]["venue"]["value"] == "Second Hall"
    runner.poll(results, state, cfg, bot, NOW + timedelta(hours=1))
    assert not state["queue"]
    bot.send.assert_not_called()

    results["gdg"].append(event("new", venue="Google Ananta"))
    runner.poll(results, state, cfg, bot, NOW + timedelta(hours=2))
    bot.send.assert_called_once()
    assert "Tech night new" in bot.send.call_args.args[0]


def test_quiet_digest_consumes_existing_queue_and_records_ist_day(cfg, quiet):
    state, bot = st.empty(), Mock()
    runner.poll({"gdg": [event("ordinary"), event("visit", venue="Google Ananta")]}, state, cfg, Mock(), NOW)
    assert state["queue"]
    assert runner.digest(state, quiet, bot, NOW) == []
    assert state["last_digest_day"] == "2026-11-12" and not state["queue"]
    assert runner.digest(state, quiet, bot, NOW + DAY) == []
    assert state["last_digest_day"] == "2026-11-13"
    bot.send.assert_not_called()


def test_last_call_window_and_exclusions(quiet):
    state, bot = st.empty(), Mock()
    runner.poll({"gdg": []}, state, quiet, bot, NOW - timedelta(hours=1))
    deadline = NOW + DAY
    visit = event("visit", ppi=True, reg_deadline=deadline)
    offer = event("offer", ppi=True, reg_deadline=deadline + timedelta(seconds=1))
    others = [
        event("ordinary", reg_deadline=deadline),
        event("sold", ppi=True, sold_out=True, reg_deadline=deadline),
        event("unknown", ppi=True),
        event("ended", ppi=True, end=NOW, reg_deadline=deadline),
        event("withdrawn", ppi=True, reg_deadline=deadline),
    ]
    runner.poll({"gdg": [visit, offer, *others]}, state, quiet, bot, NOW - timedelta(minutes=30))
    bot.send.assert_not_called()
    state["events"]["gdg:withdrawn"]["dropped"] = True
    closed = event("closed", ppi=True, reg_deadline=NOW)
    state["events"][closed.id] = st.new_record(closed, "2026-11-11")
    # The source need not repeat a listing for it to enter the window.
    runner.poll({"gdg": []}, state, quiet, bot, NOW)
    bot.send.assert_called_once()
    text = bot.send.call_args.args[0]
    assert text.count("Tech night") == 1 and visit.title in text and visit.url in text
    assert "13 Nov · 00:00 IST" in text
    runner.poll({"gdg": []}, state, quiet, bot, NOW + timedelta(seconds=1))
    assert bot.send.call_count == 2 and offer.title in bot.send.call_args.args[0]


def test_one_last_call_in_deadline_order_including_overflow(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    events = [event(str(i), ppi=True, reg_deadline=NOW + timedelta(hours=i)) for i in range(7, 0, -1)]
    runner.poll({"gdg": events}, state, quiet, bot, NOW)
    runner.poll({"gdg": events}, state, quiet, bot, NOW + timedelta(minutes=30))
    bot.send.assert_called_once()
    lines = bot.send.call_args.args[0].splitlines()
    assert len(lines) == 6 and "2 more" in lines[-1]
    for i, line in enumerate(lines[:5], 1):
        assert f"Tech night {i}" in line and f"{i:02}:00 IST" in line and event(str(i)).url in line


def test_failed_last_call_retries_then_survives_reload(quiet, tmp_path):
    state, bot = st.empty(), Mock()
    path = tmp_path / "seen.json"
    visit = event("visit", venue="Google Ananta", reg_deadline=NOW + DAY)
    runner.poll({"gdg": [visit]}, state, quiet, bot, NOW)
    bot.send.assert_not_called()
    bot.send.side_effect = [RuntimeError("offline"), None]
    report = runner.poll({"gdg": [visit]}, state, quiet, bot, NOW + timedelta(minutes=15))
    assert report.errors == ["offline"] and not report.alerted
    runner.poll({"gdg": []}, state, quiet, bot, NOW + timedelta(minutes=30), lambda: st.save(path, state))
    visit.reg_deadline -= timedelta(hours=1)
    runner.poll({"gdg": [visit]}, st.load(path), quiet, bot, NOW + timedelta(hours=1))
    assert bot.send.call_count == 2 and bot.send.call_args_list[0] == bot.send.call_args_list[1]


def test_source_health_still_warns_and_recovers(quiet):
    state, bot = st.empty(), Mock()
    quiet["alerts"]["source_fail_runs"] = 1
    for result in (RuntimeError("offline"), RuntimeError("offline"), []):
        runner.poll({"gdg": result}, state, quiet, bot, NOW)
    down, up = bot.send.call_args_list
    assert "has failed" in down.args[0] and "working again" in up.args[0]


def test_catalog_identical_in_both_modes(cfg, quiet):
    results = {"gdg": [event("visit", venue="Google Ananta", reg_deadline=NOW + DAY),
                       event("ordinary"), event("offer", ppi=True, near_capacity=True)],
               "googlealerts": [gig()]}

    def catalog(settings):
        state = st.empty()
        state["initialized"] = True
        runner.poll(results, state, settings, Mock(), NOW)
        runner.digest(state, settings, Mock(), NOW)
        data = web.build_catalog(state, settings, NOW)
        assert len(data["events"]) == 3 and data["gigs"][0]["title"] == gig().title
        return st.dumps(data)

    assert catalog(cfg) == catalog(quiet)


def test_extended_deadline_gets_a_new_last_call_once_the_old_one_passes(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    visit = event("visit", venue="Google Ananta", reg_deadline=NOW + timedelta(hours=6))
    runner.poll({"gdg": [visit]}, state, quiet, bot, NOW)
    visit.reg_deadline += DAY
    for hours, calls in ((1, 1), (7, 2), (8, 2), (31, 2)):
        runner.poll({"gdg": [visit]}, state, quiet, bot, NOW + timedelta(hours=hours))
        assert bot.send.call_count == calls


def test_quiet_digest_drops_reminders_of_past_years(quiet):
    state = st.empty()
    state["reminders"] = {"Program|2025|open": "2025-03-01", "Program|2026|open": "2026-03-01"}
    runner.digest(state, quiet, Mock(), NOW)
    assert "Program|2025|open" not in state["reminders"] and "Program|2026|open" in state["reminders"]


def test_new_office_visit_alerts_at_once_and_only_once(quiet):
    state, bot = st.empty(), Mock()
    old = event("old", venue="Google Ananta")
    runner.poll({"gdg": [old]}, state, quiet, bot, NOW)
    bot.send.assert_not_called()  # the first poll stays silent
    batch = [old, event("visit", venue="Google Ananta"), event("prize", kind="hackathon", prize_inr=200000)]
    report = runner.poll({"gdg": batch}, state, quiet, bot, NOW + timedelta(minutes=30))
    bot.send.assert_called_once()
    assert "OFFICE VISIT" in bot.send.call_args.args[0] and "Tech night visit" in bot.send.call_args.args[0]
    assert report.alerted == ["Tech night visit"]
    assert state["events"]["gdg:prize"]["alerted"] and not state["queue"]
    runner.poll({"gdg": batch}, state, quiet, bot, NOW + timedelta(hours=1))
    bot.send.assert_called_once()


def test_office_alert_retries_after_a_failed_send(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    visit = event("visit", venue="Google Ananta")
    bot.send.side_effect = [RuntimeError("offline"), None]
    for minutes, alerted in ((0, []), (30, [visit.title]), (60, [])):
        assert runner.poll({"gdg": [visit]}, state, quiet, bot, NOW + timedelta(minutes=minutes)).alerted == alerted
    assert bot.send.call_count == 2


def test_office_venue_revealed_later_alerts_once_even_if_it_flickers(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    ev = event("late", kind="hackathon", prize_inr=200000)
    runner.poll({"gdg": [ev]}, state, quiet, bot, NOW)
    bot.send.assert_not_called()
    for hours, venue in enumerate(("Google Ananta", "", "Google Ananta"), 1):
        ev.venue = venue
        runner.poll({"gdg": [ev]}, state, quiet, bot, NOW + timedelta(hours=hours))
    bot.send.assert_called_once()
    assert "OFFICE VISIT" in bot.send.call_args.args[0]


def test_office_alert_near_its_deadline_is_not_followed_by_a_last_call(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    near = event("near", venue="Google Ananta", reg_deadline=NOW + timedelta(hours=5))
    far = event("far", venue="Google Ananta", reg_deadline=NOW + 2 * DAY)
    runner.poll({"gdg": [near, far]}, state, quiet, bot, NOW)
    assert bot.send.call_count == 2 and "Last call" not in str(bot.send.call_args_list)
    runner.poll({"gdg": [near, far]}, state, quiet, bot, NOW + timedelta(hours=1))
    assert bot.send.call_count == 2
    runner.poll({"gdg": [far]}, state, quiet, bot, NOW + timedelta(hours=30))
    assert bot.send.call_count == 3 and "Last call" in bot.send.call_args.args[0]


def test_many_new_office_visits_share_one_message(quiet):
    state, bot = st.empty(), Mock()
    state["initialized"] = True
    quiet["alerts"]["max_instant_per_run"] = 2
    runner.poll({"gdg": [event(str(i), venue="Google Ananta") for i in range(3)]}, state, quiet, bot, NOW)
    bot.send.assert_called_once()
    assert all(f"Tech night {i}" in bot.send.call_args.args[0] for i in range(3))


def test_switching_to_quiet_does_not_repeat_known_office_visits(cfg, quiet):
    state, bot = st.empty(), Mock()
    visit = event("visit", venue="Google Ananta")
    runner.poll({"gdg": [visit]}, state, cfg, Mock(), NOW)
    runner.poll({"gdg": [visit]}, state, quiet, bot, NOW + timedelta(hours=1))
    bot.send.assert_not_called()
