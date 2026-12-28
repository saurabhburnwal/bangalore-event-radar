"""Public software openings. Job refreshes never participate in event delivery or health."""
from __future__ import annotations

import re
from contextlib import ExitStack
from datetime import datetime, timedelta
from itertools import groupby, zip_longest
from time import monotonic
from urllib.parse import parse_qsl, urlsplit

from .fees import text_fee
from .http import Http, SourceError
from .score import Scorer
from .sources import unstop
from .sources.batch import listing_rows
from .util import IST, entrant_count, https_url, parse_dt, parse_int, plain_lines, to_iso

LIMIT = 200
BUDGET = 60
BOARD_BUDGET = 20  # seconds per run for one kind of company board
BOARDS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
    "lever": "https://api.lever.co/v0/postings/{board}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true",
}
_SOFTWARE = re.compile(
    r"\b(?:software|sde|swe|sdet|developers?|programmers?|web apps?|"
    r"front[- ]?end|back[- ]?end|full[- ]?stack|mern|mean stack|ios|android|flutter|react|"
    r"(?:mobile|app|application|web) (?:engineering|engineer|development|intern\w*)|"
    r"data (?:scien\w+|engineer\w*|analy\w*|architecture|platform|intern\w*)|database|"
    r"ai|ml|ai/ml|gen[- ]?ai|machine learning|artificial intelligence|deep learning|"
    r"(?:cyber[- ]?)?security|python|java|node(?:\.?js)?|golang|systems|blockchain|"
    r"computer vision|nlp|llms?|mlops|cloud|devops|devsecops|sre|site reliability|prompt engineer\w*|"
    r"platform engineer\w*|automation|qa|quality assurance|test engineer\w*|software testing)\b", re.I)
_UNRELATED = re.compile(
    r"\b(?:sales(?! tools\b)|marketing|go[- ]to[- ]market|business development|business developer|"
    r"kitchen|food|pharma|curriculum|content|real estate|video editor|cfo|hr automation|"
    r"trainers?|campus ambassadors?|research associates?|tutors?|"
    r"data entry|recruit\w*|writer|content creator|designer|product manager|customer support|"
    r"mechanical|civil|electrical|industrial automation|hardware)\b", re.I)
_INTERN = re.compile(r"\bintern(?:s|ship)?\b", re.I)
_ENTRY = re.compile(r"\b(?:graduates?|new[- ]grad|trainee|apprentice(?:ship)?|associate|junior|jr|"
                    r"freshers?|entry[- ]level|(?:engineer|engr|developer|scientist|analyst|sde|swe|sdet)"
                    r"\s*[-–]?\s*(?:i|1))\b", re.I)
_SENIOR = re.compile(r"\b(?:senior|sr|lead|principal|staff|manager|director|ii|iii|iv)\b", re.I)
_REMOTE = re.compile(r"\b(?:remote|work from home|wfh)\b", re.I)
_YEAR = r"20\d{2}"
_YEARS = rf"{_YEAR}(?:\s*(?:,\s*(?:and |or )?|[/&–-]|and |or )\s*{_YEAR}){{0,8}}"
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
          r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_GRADUATION = re.compile(
    rf"\b(?:graduat(?:e[ds]?|ing) (?:in|by|of)(?: {_MONTH})?|(?:graduation|passing|pass[- ]?out) year|"
    rf"year of (?:graduation|passing)|batch(?: of)?|class of)\b\s*[:–-]?\s*({_YEARS})\b(?![-/]\d)|"
    rf"(?<![\d/-])\b({_YEARS})\s+(?:batch(?:es)?|graduates?(?!\s+program\w*)|pass[- ]?outs?)\b", re.I)
_COUNT_OR_DATE = re.compile(
    rf"\b(?:over|more than|at least|\d{{1,2}}(?:st|nd|rd|th)? {_MONTH}|"
    rf"(?:apply by|deadline|due by)(?: {_MONTH})?)\s+$", re.I)
_DURATION = r"\d{1,2}(?:\.\d+)?"
_UNIT = r"(?:years?|yrs?|months?)\b(?:\(s\)|\.)?"
_EXPERIENCE = re.compile(
    rf"(?<![\w.])(?P<low>{_DURATION})\+?\s*"
    rf"(?:(?P<unit>{_UNIT})?\s*(?:[-–—]|to)\s*(?P<high>{_DURATION})\+?\s*)?"
    rf"(?P<end_unit>{_UNIT})", re.I)
