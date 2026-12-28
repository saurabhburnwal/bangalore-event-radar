import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from radar import jobs, runner, state, web
from radar.fees import text_fee
from radar.models import Event
from radar.sources import devfolio, devpost, gdg, hackbriven, luma, meetup, unstop

NOW = datetime(2026, 12, 28, 3, 5, tzinfo=timezone.utc)


def test_counts_across_sources():
    assert unstop.parse({"data": {"data": [{"id": 1, "registerCount": "41"}]}})[0][0].entrants == 41
    assert devpost.build({"id": 2, "registrations_count": 29}).entrants == 29
    assert devfolio.build({"slug": "demo", "participants_count": 6}, {}).entrants == 6
    assert hackbriven.parse({"events": [{"slug": "relay", "participants": 15}]})[0].entrants == 15
    for value in (0, "0", -1, True, {}, None):
        assert Event("unstop", "1", "Demo", "", extra={"registered": value}).entrants is None


def test_counts_are_current_not_high_water_marks_and_never_alert(cfg):
    saved, bot = state.empty(), Mock()
    saved["initialized"] = True
    when = NOW + timedelta(days=2)
    observations = [(12, 50, 50, 0), (22, 6, 22, 30), (22, 6, 22, 30), (0, None, None, 90)]
    for i, (a, b, count, since_minute) in enumerate(observations):
        now = NOW + timedelta(minutes=30 * i)
        results = {source: [Event(source, "a", "Widget Hackathon", "", mode="online", end=when,
                                  ppi=True, kind="hackathon", entrants=value)]
                   for source, value in (("unstop", a), ("devpost", b))}
        report = runner.poll(results, saved, cfg, bot, now)
        if i:
            assert not (report.alerted or report.corrected or report.filling or report.queued)
        rec, = saved["events"].values()
        row, = web.build_catalog(saved, cfg, now)["events"]
        assert row["entrants"] == rec["entrants"] == count
        first_seen = NOW + timedelta(minutes=since_minute)
        assert row["entrants_at"] == rec["entrants_at"] == first_seen.isoformat()
    bot.send.assert_called_once()
    runner.poll({"gdg": []}, saved, cfg, bot, when + timedelta(days=8))
    archived, = web.build_catalog(saved, cfg, when + timedelta(days=8))["events"]
    assert archived["archived"] and archived["entrants_at"] == now.isoformat()


def test_legacy_catalog(cfg):
    data = web.build_catalog({"events": {"a": {"location": {"mode": "online"}}}}, cfg, NOW)
    item, = data["events"]
    assert item["entrants"] is item["entrants_at"] is None
    assert item["fee_note"] == "" and data["jobs"] == []


@pytest.mark.parametrize("field,sentence,expected", [
    ("description", "Registration fee ₹79 per member.", "₹79"),
    ("description", "Entry Fee: Rs. 299/-", "₹299"),
    ("description", "Registration fee : 79 per member", "₹79"),
    ("description", "Entry fee 100/- per team", "₹100"),
    ("description", "Training fee: 1,500 per student", "₹1,500"),
    ("perks", "Participation fee of INR 500 per team!", "₹500"),
    ("rounds", "Shortlisted teams must pay ₹499 for the finale.", "₹499"),
    ("detail_text", "Rs 100 payable on selection.", "₹100"),
    ("rounds", "Free to register, paid finale.", "paid"),
    ("description", "No registration fee, but teams must pay ₹350 for round 2.", "₹350"),
    ("description", "Entry fee: ₹3,000.50.", "₹3,000.50"),
])
def test_fee_sentence_reaches_catalog(field, sentence, expected, cfg):
    ev = Event("unstop", "2", "Sprint", "", mode="online", **{field: "Welcome. " + sentence + "\nApply now."})
    rec = state.new_record(ev, "2026-12-28")
    row, = web.build_catalog({"events": {ev.id: rec}}, cfg, NOW)["events"]
    assert (row["fee"], row["fee_note"]) == (expected, sentence)


@pytest.mark.parametrize("text", [
    "No registration fee. Free entry. Fee: NIL. Fee: ₹0. Zero cost.",
    "No entry fee of ₹400 is required.", "Registration fee ₹499 waived for everyone.",
    "Win prizes worth ₹5000 and a stipend of INR 6000.",
    "Travel refund: Rs 100 payable on selection.", "API fee ₹500 is covered by cloud credits.",
    "Optional accommodation fee: ₹200.", "Merchandise fee ₹900 (optional).",
    "You can choose a paid certificate for ₹400.", "Registration fee of ₹500 is optional.",
    "Late fee ₹300. Rule breakers must pay ₹500 as a fine.", "Entry fees are not required.",
    "Shortlisted teams receive ₹499 for the finale.", "Stipend of Rs 100 payable on selection.",
    "Free entry. We pay ₹500 per team.", "The sponsor must pay ₹500 for advertising.",
])
def test_other_money_is_not_an_entry_fee(text):
    rec = state.new_record(Event("gdg", "g", "Demo", "", description=text), "2026-12-28")
    assert rec["fee"] == rec["fee_note"] == ""


