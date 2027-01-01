"""Public India postings from named SmartRecruiters employer boards."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .http import SourceError
from .sources.batch import listing_rows
from .util import https_url, parse_dt, parse_int, plain_lines

BASE = "https://api.smartrecruiters.com/v1/companies/{board}/postings"
PAGE = 100


def _identity(row: dict, board: str) -> str:
    if str(row.get("company", {}).get("identifier", "")).casefold() != board.casefold():
        raise SourceError("wrong employer on posting")
    native = str(row.get("id", ""))
    if not re.fullmatch(r"[0-9]{1,22}", native):
        raise SourceError("invalid posting id")
    return native


def _visible(row: dict) -> bool:
    return row.get("active") is not False and row.get("visibility", "PUBLIC") == "PUBLIC"


def listings(http, board: str, page: int, now: datetime):
    offset = (page - 1) * PAGE
    url = BASE.format(board=board) + f"?country=in&limit={PAGE}&offset={offset}"
    data = http.json(url)
    rows = listing_rows(data, "content")
    total = parse_int(data.get("totalFound"))
    if (total is None or total < 0 or parse_int(data.get("offset")) != offset
            or len(rows) != min(PAGE, max(0, total - offset))):
        raise SourceError("incomplete posting page")
    result = []
    for row in rows:
        native = _identity(row, board)
        if not _visible(row):
            result.append({"id": native, "status": "closed"})
            continue
        published = parse_dt(row.get("releasedDate"))
        location = row.get("location") or {}
        if not published or published < now - timedelta(days=120) or location.get("country", "").lower() != "in":
            continue
        level = (row.get("experienceLevel") or {}).get("id")
        if level in ("director", "executive", "mid_senior_level"):
            continue
        title = row.get("name")
        if not title:
            raise SourceError("missing posting name")
        # Internship is an employment type or an experience level. Associate alone
        # is too broad. Keep the usual title gate for unlabelled and associate roles.
        intern = level == "internship" or (row.get("typeOfEmployment") or {}).get("id") == "internship"
        result.append({
            "id": native, "title": title, "company_name": row["company"]["name"],
            "country": "IN", "location": location.get("city") or "India",
            "workplaceType": "hybrid" if location.get("hybrid") else "remote" if location.get("remote") else "onsite",
            "employmentType": "Intern" if intern else "", "entry_level": level == "entry_level",
            "jobUrl": f"https://jobs.smartrecruiters.com/{board}/{native}",
            "updated_at": row.get("releasedDate"),
        })
    return result, offset + len(rows) < total


def detail(http, board: str, native: str, title: str):
    row = http.json(BASE.format(board=board) + "/" + native)
    if _identity(row, board) != native:
        raise SourceError("different posting returned")
    if row.get("active") is not True or row.get("visibility") != "PUBLIC":
        return None
    if (row.get("name") or "").strip() != title or (row.get("location") or {}).get("country", "").lower() != "in":
        raise SourceError("posting changed during sweep")
    url = https_url(row.get("postingUrl"))
    parts = urlsplit(url)
    if parts.netloc != "jobs.smartrecruiters.com" or not re.fullmatch(
            f"/{re.escape(board)}/{native}(?:-[^/]*)?/?", parts.path, re.I):
        raise SourceError("unexpected posting URL")
    sections = row.get("jobAd", {}).get("sections", {})
    description = plain_lines((sections.get("jobDescription") or {}).get("text"))
    requirements = plain_lines((sections.get("qualifications") or {}).get("text"))
    extra = plain_lines((sections.get("additionalInformation") or {}).get("text"))
    if not (description or requirements):
        raise SourceError("missing posting description")
    text = "\n".join([description, "Qualifications:", requirements, "Benefits:", extra])
    return url, text
