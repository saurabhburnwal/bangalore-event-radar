"""Keyword scoring: decides whether an event is an instant alert (HIGH), digest material, or noise."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .eligibility import team_from_text, team_label, volunteer_pay
from .models import Event
from .util import inr

HIGH, DIGEST, IGNORE = "HIGH", "DIGEST", "IGNORE"

CAT_OFFICE = "Office visits"
CAT_HACK = "Hackathons"
CAT_VOLUNTEER = "Paid volunteering"
# Unstop's audience names that include a postgraduate computing student or a recent graduate.
_MAY_ENTER = {"All", "Postgraduate", "Engineering Students", "Fresher"}
CAT_NET = "Big-tech & networking"
CAT_OTHER = "Other events"
CAT_ONLINE = "Online events"


@dataclass
class Verdict:
    tier: str
    reasons: list[str] = field(default_factory=list)
    category: str = CAT_OTHER
    filling: bool = False
    score: float = 0.0
    office: str = ""  # the tech giant whose office the event takes you into
    topics: list[str] = field(default_factory=list)


_DEFAULT_TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("AI & Agents", (r"ai", r"ml", r"machine learning", r"genai", r"llms?", r"agents?", r"agentic",
                     r"gpt", r"claude", r"gemini", r"mcp", r"rag", r"nlp", r"computer vision", r"voice ai")),
    ("Cloud & DevOps", (r"cloud", r"aws", r"kubernetes", r"docker", r"devops", r"sre", r"serverless")),
    ("Web3 & Blockchain", (r"web3", r"blockchain", r"crypto", r"defi", r"solana", r"ethereum", r"smart contracts?")),
    ("Cybersecurity", (r"security", r"cyber\w*", r"infosec", r"ctf", r"privacy")),
    ("Fintech", (r"fintech", r"payments?", r"banking")),
    ("Robotics & IoT", (r"robotics?", r"iot", r"hardware", r"embedded", r"space tech")),
    ("Climate & Health", (r"climate", r"sustainability", r"clean ?tech", r"health\w*", r"medtech", r"bio\w*", r"social impact")),
    ("Data & Analytics", (r"data", r"analytics", r"datathons?", r"sql")),
    ("Web & Mobile", (r"web", r"react", r"flutter", r"android", r"ios", r"frontend", r"full[- ]?stack",
                      r"typescript", r"javascript", r"mobile")),
    ("Open Source", (r"open[- ]?source", r"foss", r"linux", r"gsoc")),
    ("Design & Product", (r"design", r"ui/ux", r"ux", r"figma", r"product")),
    ("Startups & Founders", (r"startups?", r"founders?", r"saas", r"pitch\w*")),
)
_THEME_ALIASES = {
    "machine learning/ai": "AI & Agents",
    "artificial intelligence": "AI & Agents",
    "blockchain": "Web3 & Blockchain",
    "cybersecurity": "Cybersecurity",
    "fintech": "Fintech",
    "iot": "Robotics & IoT",
    "climate tech": "Climate & Health",
    "health": "Climate & Health",
    "social impact": "Climate & Health",
    "design": "Design & Product",
    "web": "Web & Mobile",
    "web development": "Web & Mobile",
    "mobile": "Web & Mobile",
    "open ended": "",
    "beginner friendly": "",
}


_OFFICE_WORDS = r"(?:offices?|campus|headquarters|hq|reactor)"
_FINALE = re.compile(r"\b(?:finale|finals?|final round|offline round|demo day|on-?site round)\b", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n|•|\s\|\s")
_ORG_PARTS = re.compile(r",\s*|\s+[x×&]\s+")


def _words(items) -> re.Pattern | None:
    items = [i for i in (items or []) if i]
    if not items:
        return None
    return re.compile(r"(?<![\w])(?:" + "|".join(f"(?:{i})" for i in items) + r")(?![\w])", re.I)


def _find(p: re.Pattern | None, text: str) -> str | None:
    if not p or not text:
        return None
    m = p.search(text)
    return m.group(0) if m else None


def _name(text: str) -> str:
    """Display form of a matched company name: keep the source's casing unless it was all lower case."""
    t = text.strip()
    if not t.islower():
        return t
    return t.upper() if len(t) <= 3 else t.title()


