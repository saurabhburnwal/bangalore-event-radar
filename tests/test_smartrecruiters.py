from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from radar import jobs, smartrecruiters as sr
from radar.http import Http, SourceError
from radar.util import https_url

NOW = datetime(2027, 1, 1, 10, tzinfo=timezone.utc)
BOARD = "Finch"
BASE = "https://api.smartrecruiters.com/v1/companies/Finch/postings"
LIST = BASE + "?country=in&limit=100&offset=0"
LINK = "https://jobs.smartrecruiters.com/Finch/123-backend-developer"
TITLE = "Backend Developer"


def posting(**changes):
    return {"id": "123", "company": {"identifier": BOARD, "name": "Finch Labs"}, "name": TITLE,
            "releasedDate": NOW.isoformat(), "location": {"country": "in", "city": "Bangalore"},
            "experienceLevel": {"id": "entry_level"}, "active": True, "visibility": "PUBLIC",
            "postingUrl": LINK, "jobAd": {"sections": {"jobDescription": {"text": "<p>Build APIs.</p>"},
                                                     "qualifications": {"text": "<p>Python.</p>"}}}, **changes}


def page(*rows):
    return {"offset": 0, "totalFound": len(rows), "content": list(rows)}


def test_page_filters_old_foreign_and_senior_before_details_and_keeps_closure_evidence():
    http = Mock()
    http.json.return_value = page(
        posting(typeOfEmployment={"id": "internship"}), posting(id="2", active=False),
        posting(id="3", visibility="PRIVATE"), posting(id="4", location={"country": "us", "remote": True}),
        posting(id="5", releasedDate=(NOW - timedelta(days=121)).isoformat()), posting(id="6", releasedDate=None),
        posting(id="7", experienceLevel={"id": "mid_senior_level"}))
    rows, more = sr.listings(http, BOARD, 1, NOW)
    http.json.assert_called_once_with(LIST)
    assert not more and rows[0]["employmentType"] == "Intern"
    assert rows[1:] == [{"id": "2", "status": "closed"}, {"id": "3", "status": "closed"}]


@pytest.mark.parametrize("response", [
    dict(page(), totalFound=1), dict(page(), offset=100), dict(page(), totalFound=-1), {},
    page(posting(company={"identifier": "Other", "name": "Finch Labs"})), page(posting(id="abc")),
])
def test_incomplete_or_wrong_board_cannot_establish_absence(response):
    http = Mock()
    http.json.return_value = response
    with pytest.raises(SourceError):
        sr.listings(http, BOARD, 1, NOW)


@pytest.mark.parametrize("changes", [
    {"id": "124"}, {"name": "Different role"}, {"location": {"country": "us"}},
    {"company": {"identifier": "Another", "name": "Finch Labs"}}, {"jobAd": {}},
    {"postingUrl": LINK.replace("https:", "http:")}, {"postingUrl": LINK.replace("123", "1234")},
    {"postingUrl": LINK.replace("/Finch/", "/Other/")}, {"postingUrl": LINK.replace(".com/", ".com.example/")},
])
def test_detail_rejects_other_jobs_and_untrusted_destinations(changes):
    http = Mock()
    http.json.return_value = posting(**changes)
    with pytest.raises(SourceError):
        sr.detail(http, BOARD, "123", TITLE)
    http.json.assert_called_once_with(BASE + "/123")


@pytest.fixture
def feed(cfg, monkeypatch):
    pages = {LIST: page(posting()), BASE + "/123": posting()}
    calls = []
    state = {}
    settings = {**cfg, "jobs": {"boards": {"smartrecruiters": [BOARD]}}}

    def read(http, url):
        assert https_url(url, http.source)
        if http.source == "unstop":
            return {"data": {"current_page": 1, "last_page": 1, "data": []}}
        calls.append(url)
        return pages[url]

    monkeypatch.setattr(Http, "json", read)

    def refresh(hours=0):
        at = NOW + timedelta(hours=hours)
        jobs.refresh(state, settings, at)
        return jobs.catalog(state["jobs"], at)

    return pages, calls, refresh


@pytest.mark.parametrize("name,value", [("active", False), ("visibility", "PRIVATE"),
                                         ("active", None), ("visibility", None)])
def test_only_confirmed_public_details_can_be_published(feed, name, value):
    pages, calls, refresh = feed
    if value is None:
        pages[BASE + "/123"].pop(name)
    else:
        pages[BASE + "/123"][name] = value
    assert not refresh()
    assert calls == [LIST, BASE + "/123"]


def test_refresh_requires_fresh_matching_detail_on_title_change_then_removes_closed(feed):
    pages, calls, refresh = feed
    job, = refresh()
    assert (job["id"], job["company"], job["kind"], job["place"]) == (
        "smartrecruiters:Finch:123", "Finch Labs", "job", "Bengaluru")
    assert job["apply_url"] == job["url"] == LINK
    assert job["requirements"] == "Python." and "Build APIs." in job["summary"]
    assert job["closes"] is job["exp_min"] is job["pay_min"] is job["pay_max"] is job["paid"] is None
    assert not job["batch"] and not job["fee"]
    pages[LIST] = page(posting(name="Frontend Developer"))
    assert not refresh(1)
    assert calls == [LIST, BASE + "/123"] * 2
    pages[BASE + "/123"] = posting(name="Frontend Developer", postingUrl=LINK.replace("backend", "frontend"))
    updated, = refresh(2)
    assert updated["title"] == "Frontend Developer" and "frontend" in updated["url"]
    pages[LIST] = page(posting(active=False))
    assert not refresh(3)
    assert calls[-1] == LIST


def test_public_title_whitespace_is_harmless_but_senior_requirements_override_an_entry_label(feed):
    pages, _, refresh = feed
    pages[BASE + "/123"]["name"] += " "
    assert len(refresh()) == 1
    pages[LIST] = page(posting(releasedDate=(NOW + timedelta(hours=1)).isoformat()))
    pages[BASE + "/123"]["jobAd"]["sections"]["qualifications"]["text"] = "8 years of cloud experience."
    assert refresh(1) == []
