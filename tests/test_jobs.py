from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from radar import jobs, state, web
from radar.http import Http, SourceError
from radar.sources import unstop
from radar.util import https_url

NOW = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
GREENHOUSE = jobs.BOARDS["greenhouse"].format(board="alpha")


def board_job(key=1, title="Software Engineer I", **fields):
    return {"id": key, "title": title, "location": {"name": "Bengaluru"},
            "absolute_url": f"https://example.org/{key}", "company_name": "Alpha", **fields}


def details(pages, key, **fields):
    pages[unstop.DETAIL.format(id=key)] = {"data": {"competition": {"details": "Build APIs.", **fields}}}


def listing(key=42, title="Backend Developer", **fields):
    return {"id": key, "title": title, "seo_url": f"https://unstop.com/jobs/demo-{key}",
            "region": "online", "organisation": {"name": "Demo"}, "registerCount": "10",
            "regnRequirements": {"end_regn_dt": "2027-01-11T00:00:00+05:30"},
            "filters": [{"type": "eligible", "name": "Fresher"}, {"type": "category", "name": "Other"}],
            "jobDetail": {"type": "hybrid", "locations": ["Bangalore", "Hyderabad"], "currency": "fa-rupee",
                          "show_salary": 1, "paid_unpaid": "paid", "pay_in": "annually",
                          "min_salary": 480000, "max_salary": 720000}, **fields}


@pytest.fixture
def feed(cfg, monkeypatch):
    pages, calls = {}, []
    settings = {**cfg, "jobs": {"boards": {}}}
    saved = state.empty()

    def fetch(http, url):
        assert https_url(url, http.source)
        query = parse_qs(urlsplit(url).query)
        key = (query["opportunity"][0], int(query["page"][0])) if "opportunity" in query else url
        calls.append(key)
        value = pages.get(key, [])
        if isinstance(value, Exception):
            raise value
        if isinstance(key, tuple) and isinstance(value, list):
            return {"data": {"current_page": key[1], "last_page": key[1], "data": value}}
        return value

    monkeypatch.setattr(Http, "json", fetch)
    def refresh(now=NOW):
        jobs.refresh(saved, settings, now)
        return web.build_catalog(saved, settings, now)["jobs"]
    return pages, calls, refresh, settings, saved


def test_unstop_filters_then_enriches_and_exports_only_contract_fields(feed):
    pages, calls, refresh, settings, saved = feed
    pages["jobs", 1] = [listing(), listing(2, "Business Development Associate"), listing(3, "AI Product Sales"),
                         listing(4, jobDetail={"type": "in_office", "locations": ["Mumbai"]}),
                         listing(5, "Data Entry Operator"), listing(6, regn_open=0), listing(7, "Web Designer")]
    details(pages, 6, regn_open=0)
    detail = unstop.DETAIL.format(id=42)
    pages[detail] = {"data": {"competition": {
        "details": "<p>Build tools.</p><h3>Requirements:</h3><ul><li>2026 and 2027 graduates.</li>"
                   "<li>Python needed.</li></ul><p>Benefits:</p><p>Training fee of ₹6,000.</p>",
        "regn_url": "https://example.org/apply", "job_detail": {"min_experience": 0}}}}
    job, = refresh()
    assert job == {
        "id": "unstop:42", "url": "https://unstop.com/jobs/demo-42", "apply_url": "https://example.org/apply",
        "title": "Backend Developer", "company": "Demo", "kind": "job", "mode": "hybrid",
        "place": "Bengaluru, Hyderabad", "paid": True, "pay_min": 40000, "pay_max": 60000, "exp_min": 0,
        "audience": ["Fresher"], "batch": [2026, 2027], "fee": "₹6,000", "fee_note": "Training fee of ₹6,000.",
        "entrants": 10, "closes": "2027-01-11T00:00:00+05:30", "first_seen": "2026-12-28",
        "summary": "Build tools. Requirements: 2026 and 2027 graduates. Python needed. Benefits: Training fee of ₹6,000.",
        "requirements": "2026 and 2027 graduates. Python needed.",
    }
    assert calls == [("internships", 1), ("jobs", 1), detail, unstop.DETAIL.format(id=6)]
    assert "unstop:6" not in saved["jobs"]["items"]
    assert not saved["events"] and not saved["sources"] and not saved["queue"]
    assert refresh(NOW + timedelta(minutes=59)) == [job] and len(calls) == 4
    pages["jobs", 1][0]["registerCount"] = 15
    updated, = refresh(NOW + timedelta(days=1))
    assert updated == dict(job, entrants=15)