_UPPER_BOUND = re.compile(r"\b(?:up to|less than|under|max(?:imum)?)\s*[:–—-]?\s*$", re.I)
_EXP_LABEL = re.compile(r"\bexperience\s*[:–—-]?\s*(?:of|required|minimum|at least)?\s*[:–—-]?\s*$", re.I)
_EXP_SUFFIX = re.compile(r"^['’\s]+(?:of )?(?:[\w-]+ ){0,3}experience\b", re.I)
_REQUIREMENTS = re.compile(
    r"^(?:(?:minimum|basic|preferred|key|required|technical|essential) )?"
    r"(?:requirements?|qualifications?|eligibility(?: criteria)?|skills(?: required)?|who can apply|"
    r"about you|what (?:you(?:'ll|’ll| will)? (?:need|bring)|we(?:'re|’re| are) looking for)|"
    r"what makes you a good fit)\b\s*[?:–-]*\s*", re.I)
_END_SECTION = re.compile(
    r"^(?:benefits|perks|compensation|stipend|salary|responsibilities|what we offer|"
    r"how to apply|about (?:us|the company)|selection process|join us|why join|equal opportunity)\b", re.I)


def graduation_years(text: str, now_year: int | None = None) -> list[int]:
    if now_year is None:
        now_year = datetime.now(IST).year
    years = set()
    for match in _GRADUATION.finditer(text):
        if match[2] and _COUNT_OR_DATE.search(text[max(0, match.start() - 30):match.start()]):
            continue
        for year in re.findall(_YEAR, match[1] or match[2]):
            if now_year - 1 <= int(year) <= now_year + 6:
                years.add(int(year))
    return sorted(years)


def _experience(text: str, *, requirements: bool = False) -> float | None:
    for match in _EXPERIENCE.finditer(text):
        before = re.split(r"[.!?\n]", text[max(0, match.start() - 80):match.start()])[-1]
        after = text[match.end():match.end() + 65]
        upper = _UPPER_BOUND.search(before)
        label = _EXP_LABEL.search(before[:upper.start()] if upper else before)
        suffix = _EXP_SUFFIX.match(after)
        if not (label or suffix) or (suffix and re.search(r"\bdegree\b", suffix[0], re.I)):
            continue
        tail = after[suffix.end():] if suffix else after
        if re.match(r"\s*(?:degree|(?:is )?(?:preferred|optional|a plus|not required))\b", tail, re.I):
            continue
        # A company history can use the very same "years of experience" wording.
        if re.search(r"\b(?:we|our team|company|organization|firm) (?:has|have|with|brings?)\b", before, re.I):
            continue
        if not requirements and not label:
            if not (upper or match["high"] or re.search(r"\b(?:minimum|at least|must have|you have)\s*$", before, re.I)
                    or re.match(r"\s*(?:is )?required\b", tail, re.I)):
                continue
        if upper:
            return 0.0
        unit = match["unit"] or match["end_unit"]
        return float(match["low"]) / (12 if unit.lower().startswith("month") else 1)
    return None


def _sections(lines: str):
    """Keep preferred qualifications in the excerpt without treating them as minimums."""
    section = None
    for line in re.split(r"\n|(?<=[.!?])\s+(?=[\w ]{2,36}:)", lines):
        if heading := _REQUIREMENTS.match(line):
            section = "preferred" if line.lower().startswith("preferred ") else "required"
            line = line[heading.end():]
        elif _END_SECTION.match(line):
            section = None
        if line:
            yield section, line


def _describe(job: dict, text: str, structured_fee: str = "") -> None:
    if text:
        job["summary"] = " ".join(text.split())[:400].strip()
        sections = list(_sections(text))
        job["requirements"] = " ".join(line for section, line in sections if section)[:1200].strip()
        job["batch"] = graduation_years(text)
        if job["exp_min"] is None:
            required = " ".join(line for section, line in sections if section == "required")
            exp = _experience(required, requirements=True)
            if exp is None:
                exp = _experience("\n".join(line for section, line in sections if not section))
            job["exp_min"] = exp
    amount, note = text_fee(text)
    if structured_fee and structured_fee != "paid":
        job.update(fee=structured_fee, fee_note="")
    elif amount and (not job["fee"] or job["fee_note"] or job["fee"] == "paid"):
        job.update(fee=amount, fee_note=note)
    elif structured_fee and not job["fee"]:
        job["fee"] = structured_fee


def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        n = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return n if 0 <= n < 2**63 else None


