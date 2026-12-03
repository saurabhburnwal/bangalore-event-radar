from datetime import datetime, timezone
from html import escape
from urllib.parse import urlencode

from radar import runner, state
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
    dump = state.dumps(saved)
    assert "Private alert title" not in dump and url not in dump
