"""Parsers against real responses saved on 2026-11-11."""
from datetime import datetime, timezone

import pytest

from conftest import data, text

from radar.http import SourceError
from radar.sources import MAY_BE_EMPTY, SOURCES, devevents, devfolio, gdg, hack2skill, hackbriven, hasgeek, luma, meetup, mlh, reskilll, unstop
from radar.util import event_url, https_url


def by_title(events, prefix):
    return next(e for e in events if e.title.startswith(prefix))


def test_luma():
    evs = luma.parse(data("luma.json"))
    assert len(evs) == 17
    e = by_title(evs, "Build Out Loud")
    assert e.city == "Bengaluru" and e.spots_left == 295 and e.url == "https://luma.com/" + e.url.rsplit("/", 1)[1]
    assert e.start.isoformat().startswith("2026-11-15")
    full = by_title(evs, "AI Tools that Earn")
    assert full.sold_out


def test_luma_calendar_uses_same_format():
    assert any("Bolna" in e.org for e in luma.parse(data("luma_calendar.json")))


def test_meetup_spots_and_venue():
    evs = meetup.parse(text("meetup.html"))
    assert len(evs) == 11
    ibm = by_title(evs, "[in-person] Polyglot day")
    assert "IBM" in ibm.venue and ibm.spots_left == 9 and ibm.mode == "offline"
    atlassian = by_title(evs, "Agentic AI in Practice")
    assert atlassian.sold_out and "Atlassian" in atlassian.venue
    assert by_title(evs, "AWS Certificate Preparation").mode == "online"


def test_unstop_prizes_and_ppi():
    evs, last = unstop.parse(data("unstop.json"))
    assert last == 7 and len(evs) >= 25
    bs = by_title(evs, "BuildSprint")
    assert bs.ppi and bs.prize_inr == 35000 and "internship" in bs.perks
    inc = by_title(evs, "Inceptrix 3.0")
    assert inc.city == "Bangalore" and inc.prize_inr == 250000 and inc.mode == "hybrid"
    assert inc.reg_deadline is not None and inc.kind == "hackathon"
    assert (inc.team_min, inc.team_max) == (4, 5) and (bs.team_min, bs.team_max) == (1, 1)


def test_unstop_says_who_may_enter():
    listing = data("unstop.json")
    rows = listing["data"]["data"]
    rows[0]["filters"] = [{"type": "eligible", "name": "School Students"}, {"type": "category", "name": "Coding"}, None]
    rows[1]["filters"] = None
    evs, _ = unstop.parse(listing)
    assert evs[0].open_to == ("School Students",) and evs[1].open_to == ()


def test_unstop_round_lists():
    # CODERED'26 (hybrid, Yelahanka): idea submission → online evaluation → on-campus sprint.
    d = unstop.parse_detail(data("unstop_competition_codered.json"))
    assert d["screen"] is True
    assert d["rounds"].startswith("Round 1 (Idea Submission) (online) → Round 2")
    assert d["rounds"].endswith("(in person)")
    # WIE HackEarth: a "Registration Timeline" step filed as an offline round, then a PPT submission.
    assert unstop.parse_detail(data("unstop_competition_wie_hackearth.json"))["screen"] is True
    # A CTF with only an offline round: no screening.
    assert unstop.parse_detail(data("unstop_competition_ctf_davanagere.json"))["screen"] is False
    # Hacksmart (hybrid): Unstop's "Application Screening" is profile review and doesn't count, but the
    # online Round 1 of a hybrid event does.
    hs = unstop.parse_detail(data("unstop_competition_hacksmart.json"))
    assert hs["screen"] is True and "Application" not in hs["rounds"]
    assert unstop.parse_detail({"data": {"competition": {"rounds": []}}}) == {"screen": None, "rounds": ""}


class FakeHttp:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def json(self, url):
        self.calls.append(url)
        response = self.pages[url]
        if isinstance(response, Exception):
            raise response
        return response

    text = json


