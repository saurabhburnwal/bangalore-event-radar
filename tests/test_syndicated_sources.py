from html import escape

from radar.score import CAT_VOLUNTEER, IGNORE, Scorer
from radar.sources import fossunited, reliefweb


def test_foss_united_event_dates_and_location(cfg):
    content = """<p><strong>Start:</strong> 03 December 2026, 01:00 PM</p>
    <p><strong>Location:</strong> Bengaluru</p><p><strong>Type:</strong> Hackathon</p>"""
    page = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <id>evt1</id><title>Build | Bengaluru</title><link rel="alternate" href="https://fossunited.org/c/blr/build"/>
    <content type="html">{escape(content)}</content></entry></feed>"""
    event, = fossunited.parse(page)
    assert (event.title, event.start.hour, event.kind) == ("Build", 13, "hackathon")
    assert Scorer(cfg)(event).tier != IGNORE
    away, = fossunited.parse(page.replace("Bengaluru", "Delhi"))
    assert Scorer(cfg)(away).tier == IGNORE


def test_reliefweb_checks_location_pay_and_deadline(cfg):
    content = """<div class="date closing">Closing date: 30 Dec 2026</div>
    <p><strong>Location:</strong> Remote</p><p>Volunteers receive a stipend of ₹800.</p>"""
    page = f"""<rss><channel><item><title>Event volunteer</title>
    <link>https://reliefweb.int/job/123/event-volunteer</link>
    <description>{escape(content)}</description></item></channel></rss>"""
    score = Scorer(cfg)
    event, = reliefweb.parse(page)
    assert (event.native_id, event.mode, event.reg_deadline.day) == ("123", "online", 30)
    assert score(event).category == CAT_VOLUNTEER
    for location, eligible in (("Bengaluru", True), ("Delhi", False), ("Remote within the US", False)):
        item, = reliefweb.parse(page.replace("Remote", location))
        assert (score(item).tier != IGNORE) == eligible
    unpaid, = reliefweb.parse(page.replace("Volunteers receive a stipend of ₹800.", "Meals included."))
    assert score(unpaid).tier == IGNORE
