from datetime import datetime, timezone

import pytest
from conftest import data, text

from radar.models import Event
from radar.score import CAT_HACK, CAT_NET, CAT_OFFICE, CAT_ONLINE, CAT_VOLUNTEER, DIGEST, HIGH, IGNORE, Scorer
from radar.sources import hasgeek, luma, meetup, unstop

T = datetime(2026, 11, 21, 4, 30, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def score(cfg):
    return Scorer(cfg)


def ev(**kw):
    base = dict(source="luma", native_id="x", title="Event", url="https://example.com", start=T)
    base.update(kw)
    return Event(**base)


def test_google_office_gdg_event_is_instant(score):
    v = score(ev(source="gdg", title="GSoC Meetup @Google Ananta", city="Bangalore", tech_source=True))
    assert v.tier == HIGH and any("Google" in r for r in v.reasons)


def test_gdg_event_at_google_venue_is_instant(score):
    v = score(ev(source="gdg", title="Flutter Meetup", city="Bengaluru", tech_source=True,
                 venue="Google Ananta, Rio Business Park, Mahadevapura"))
    assert v.tier == HIGH


def test_bangalore_hackathon_with_ppi_is_instant(score):
    v = score(ev(source="unstop", title="Some Hackathon", city="Bengaluru", kind="hackathon",
                 ppi=True, prize_data=True, tech_source=True))
    assert v.tier == HIGH and "internship/PPO offer" in v.reasons and v.category == CAT_HACK


def test_walking_club_is_ignored(score):
    walking = next(e for e in luma.parse(data("luma.json")) if "Walking Club" in e.title)
    assert score(walking).tier == IGNORE


@pytest.mark.parametrize("title, description, evidence", [
    ("Paid event volunteers for a music festival", "", "Paid event volunteers"),
    ("Volunteer at the festival", "Stipend: ₹1,000 per shift", "₹1,000 per shift"),
    ("Volunteer opportunity", "A stipend of ₹900 per day will be provided.", "₹900 per day"),
    ("Join the event crew", "Volunteers will receive a stipend of ₹800.", "₹800"),
])
def test_paid_volunteering_in_digest(score, title, description, evidence):
    for location in ({"mode": "online"}, {"city": "Bengaluru"}):
        v = score(ev(title=title, description=description, **location))
        assert (v.tier, v.category) == (DIGEST, CAT_VOLUNTEER)
        assert evidence in v.reasons[0]
    assert score(ev(title=title, description=description, city="Mumbai")).tier == IGNORE


@pytest.mark.parametrize("details", [
    "Unpaid position. Paid tickets available.", "Pay a ₹500 registration fee.",
    "Travel reimbursement only, plus meals.", "Winners receive a ₹10,000 prize.",
    "Speaker stipend: ₹1000.", "Volunteers will be paid in swag.",
    "Volunteers will be paid travel expenses.", "Volunteers will receive a stipend of ₹0.",
])
def test_volunteering_requires_compensation_for_role(score, details):
    assert score(ev(title="Event volunteers", mode="online", description=details, tech_source=True)).tier == IGNORE


@pytest.mark.parametrize("open_to, dropped", [
    (("School Students",), True), (("Experienced Professionals",), True), (("School Students", "Undergraduate"), True),
    (("All",), False), ((), False), (("Postgraduate", "School Students"), False), (("Engineering Students", "Undergraduate"), False),
])
def test_events_closed_to_a_postgraduate_student_are_dropped(score, open_to, dropped):
    v = score(ev(source="unstop", title="Tiny Online Hack", mode="online", kind="hackathon",
                 prize_inr=8800000, prize_data=True, tech_source=True, open_to=open_to))
    assert (v.tier == IGNORE) == dropped
    if dropped:
        assert v.reasons == ["only open to " + ", ".join(open_to)]


def test_okta_developer_connect_goes_to_digest(score):
    v = score(ev(title="Okta Developer Connect Bengaluru", city="Bengaluru", org="Okta for Developers"))
    assert v.tier == DIGEST


def test_online_hackathon_without_offer_goes_to_online_digest(score):
    v = score(ev(source="unstop", title="Tiny Online Hack", mode="online", kind="hackathon",
                 prize_inr=5000, prize_data=True, tech_source=True))
    assert v.tier == DIGEST and v.category == CAT_ONLINE


def test_online_hackathon_with_structured_ppi_alerts(score):
    v = score(ev(source="unstop", title="Remote Hiring Hack", mode="online", kind="hackathon", ppi=True,
                 prize_data=True, tech_source=True, team_min=1, team_max=2))
    assert v.tier == HIGH and v.category == CAT_ONLINE


def test_hybrid_hackathon_elsewhere_with_online_quiz_first_and_ppi_is_ignored(score):
    # BuildSprint (Hyderabad, hybrid, solo): "Round 1 – Online Technical Quiz", finale at the organiser's office.
    bs = next(e for e in unstop.parse(data("unstop.json"))[0] if e.title == "BuildSprint")
    v = score(bs)
    assert v.tier == IGNORE


@pytest.mark.parametrize("city,description,eligible", [
    ("Nagpur", "Round 2 will be conducted offline at SVPCET, Nagpur.", False),
    ("", "Participants must attend the on-campus round.", False),
    ("Bengaluru", "The finale will be held in person.", True),
    ("Nagpur", "Participants may attend an optional on-campus meetup.", True),
])
def test_unstop_online_label_with_physical_round(score, city, description, eligible):
    listing = {"id": 1, "title": "Hackathon", "region": "online", "details": description,
               "address_with_country_logo": {"city": city}}
    events, _ = unstop.parse({"data": {"data": [listing]}})
    assert (score(events[0]).tier != IGNORE) == eligible


def test_unstop_description_mentioning_internship_season_is_not_an_offer(score):
    eh = next(e for e in unstop.parse(data("unstop.json"))[0] if e.title.startswith("Expanding Horizons 8.0 Chemical"))
    v = score(eh)
    assert v.tier == DIGEST and all("internship" not in reason for reason in v.reasons)


def forge():
    return next(e for e in unstop.parse(data("unstop.json"))[0] if e.title == "The Forge")


def test_offline_hackathon_elsewhere_without_a_screening_round_is_ignored_even_with_ppi(score):
    e = forge()
    e.screening = False  # what Unstop's round list would say if there were no online round
    assert e.ppi and score(e).tier == IGNORE


def test_offline_hackathon_elsewhere_with_online_round_first_is_ignored(score):
    # The Forge (Delhi): "Round 1: Online — …", then the shortlisted go to Delhi NCR. No round list here,
    # so the description decides.
    e = forge()
    assert e.screening is None
    v = score(e)
    assert v.tier == IGNORE


def test_offline_hackathon_elsewhere_with_screening_but_nothing_on_offer_is_ignored(score):
    v = score(ev(source="unstop", title="Small College Hack", city="Bidar", mode="offline", kind="hackathon",
                 prize_inr=30000, prize_data=True, tech_source=True, screening=True, team_min=2, team_max=4))
    assert v.tier == IGNORE


def test_offline_hackathon_elsewhere_with_screening_and_big_prize_is_ignored(score):
    v = score(ev(source="unstop", title="Quasar 5.0", city="Mumbai", mode="offline", kind="hackathon",
                 prize_inr=300000, prize_data=True, tech_source=True, screening=True, team_min=2, team_max=4))
    assert v.tier == IGNORE


def test_hackathon_needing_five_is_ignored(score):
    v = score(ev(source="unstop", title="StarForge", city="Bangalore", mode="offline", kind="hackathon",
                 prize_inr=65000, prize_data=True, tech_source=True, team_min=5, team_max=6))
    assert v.tier == IGNORE and v.reasons == ["needs a team of 5+"]


def test_hackathons_with_an_achievable_team_size_are_kept(score):
    for lo, hi, label in ((1, 1, "solo only"), (2, 2, "team of 2"), (1, 4, "team 1–4"),
                          (2, 5, "team 2–5"), (3, 4, "team 3–4"), (4, 4, "team of 4")):
        v = score(ev(source="unstop", title="Some Hack", city="Bangalore", kind="hackathon", tech_source=True,
                     prize_data=True, team_min=lo, team_max=hi))
        assert v.tier != IGNORE and label in v.reasons


def test_team_size_from_the_description_when_the_site_has_none(score):
    big_team = score(ev(source="meetup", title="Weekend Hackathon", city="Bengaluru",
                        description="Form teams of 3-4 members and build for 24 hours."))
    assert big_team.tier == DIGEST and "team 3–4" in big_team.reasons
    unknown = score(ev(title="AI Tools that Earn: a hackathon by Apify", city="Bengaluru"))
    assert unknown.tier != IGNORE and "team size not listed" in unknown.reasons


def test_team_size_does_not_apply_to_meetups(score):
    v = score(ev(source="meetup", title="Kafka Meetup", city="Bengaluru", tech_source=True,
                 description="Come in teams of 5 from your company!"))
    assert v.tier == DIGEST and not any("team" in r for r in v.reasons)


def test_event_at_microsoft_office_is_an_office_visit(score):
    wis = next(e for e in hasgeek.parse(text("hasgeek.html")) if e.title.startswith("Women in Systems"))
    v = score(wis)
    assert v.tier == HIGH and v.office == "Microsoft" and v.category == CAT_OFFICE
    assert v.reasons[0] == "at Microsoft office"


def test_hackathon_finale_at_a_tech_giant_office_elsewhere_is_ignored(score):
    v = score(ev(source="unstop", title="Build for Bharat", city="Hyderabad", mode="hybrid", kind="hackathon",
                 prize_data=True, tech_source=True, screening=True, team_min=1, team_max=3,
                 description="Round 1 is an online idea submission. The grand finale will be held at Google's Hyderabad office."))
    assert v.tier == IGNORE


def test_finale_at_an_office_elsewhere_is_ignored(score):
    v = score(ev(source="unstop", title="Walk-in Hack", city="Hyderabad", mode="offline", kind="hackathon",
                 prize_data=True, tech_source=True, screening=False, venue="Google, Gachibowli"))
    assert v.tier == IGNORE


def test_online_hackathon_stays_in_online_category(score):
    v = score(ev(source="unstop", title="Remote Design Sprint", mode="online", kind="hackathon", prize_data=True,
                 tech_source=True, perks="Office visit to Atlassian HQ for the winners / Goodies"))
    assert v.tier == DIGEST and v.category == CAT_ONLINE and not v.office


def test_in_person_event_organised_by_the_company_counts(score):
    v = score(ev(title="Gemini Builders Night", city="Bengaluru", venue="WeWork Galaxy", org="Google for Developers"))
    assert v.tier == HIGH and v.office == "Google" and v.reasons[0] == "organised by Google"


def test_student_club_with_a_brand_name_is_not_the_company(score):
    v = score(ev(title="Azure Study Jam", city="Bengaluru", venue="RV College",
                 org="Microsoft Learn Student Ambassadors RVCE"))
    assert not v.office and v.category != CAT_OFFICE


def test_online_event_run_by_the_company_is_not_tagged_as_an_office_visit(score):
    v = score(ev(title="Gemini API Office Hours Bengaluru", mode="online", org="Google for Developers"))
    assert v.category == CAT_ONLINE and not v.office


def test_description_naming_a_company_without_its_office_is_not_a_visit(score):
    v = score(ev(source="hasgeek", title="Serverless Workshop", city="Bengaluru", venue="91springboard", tech_source=True,
                 description="Hands-on with AWS Lambda. Speakers from Google and Microsoft."))
    assert not v.office and v.tier == DIGEST


def test_ibm_meetup_with_few_spots_is_instant_and_filling(score):
    ibm = next(e for e in meetup.parse(text("meetup.html")) if e.title.startswith("[in-person] Polyglot"))
    v = score(ibm)
    assert v.tier == HIGH and v.filling and any("IBM" in r for r in v.reasons)


def test_aws_in_title_at_a_college_is_not_big_tech(score):
    e = next(e for e in meetup.parse(text("meetup.html")) if e.title.startswith("AWS Cloud Quest"))
    assert score(e).tier == DIGEST


def test_luma_event_filling_fast_escalates(score):
    v = score(ev(title="Rust Systems Night", city="Bengaluru", spots_left=12))
    assert v.tier == HIGH and v.filling


def test_sold_out_is_not_filling(score):
    v = score(ev(title="Rust Systems Night", city="Bengaluru", spots_left=0, sold_out=True))
    assert v.tier == DIGEST and not v.filling and "full — waitlist only" in v.reasons


def test_big_bangalore_prize_is_instant(score):
    v = score(ev(source="unstop", title="Inceptrix 3.0", city="Bangalore", mode="hybrid", kind="hackathon",
                 prize_inr=250000, prize_data=True, tech_source=True))
    assert v.tier == HIGH and "₹2,50,000 prize pool" in v.reasons


def test_restricted_event_is_ignored(score):
    crown = next(e for e in meetup.parse(text("meetup_hackathon.html")) if e.title == "Crown Royale")
    assert score(crown).tier == IGNORE


def test_call_for_proposals_is_ignored(score):
    v = score(ev(source="hasgeek", title="Rootconf 2026 Annual Conference: Call for Proposals",
                 city="Bangalore & Hybrid", tech_source=True))
    assert v.tier == IGNORE


def test_non_tech_bangalore_event_is_ignored(score):
    assert score(ev(title="Sunday Brunch Social", city="Bengaluru")).tier == IGNORE


def test_event_closed_to_your_college_is_kept(score):
    v = score(ev(source="meetup", title="CodeSprint", city="Bengaluru", tech_source=True,
                 description="A coding contest. This event is exclusively open to CHRIST (Deemed to be University) students."))
    assert v.tier != IGNORE and "open to your college only" in v.reasons


def test_event_closed_to_another_college_is_still_ignored(score):
    v = score(ev(source="meetup", title="CodeSprint", city="Bengaluru", tech_source=True,
                 description="This event is exclusively open to RV University students. Judges from Christ University."))
    assert v.tier == IGNORE


def test_event_held_at_your_college_is_tagged(score):
    v = score(ev(source="unstop", title="Hack Christ", city="Bangalore", kind="hackathon", tech_source=True,
                 prize_data=True, venue="Christ University, Hosur Road"))
    assert "at your college" in v.reasons


def test_students_of_your_college_phrasing_is_kept(score):
    v = score(ev(source="meetup", title="Cloud Jam", city="Bengaluru", tech_source=True,
                 description="Only for students of Christ University, Bangalore. Bring your laptop."))
    assert v.tier != IGNORE and "open to your college only" in v.reasons


def test_known_city_takes_precedence_over_the_title(score):
    e = ev(title="Bangalore Builders Meetup", source="meetup", city="Pune", tech_source=True)
    assert score(e).tier == IGNORE


@pytest.mark.parametrize("city, venue, mode, eligible", [
    ("", "Workshop Space, Whitefield", "offline", True),
    ("Bengaluru", "Community Center", "hybrid", True),
    ("", "", "offline", False),
    ("", "MG Road", "offline", False),
    ("Pune", "Workshop Space, Whitefield", "offline", False),
    ("", "", "online", True),
    ("Pune", "", "online", True),
    ("Pune", "", "hybrid", False),
    ("", "", "", False),
])
def test_location_uses_city_or_venue_even_for_high_priority_events(score, city, venue, mode, eligible):
    result = score(ev(title="DevFest Bengaluru", city=city, venue=venue, mode=mode, tech_source=True))
    assert (result.tier == HIGH) is eligible