def test_text_fee_survives_merge_and_structured_amount_wins():
    first = Event("gdg", "a", "Demo", "", description="Welcome.")
    second = Event("unstop", "b", "Demo", "", description="Entry fee ₹55 per person " + "word " * 50)
    state.absorb(first, second)
    rec = state.new_record(first, "2026-12-28")
    assert rec["fee"] == "₹55" and 0 < len(rec["fee_note"]) <= 160
    state.absorb(first, Event("luma", "c", "Demo", "", fee="₹200"))
    assert state.new_record(first, "2026-12-28")["fee"] == "₹200"


def test_quiet_last_calls_exclude_paid_only(cfg):
    saved, bot = state.empty(), Mock()
    saved["initialized"] = True
    due = NOW + timedelta(hours=3)
    events = [Event("gdg", key, key, "", ppi=True, mode="online", tech_source=True, reg_deadline=due, **kw)
              for key, kw in [("Structured", {"fee": "paid"}), ("Finale", {"rounds": "Entry fee: ₹400"}),
                              ("Open", {"description": "No registration fee."})]]
    runner.poll({"gdg": events}, saved, {**cfg, "alerts": {"mode": "quiet"}}, bot, NOW)
    bot.send.assert_called_once()
    message = bot.send.call_args.args[0]
    assert "Open" in message and "Finale" not in message and "Structured" not in message
    assert "last_call_sent" not in saved["events"]["gdg:Finale"]


def test_online_round_body_is_cached_without_affecting_scoring():
    http, cache = Mock(), {}
    rows = [{"id": i, "region": "online", "details": "Free to register."} for i in (1, 2)]
    note = "Shortlisted teams must pay ₹499 for the finale."
    detail = {"rounds": [{"details": [{"title": "Final", "description": f"<p>{note}</p>"}]}]}
    http.json.side_effect = lambda url: ({"data": {"data": rows}} if "search-result" in url
                                         else {"data": {"competition": detail}})
    cfg = {"details_per_run": 1}
    a, b = unstop.fetch(http, cfg, cache)
    assert a.fee == "₹499" and a.fee_note == note and not b.fee
    assert a.description == "Free to register." and a.screening is None
    a, b = unstop.fetch(http, cfg, cache)
    assert a.fee == b.fee == "₹499"
    assert http.json.call_count == 4
    rows[0]["updated_at"] = "new"
    detail.update(rounds=[], details="Free registration. Entry fee: ₹700 for the final.")
    assert unstop.fetch(http, cfg, cache)[0].fee == "₹700"


def test_online_details_share_the_total_budget_but_have_their_own_cap():
    http, cache = Mock(), {}
    rows = [{"id": i, "region": "online"} for i in range(7)] + [{"id": 10, "region": "offline"}]
    http.json.side_effect = lambda url: ({"data": {"data": rows}} if "search-result" in url
                                         else {"data": {"competition": {"details": "Entry fee ₹10."}}})
    unstop.fetch(http, {"details_per_run": 3, "online_details_per_run": 2}, cache)
    assert set(cache) == {"0", "1", "10"}


def test_fee_beyond_a_short_description_and_in_stage_prose():
    event, = hackbriven.parse({"events": [{"slug": "a", "stages": [{"name": "Pitch", "description":
                                             "<p>Shortlisted teams must pay ₹400 for the finale.</p>"}]}]})
    assert event.fee == "₹400"
    desc = "Intro. " * 300 + "Entry fee ₹500."
    event, = unstop.parse({"data": {"data": [{"id": 2, "details": desc}]}})[0]
    assert event.fee == "₹500" and "fee" not in event.description


@pytest.mark.parametrize("body", [
    "<p>No registration fee</p><p>Finalists must pay ₹500 for the finale</p>",
    "<p>No registration fee in round one. Finalists must pay ₹500 for the finale</p>",
])
def test_free_first_round_does_not_hide_later_payments(body):
    event, = unstop.parse({"data": {"data": [{"id": 30, "details": body}]}})[0]
    assert (event.fee, event.fee_note) == ("₹500", "Finalists must pay ₹500 for the finale")


