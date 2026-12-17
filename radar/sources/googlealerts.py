"""Optional Google Alerts Atom feeds.

Sites whose terms forbid automated reading are reached only through Google's own search results:
Devpost, My Event Mitra, Internshala, Indeed, Apna, GrowthX, DoraHacks, lablab.ai and HackQuest.
Each alert hit becomes a Telegram lead, and paid-gig leads also appear on the website for a week.
"""
import os
import re
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit, urlunsplit
from xml.etree import ElementTree

from ..eligibility import _NO_PAY, team_from_text, team_label, volunteer_pay
from ..http import SourceError
from ..models import Event
from ..util import html_to_text, https_url, parse_dt
from .batch import ListingBatch

ENV = "GOOGLE_ALERT_FEEDS"
ATOM = "{http://www.w3.org/2005/Atom}"
_FEED_PATH = re.compile(r"/alerts/feeds/\d+/[\w-]+")
_MITRA_LISTING = re.compile(r"/events/(EVT\d+)/?", re.I)
_DEVPOST_SUBDOMAIN = re.compile(r"[a-z0-9-]+\.devpost\.com")
_DEVPOST_RESERVED = {"www", "info", "blog", "help", "secure", "support", "admin", "api", "login", "status"}
_APNA_JOB = re.compile(r"/job/[\w-]+/[\w-]+-\d+/?")
_INDEED_JOB = re.compile(r"/(?:viewjob|rc/clk)/?")
_INDEED_KEY = re.compile(r"[0-9a-f]{16}")
_GROWTHX_EVENT = re.compile(r"/events/(?!(?:home|create)/?$)[\w-]+/?")
_INTERNSHALA_COMPETITION = re.compile(r"/competitions/(?!(?:hackathons|page|category|wp-json)(?:/|$))[\w-]+/?")
_DORAHACKS = re.compile(r"/hackathon/[\w-]+(?:/detail)?/?")
_HACKQUEST = re.compile(r"/(?:[a-z]{2}/)?hackathons/[\w-]+/?")
_LABLAB = re.compile(r"/event/[\w-]+/?")
_HACKATHON = re.compile(r"\bhack\w*", re.I)
_EVENT_WORK = re.compile(
    r"\b(?:events?|exhibitions?|expo|promoters?|ushers?|hostess(?:es)?|emcees?|brand activations?|registration desk|stalls?)\b", re.I)
SITE_LABELS = {
    "myeventmitra.co.in": "My Event Mitra", "devpost.com": "Devpost", "internshala.com": "Internshala",
    "indeed.com": "Indeed", "apna.co": "Apna", "growthx.club": "GrowthX", "dorahacks.io": "DoraHacks",
    "hackquest.io": "HackQuest", "lablab.ai": "lablab.ai",
}
_BANGALORE = re.compile(r"\b(?:bengaluru|bangalore|blr)\b", re.I)
_ONLINE = re.compile(r"\b(?:fully online|entirely online|online hackathon|virtual hackathon)\b", re.I)
_IN_PERSON = re.compile(r"\b(?:hybrid|offline|in[- ]person|on[- ](?:campus|site|ground))\b", re.I)
_CLOSED = re.compile(r"\b(?:registration (?:is |has )?closed|event (?:has ended|was cancelled?)|positions? filled)\b", re.I)
# My Event Mitra lists paid event-staff jobs that never say "volunteer", e.g. "Daily Pay: ₹750".
# Anchored on pay words, so an entry fee or ticket price never counts as pay.
_GIG_PAY = re.compile(
    r"\b(?:(?:daily|per[- ]day) pay\s*[:–-]?|(?:pay(?: rate)?|salary|wages?|stipend|honorarium)\s*(?:[:–-]|\b(?:of|is)\b))"
    r"\s*(?:₹|INR|Rs\.?)\s*[1-9][\d,]*(?:\s*(?:/|per|a)\s*(?:day|shift|hour))?", re.I)
_GIG_PAY_UNLISTED = re.compile(r"\bdaily pay provided\b", re.I)
# Job boards print pay as a field ("₹1,000 - ₹1,500 per day"), so an amount with a period is enough there.
_JOB_PAY = re.compile(
    r"(?:₹|INR|Rs\.?)\s*[1-9][\d,]*(?:\.\d+)?(?:\s*[-–]\s*(?:₹|INR|Rs\.?)?\s*[\d,]+(?:\.\d+)?)?"
    r"\s*(?:(?:/|per|a)\s*(?:day|shift|hour|week|month)|(?:daily|weekly|monthly))\b", re.I)


def site_label(url: str) -> str:
    host = urlsplit(url).hostname or ""
    return next((label for domain, label in SITE_LABELS.items() if host == domain or host.endswith("." + domain)), "Google Alerts")


def job_pay(title: str, snippet: str) -> str:
    """Return the pay a job-board listing states, or "" when it states none or says unpaid."""
    text = f"{title}\n{snippet}"
    if _NO_PAY.search(text):
        return ""
    found = _GIG_PAY.search(text) or _JOB_PAY.search(text)
    return " ".join(found.group().split()) if found else ""