def test_unstop_fetches_round_lists_for_in_person_events_once_until_they_change():
    listing = data("unstop.json")
    listing["data"]["last_page"] = 1
    detail = data("unstop_competition_codered.json")
    pages = {unstop.API.format(page=1): listing}
    in_person = [str(o["id"]) for o in listing["data"]["data"] if o["region"] != "online"]
    for i in in_person:
        pages[unstop.DETAIL.format(id=i)] = detail
    http, cache = FakeHttp(pages), {}
    evs = unstop.fetch(http, {"details_per_run": 100, "online_details_per_run": 0}, cache)
    assert len(http.calls) == 1 + len(in_person) and set(cache) == set(in_person)
    assert all(e.screening is True for e in evs if e.native_id in in_person)
    assert all(e.screening is None for e in evs if e.native_id not in in_person)
    http.calls.clear()
    unstop.fetch(http, {"online_details_per_run": 0}, cache)
    assert http.calls == [unstop.API.format(page=1)]  # cached: only the listing again
    listing["data"]["data"][0]["updated_at"] = "2099-01-01T00:00:00+05:30"
    http.calls.clear()
    unstop.fetch(http, {"online_details_per_run": 0}, cache)
    changed = str(listing["data"]["data"][0]["id"])
    assert http.calls == [unstop.API.format(page=1)] + ([unstop.DETAIL.format(id=changed)] if changed in in_person else [])


def test_unstop_detail_fetches_are_capped_per_run():
    listing = data("unstop.json")
    listing["data"]["last_page"] = 1
    pages = {unstop.API.format(page=1): listing}
    for o in listing["data"]["data"]:
        pages[unstop.DETAIL.format(id=o["id"])] = data("unstop_competition_codered.json")
    http, cache = FakeHttp(pages), {}
    unstop.fetch(http, {"details_per_run": 3}, cache)
    assert len(http.calls) == 1 + 3 and len(cache) == 3


@pytest.mark.parametrize("legacy_detail", [
    None,
    {"screen": None, "rounds": ""},
    {"screen": True, "rounds": "Legacy online round"},
])
def test_unstop_retries_failed_details_and_refreshes_legacy_cache(legacy_detail):
    listing = data("unstop.json")
    entry = next(o for o in listing["data"]["data"] if o["region"] != "online")
    listing["data"].update(data=[entry], last_page=1)
    listing_url = unstop.API.format(page=1)
    detail_url = unstop.DETAIL.format(id=entry["id"])
    event_id = str(entry["id"])
    old = {"u": entry.get("updated_at"), **legacy_detail} if legacy_detail is not None else None
    cache = {event_id: old} if old is not None else {}
    http = FakeHttp({listing_url: listing, detail_url: ConnectionError("temporary detail outage")})

    event, = unstop.fetch(http, {}, cache)
    assert event.screening is None
    assert cache.get(event_id) == old

    http.pages[detail_url] = data("unstop_competition_ctf_davanagere.json")
    event, = unstop.fetch(http, {}, cache)
    assert event.screening is False

    event, = unstop.fetch(http, {}, cache)
    assert event.screening is False
    assert http.calls == [listing_url, detail_url, listing_url, detail_url, listing_url]


def test_devfolio_listing_and_detail():
    listing = devfolio.parse_listing(text("devfolio.html"))
    assert len(listing) == 21
    detail = devfolio.parse_detail(text("devfolio_detail_devnexus2.html"))
    assert detail["city"] == "Kolkata"
    ev = devfolio.build(next(h for h in listing if h["slug"] == "devnexus2"), detail)
    assert ev.city == "Kolkata" and ev.reg_deadline is not None and ev.url == "https://devnexus2.devfolio.co/"


def test_devfolio_detail_team_size_and_rounds():
    d = devfolio.parse_detail(text("devfolio_detail_innerve11.html"))
    assert (d["team_min"], d["team_max"]) == (2, 4) and d["city"] == "Pune"
    assert "Idea submission round" in d["rounds"] and "*" not in d["rounds"]
    ev = devfolio.build({"slug": "innerve-11", "name": "Innerve 11", "is_online": False}, d)
    assert (ev.team_min, ev.team_max) == (2, 4) and ev.screening is None and ev.rounds


def test_gdg_chapter_and_detail():
    chapter, upcoming = gdg.parse_chapter(text("gdg.html"))
    assert chapter["title"] == "GDG Bangalore"
    assert [e["title"] for e in upcoming] == ["Flutter Meetup", "DevFest Bengaluru 2026"]
    detail = gdg.parse_detail(text("gdg_event_flutter.html"))
    assert detail["city"] == "Bengaluru" and "22nd Main" in detail["venue"]
    ev = gdg.build(chapter, upcoming[0], detail)
    assert ev.url.startswith("https://gdg.community.dev/events/details/")
    _, cloud = gdg.parse_chapter(text("gdg_cloud.html"))
    assert cloud and cloud[0]["title"] == "Devfest 2026"