def test_internships_hidden_pay_empty_entrants_and_long_detail(feed):
    pages, calls, refresh, _, _ = feed
    jd = dict(listing()["jobDetail"], type="wfh", locations=[], show_salary=0, pay_in="monthly")
    pages["internships", 1] = [listing(jobDetail=jd, registerCount=0)]
    pages[unstop.DETAIL.format(id=42)] = {"data": {"competition": {
        "regn_url": "javascript:bad()", "details": "<p>Summer Program 2029. Apply by 01/05/2028.</p>"
        "<p>Eligibility:</p>Graduating in 2027. 1-3 years of experience. " + "Skills " * 300 +
        ". A refundable security deposit is required."}}}
    job, = refresh()
    assert job["kind"] == "internship" and job["mode"] == "remote" and job["place"] == ""
    assert job["paid"] is True and job["pay_min"] is job["pay_max"] is job["entrants"] is None
    assert job["exp_min"] == 1 and job["batch"] == [2027] and job["apply_url"] == ""
    assert 0 < len(job["summary"]) <= 400 and 0 < len(job["requirements"]) <= 1200
    assert job["fee"] == "paid" and "security deposit" in job["fee_note"]


@pytest.mark.parametrize("message,years", [
    ("Class of 2027. 2026 and 2027 graduates. Graduating in 2028.", [2026, 2027, 2028]),
    ("2027 batch only. Applications end 2026-10-01.", [2027]),
    ("Program 2028. Apply by 28 August 2027. Graduate engineer.", []),
    ("Summer 2027 Graduate Program. Deadline 2026-05-01.", []),
    ("Graduation year: 2028. Batch of 2027.", [2027, 2028]),
    ("Applications due on 31 May 2027, graduates welcome.", []),
])
def test_graduation_years_only(message, years):
    assert jobs.graduation_years(message, now_year=NOW.year) == years


def test_boards_filter_before_detail_reads_and_use_embedded_descriptions(feed):
    pages, calls, refresh, settings, _ = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"], "lever": ["beta"], "ashby": ["gamma"]}
    gh = "https://boards-api.greenhouse.io/v1/boards/alpha/jobs"
    row = {"id": 1, "title": "Software Engineer I", "location": {"name": "Whitefield"},
           "company_name": "Alpha", "absolute_url": "https://example.org/1"}
    pages[gh] = {"jobs": [row, dict(row, id=2, title="Software Engineer II"),
                          dict(row, id=3, title="Sales Engineer Intern"),
                          dict(row, id=4, location={"name": "Remote, US"}),
                          dict(row, id=5, title="Senior Software Engineer I")]}
    pages[gh + "/1?pay_transparency=true"] = {"content": "&lt;p&gt;Build APIs.&lt;/p&gt;&lt;p&gt;About You&lt;/p&gt;"
                                   "&lt;p&gt;2027 graduates only.&lt;/p&gt;"}
    lever = {"id": "a", "text": "QA Automation Intern", "categories": {"location": "Remote"},
             "country": "IN", "workplaceType": "remote", "hostedUrl": "https://example.org/a",
             "applyUrl": "https://example.org/a/apply", "descriptionPlain": "Test apps.",
             "lists": [{"text": "Qualifications", "content": "<li>Python</li>"}],
             "salaryRange": {"min": 10000, "max": 14000, "currency": "INR", "interval": "per-month"}}
    pages["https://api.lever.co/v0/postings/beta?mode=json"] = [
        lever, dict(lever, id="b", country="US"), dict(lever, id="c", country="")]
    ashby = {"id": "x", "title": "Cloud DevOps Engineer", "employmentType": "Intern",
             "location": "Bengaluru", "workplaceType": "OnSite", "jobUrl": "https://example.org/x",
             "applyUrl": "https://example.org/apply", "descriptionPlain": "Build systems. No security deposit."}
    pages["https://api.ashbyhq.com/posting-api/job-board/gamma?includeCompensation=true"] = {
        "jobs": [ashby, dict(ashby, id="y", employmentType="FullTime"), dict(ashby, id="z", location="Mumbai")]}
    rows = {j["id"]: j for j in refresh()}
    assert set(rows) == {"greenhouse:alpha:1", "lever:beta:a", "ashby:gamma:x"}
    assert rows["greenhouse:alpha:1"]["requirements"] == "2027 graduates only."
    assert rows["greenhouse:alpha:1"]["batch"] == [2027] and len(calls) == 6
    assert rows["lever:beta:a"]["requirements"] == "Python" and rows["lever:beta:a"]["pay_max"] == 14000
    assert rows["lever:beta:a"]["apply_url"] == lever["applyUrl"]
    assert rows["ashby:gamma:x"]["fee"] == "" and rows["ashby:gamma:x"]["kind"] == "internship"
    assert rows["ashby:gamma:x"]["mode"] == "office" and rows["ashby:gamma:x"]["paid"] is None