def _pay(job: dict, currency, interval, low, high) -> None:
    months = {"monthly": 1, "month": 1, "per-month": 1, "annual": 12, "annually": 12, "yearly": 12,
              "year": 12, "per-year": 12, "1 month": 1, "1 year": 12,
              "per-year-salary": 12, "per-month-salary": 1}.get(str(interval).lower())
    if not months or str(currency).lower() not in ("inr", "fa-rupee", "₹"):
        return
    for field, value in (("pay_min", low), ("pay_max", high)):
        if number := _number(value):
            job[field] = round(number / months, 2)
            job["paid"] = True


def _greenhouse_detail(job: dict, row: dict) -> None:
    _describe(job, plain_lines(row["content"]))
    job["closes"] = to_iso(parse_dt(row.get("application_deadline"))) or job["closes"]
    for pay in row.get("pay_input_ranges") or []:
        # A range may be hourly, monthly or annual. Do not guess the period from its size.
        period = re.search(r"\b(annual|yearly|monthly|per[- ](?:month|year))\b", pay.get("title") or "", re.I)
        if period and pay.get("currency_type") == "INR":
            low, high = _number(pay.get("min_cents")), _number(pay.get("max_cents"))
            _pay(job, "INR", period[1].replace(" ", "-"), low and low / 100, high and high / 100)
            break


def _cities(locations) -> str:
    cities = []
    for loc in locations:
        city = loc.get("city") if isinstance(loc, dict) else loc
        for part in re.split(r"[,;/]", city or ""):
            part = re.sub(r"\b(?:India|Karnataka|remote|hybrid|onsite)\b", "", part, flags=re.I).strip(" ()-–")
            if part and part.lower() != "multiple":
                cities.append("Bengaluru" if part.lower() in ("blr", "bangalore", "bengaluru") else part)
    return ", ".join(dict.fromkeys(cities))[:300]


def _base(key: str, title: str, company: str, url: str, kind: str, mode: str, place: str, today: str) -> dict:
    return dict(id=key, title=title.strip()[:300], company=company.strip()[:200], url=https_url(url), apply_url="",
                kind=kind, mode=mode, place=place, paid=None, pay_min=None, pay_max=None, exp_min=None,
                audience=[], batch=[], fee="", fee_note="", closes=None, entrants=None, summary="",
                requirements="", first_seen=today)


def _unstop(row: dict, kind: str, local, today: str) -> dict | None:
    info = row.get("jobDetail") or row.get("job_detail") or {}
    place = _cities(info.get("locations") or row.get("locations") or [row.get("address_with_country_logo")])
    mode = {"wfh": "remote", "remote": "remote", "in_office": "office", "hybrid": "hybrid",
            "office": "office"}.get(info.get("type"), "")
    # region=online also appears on in-office openings. Only the work mode describes the job.
    if mode != "remote" and not local.search(place):
        return None
    link = https_url(row.get("seo_url"), "unstop")
    if not link and row.get("public_url"):
        link = "https://unstop.com/" + row["public_url"].lstrip("/")
    job = _base(f"unstop:{row['id']}", row["title"], (row.get("organisation") or {}).get("name") or "",
                link, kind, mode, place, today)
    job["entrants"] = entrant_count(row.get("registerCount"))
    job["audience"] = [f["name"] for f in row.get("filters") or []
                       if isinstance(f, dict) and f.get("type") == "eligible" and isinstance(f.get("name"), str)]
    job["paid"] = {"paid": True, "unpaid": False}.get(info.get("paid_unpaid"))
    if (job["paid"] is not False and info.get("show_salary") not in (0, "0", False)
            and info.get("not_disclosed") not in (1, "1", True)):
        _pay(job, info.get("currency") or "INR", info.get("pay_in"), info.get("min_salary"), info.get("max_salary"))
    _unstop_detail(job, row)
    return job


def _unstop_detail(job: dict, row: dict) -> None:
    info = row.get("job_detail") or row.get("jobDetail") or {}
    if (exp := _number(info.get("min_experience"))) is not None:
        job["exp_min"] = exp
    job["apply_url"] = https_url(row.get("regn_url")) or job["apply_url"]
    end = (row.get("regnRequirements") or {}).get("end_regn_dt") or row.get("end_date")
    job["closes"] = to_iso(parse_dt(end)) or job["closes"]
    _describe(job, plain_lines(row.get("details")), unstop._fee(row))