def test_hasgeek_cards():
    evs = hasgeek.parse(text("hasgeek.html"))
    assert len(evs) == 13
    wis = by_title(evs, "Women in Systems")
    assert wis.venue == "Microsoft, Bengaluru" and wis.start.date().isoformat() == "2026-11-28"
    assert by_title(evs, "Sponsor Rootconf").mode == "online"
    assert wis.end.date().isoformat() == "2026-11-29"


def test_hasgeek_date_labels():
    p = hasgeek.parse_date_label
    assert p("28 Nov 2026, Bengaluru".split(",")[0]).day == 28
    assert p("20–21 Nov 2026").day == 20
    d = p("20 Nov–12 Dec 2026")
    assert (d.month, d.day) == (11, 20)
    d = p("28 Sep 2025–31 Dec 2026")
    assert (d.year, d.month) == (2025, 9)
    assert p("30 Dec–2 Jan 2027").year == 2026


def test_hackbriven():
    evs = hackbriven.parse(data("hackbriven_ongoing.json"))
    assert {e.title for e in evs} == {"Notion Workshop BLR", "Build Bengaluru 2.0"}
    assert by_title(evs, "Build Bengaluru").kind == "hackathon"
    assert hackbriven.parse(data("hackbriven_upcoming.json")) == []


def test_hackbriven_virtual_events_team_size_and_stages():
    evs = hackbriven.parse(data("hackbriven_ongoing_virtual.json"))
    bol = by_title(evs, "BOLBHARAT")
    assert bol.mode == "online"  # Hackbriven calls online events "virtual"
    assert (bol.team_min, bol.team_max) == (1, 1) and bol.screening is True and bol.rounds == "Round 1 (online)"
    notion = by_title(evs, "Notion Workshop")
    assert notion.mode == "offline" and notion.screening is None


def test_unstop_scores_read_pages_and_recovers_without_realert(cfg):
    from datetime import datetime, timezone
    from radar import health, runner, state
    from radar.notify import Console

    def page(n):
        return {"data": {"last_page": 4, "data": [{"id": n, "title": f"Campus Sprint {n}", "region": "offline",
                "address_with_country_logo": {"city": "Bangalore"}, "prizes": [{"cash": 150000}]}]}}

    pages = {unstop.API.format(page=n): page(n) for n in range(1, 5)}
    pages[unstop.API.format(page=3)] = RuntimeError()
    cache = {"unread": {}}
    http = FakeHttp(pages)
    settings = {"details_per_run": 0}
    batch = unstop.fetch(http, settings, cache)
    assert health.source_status("unstop", batch)[0] == "partial" and "unread" in cache
    now = datetime(2026, 11, 1, tzinfo=timezone.utc)
    saved = state.empty()
    first = runner.poll({"unstop": batch}, saved, cfg, Console(), now)
    assert len(first.scored) == len(first.alerted) == 3
    assert saved["health"]["sources"]["unstop"]["outcome"] == "partial"
    pages[unstop.API.format(page=3)] = page(3)
    batch = unstop.fetch(http, settings, cache)
    assert health.source_status("unstop", batch)[0] == "complete" and "unread" not in cache
    second = runner.poll({"unstop": batch}, saved, cfg, Console(), now)
    assert second.alerted == ["Campus Sprint 3"]


@pytest.mark.parametrize("reader,options,payload", [
    (luma, {"calendars": ["second"]}, "luma_calendar.json"),
    (meetup, {"urls": ["first", "second"]}, "meetup.html"),
    (gdg, {"chapters": ["first", "second"]}, "gdg.html"),
    (hackbriven, {}, "hackbriven_ongoing.json"),
])
def test_independent_listing_pages_survive_first_failure(reader, options, payload):
    from radar.health import source_status
    class Feed:
        calls = 0
        def read(self, url):
            self.calls += 1
            if self.calls == 1:
                raise ConnectionError()
            return data(payload) if payload.endswith(".json") else text(payload)
        text = json = read

    cache = {"unread": {}}
    batch = reader.fetch(Feed(), options, cache)
    assert source_status(reader.__name__.split(".")[-1], batch)[0] == "partial"
    assert batch and "unread" in cache