def test_incomplete_listing_does_not_age_out_jobs_and_closures_take_effect_immediately(feed):
    pages, _, refresh, _, saved = feed
    pages["jobs", 1] = [listing(), listing(2), listing(3)]
    pages["internships", 1] = [listing(4)]
    for key in (42, 2, 3, 4):
        details(pages, key)
    assert len(refresh()) == 4
    pages["jobs", 1] = {"data": {"last_page": 2, "data": [listing(2, status="CLOSED"),
                                                            listing(3, regnRequirements={"end_regn_dt": "2026-12-26"})]}}
    pages["jobs", 2] = SourceError("outage")
    pages["internships", 1] = []
    assert len(refresh(NOW + HOUR)) == 2
    assert [j["id"] for j in refresh(NOW + 25 * HOUR)] == ["unstop:42"]
    pages["jobs", 2] = []
    assert refresh(NOW + 26 * HOUR)
    assert refresh(NOW + 49 * HOUR)
    assert not refresh(NOW + 50 * HOUR)
    assert not saved["sources"]


def test_timeout_resumes_pages_and_details_without_restarting(feed, monkeypatch):
    pages, calls, refresh, _, saved = feed
    clock = [0]
    monkeypatch.setattr(jobs, "monotonic", lambda: clock[0])
    old = Http.json
    def slow(http, url):
        clock[0] += 31
        return old(http, url)
    monkeypatch.setattr(Http, "json", slow)
    pages["jobs", 1] = {"data": {"last_page": 2, "data": [listing()]}}
    pages["jobs", 2] = [listing(2)]
    for i in (42, 2):
        pages[unstop.DETAIL.format(id=i)] = {"data": {"competition": {"details": "Build APIs."}}}
    refresh()
    assert len(calls) == 2 and saved["jobs"]
    refresh(NOW + HOUR)
    rows = refresh(NOW + 2 * HOUR)
    assert len(rows) == 2 and all(row["summary"] == "Build APIs." for row in rows)
    assert calls.count(("jobs", 1)) == calls.count(("jobs", 2)) == 1


def test_catalog_caps_only_public_rows_without_churning_first_seen_or_details(feed):
    pages, calls, refresh, settings, saved = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    for page in range(1, 9):
        ids = range((page - 1) * 30, page * 30)
        pages["jobs", page] = {"data": {"last_page": 8, "total": 240,
                                        "data": [listing(i, updated_at="v1") for i in ids]}}
        for key in ids:
            details(pages, key)
    pages[GREENHOUSE] = {"jobs": [board_job(i, updated_at="v1") for i in range(10)]}
    for i in range(10):
        pages[f"{GREENHOUSE}/{i}?pay_transparency=true"] = {"content": "Build APIs."}
    first = refresh()
    assert len(first) == 200 and sum(j["id"].startswith("greenhouse:") for j in first) == 10
    for day in (1, 2):
        calls.clear()
        assert refresh(NOW + day * 24 * HOUR) == first
        assert len(saved["jobs"]["items"]) == len(saved["jobs"]["versions"]) == 250
        assert {j["first_seen"] for j in saved["jobs"]["items"].values()} == {"2026-12-28"}
        assert len(calls) == 10  # nine listing pages plus the board
    live = web.build_catalog(saved, settings, NOW + timedelta(days=20))["jobs"]
    assert {j["id"] for j in live} == {f"greenhouse:alpha:{i}" for i in range(10)}