def test_detail_fee_survives_failures_and_counts_stay_current():
    http, cache = Mock(), {}
    listing = {"id": 12, "region": "online", "updated_at": "first", "registerCount": 11}
    http.json.side_effect = [{"data": {"data": [listing]}}, {"data": {"competition": {
        "rounds": [{"details": {"title": "Round 3", "description": "Entry fee: ₹250."}}]}}}]
    assert unstop.fetch(http, {}, cache)[0].fee == "₹250"
    listing.update(updated_at="second", registerCount=16)
    http.json.side_effect = [{"data": {"data": [listing]}}, ConnectionError()]
    event, = unstop.fetch(http, {}, cache)
    assert (event.fee, event.entrants) == ("₹250", 16)


@pytest.mark.parametrize("sentence", [
    "Registration fee: ₹200, optional.", "Do not pay a security deposit.",
    "Credit worth ₹5000. Fee ₹0.", "Free registration and free entry.",
    "Use the cloud API for a fee of ₹20.", "Teams may pay ₹200 for the finale.",
    "Travel stipend of Rs 200 payable on selection.", "Travel reimbursement fee: ₹500.",
    "A fee of ₹500 may apply.", "Our company will never ask candidates to pay a fee.",
])
def test_no_unambiguous_obligation(sentence):
    event = Event("devfolio", "f", "Demo", "", description=sentence)
    assert (event.fee, event.fee_note) == ("", "")


def test_required_service_and_matching_fee_evidence():
    listing = {"id": 3, "payment_services": [{"amount": 500, "required": 1}, {"amount": 100, "required": "0"}],
               "details": "Registration fee ₹500 per team."}
    event, = unstop.parse({"data": {"data": [listing]}})[0]
    rec = state.new_record(event, "2026-12-28")
    assert (rec["fee"], rec["fee_note"]) == ("₹500", listing["details"])
    listing["details"] = "Registration fee ₹300 per team."
    event, = unstop.parse({"data": {"data": [listing]}})[0]
    assert event.fee == "₹500"


def test_unstop_cold_cache_keeps_previous_in_person_rounds_until_refreshed():
    http = Mock()
    http.json.return_value = {"data": {"data": [{"id": 1, "region": "offline", "updated_at": "a"}]}}
    cache = {"1": {"version": 1, "u": "a", "screen": True, "rounds": "Pitch online"}}
    event, = unstop.fetch(http, {"details_per_run": 0}, cache)
    assert event.screening and event.rounds == "Pitch online"


@pytest.mark.parametrize("key, text, amount", [
    (1890458, "pay the ₹1,000 RSVP fee per team", "₹1,000"),
    (1857225, "pay ₹500 per team upon confirmation", "₹500"),
    (1891373, "Registration Fee\n₹250 per participant", "₹250"),
    (42, "Registration fee: ₹500, waived for all students.", ""),
])
def test_unstop_refreshes_cached_fees_from_previous_parser_once(key, text, amount):
    http = Mock()
    listing = {"data": {"data": [{"id": key, "region": "online", "updated_at": "v1"}]}}
    cache = {str(key): {"version": 2, "u": "v1", "fee": "paid"}}
    http.json.side_effect = [listing, {"data": {"competition": {"details": text}}}, listing]
    for _ in range(2):
        event, = unstop.fetch(http, {}, cache)
        assert event.fee == amount
    assert http.json.call_count == 3


@pytest.mark.parametrize("sentence", [
    "No registration and entry fee of ₹500.",
    "No registration and confirmation fee of ₹500.",
    "Registration fee: ₹500, waived for all students.",
    "Registration fee ₹500 is sponsored by Acme.",
    "Win a scholarship covering your tuition fee of ₹50,000.",
    "Full refund of registration fee ₹500",
    "Company reimburses certification fee of $300.",
    "T-shirt fee: ₹299",
    "Registration fee ₹500; waived for all students.",
    "Registration fee: ₹500, not payable by participants.",
    "Registration fee covered by Acme.",
    "Registration fee", "Security deposit", "An RSVP fee may apply.",
])
def test_waived_unrelated_or_uncertain_charges_keep_quiet_last_calls(sentence, cfg):
    saved, bot = state.empty(), Mock()
    saved["initialized"] = True
    event = Event("gdg", "free", "Demo", "", description=sentence, mode="online", ppi=True,
                  tech_source=True, reg_deadline=NOW + timedelta(hours=3))
    assert (event.fee, event.fee_note) == ("", "")
    runner.poll({"gdg": [event]}, saved, {**cfg, "alerts": {"mode": "quiet"}}, bot, NOW)
    bot.send.assert_called_once()
    assert "Demo" in bot.send.call_args.args[0]


