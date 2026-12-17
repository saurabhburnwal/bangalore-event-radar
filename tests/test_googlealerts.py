from datetime import datetime, timedelta, timezone
from html import escape
from unittest.mock import Mock
from urllib.parse import urlencode

import pytest

from radar import runner, state
from radar.models import Event
from radar.sources import googlealerts

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def entry(url, title, snippet):
    redirect = "https://www.google.com/url?" + urlencode({"url": url, "usg": "example"})
    return (f'<entry><title>{escape(title)}</title><link href="{escape(redirect, quote=True)}"/>'
            f'<content>{escape(snippet)}</content><published>{NOW.isoformat()}</published></entry>')


def test_google_leads_use_public_listing_urls_and_match_radar_preferences():
    items = [
        entry("https://example-hack.devpost.com/?utm_source=alert",
              "<b>Example</b> Hackathon", "Virtual hackathon. Teams of 3–4 members."),
        entry("https://myeventmitra.co.in/events/EVT42", "Volunteers needed in Bengaluru", "Pay is ₹800 per day."),
        entry("https://wrong-city.devpost.com/", "Virtual hackathon", "The finale is in person in Delhi."),
        entry("https://big-teams.devpost.com/", "Virtual hackathon", "Minimum 5 members per team."),
        entry("https://myeventmitra.co.in/events/EVT43", "Volunteers needed in Bengaluru", "Travel reimbursement only."),
        entry("https://devpost.com/software/hack-project", "Virtual hackathon", "This is a project."),
        entry("https://example.com/", "Virtual hackathon", "This points outside the supported sites."),
    ]
    feed = f'<feed xmlns="http://www.w3.org/2005/Atom">{"".join(items)}</feed>'
    events = googlealerts.parse(feed, NOW)
    leads = [(ev.url, reasons) for ev in events if (reasons := googlealerts.evidence(ev, 4))]
    assert leads == [
        ("https://example-hack.devpost.com/", ["online in listing", "team 3–4"]),
        ("https://myeventmitra.co.in/events/EVT42", ["Bengaluru", "Pay is ₹800 per day"]),
    ]
    assert len(events) == 5


def test_google_delivery_retries_and_saves_only_delivery_key(cfg):
    class Notifier:
        sent = []
        fail = True

        def send(self, body, url=None):
            if self.fail:
                raise RuntimeError("send failed")
            self.sent.append(body)

    url = "https://example-hack.devpost.com/"
    item = entry(url, "Private alert title", "Virtual hackathon. Teams of 3–4 members.")
    events = googlealerts.parse(f'<feed xmlns="http://www.w3.org/2005/Atom">{item}</feed>', NOW)
    results = {"googlealerts": events}
    saved = state.empty()
    saved["initialized"] = True
    notifier = Notifier()
    assert runner.poll(results, saved, cfg, notifier, NOW).errors
    notifier.fail = False
    assert runner.poll(results, saved, cfg, notifier, NOW).alerted == ["Private alert title"]
    assert url in notifier.sent[0] and "Check availability" in notifier.sent[0]
    assert runner.poll(results, saved, cfg, notifier, NOW).alerted == []
    assert saved["gigs"] == {}
    dump = state.dumps(saved)
    assert "Private alert title" not in dump and url not in dump


def test_paid_gig_saved_even_after_delivery_and_expires_from_first_seen(cfg, tmp_path):
    path = tmp_path / "seen.json"
    gig = Event("googlealerts", "g", "Bengaluru " + "x" * 140, "https://myeventmitra.co.in/events/EVT1",
                description="Daily Pay: ₹750. Private snippet.", kind="volunteer")
    saved = state.empty()
    saved["initialized"] = True
    saved["cache"]["googlealerts"] = {"g": "2026-12-03"}
    notifier = Mock()

    def poll(days, leads):
        runner.poll({"googlealerts": leads}, saved, cfg, notifier, NOW + timedelta(days=days),
                    checkpoint=lambda: state.save(path, saved))
        return state.load(path)["gigs"]

    assert poll(0, [gig]) == {"g": {
        "title": gig.title[:140], "url": gig.url, "pay": "Daily Pay: ₹750", "first_seen": "2026-12-03",
    }}
    gig.title = "Bengaluru staff"
    updated = poll(7, [gig])["g"]
    assert updated["title"] == gig.title and updated["first_seen"] == "2026-12-03"
    assert poll(8, []) == {}
    notifier.send.assert_not_called()