def test_catalog_prefers_internships_then_newest_at_the_limit(feed):
    pages, _, refresh, _, saved = feed
    pages["internships", 1] = [listing(1)]
    pages["jobs", 1] = [listing(i) for i in range(2, 201)]
    for i in range(1, 202):
        details(pages, i)
    refresh()
    pages["jobs", 1].append(listing(201))
    rows = refresh(NOW + 24 * HOUR)
    assert len(rows) == 200 and len(saved["jobs"]["items"]) == 201
    assert [j["id"] for j in rows[:2]] == ["unstop:1", "unstop:201"]


def test_changed_details_clear_withdrawn_terms_and_unchanged_details_are_cached(feed):
    pages, calls, refresh, _, saved = feed
    detail = unstop.DETAIL.format(id=42)
    pages["jobs", 1] = [listing(updated_at="v1")]
    pages[detail] = {"data": {"competition": {"regn_url": "https://example.org/apply",
                     "details": "Requirements: 2 years of experience. Training fee ₹500."}}}
    one, = refresh()
    assert one["fee"] == "₹500" and one["exp_min"] == 2
    assert refresh(NOW + HOUR) == [one] and calls.count(detail) == 1
    pages["jobs", 1][0].update(updated_at="v2")
    pages[detail] = SourceError("outage")
    assert refresh(NOW + HOUR * 2) == [one]
    pages[detail] = {"data": {"competition": {"regn_url": None, "details": "No training fee. All welcome."}}}
    new, = refresh(NOW + HOUR * 3)
    assert new["fee"] == new["fee_note"] == new["apply_url"] == ""
    assert new["exp_min"] is None and new["first_seen"] == one["first_seen"]


def test_hidden_salary_and_inline_requirements(feed):
    pages, _, refresh, _, _ = feed
    pages["jobs", 1] = [listing(jobDetail=dict(listing()["jobDetail"], not_disclosed=True))]
    pages[unstop.DETAIL.format(id=42)] = {"data": {"competition": {
        "details": "Build apps. Requirements: 6 months of experience. Benefits: Flexible schedule.",
        "regn_url": "https://example.org/apply"}}}
    row, = refresh()
    assert row["pay_min"] is row["pay_max"] is None and row["exp_min"] == .5
    assert row["requirements"] == "6 months of experience."


def test_detail_can_supply_an_application_link_without_prose(feed):
    pages, _, refresh, _, _ = feed
    pages["internships", 1] = [listing()]
    pages[unstop.DETAIL.format(id=42)] = {"data": {"competition": {"regn_url": "https://example.org/apply"}}}
    row, = refresh()
    assert row["apply_url"] == "https://example.org/apply"


def test_ashby_remote_india_and_annual_pay(feed):
    pages, _, refresh, cfg, _ = feed
    cfg["jobs"]["boards"] = {"ashby": ["beta"]}
    row = {"id": "x", "title": "New Grad Data Scientist", "location": "Remote", "isRemote": True,
           "address": {"postalAddress": {"addressCountry": "India"}}, "jobUrl": "https://example.org/x",
           "compensation": {"summaryComponents": [{"compensationType": "Salary", "currencyCode": "INR",
                            "interval": "1 YEAR", "minValue": 600000, "maxValue": 960000}]}}
    pages["https://api.ashbyhq.com/posting-api/job-board/beta?includeCompensation=true"] = {"jobs": [row]}
    job, = refresh()
    assert job["mode"] == "remote" and job["pay_min"] == 50000 and job["pay_max"] == 80000


