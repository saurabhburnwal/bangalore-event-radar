"""Volunteer openings from ReliefWeb's public jobs RSS search."""
import re
from datetime import datetime, time
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from ..http import SourceError
from ..models import Event
from ..util import IST, https_url

FEED = "https://reliefweb.int/jobs/rss.xml?search=title%3Avolunteer%20AND%20%28remote%20OR%20Bengaluru%20OR%20Bangalore%20OR%20worldwide%29"
_CITY = re.compile(r"\b(?:Bengaluru|Bangalore)\b", re.I)
_LOCATION = re.compile(r"^(?:work location|location|duty station|place of work)\s*:\s*(.+)", re.I)
_REMOTE = re.compile(r"(?:fully\s+)?(?:remote|home[- ]based|online|virtual)(?:\s*[-–,(]?\s*(?:worldwide|global|anywhere|India)\)?)?", re.I)
_ROLE = re.compile(r"\bvolunteer(?:ing|s)?\b", re.I)
_JOB_URL = re.compile(r"https://reliefweb\.int/job/(\d+)(?:/|$)")


def parse(page: str) -> list[Event]:
    channel = ElementTree.fromstring(page).find("channel")
    if channel is None:
        raise SourceError("missing ReliefWeb jobs feed")
    events = []
    for item in channel.findall("item"):
        title = item.findtext("title") or ""
        url = https_url(item.findtext("link") or "", "reliefweb")
        job = _JOB_URL.match(url)
        if not job or not _ROLE.search(title):
            continue
        body = BeautifulSoup(item.findtext("description") or "", "html.parser")
        country = body.select_one(".tag.country")
        countries = country.get_text(" ", strip=True).partition(":")[2].strip() if country else ""
        if countries.casefold() not in {"", "india"}:
            continue
        locations = [part.strip(" )") for part in re.split(r"[|(]|\s[-–]\s", title)[1:]]
        for paragraph in body.select("p, li"):
            match = _LOCATION.match(paragraph.get_text(" ", strip=True))
            if match:
                locations.append(match[1].strip().rstrip("."))
        remote = any(_REMOTE.fullmatch(place) for place in locations)
        city = next((place for place in locations if _CITY.search(place)), "")
        closing = body.select_one(".date.closing")
        if not closing:
            continue
        day = datetime.strptime(closing.get_text(" ", strip=True).partition(":")[2].strip(), "%d %b %Y")
        events.append(Event(
            source="reliefweb", native_id=job[1], title=title, url=url,
            mode="online" if remote else "offline", city=city, description=body.get_text("\n", strip=True),
            reg_deadline=datetime.combine(day.date(), time(23, 59), tzinfo=IST),
        ))
    return events


def fetch(http, cfg, cache):
    return parse(http.text(FEED))