def _board(row: dict, source: str, board: str, local, today: str) -> dict | None:
    title = row.get("title") or row.get("text") or ""
    categories = row.get("categories") or {}
    employment = row.get("employmentType") or categories.get("commitment") or ""
    internship = _INTERN.search(title) or _INTERN.search(employment)
    if not (internship or _ENTRY.search(title)):
        return None
    location = row.get("location") or categories.get("location") or ""
    if isinstance(location, dict):
        location = location.get("name") or ""
    address = (row.get("address") or {}).get("postalAddress") or {}
    locations = categories.get("allLocations") or [location or address.get("addressLocality")]
    locations = [*locations, *(item.get("location") for item in row.get("secondaryLocations") or [])]
    place = _cities(locations)
    location_text = " ".join(filter(None, locations))
    country = row.get("country") or address.get("addressCountry")
    in_city = bool(local.search(place))
    if country and country.lower() not in ("india", "in", "ind"):
        return None
    workplace = (row.get("workplaceType") or "").lower()
    if workplace == "hybrid" or re.search(r"\bhybrid\b", location_text, re.I):
        mode = "hybrid"
    elif workplace == "remote" or row.get("isRemote") or _REMOTE.search(location_text):
        mode = "remote"
    else:
        mode = "office" if workplace == "onsite" or in_city else ""
    if not in_city and not (mode == "remote" and (country or re.search(r"\bindia\b", location_text, re.I))):
        return None
    company = row.get("company_name") or board
    link = row.get("absolute_url") or row.get("hostedUrl") or row.get("jobUrl")
    job = _base(f"{source}:{board}:{row['id']}", title, company.removesuffix(" Job Board"), link,
                "internship" if internship else "job", mode, place, today)
    job["apply_url"] = https_url(row.get("applyUrl")) or (job["url"] if source == "greenhouse" else "")
    job["closes"] = to_iso(parse_dt(row.get("application_deadline")))
    if source == "lever":
        parts = [row.get("descriptionPlain") or row.get("description")]
        for section in row.get("lists") or []:
            parts.extend([section.get("text"), section.get("content")])
        parts.append(row.get("additionalPlain") or row.get("additional"))
        _describe(job, "\n".join(map(plain_lines, parts)))
        pay = row.get("salaryRange") or {}
        _pay(job, pay.get("currency"), pay.get("interval"), pay.get("min"), pay.get("max"))
    elif source == "ashby":
        _describe(job, plain_lines(row.get("descriptionPlain") or row.get("descriptionHtml")))
        if row.get("shouldDisplayCompensationOnJobPostings") is not False:
            for pay in (row.get("compensation") or {}).get("summaryComponents") or []:
                if pay.get("compensationType") == "Salary":
                    _pay(job, pay.get("currencyCode"), pay.get("interval"), pay.get("minValue"), pay.get("maxValue"))
    elif row.get("content"):
        _greenhouse_detail(job, row)
    return job


def _expired(job: dict, now: datetime) -> bool:
    closes = parse_dt(job.get("closes"))
    return closes is not None and closes <= now


def _closed(row: dict) -> bool:
    # Unstop also sends regn_open 0 for openings that take applications on the company's own site.
    return (row.get("isListed") is False
            or row.get("visibility") in ("private", "hidden", "unlisted")
            or str(row.get("status")).lower() in ("closed", "expired", "cancelled", "canceled")
            or bool(row.get("closed_at")))


def _owner(job: dict) -> str:
    if job["id"].startswith("unstop:"):
        return f"unstop:{job['kind']}s"
    return job["id"].rsplit(":", 1)[0]


def _ranked(rows: list[dict]):
    """Alternate feeds on ties so a large first sweep cannot crowd out smaller boards."""
    def priority(job):
        return job["kind"] == "internship", job["first_seen"]

    rows.sort(key=priority, reverse=True)
    for _, tied in groupby(rows, key=priority):
        feeds = {}
        for job in sorted(tied, key=lambda j: j["id"]):
            feeds.setdefault(_owner(job), []).append(job)
        for group in zip_longest(*feeds.values()):
            yield from (job for job in group if job is not None)


def _application(url: str) -> tuple:
    # Preserve job identifiers in the query, but ignore tracking and page anchors.
    parts = urlsplit(url)
    query = sorted((k, v) for k, v in parse_qsl(parts.query)
                   if not k.lower().startswith("utm_") and k.lower() not in ("source", "gh_src", "ref"))
    return parts.hostname, parts.path.rstrip("/"), tuple(query)