@pytest.mark.parametrize("sentence, expected", [
    ("Free registration! Finale entry ₹999", "₹999"),
    ("INR 500 to confirm your slot", "₹500"),
    ("Rs.299/- per team", "₹299"),
    ("pay 499 if selected", "₹499"),
    ("Registration fee — ₹250", "₹250"),
    ("pay the ₹1,000 RSVP fee per team", "₹1,000"),
    ("pay ₹500 per team upon confirmation", "₹500"),
    ("Registration Fee\n₹250 per participant", "₹250"),
    ("A refundable security deposit of ₹500 is required.", "₹500"),
    ("No entry fee and shortlisted teams must pay ₹300 for the finale.", "₹300"),
    ("Registration fee ₹500 and free lunch.", "₹500"),
    ("Registration fee ₹500 includes free lunch.", "₹500"),
    ("Registration fee ₹500, free snacks included.", "₹500"),
    ("Entry fee ₹100 (includes T-shirt)", "₹100"),
    ("Finale entry ₹999 with food included.", "₹999"),
    ("Registration fee ₹300 and entry fee ₹500 waived.", "₹300"),
    ("Please pay the RSVP fee.", "paid"),
    ("Applicants must pay the registration fee.", "paid"),
])
def test_real_payments_include_amount_and_evidence(sentence, expected):
    fee, note = text_fee(sentence)
    assert fee == expected and note and note in " ".join(sentence.split())


@pytest.mark.parametrize("source", ["devfolio", "devpost", "devpost-fallback", "gdg", "hackbriven"])
def test_fee_is_separate_from_earlier_html_paragraphs(source):
    body = "<p>No prior experience needed</p><p>Registration fee: ₹300</p>"
    page = {"props": {"pageProps": {"hackathon": {"desc": body}, "description": body}}}
    html = f'<script id="__NEXT_DATA__">{json.dumps(page)}</script>'
    if source == "devfolio":
        result = devfolio.parse_detail(html)
    elif source == "devpost":
        item = {"@type": "Event", "description": body}
        result = devpost.parse_detail(f'<script type="application/ld+json">{json.dumps(item)}</script>')
    elif source == "devpost-fallback":
        result = devpost.parse_detail(f'<div id="challenge-description">{body}</div>')
    elif source == "gdg":
        result = gdg.parse_detail(html)
    else:
        event, = hackbriven.parse({"events": [{"slug": "demo", "description": body}]})
        result = vars(event)
    assert (result["fee"], result["fee_note"]) == ("₹300", "Registration fee: ₹300")


def test_unchanged_counts_do_not_rewrite_events_or_catalog_after_thirty_minutes(cfg):
    saved = state.empty()
    saved["jobs"]["items"] = {f"lever:alpha:{i}": jobs._base(
        f"lever:alpha:{i}", f"Software Engineer {i}", "Alpha", f"https://example.org/{i}",
        "job", "remote", "", "2026-12-28") for i in range(200)}
    events = [Event("gdg", str(i), f"Cloud workshop {i}", "", mode="online", tech_source=True,
                    entrants=i, start=NOW + timedelta(days=2)) for i in range(384)]
    for event in events:
        saved["events"][event.id] = state.new_record(event, "2026-12-28", seen_at=NOW)
    original = state.dumps(saved)
    catalog = web.build_catalog(saved, cfg, NOW)
    assert len(catalog["events"]) == 384 and len(catalog["jobs"]) == 200
    later = NOW + timedelta(minutes=30)
    for event in events:
        state.refresh(saved["events"][event.id], event, "2026-12-28", seen_at=later)
    assert state.dumps(saved) == original
    assert web.build_catalog(saved, cfg, later) == catalog


def test_luma_guests_and_meetup_going_are_entrants_and_merge_by_maximum():
    guest, = luma.parse({"entries": [{"event": {"url": "demo", "name": "Demo"}, "guest_count": 85}]})
    item = {"id": "1", "title": "Demo", "eventUrl": "https://www.meetup.com/g/events/1/",
            "rsvps": {"totalCount": 120}}
    payload = {"props": {"pageProps": {"__APOLLO_STATE__": {"Event:1": item}}}}
    going, = meetup.parse(f'<script id="__NEXT_DATA__">{json.dumps(payload)}</script>')
    assert (guest.entrants, going.entrants) == (85, 120)
    primary = Event("unstop", "1", "Demo", "", extra={"registered": 41})
    state.absorb(primary, guest)
    assert primary.entrants == 85
    state.absorb(primary, going)
    assert primary.entrants == 120
    assert Event("luma", "1", "Demo", "", extra={"registered": None, "guests": 85}).entrants == 85


@pytest.mark.parametrize("sentence", [
    "Registration fee: 2 members per team", "Application fee for 4 members per team",
    "No registration fee: 79 per member", "Fee: 0 per team",
])
def test_bare_numbers_that_are_no_charge(sentence):
    assert text_fee(sentence) == ("", "")