def gig_pay(title: str, snippet: str) -> str:
    """Return what the listing says about pay, or "" when it does not promise money."""
    text = f"{title}\n{snippet}"
    if _NO_PAY.search(text):
        return ""
    if found := volunteer_pay(title, snippet, "") or (match := _GIG_PAY.search(text)) and match.group():
        return found
    return "daily pay (amount not listed)" if _GIG_PAY_UNLISTED.search(text) else ""


def listing_url(link: str) -> tuple[str, str] | None:
    if not https_url(link):
        return None
    parts = urlsplit(link)
    if parts.hostname in {"www.google.com", "google.com"} and parts.path == "/url":
        params = parse_qs(parts.query)
        link = (params.get("url") or params.get("q") or [""])[0]
        if not https_url(link):
            return None
        parts = urlsplit(link)
    host = parts.hostname
    if host in {"myeventmitra.co.in", "www.myeventmitra.co.in"} and (match := _MITRA_LISTING.fullmatch(parts.path)):
        return f"https://myeventmitra.co.in/events/{match[1].upper()}", "volunteer"
    if (_DEVPOST_SUBDOMAIN.fullmatch(host) and host.split(".")[0] not in _DEVPOST_RESERVED
            and parts.path.rstrip("/") in {"", "/details/rules", "/rules"}):
        return urlunsplit(("https", host, "/", "", "")), "hackathon"
    path = parts.path
    if host in {"in.indeed.com", "www.indeed.com", "indeed.com"} and _INDEED_JOB.fullmatch(path):
        key = (parse_qs(parts.query).get("jk") or [""])[0]
        return (f"https://{host}/viewjob?jk={key}", "job") if _INDEED_KEY.fullmatch(key) else None
    if host in {"apna.co", "www.apna.co"} and _APNA_JOB.fullmatch(path):
        return urlunsplit(("https", host, path.rstrip("/"), "", "")), "job"
    if host in {"growthx.club", "www.growthx.club"} and _GROWTHX_EVENT.fullmatch(path):
        return urlunsplit(("https", host, path.rstrip("/"), "", "")), "event"
    for hosts, pattern in (
        ({"internshala.com", "www.internshala.com"}, _INTERNSHALA_COMPETITION),
        ({"dorahacks.io", "www.dorahacks.io"}, _DORAHACKS),
        ({"hackquest.io", "www.hackquest.io"}, _HACKQUEST),
        ({"lablab.ai", "www.lablab.ai"}, _LABLAB),
    ):
        if host in hosts and pattern.fullmatch(path):
            return urlunsplit(("https", host, path.rstrip("/"), "", "")), "hackathon"
    return None


def parse(page: str, since: datetime) -> list[Event]:
    root = ElementTree.fromstring(page)
    if root.tag != ATOM + "feed":
        raise SourceError("expected a Google Alerts Atom feed")
    events = []
    for entry in root.findall(ATOM + "entry"):
        link = entry.find(ATOM + "link")
        match = listing_url(link.get("href", "")) if link is not None else None
        title = html_to_text(entry.findtext(ATOM + "title"), 200)
        snippet = html_to_text(entry.findtext(ATOM + "content") or entry.findtext(ATOM + "summary"))
        published = parse_dt(entry.findtext(ATOM + "published") or entry.findtext(ATOM + "updated"))
        if not match or not title or published is None or published < since or _CLOSED.search(f"{title} {snippet}"):
            continue
        url, kind = match
        events.append(Event("googlealerts", sha256(url.encode()).hexdigest(), title, url,
                            description=snippet, kind=kind))
    return events


def evidence(event: Event, max_team: int) -> list[str]:
    text = f"{event.title} {event.description}"
    local = bool(_BANGALORE.search(text))
    if event.kind == "volunteer":
        pay = gig_pay(event.title, event.description)
        return ["Bengaluru", pay] if local and pay else []
    if event.kind == "job":
        pay = job_pay(event.title, event.description)
        return ["Bengaluru", pay] if local and pay and _EVENT_WORK.search(text) else []
    if event.kind == "event":
        return ["Bengaluru"] if local else []
    if site_label(event.url) != "Devpost" and not _HACKATHON.search(text):
        return []  # Internshala and similar sites also list quizzes and case competitions
    online = _ONLINE.search(text) and not _IN_PERSON.search(text)
    if not (local or online):
        return []
    team = team_from_text(text)
    if team and team[0] > max_team:
        return []
    return ["Bengaluru" if local else "online in listing", team_label(*team) if team else "check team size"]


def fetch(http, cfg, cache):
    batch = ListingBatch()
    since = datetime.now(timezone.utc) - timedelta(days=7)
    for index, url in enumerate(dict.fromkeys(os.environ.get(ENV, "").split()), 1):
        with batch.page(f"feed {index}"):
            if not https_url(url, "googlealerts") or not _FEED_PATH.fullmatch(urlsplit(url).path):
                raise SourceError("expected a Google Alerts feed URL")
            batch.extend(parse(http.text(url), since))
    batch.deduplicate()
    return batch