class Scorer:
    def __init__(self, cfg: dict):
        s = cfg.get("scoring") or {}
        self.s = s
        aliases = (cfg.get("location") or {}).get("aliases", ["bangalore", "bengaluru", "blr"])
        self.blr = _words(aliases)
        self.big = _words(s.get("big_tech"))
        big_alt = "|".join(f"(?:{i})" for i in s.get("big_tech") or ["$^"])
        self.at_big = re.compile(rf"(?:@|\bat)\s*(?P<co>{big_alt})\b", re.I)
        # "held at the Google office", "at Microsoft Reactor", "venue: Atlassian's Bengaluru office"
        self.at_office = re.compile(
            rf"(?:\bat|@|\bvenue\s*:?|\bin)\s+(?:the\s+)?(?P<co>{big_alt})(?:'s|’s)?\s+(?:[\w-]+\s+){{0,3}}?{_OFFICE_WORDS}\b", re.I)
        # "a visit to Google's office", "Atlassian office tour"
        self.visit_co = re.compile(
            rf"(?:visit|tour)\w*\s+(?:to\s+|of\s+|at\s+)?(?:the\s+)?(?P<co>{big_alt})(?:'s|’s)?\s+(?:[\w-]+\s+){{0,3}}?{_OFFICE_WORDS}\b"
            rf"|(?P<co2>{big_alt})(?:'s|’s)?\s+(?:[\w-]+\s+){{0,2}}?{_OFFICE_WORDS}\s+(?:visit|tour)", re.I)
        self.intern = _words(s.get("internship_keywords"))
        self.office_kw = _words(s.get("office_visit_keywords"))
        self.not_company = _words(s.get("organiser_not_company"))
        self.high_title = _words(s.get("high_title_keywords"))
        self.hack = _words(s.get("hackathon_keywords"))
        self.tech = _words(s.get("tech_keywords"))
        self.swag = _words(s.get("swag_keywords"))
        self.net = _words(s.get("networking_keywords"))
        self.deny = _words(s.get("deny_keywords"))
        self.restricted = _words(s.get("restricted_keywords"))
        self.college = _words(s.get("my_college"))
        topic_cfg = s.get("topic_keywords")
        if isinstance(topic_cfg, dict) and topic_cfg:
            self.topic_patterns = [(label, pat) for label, kws in topic_cfg.items() if (pat := _words(kws))]
        else:
            self.topic_patterns = [(label, pat) for label, kws in _DEFAULT_TOPICS if (pat := _words(kws))]

    def extract_topics(self, text: str, themes: list[str] | None = None, limit: int = 4) -> list[str]:
        found: list[str] = []
        for theme in themes or []:
            t = str(theme).strip()
            mapped = _THEME_ALIASES.get(t.casefold())
            if mapped is None:
                for label, pat in self.topic_patterns:
                    if pat.search(t):
                        mapped = label
                        break
            if mapped and mapped not in found:
                found.append(mapped)
        for label, pat in self.topic_patterns:
            if len(found) >= limit:
                break
            if label not in found and pat.search(text):
                found.append(label)
        return found[:limit]

    def matches_location(self, *, city: str = "", venue: str = "", mode: str = "") -> bool:
        return mode == "online" or (mode in ("offline", "hybrid") and bool(_find(self.blr, city or venue)))

    def location_allowed(self, ev: Event) -> bool:
        return self.matches_location(city=ev.city, venue=ev.venue, mode=ev.mode)

    def is_filling(self, ev: Event) -> bool:
        if ev.sold_out:
            return False
        if ev.near_capacity:
            return True
        return ev.spots_left is not None and 0 < ev.spots_left <= self.s.get("filling_spots", 25)

    def org_company(self, org: str) -> str | None:
        """A big-tech organiser, skipping student clubs and user groups that only carry the brand name."""
        for part in _ORG_PARTS.split(org or ""):
            co = _find(self.big, part)
            if co and not _find(self.not_company, part):
                return co
        return None

    def office(self, ev: Event) -> tuple[str, str] | None:
        """(company, reason) when the event takes you into a tech giant's office: held there, its finale is
        there, the prize is a visit, or the company itself organises it."""
        co = _find(self.big, ev.venue)
        if co:
            return _name(co), f"at {_name(co)} office"
        m = self.at_big.search(ev.title)
        if m:
            return _name(m.group("co")), f"at {_name(m.group('co'))} office"
        text = " ".join([ev.title, ev.description, ev.perks, ev.rounds])
        sentences = [x for x in _SENTENCES.split(text) if x and x.strip()]
        held = None
        for sent in sentences:
            m = self.at_office.search(sent)
            if m and _FINALE.search(sent):
                return _name(m.group("co")), f"finale at {_name(m.group('co'))} office"
            held = held or (m and _name(m.group("co")))
        if held:
            return held, f"at {held} office"
        for sent in sentences:
            m = self.visit_co.search(sent)
            co = (m.group("co") or m.group("co2")) if m else (_find(self.big, sent) if _find(self.office_kw, sent) else None)
            if co:
                return _name(co), f"{_name(co)} office visit"
        co = self.org_company(ev.org)
        if co:
            return _name(co), f"organised by {_name(co)}"
        return None

    def __call__(self, ev: Event) -> Verdict:
        if not self.location_allowed(ev):
            return Verdict(IGNORE, ["requires an online format or a confirmed Bangalore venue"])

        s = self.s
        title = ev.title
        blob = " ".join([ev.title, ev.description, ev.perks])

        if ev.open_to and not _MAY_ENTER.intersection(ev.open_to):
            return Verdict(IGNORE, ["only open to " + ", ".join(ev.open_to)])

        m = self.restricted.search(ev.description) if self.restricted and ev.description else None
        mine_only = False
        if m:
            # Closed events are skipped unless they're closed to *your* college.
            # Look at the matched phrase plus the rest of its sentence ("…only for students of X.").
            tail = re.split(r"[.!?\n]", ev.description[m.end():m.end() + 80], maxsplit=1)[0]
            if _find(self.college, m.group(0) + tail):
                mine_only = True
            else:
                return Verdict(IGNORE, [f"restricted: {m.group(0)}"])

        pay = volunteer_pay(title, ev.description, ev.perks)
        if pay:
            return Verdict(DIGEST, [pay], CAT_VOLUNTEER)
        if pay == "":
            return Verdict(IGNORE, ["volunteer pay unconfirmed"])

        denied = _find(self.deny, title)
        if denied:
            return Verdict(IGNORE, [f"ignored word: {denied}"])

        hack = ev.kind == "hackathon" or bool(_find(self.hack, title))

        team = None
        if hack:
            team = (ev.team_min, ev.team_max) if ev.team_min else team_from_text(" ".join([title, ev.description, ev.rounds]))
            if team and team[0] > s.get("my_team_size", 4):
                return Verdict(IGNORE, [f"needs a team of {team[0]}+"])

        offer_text = " ".join([ev.title, ev.perks] + ([] if ev.prize_data else [ev.description]))
        offer = ev.ppi or (hack and bool(_find(self.intern, offer_text)))
        org_co = self.org_company(ev.org)
        big = _find(self.big, ev.venue) or org_co or _find(self.at_big, title)
        filling = self.is_filling(ev)
        prize = ev.prize_inr or 0
        online = ev.mode == "online"
        office = None if online else self.office(ev)

        reasons: list[str] = [office[1]] if office else []
        tech = hack or ev.tech_source or bool(_find(self.tech, blob + " " + ev.host + " " + ev.org))
        if not tech:
            return Verdict(IGNORE, ["not a tech event"])
        if hack and offer:
            reasons.append("internship/PPO offer")
        generic_visit = _find(self.office_kw, blob)
        if generic_visit and not office and not online:
            reasons.append(generic_visit.lower())
        ht = _find(self.high_title, title)
        if ht:
            reasons.append(ht)
        if hack and prize >= s.get("high_prize_inr", 100000):
            reasons.append(f"{inr(prize)} prize pool")
        tier = HIGH if reasons else DIGEST
        if hack and not reasons:
            reasons.append("hackathon" + (f", {inr(prize)} prizes" if prize else ""))
        if filling:
            reasons.append(f"filling fast ({ev.spots_left} spots left)" if ev.spots_left else "filling fast")
            tier = HIGH
        if not reasons:
            reasons.append("online tech event" if online else "tech event in Bangalore")

        if hack:
            reasons.append(team_label(*team) if team else "team size not listed")
        if mine_only:
            reasons.append("open to your college only")
        elif _find(self.college, " ".join([ev.title, ev.venue, ev.host, ev.org])):
            reasons.append("at your college")
        if _find(self.swag, blob):
            reasons.append("swag")
        if ev.sold_out:
            reasons.append("full — waitlist only")

        if online:
            cat = CAT_ONLINE
        elif office:
            cat = CAT_OFFICE
        elif hack:
            cat = CAT_HACK
        elif big or _find(self.net, blob) or _find(self.high_title, title):
            cat = CAT_NET
        else:
            cat = CAT_OTHER

        score = (100 if tier == HIGH else 0) + (20 if office else 0) + len(reasons) * 5 + min(prize / 20000, 25)
        topics = self.extract_topics(f"{ev.title} {ev.description} {ev.perks}", ev.extra.get("themes"))
        return Verdict(tier, reasons, cat, filling, score, office[0] if office else "", topics)
