"""Tests for Devpost and HackerEarth source readers."""
from radar.sources import devpost, hackerearth
from radar.util import https_url


def test_devpost_https_url_allows_subdomains():
    assert https_url("https://kiroween.devpost.com/", "devpost")
    assert https_url("https://devpost.com/api/hackathons", "devpost")
    assert not https_url("https://evil.example.com/", "devpost")


def test_devpost_parse_period_formats():
    s1, e1 = devpost.parse_period("Oct 30 - Dec 04, 2026")
    assert (s1.year, s1.month, s1.day) == (2026, 10, 30)
    assert (e1.year, e1.month, e1.day) == (2026, 12, 4)

    s2, e2 = devpost.parse_period("Nov 11, 2026 - Jan 11, 2027")
    assert (s2.year, s2.month, s2.day) == (2026, 11, 11)
    assert (e2.year, e2.month, e2.day) == (2027, 1, 11)

    s3, e3 = devpost.parse_period("Dec 04 - 05, 2026")
    assert (s3.month, s3.day, e3.month, e3.day) == (12, 4, 12, 5)

    s4, e4 = devpost.parse_period("Dec 08, 2026")
    assert (s4.month, s4.day, e4.hour, e4.minute) == (12, 8, 23, 59)


def test_devpost_parse_prize_currencies():
    assert devpost.parse_prize("$<span data-currency-value>10,000</span>", 88) == 880000
    assert devpost.parse_prize("₹ <span data-currency-value>50,000</span>", 88) == 50000
    assert devpost.parse_prize("$<span data-currency-value>0</span>", 88) == 0


def test_devpost_parse_detail_json_ld():
    html = """
    <html><head>
    <script type="application/ld+json">
    {
      "@type": "Event",
      "name": "Circuitbreak 2026",
      "startDate": "2026-12-08T09:00:00+05:30",
      "endDate": "2026-12-09T18:00:00+05:30",
      "description": "<p>Build cybersecurity tools in Bengaluru.</p>",
      "location": {
        "@type": "Place",
        "name": "Gear Innovative International School",
        "address": {
          "@type": "PostalAddress",
          "addressLocality": "Bengaluru",
          "streetAddress": "Outer Ring Rd, Bengaluru"
        }
      }
    }
    </script></head></html>
    """
    detail = devpost.parse_detail(html)
    assert detail["city"] == "Bengaluru"
    assert "Gear Innovative International School" in detail["venue"]
    assert "cybersecurity tools" in detail["desc"]


def test_devpost_fetch_skips_invite_only_and_caches_local_details():
    class FakeHttp:
        def __init__(self):
            self.detail_calls = 0

        def json(self, url):
            if "search=bengaluru" in url:
                return {
                    "meta": {"total_count": 2, "per_page": 9},
                    "hackathons": [
                        {
                            "id": 101,
                            "title": "BLR AI Hack",
                            "url": "https://blr-ai.devpost.com/",
                            "displayed_location": {"icon": "map-marker-alt", "location": "Some Hall"},
                            "submission_period_dates": "Dec 10 - Dec 11, 2026",
                            "themes": [{"name": "Machine Learning/AI"}],
                            "prize_amount": "$<span data-currency-value>1,000</span>",
                            "registrations_count": 120,
                            "organization_name": "AI Guild",
                            "invite_only": False,
                        },
                        {
                            "id": 102,
                            "title": "Closed Hack",
                            "url": "https://closed.devpost.com/",
                            "displayed_location": {"icon": "map-marker-alt", "location": "Bengaluru"},
                            "invite_only": True,
                        },
                    ],
                }
            return {"meta": {"total_count": 0, "per_page": 9}, "hackathons": []}

        def text(self, url):
            self.detail_calls += 1
            return '<script type="application/ld+json">{"@type":"Event","location":{"name":"Some Hall","address":{"addressLocality":"Bengaluru"}}}</script>'

    cache = {}
    http = FakeHttp()
    events = devpost.fetch(http, {"local_pages": 1, "online_pages": 1, "usd_inr": 88}, cache)
    assert len(events) == 1
    ev = events[0]
    assert ev.city == "Bengaluru"
    assert ev.prize_inr == 88000
    assert ev.extra["themes"] == ["Machine Learning/AI"]
    assert http.detail_calls == 1

    # Second call uses cache
    devpost.fetch(http, {"local_pages": 1, "online_pages": 1, "usd_inr": 88}, cache)
    assert http.detail_calls == 1


def test_hackerearth_parse():
    payload = {
        "response": [
            {
                "title": "ContextCon: Remember Everything",
                "description": "<p>Build agentic memory apps.</p>",
                "url": "https://www.hackerearth.com/challenges/hackathon/contextcon-remember-everything/",
                "status": "ONGOING",
                "college": False,
                "start_utc_tz": "2026-11-07 13:30:00+00:00",
                "end_utc_tz": "2027-01-17 17:30:00+00:00",
                "challenge_type": "Monthly Challenges",
            },
            {
                "title": "Old Ended Challenge",
                "description": "<p>Done.</p>",
                "url": "https://www.hackerearth.com/challenges/hackathon/old-challenge/",
                "status": "ENDED",
            },
        ]
    }
    events = hackerearth.parse(payload)
    assert len(events) == 1
    ev = events[0]
    assert ev.source == "hackerearth"
    assert ev.native_id == "contextcon-remember-everything"
    assert ev.kind == "hackathon"
    assert ev.mode == "online"
    assert ev.start.year == 2026 and ev.end.year == 2027