def test_cancellation_requires_explicit_event_signal():
    listing = data("hackbriven_ongoing.json")
    event = listing["events"][0]
    event["registrationStatus"] = "cancelled"
    assert not hackbriven.parse(listing)[0].cancelled
    event["eventStatus"] = "cancelled"
    assert hackbriven.parse(listing)[0].cancelled
    listing = data("luma.json")
    listing["entries"][0]["event"]["canceled_at"] = "2026-11-25T06:00:00Z"
    assert luma.parse(listing)[0].cancelled


def test_empty_feed_requires_a_valid_listing():
    from radar.http import SourceError
    assert hackbriven.parse({"events": []}) == []
    with pytest.raises(SourceError):
        hackbriven.parse({"message": "temporarily offline"})
    with pytest.raises(SourceError):
        gdg.parse_chapter(text("gdg_event_flutter.html"))


@pytest.mark.parametrize("region, mode", [("remote", "online"), ("hybrid", "hybrid"), ("", "")])
def test_unstop_requires_explicit_remote_format(region, mode):
    listing = {"data": {"data": [{"id": 1, "title": "Test contest", "region": region}]}}
    events, _ = unstop.parse(listing)
    assert events[0].mode == mode


def test_hybrid_lists_with_online_word_keep_the_physical_component():
    listing = data("luma.json")
    listing["entries"][0]["event"]["location_type"] = "hybrid"
    assert luma.parse(listing)[0].mode == "hybrid"
    chapter, events = gdg.parse_chapter(text("gdg.html"))
    event = dict(events[0], event_type_title="Hybrid (in-person and online)")
    assert gdg.build(chapter, event, {}).mode == "hybrid"


def test_luma_follows_encoded_cursor_and_keeps_unique_category_events():
    import json
    from urllib.parse import urlencode

    first, second, category = data("luma.json")["entries"][:3]
    place = luma.DISCOVER.format(place="city")
    cursor = "next cursor+"
    page_two = place + "&" + urlencode({"pagination_cursor": cursor})

    class Feed(FakeHttp):
        def text(self, url):
            assert url == luma.CATEGORY + "ai"
            props = {"props": {"pageProps": {"initialEvents": [second, category]}}}
            return '<script id="__NEXT_DATA__">' + json.dumps(props) + '</script>'

    http = Feed({
        place: {"entries": [first], "has_more": True, "next_cursor": cursor},
        page_two: {"entries": [second], "has_more": True, "next_cursor": "another"},
    })
    options = {"place_id": "city", "max_pages": 2, "bengaluru_categories": ["ai"]}
    batch = luma.fetch(http, options, {})
    assert len(batch) == 3 and not batch.failures
    assert http.calls == [place, page_two]


@pytest.mark.parametrize("next_page", [RuntimeError(), {"entries": [], "has_more": True, "next_cursor": "next"}])
def test_luma_keeps_readable_events_when_pagination_stalls(next_page):
    from radar.health import source_status

    place = luma.DISCOVER.format(place="city")
    http = FakeHttp({
        place: {"entries": data("luma.json")["entries"][:1], "has_more": True, "next_cursor": "next"},
        place + "&pagination_cursor=next": next_page,
    })
    batch = luma.fetch(http, {"place_id": "city"}, {})
    assert len(batch) == 1 and len(http.calls) == 2
    assert source_status("luma", batch)[0] == "partial"


@pytest.mark.parametrize("limit", [1, 2])
def test_hackbriven_respects_page_limit_in_both_phases(cfg, limit):
    pages = {}
    for phase in ("upcoming", "ongoing"):
        for index in range(1, limit + 1):
            url = hackbriven.API.format(phase=phase, page=index)
            pages[url] = {"events": [{"slug": f"{phase}-{index}"}], "hasMore": index == 1}
    http = FakeHttp(pages)
    options = cfg["sources"]["hackbriven"] if limit == 1 else {"max_pages": limit}
    batch = hackbriven.fetch(http, options, {})
    assert len(batch) == 2 * limit
    assert http.calls == list(pages) and not batch.failures