def catalog(bucket: dict, now: datetime) -> list[dict]:
    # The full text names the fee, the batch and the experience. Without it a listing is not a fact yet.
    read = bucket.get("versions", {})
    rows = [j for j in bucket.get("items", {}).values()
            if not _expired(j, now) and (j["id"] in read or j["id"].startswith(("lever:", "ashby:")))]
    result, links, roles = [], {}, {}
    for job in _ranked(rows):
        source = job["id"].split(":")[0]
        link = job.get("apply_url") and _application(job["apply_url"])
        role = tuple(" ".join(job.get(k, "").casefold().split()) for k in ("company", "title"))
        # Separate requisitions on one site can share a title and employer.
        if (link and links.get(link, source) != source) or (all(role) and roles.get(role, source) != source):
            continue
        if link:
            links[link] = source
        if all(role):
            roles[role] = source
        result.append(job)
        if len(result) == LIMIT:
            break
    return result


def _read_page(http, source: str, board: str, page: int) -> tuple[list, bool]:
    if source == "unstop":
        data = http.json(unstop.SEARCH.format(kind=board, page=page))["data"]
        rows = listing_rows(data, "data")
        last = parse_int(data.get("last_page"))
        total = parse_int(data.get("total")) or 0
        per_page = parse_int(data.get("per_page")) or 30
        if not last or last < 1 or parse_int(data.get("current_page", page)) != page or last * per_page < total:
            raise SourceError("invalid job pagination")
        # A previous successful page queued this request. The tail can vanish between polls.
        if page > last and not rows:
            return [], False
        if (page > last or (not rows and (total > 0 or page < last))
                or len(rows) + (last - 1) * per_page < total):
            raise SourceError("incomplete job listing")
        return rows, page < last
    payload = http.json(BOARDS[source].format(board=board))
    if source == "lever":
        return listing_rows({"jobs": payload}, "jobs"), False
    rows = listing_rows(payload, "jobs")
    total = parse_int((payload.get("meta") or {}).get("total"))
    if total is not None and total > len(rows):
        raise SourceError("incomplete job board")
    return rows, False


def _complete(bucket: dict, feed: str, now: datetime) -> None:
    """Only a final, successful page can supply evidence of absence, scoped to this feed."""
    seen = set(bucket["seen"].pop(feed, []))
    missing = bucket["missing"]
    for key, job in list(bucket["items"].items()):
        if _owner(job) != feed or key in seen:
            continue
        since = missing.setdefault(key, now.isoformat())
        if now - parse_dt(since) >= timedelta(days=1):
            del bucket["items"][key]


def _listing(bucket: dict, task: dict, http, local, now: datetime) -> None:
    feed, page = task["feed"], task["page"]
    source, board = feed.split(":")
    if page > 1 and feed not in bucket["seen"]:
        raise SourceError("missing prior job page")
    rows, more = _read_page(http, source, board, page)
    items, seen = bucket["items"], bucket["seen"].setdefault(feed, [])
    today = now.astimezone(IST).date().isoformat()
    for row in rows:
        native = str(row["id"])
        if not re.fullmatch(r"[\w-]+", native):
            raise SourceError("invalid job id")
        key = f"unstop:{native}" if source == "unstop" else f"{feed}:{native}"
        if _closed(row):
            items.pop(key, None)
            continue
        title = row.get("title") or row.get("text")
        if not isinstance(title, str):
            raise SourceError("missing job title")
        if not _SOFTWARE.search(title) or _UNRELATED.search(title) or _SENIOR.search(title):
            continue
        if source == "unstop":
            job = _unstop(row, board.removesuffix("s"), local, today)
        else:
            job = _board(row, source, board, local, today)
        if not job or not job["url"]:
            continue
        if _expired(job, now):
            items.pop(key, None)
            continue
        if key in seen:
            continue
        seen.append(key)
        bucket["missing"].pop(key, None)
        old = items.get(key)
        if old:
            job["first_seen"] = old["first_seen"]
        if source in ("unstop", "greenhouse") and not row.get("content"):
            version = row.get("updated_at")
            cached = old and version and bucket["versions"].get(key) == version
            elsewhere = source == "unstop" and row.get("regn_open") in (0, "0")
            if cached and elsewhere and not (job["apply_url"] or old["apply_url"]):
                del items[key]
                continue
            if not cached:
                task_detail = {"feed": feed, "id": key, "version": version}
                if elsewhere:
                    task_detail["elsewhere"] = True
                if old:
                    # Reapply only current listing facts after a successful read. A revised
                    # description can withdraw an application link or fee altogether.
                    task_detail["terms"] = {k: job[k] for k in ("apply_url", "exp_min", "fee", "fee_note", "closes")}
                bucket["pending"].append(task_detail)
            if old:
                # Keep the last successful detail during an outage or while work is queued.
                for field in ("summary", "requirements", "batch", "apply_url", "exp_min", "fee", "fee_note", "closes"):
                    if field in ("closes", "apply_url") and job[field]:
                        continue
                    if cached or job[field] in ("", [], None):
                        job[field] = old[field]
                if source == "greenhouse":
                    for field in ("paid", "pay_min", "pay_max"):
                        job[field] = old[field]
        items[key] = job

    if more:
        bucket["pending"].append({"feed": feed, "page": page + 1})
    else:
        _complete(bucket, feed, now)