def test_private_or_closed_posts_do_not_publish_and_other_boards_survive_failure(feed):
    pages, _, refresh, settings, _ = feed
    settings["jobs"]["boards"] = {"greenhouse": ["bad", "good"]}
    pages["jobs", 1] = [listing(visibility="private"), listing(2, status="closed")]
    pages["https://boards-api.greenhouse.io/v1/boards/bad/jobs"] = SourceError("unavailable")
    url = "https://boards-api.greenhouse.io/v1/boards/good/jobs"
    pages[url] = {"jobs": [{"id": 5, "title": "Junior Software Engineer", "location": {"name": "Bangalore"},
                            "absolute_url": "https://example.org/5"}]}
    pages[url + "/5?pay_transparency=true"] = {
        "content": "<p>Write code.</p>", "pay_input_ranges": [
            {"title": "Annual salary", "min_cents": 48000000, "max_cents": 66000000, "currency_type": "INR"}]}
    row, = refresh()
    assert row["id"] == "greenhouse:good:5" and row["summary"] == "Write code."
    assert row["pay_min"] == 40000 and row["pay_max"] == 55000


def test_unstop_pages_before_details_before_boards_and_only_read_details_publish(feed):
    pages, calls, refresh, settings, saved = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages["internships", 1] = {"data": {"last_page": 2, "data": [listing(1)]}}
    pages["internships", 2] = [listing(2)]
    pages["jobs", 1] = [listing(3)]
    details(pages, 1)
    details(pages, 2)
    pages[unstop.DETAIL.format(id=3)] = SourceError("outage")
    pages[GREENHOUSE] = {"jobs": [board_job()]}
    detail_url = GREENHOUSE + "/1?pay_transparency=true"
    pages[detail_url] = SourceError("outage")
    assert {j["id"] for j in refresh()} == {"unstop:1", "unstop:2"}
    assert calls[:3] == [("internships", 1), ("jobs", 1), ("internships", 2)]
    assert set(calls[3:6]) == {unstop.DETAIL.format(id=i) for i in (1, 2, 3)}
    assert calls[6:] == [GREENHOUSE, detail_url]
    assert len(saved["jobs"]["items"]) == 4
    details(pages, 3, details="")
    pages[detail_url] = {"content": "Write code."}
    assert {j["id"] for j in refresh(NOW + HOUR)} == set(saved["jobs"]["versions"]) == {
        "unstop:1", "unstop:2", "unstop:3", "greenhouse:alpha:1"}


def test_external_application_requires_a_valid_link_after_reading_details(feed):
    pages, calls, refresh, _, saved = feed
    url = "https://example.org/apply"
    pages["jobs", 1] = [listing(1, regn_open=0), listing(2, regn_open="0", regn_url=url),
                        listing(3, regn_open=0), listing(4)]
    details(pages, 1, regn_open=0, regn_url=url)
    details(pages, 2, regn_open=0)
    details(pages, 3)  # only the listing carried regn_open
    details(pages, 4, regn_open="0", regn_url="javascript:bad()")
    assert {j["id"]: j["apply_url"] for j in refresh()} == {"unstop:1": url, "unstop:2": url}
    assert set(saved["jobs"]["items"]) == {"unstop:1", "unstop:2"}
    assert all(unstop.DETAIL.format(id=i) in calls for i in range(1, 5))


def test_removed_board_is_pruned_on_next_sweep(feed):
    pages, calls, refresh, settings, saved = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages[GREENHOUSE] = {"jobs": [board_job()]}
    pages[GREENHOUSE + "/1?pay_transparency=true"] = {"content": "Build APIs."}
    assert refresh()
    settings["jobs"]["boards"] = {}
    assert not refresh(NOW + HOUR)
    assert not saved["jobs"]["items"] and not saved["jobs"]["versions"]
    assert calls.count(GREENHOUSE) == 1


def test_greenhouse_detail_deadline_survives_cached_sweep(feed):
    pages, calls, refresh, settings, saved = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages[GREENHOUSE] = {"jobs": [board_job(updated_at="v1")]}
    url = GREENHOUSE + "/1?pay_transparency=true"
    end = NOW + 2 * HOUR
    pages[url] = {"content": "Build APIs.", "application_deadline": end.isoformat()}
    row, = refresh()
    assert row["closes"] == end.isoformat()
    assert refresh(NOW + HOUR) == [row] and calls.count(url) == 1
    assert not jobs.catalog(saved["jobs"], end)