def test_unstop_caps_open_listings_at_ten_pages(cfg):
    pages = {
        unstop.API.format(page=index): {"data": {"last_page": 12, "data": [{"id": index, "region": "online"}]}}
        for index in range(1, 13)
    }
    http = FakeHttp(pages)
    batch = unstop.fetch(http, cfg["sources"]["unstop"], {})
    assert len(batch) == 10 and http.calls[:10] == list(pages)[:10]
    assert http.calls[10:] == [unstop.DETAIL.format(id=i) for i in range(1, 6)]
    assert not batch.failures


def test_devevents_keeps_in_person_events_and_marks_hackathons():
    hacks = devevents.parse(text("devevents_hackathons.html"))
    inc, = hacks  # the online masterclass in the fixture is a promoted slot
    assert inc.title.startswith("Inceptrix") and inc.kind == "hackathon"
    assert inc.mode == "offline" and inc.city == "Bengaluru" and inc.venue == ""

    meets = devevents.parse(text("devevents_meetups.html"))
    assert len(meets) == 4 and all(e.kind == "" for e in meets)
    plat = by_title(meets, "Platform Engineering")
    assert plat.mode == "offline" and plat.city == "Bengaluru"
    assert plat.start.date().isoformat() == "2026-12-19" and plat.end.date().isoformat() == "2026-12-20"

    http = FakeHttp({
        devevents.URLS[0]: text("devevents_hackathons.html"),
        devevents.URLS[1]: text("devevents_meetups.html"),
    })
    batch = devevents.fetch(http, {}, {})
    assert not batch.failures and http.calls == list(devevents.URLS)
    assert len(batch) == 4  # the fixture lists "The Builders' Day Out" twice under different ids
    assert sum(1 for e in batch if e.title.startswith("The Builders' Day Out")) == 1
    assert all(e.tech_source and e.mode != "online" for e in batch)


def test_mlh_filters_india_and_digital_events_with_url_fallback():
    import json

    evs = mlh.parse(text("mlh.html"))
    assert [e.title for e in evs] == ["DeFy'27", "Techacks 5.0", "Makeathon 9.0"]
    defy = by_title(evs, "DeFy'27")
    assert defy.url == "https://defy.daocommunity.in" and defy.city == "Chennai"
    assert defy.mode == "offline" and defy.kind == "hackathon" and defy.tech_source

    payload = {
        "props": {
            "upcomingEvents": [
                {
                    "id": "1",
                    "slug": "global-hack",
                    "name": "Global Online Hack",
                    "startsAt": "2027-02-01T10:00:00Z",
                    "endsAt": "2027-02-02T10:00:00Z",
                    "url": "/events/global-hack/prizes",
                    "formatType": "digital",
                    "websiteUrl": None,
                    "venueAddress": {"city": "Boston", "country": "US"},
                    "organizationName": "MLH Org",
                },
                {
                    "id": "2",
                    "slug": "christ-hack",
                    "name": "Christ Hybrid Hack",
                    "startsAt": "2027-02-10T04:00:00Z",
                    "endsAt": "2027-02-11T12:00:00Z",
                    "url": "/events/christ-hack/prizes",
                    "formatType": "hybrid_physical",
                    "websiteUrl": "https://christ.example.in",
                    "venueAddress": {"city": "Bengaluru", "country": "IN", "venue": "Christ University"},
                    "organizationName": "Christ Dev",
                },
                {
                    "id": "3",
                    "slug": "austin-hybrid",
                    "name": "Austin Hybrid Hack",
                    "url": "/events/austin-hybrid/prizes",
                    "formatType": "hybrid_physical",
                    "websiteUrl": "https://austin.example.com",
                    "venueAddress": {"city": "Austin", "country": "US"},
                },
            ]
        }
    }
    inline = mlh.parse(f'<script data-page="app" type="application/json">{json.dumps(payload)}</script>')
    assert len(inline) == 2
    online = by_title(inline, "Global Online")
    assert online.mode == "online" and online.city == "" and online.venue == ""
    assert online.url == "https://www.mlh.com/events/global-hack/prizes" and online.org == "MLH Org"
    hybrid = by_title(inline, "Christ Hybrid")
    assert hybrid.mode == "hybrid" and hybrid.city == "Bengaluru" and hybrid.venue == "Christ University"
    assert hybrid.org == "Christ Dev" and hybrid.kind == "hackathon"
    with pytest.raises(SourceError):
        mlh.parse("<html></html>")