def test_paid_gig_saved_when_delivery_fails(cfg):
    gig = Event("googlealerts", "g", "Staff in Bengaluru", "https://myeventmitra.co.in/events/EVT1",
                description="Daily Pay: ₹750", kind="volunteer")
    saved = state.empty()
    saved["initialized"] = True
    notifier = Mock()
    notifier.send.side_effect = RuntimeError("send failed")
    assert runner.poll({"googlealerts": [gig]}, saved, cfg, notifier, NOW).errors == ["send failed"]
    assert saved["gigs"]["g"]["pay"] == "Daily Pay: ₹750"
    assert "g" not in saved["cache"]["googlealerts"]


_VENUE = "Prestige Technostar, Doddanakundi Industrial Area 2, Phase 1, Doddanekkundi, Bengaluru, Karnataka 560048"


@pytest.mark.parametrize("title, snippet, pay", [
    # Wording taken from real My Event Mitra page descriptions.
    (f"Registration in {_VENUE} | Exhibition Event",
     f"Registration needed for Exhibition Event in {_VENUE}. Daily Pay: ₹750. Reporting: 10 AM to 6 PM.",
     "Daily Pay: ₹750"),
    ("Store Excutive - Job Opening",
     "Store Excutive needed for Job Opening in Phoenix Mall Of Asia, Bengaluru. Daily Pay Provided.",
     "daily pay (amount not listed)"),
    ("Promoter wanted, Bengaluru", "Salary: ₹900 per day.", "Salary: ₹900 per day"),
])
def test_paid_event_staff_jobs_need_not_say_volunteer(title, snippet, pay):
    ev = Event("googlealerts", "x", title, "https://myeventmitra.co.in/events/EVT1", description=snippet, kind="volunteer")
    assert googlealerts.evidence(ev, 4) == ["Bengaluru", pay]


@pytest.mark.parametrize("snippet", [
    "Exhibition in Bengaluru. Entry fee ₹750 per day.",
    "Exhibition in Bengaluru. Tickets ₹750/day.",
    "You pay ₹500 to register in Bengaluru.",
    "Volunteers needed in Bengaluru. Unpaid.",
    "Event staff in Bengaluru. Daily Pay: ₹0.",
    "Event staff in Bengaluru. Travel reimbursement only.",
    "Volunteers needed in Bengaluru.",
])
def test_fees_and_unpaid_listings_are_not_gigs(snippet):
    ev = Event("googlealerts", "x", "Event in Bengaluru", "https://myeventmitra.co.in/events/EVT1",
               description=snippet, kind="volunteer")
    assert googlealerts.evidence(ev, 4) == []


