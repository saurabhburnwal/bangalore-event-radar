"""Optional Google Alerts Atom feeds for Devpost and My Event Mitra listings."""
import os
import re
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit, urlunsplit
from xml.etree import ElementTree

from ..eligibility import team_from_text, team_label, volunteer_pay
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
_BANGALORE = re.compile(r"\b(?:bengaluru|bangalore|blr)\b", re.I)
_ONLINE = re.compile(r"\b(?:fully online|entirely online|online hackathon|virtual hackathon)\b", re.I)
_IN_PERSON = re.compile(r"\b(?:hybrid|offline|in[- ]person|on[- ](?:campus|site|ground))\b", re.I)
_CLOSED = re.compile(r"\b(?:registration (?:is |has )?closed|event (?:has ended|was cancelled?)|positions? filled)\b", re.I)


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
        pay = volunteer_pay(event.title, event.description, "")
        return ["Bengaluru", pay] if local and pay else []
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