def _detail(bucket: dict, task: dict, http, now: datetime) -> None:
    key = task["id"]
    if key not in bucket["items"]:
        return
    source, board = task["feed"].split(":")
    native = key.rsplit(":", 1)[1]
    job = {**bucket["items"][key], **task.get("terms", {})}
    if source == "unstop":
        row = http.json(unstop.DETAIL.format(id=native))["data"]["competition"]
        _unstop_detail(job, row)
    else:
        row = http.json(f"{BOARDS[source].format(board=board)}/{native}?pay_transparency=true")
        job.update(paid=None, pay_min=None, pay_max=None)
        _greenhouse_detail(job, row)
    elsewhere = source == "unstop" and (task.get("elsewhere") or row.get("regn_open") in (0, "0"))
    if _closed(row) or _expired(job, now) or (elsewhere and not job["apply_url"]):
        del bucket["items"][key]
    else:
        bucket["items"][key] = job
        # Any entry means the page was read. Without text the version stays open, so the next sweep looks again.
        bucket["versions"][key] = (task.get("version") or "") if row.get("details") or row.get("content") else ""


def _turn(task: dict) -> int:
    """Unstop holds most openings and answers quickly. Boards that send every description at once go last."""
    source = task["feed"].split(":")[0]
    if source == "unstop":
        return 0 if "page" in task else 1
    return {"greenhouse": 2, "ashby": 3}.get(source, 4)


def refresh(state: dict, cfg: dict, now: datetime) -> bool:
    """Resume an interrupted sweep, or start one if an hour has passed. Persist no raw responses."""
    deadline = monotonic() + BUDGET
    bucket = state.setdefault("jobs", {})
    items = bucket.setdefault("items", {})
    for key in list(items):
        if _expired(items[key], now):
            del items[key]
    if not bucket.get("pending"):
        last = parse_dt(bucket.get("completed"))
        if last and now - last < timedelta(hours=1):
            return False
        boards = cfg["jobs"].get("boards") or {}
        feeds = ["unstop:internships", "unstop:jobs"]
        feeds.extend(f"{source}:{board}" for source in BOARDS for board in boards.get(source, [])
                     if re.fullmatch(r"[\w-]+", board))
        for key in list(items):
            if _owner(items[key]) not in feeds:
                del items[key]
        bucket.update(pending=[{"feed": feed, "page": 1} for feed in feeds], seen={})
    bucket.setdefault("missing", {})
    bucket.setdefault("versions", {})
    local = Scorer(cfg).blr
    pending = bucket["pending"]
    clients = {}
    with ExitStack() as stack:
        while pending and (remaining := deadline - monotonic()) > 0:
            pending.sort(key=_turn)
            task = pending.pop(0)
            source = task["feed"].split(":")[0]
            try:
                if source not in clients:
                    budget = remaining if source == "unstop" else min(remaining, BOARD_BUDGET)
                    clients[source] = stack.enter_context(Http(source, timeout=6, retries=0, budget=budget))
                if "page" in task:
                    _listing(bucket, task, clients[source], local, now)
                else:
                    _detail(bucket, task, clients[source], now)
            except Exception as exc:
                if monotonic() >= deadline:
                    pending.insert(0, task)
                    break
                # No absence decisions on interrupted pagination. Retry on the next sweep.
                print(f"jobs {task['feed']}: {type(exc).__name__}")
                if isinstance(exc, SourceError) and exc.status_code == 429:
                    pending[:] = [t for t in pending if not t["feed"].startswith(source + ":")]
    if not pending:
        bucket["completed"] = now.isoformat()
        bucket.pop("seen")
    for field in ("missing", "versions"):
        bucket[field] = {key: value for key, value in bucket[field].items() if key in items}
    return True