@pytest.mark.parametrize("link, expected", [
    ("https://internshala.com/competitions/hack-with-bangalore-4-0/?utm=x", ("https://internshala.com/competitions/hack-with-bangalore-4-0", "hackathon")),
    ("https://internshala.com/competitions/hackathons/", None),
    ("https://internshala.com/competitions/?p=12615", None),
    ("https://internshala.com/competitions/wp-json/wp/v2/posts/3729", None),
    ("https://in.indeed.com/viewjob?jk=0123456789abcdef&from=serp", ("https://in.indeed.com/viewjob?jk=0123456789abcdef", "job")),
    ("https://in.indeed.com/Part-Time-Event-jobs-in-Bangalore,-Karnataka", None),
    ("https://apna.co/job/bengaluru-bangalore/event-associate-96471330", ("https://apna.co/job/bengaluru-bangalore/event-associate-96471330", "job")),
    ("https://apna.co/jobs/legal-regulatory-jobs", None),
    ("https://growthx.club/events/vision-hack", ("https://growthx.club/events/vision-hack", "event")),
    ("https://growthx.club/events/home", None),
    ("https://growthx.club/events", None),
    ("https://dorahacks.io/hackathon/some-hack/detail", ("https://dorahacks.io/hackathon/some-hack/detail", "hackathon")),
    ("https://hackquest.io/en/hackathons/Hack4Bengal-30", ("https://hackquest.io/en/hackathons/Hack4Bengal-30", "hackathon")),
    ("https://lablab.ai/event/some-event", ("https://lablab.ai/event/some-event", "hackathon")),
    ("https://evil.example/events/vision-hack", None),
    ("http://growthx.club/events/vision-hack", None),
])
def test_alert_links_from_sites_that_forbid_scraping_are_recognised(link, expected):
    redirect = "https://www.google.com/url?" + urlencode({"url": link, "usg": "x"})
    assert googlealerts.listing_url(redirect) == expected


def lead(url, kind, title, snippet):
    return Event("googlealerts", "x", title, url, description=snippet, kind=kind)


@pytest.mark.parametrize("kind, title, snippet, expected", [
    ("job", "Event Associate - Bengaluru", "Weekend event associate. ₹1,000 - ₹1,500 per day. Bengaluru.", ["Bengaluru", "₹1,000 - ₹1,500 per day"]),
    ("job", "Promoter, Bengaluru", "Exhibition promoter. Pay: ₹900 per day", ["Bengaluru", "Pay: ₹900 per day"]),
    ("job", "Event Associate - Bengaluru", "Weekend event associate. ₹15,000 - ₹38,000 monthly.", ["Bengaluru", "₹15,000 - ₹38,000 monthly"]),
    ("job", "Software Engineer, Bengaluru", "Build backend services. ₹1,000 per day.", []),      # not event work
    ("job", "Event Associate - Mumbai", "Weekend event associate. ₹1,000 per day.", []),         # not Bengaluru
    ("job", "Event Associate - Bengaluru", "Weekend event associate. Salary not disclosed.", []),
    ("job", "Event Volunteer - Bengaluru", "Unpaid event volunteer. ₹0 per day.", []),
    ("event", "Vision Hack", "Offline build day in Bengaluru.", ["Bengaluru"]),
    ("event", "NRI Homecoming Meetup", "Meetup in Pune.", []),
])
def test_job_board_and_growthx_leads_need_bengaluru_and_a_reason(kind, title, snippet, expected):
    assert googlealerts.evidence(lead("https://example.com/x", kind, title, snippet), 4) == expected


def test_competition_sites_need_a_hackathon_and_a_place():
    url = "https://internshala.com/competitions/hack-with-bangalore-4-0"
    assert googlealerts.evidence(lead(url, "hackathon", "Hack With Bangalore 4.0", "In-person hackathon in Bengaluru."), 4) == ["Bengaluru", "check team size"]
    assert googlealerts.evidence(lead(url, "hackathon", "Case Study Competition", "Held in Bengaluru."), 4) == []
    assert googlealerts.evidence(lead(url, "hackathon", "Mumbai Hackathon", "In-person at IIT Bombay."), 4) == []


def test_site_label_names_each_site():
    assert [googlealerts.site_label(u) for u in (
        "https://in.indeed.com/viewjob?jk=0123456789abcdef", "https://apna.co/job/x/y-1", "https://growthx.club/events/a",
        "https://internshala.com/competitions/a", "https://myeventmitra.co.in/events/EVT1", "https://x.devpost.com/",
        "https://other.example/")] == ["Indeed", "Apna", "GrowthX", "Internshala", "My Event Mitra", "Devpost", "Google Alerts"]
