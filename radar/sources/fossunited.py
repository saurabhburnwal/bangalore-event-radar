"""Public FOSS United upcoming-events Atom feed."""
from datetime import datetime
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from ..http import SourceError
from ..models import Event
from ..util import IST, https_url

FEED = "https://fossunited.org/events/timeline/rss.xml"
TIMELINE = "https://fossunited.org/events/timeline"
ATOM = "{http://www.w3.org/2005/Atom}"


def event_time(label: str):
    return datetime.strptime(label, "%d %B %Y, %I:%M %p").replace(tzinfo=IST)


def parse(page: str) -> list[Event]:
    root = ElementTree.fromstring(page)
    if root.tag != ATOM + "feed":
        raise SourceError("missing FOSS United event feed")
    events = []
    for entry in root.findall(ATOM + "entry"):
        key = entry.findtext(ATOM + "id")
        title = entry.findtext(ATOM + "title")
        if not key or not title:
            continue
        body = BeautifulSoup(entry.findtext(ATOM + "content") or "", "html.parser")
        fields = {}
        for label in body.select("p > strong:first-child"):
            name = label.get_text(strip=True)
            if name in ("Start:", "End:", "Location:", "Type:", "Chapter:"):
                fields[name] = label.parent.get_text(" ", strip=True).removeprefix(name).strip()
        venue = fields.get("Location:", "")
        online = venue.casefold() in {"online", "virtual", "remote"} or venue.startswith("https://meet.fossunited.org/")
        link = entry.find(ATOM + "link[@rel='alternate']")
        url = link.get("href", "") if link is not None else key
        events.append(Event(
            source="fossunited", native_id=key, title=title.removesuffix(" | " + venue),
            url=https_url(url, "fossunited") or TIMELINE,
            start=event_time(fields["Start:"]), end=event_time(fields["End:"]) if fields.get("End:") else None,
            mode="online" if online else "offline", venue=venue, host=fields.get("Chapter:", ""),
            description=body.get_text(" ", strip=True), tech_source=True,
            kind="hackathon" if fields.get("Type:", "").casefold() == "hackathon" else "",
        ))
    return events


def fetch(http, cfg, cache):
    return parse(http.text(FEED))