def test_reskilll_keeps_only_bengaluru_items_as_offline_hackathons():
    import json

    evs = reskilll.parse(text("reskilll.html"))
    assert [e.title for e in evs] == ["iQOO Hackathon 2026 - Bengaluru", "Buildathon - Bengaluru Tech Week 2026"]
    iqoo = by_title(evs, "iQOO")
    assert iqoo.mode == "offline" and iqoo.city == "Bengaluru" and iqoo.kind == "hackathon" and iqoo.tech_source
    assert iqoo.org == "iQOO" and iqoo.url == "https://iqoo-blr.reskilll.com/"
    assert iqoo.start.date().isoformat() == "2026-06-13" and iqoo.end.date().isoformat() == "2026-06-15"
    btw = by_title(evs, "Buildathon")
    assert btw.org == "Bengaluru Tech Week" and btw.url == "https://btw.mastryhub.com/"

    doc = {
        "@type": "CollectionPage",
        "mainEntity": {
            "itemListElement": [
                {
                    "name": "Future Builders",
                    "url": "https://reskilll.com/hack/bangalore-2027",
                    "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
                    "startDate": "2027-02-01",
                    "endDate": "2027-02-01",
                },
                {
                    "name": "Mumbai Summit",
                    "url": "https://reskilll.com/hack/mumbai-2027",
                    "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
                },
            ]
        },
    }
    matched, = reskilll.parse(f'<script type="application/ld+json">{json.dumps(doc)}</script>')
    assert matched.title == "Future Builders" and matched.mode == "offline" and matched.city == "Bengaluru"
    assert matched.kind == "hackathon"


def test_hack2skill_reads_both_lists_filters_expired_and_team_visibility():
    now = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
    evs = hack2skill.parse(data("hack2skill.json"), now=now)
    assert [e.native_id for e in evs] == ["nest3", "agentic-architect-accelerator-in", "irys_hackathon"]

    nest = by_title(evs, "NEST 3.0")
    assert nest.mode == "hybrid" and nest.city == "" and nest.kind == "hackathon" and nest.tech_source
    assert nest.team_min is None and nest.team_max is None
    assert nest.url == "https://hack2skill.com/event/nest3"
    assert nest.reg_deadline.astimezone(timezone.utc) == datetime(2027, 1, 24, 18, 29, tzinfo=timezone.utc)

    agentic = by_title(evs, "Agentic")
    assert agentic.mode == "online" and (agentic.team_min, agentic.team_max) == (1, 1)

    payload = {
        "data": {
            "flagshipEvents": [],
            "communityEvents": [
                {
                    "eventUrl": "blr-ai",
                    "title": "Bengaluru AI Summit",
                    "registrationEnd": "2099-03-01T18:30:00.000Z",
                    "tags": {
                        "mode": {"value": "IN_PERSON", "isHidden": False},
                        "teamSize": {"min": 2, "max": 4, "isHidden": False},
                    },
                }
            ],
        }
    }
    http = FakeHttp({hack2skill.API: payload})
    fetched = hack2skill.fetch(http, {}, {})
    assert http.calls == [hack2skill.API]
    assert len(fetched) == 1 and fetched[0].mode == "offline" and fetched[0].city == "Bengaluru"
    assert (fetched[0].team_min, fetched[0].team_max) == (2, 4)
    assert fetched[0].url == "https://hack2skill.com/event/blr-ai" and fetched[0].kind == "hackathon"


def test_new_sources_registration_order_and_url_safety():
    names = ["devevents", "mlh", "reskilll", "hack2skill"]
    assert list(SOURCES)[-4:] == names
    assert set(names) <= MAY_BE_EMPTY
    assert event_url("https://defy.daocommunity.in", "mlh") == "https://defy.daocommunity.in"
    assert event_url("https://btw.mastryhub.com/", "reskilll") == "https://btw.mastryhub.com/"
    assert https_url("https://defy.daocommunity.in", "mlh") == ""
    assert https_url("https://www.mlh.com/seasons/2027/events", "mlh") == "https://www.mlh.com/seasons/2027/events"