def test_shrinking_unstop_pagination_completes_after_prior_page(feed, monkeypatch):
    pages, _, refresh, _, saved = feed
    pages["jobs", 1] = [listing(1), listing(2)]
    details(pages, 1)
    details(pages, 2)
    assert len(refresh()) == 2
    pages["jobs", 1] = {"data": {"last_page": 2, "data": [listing(1)]}}
    now = [0]
    monkeypatch.setattr(jobs, "monotonic", lambda: now[0])
    fetch = Http.json

    def pause(http, url):
        if "opportunity=jobs" in url and "page=1" in url:
            now[0] += jobs.BUDGET
        return fetch(http, url)

    monkeypatch.setattr(Http, "json", pause)
    refresh(NOW + HOUR)
    assert {"feed": "unstop:jobs", "page": 2} in saved["jobs"]["pending"]
    pages["jobs", 2] = {"data": {"current_page": 2, "last_page": 1, "total": 1, "data": []}}
    refresh(NOW + 2 * HOUR)
    assert saved["jobs"]["missing"] == {"unstop:2": (NOW + 2 * HOUR).isoformat()}
    pages["jobs", 1] = [listing(1)]
    assert [j["id"] for j in refresh(NOW + 26 * HOUR)] == ["unstop:1"]


@pytest.mark.parametrize("data", [
    {"current_page": 1, "last_page": 1, "total": 500, "data": []},
    {"current_page": 1, "last_page": 1, "total": 1, "data": []},
    {"current_page": 1, "last_page": 1, "total": 500, "data": [listing(2)]},
    {"current_page": 1, "last_page": 1, "total": "2", "per_page": "1", "data": [listing(2)]},
    {"current_page": 1, "last_page": 1, "total": 2, "data": [listing(2)]},
])
def test_truncated_unstop_page_never_starts_absence_clock(feed, data):
    pages, _, refresh, _, saved = feed
    pages["jobs", 1] = [listing(1, updated_at="v1")]
    details(pages, 1)
    row, = refresh()
    pages["jobs", 1] = {"data": data}
    for hour in (1, 25):
        assert refresh(NOW + hour * HOUR) == [row]
        assert saved["jobs"]["missing"] == {}


@pytest.mark.parametrize("text, minimum", [
    ("freshers and up to 1 year of experience", 0.0),
    ("less than 6 months of experience", 0.0),
    ("Experience: maximum 2 years", 0.0),
    ("3 years degree or equivalent experience", None),
    ("0.5-1.5 years of experience", .5),
    ("6 months - 1 year of experience", .5),
    ("1-2 years of hands-on experience", 1),
    ("1-2 year(s) of experience", 1),
    ("1-2 yrs. of experience", 1),
    ("Experience – 1-2 years", 1),
    ("About us\nWe have 15 years of experience building tools.\nWhat you'll do\nWrite code.", None),
    ("Our company has 15 years of experience.\nWhat you need\n1-2 years of experience.", 1),
    ("15 years of experience", None),
    ("Experience: 4 years preferred", None),
    ("Preferred qualifications\n3 years of experience", None),
    ("Preferred skills\nExperience: 1-2 years", None),
    ("Preferred qualifications\n3 years of experience\nRequired skills\n6 months of experience", .5),
    ("Our company has experience of 15 years", None),
    ("About us\nOur company has 15 years of experience.\nExperience – 1-2 years", 1),
])
def test_minimum_experience_from_details(feed, text, minimum):
    pages, _, refresh, _, _ = feed
    pages["jobs", 1] = [listing()]
    details(pages, 42, details=text)
    job, = refresh()
    assert job["exp_min"] == minimum


@pytest.mark.parametrize("text, years", [
    ("2026-2027 batch", [2026, 2027]),
    ("2026 - 2027 batch", [2026, 2027]),
    ("2026–2027 batch", [2026, 2027]),
    ("Batch 2027", [2027]),
    ("Batch 2026/2027", [2026, 2027]),
    ("graduating in May 2027", [2027]),
    ("May 2027 graduates", [2027]),
    ("2027 graduate", [2027]),
    ("More than 2000 graduates work at our company", []),
    ("Over 2027 graduates work at our company", []),
    ("Batch 2027-01-31", []),
    ("Apply by 31 May 2027 graduates only", []),
    ("Apply by May 2027 graduates welcome", []),
    ("2020 graduates or 2040 batch", []),
])
def test_batch_ranges_dates_and_headcounts(text, years):
    assert jobs.graduation_years(text, now_year=NOW.year) == years


@pytest.mark.parametrize("interval, low, high", [
    ("per-year-salary", 50000, 75000), ("per-month-salary", 600000, 900000),
])
def test_lever_salary_intervals(feed, interval, low, high):
    pages, _, refresh, settings, _ = feed
    settings["jobs"]["boards"] = {"lever": ["beta"]}
    pages[jobs.BOARDS["lever"].format(board="beta")] = [{
        "id": "a", "text": "Software Engineer I", "categories": {"location": "Bangalore"},
        "hostedUrl": "https://example.org/a",
        "salaryRange": {"currency": "INR", "interval": interval, "min": 600000, "max": 900000}}]
    job, = refresh()
    assert (job["pay_min"], job["pay_max"], job["paid"]) == (low, high, True)


def test_unstop_null_currency_defaults_to_inr(feed):
    pages, _, refresh, _, _ = feed
    pages["jobs", 1] = [listing(jobDetail={"type": "wfh", "currency": None, "pay_in": "annually",
                                          "min_salary": 600000})]
    details(pages, 42)
    job, = refresh()
    assert (job["pay_min"], job["pay_max"]) == (50000, None)


@pytest.mark.parametrize("title", [
    "Cloud Kitchen Operations Intern", "Quality Assurance Intern (Food Safety)", "Curriculum Developer Intern",
    "HR Automation Intern", "AI Video Editor Intern", "CFO, Finance Manager, Accountant, AI Engineer...",
    "Python Trainer", "Software Campus Ambassador", "AI Research Associate", "Java Tutor",
    "Software Engineer II", "Software Engr II", "SDE II",
])
def test_unrelated_and_non_entry_titles_are_filtered_before_details(feed, title):
    pages, calls, refresh, settings, _ = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages["jobs", 1] = [listing(1881546, title)]
    pages[GREENHOUSE] = {"jobs": [board_job(title=title, employmentType="Intern")]}
    assert refresh() == []
    assert calls == [("internships", 1), ("jobs", 1), GREENHOUSE]


@pytest.mark.parametrize("title", [
    "Cybersecurity Intern", "Python Intern", "Node.js Intern", "Software Engineer Intern - Sales Tools",
    "Android HMI Development Internship", "Associate SDE", "Software Developer I", "Data Scientist I",
    "Fresher Software Engineer", "Entry-level Security Analyst", "Data Analyst I", "Fresh grad Software Engineer", "DataOps Engineer I",
])
def test_software_entry_titles_on_unstop_and_boards(feed, title):
    pages, _, refresh, settings, _ = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages["jobs", 1] = [listing(1, title)]
    details(pages, 1)
    pages[GREENHOUSE] = {"jobs": [board_job(title=title)]}
    pages[GREENHOUSE + "/1?pay_transparency=true"] = {"content": "Build APIs."}
    assert {j["id"] for j in refresh()} == {"unstop:1", "greenhouse:alpha:1"}


@pytest.mark.parametrize("title,link", [
    ("Software Engineer I", ""),
    ("Junior Software Engineer", "https://Jobs.Example.org/razorpay/1/?utm_source=unstop#apply"),
])
def test_same_opening_on_unstop_and_greenhouse_appears_once(feed, title, link):
    pages, _, refresh, settings, saved = feed
    settings["jobs"]["boards"] = {"greenhouse": ["alpha"]}
    pages["jobs", 1] = [listing(1, title, organisation={"name": "Razorpay"})]
    details(pages, 1, regn_url=link)
    pages[GREENHOUSE] = {"jobs": [board_job(title="Software Engineer I", company_name="RAZORPAY Job Board",
                                               absolute_url="https://jobs.example.org/razorpay/1")]}
    pages[GREENHOUSE + "/1?pay_transparency=true"] = {"content": "Build APIs."}
    row, = refresh()
    assert row["apply_url"] and len(saved["jobs"]["items"]) == 2
