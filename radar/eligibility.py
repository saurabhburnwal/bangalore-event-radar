"""Can you enter? Allowed team sizes and screening rounds, shared by the source readers and the scorer."""
from __future__ import annotations

import re
from dataclasses import dataclass

_OFFLINE = re.compile(r"\b(?:offline|on[- ]?campus|on[- ]?ground|in[- ]?person|on[- ]?site|finale|finals?|venue)\b", re.I)
_ONLINE = re.compile(r"\b(?:online|virtual|remote)\b", re.I)
# Steps that aren't a round of work: signing up, profile review, joining a group, announcements, mentoring.
_NOT_WORK = re.compile(
    r"\b(?:registrations?|register|whatsapp|discord|telegram|results?|announcements?|declaration|profile|"
    r"application screening|mentor\w*|orientation|inauguration|timeline|evaluation period|"
    r"problem statements? release)\b", re.I)
_SESSION = re.compile(r"\bsessions?\b", re.I)
_WORK = re.compile(r"\b(?:submissions?|assessments?|pitch\w*|quizzes|quiz|tests?|demos?|qualif\w*|hackathons?)\b", re.I)


def _work_round(title: str) -> bool:
    return not _NOT_WORK.search(title) and (not _SESSION.search(title) or bool(_WORK.search(title)))


@dataclass
class Round:
    title: str
    online: bool | None       # what the site says about this round: True online, False in person, None unknown
    eliminator: bool = False  # the site marks it as knocking teams out


def round_mode(r: Round) -> bool | None:
    """True online, False in person, None unknown. The title wins over the site's label, because organisers
    often file 'Round 1 (Online)' as an offline round and 'Offline Finals' as a submission round."""
    on, off = _ONLINE.search(r.title), _OFFLINE.search(r.title)
    if on and not off:
        return True
    if off and not on:
        return False
    return r.online


def has_screening(rounds: list[Round], hybrid: bool = False) -> bool:
    """True when the first round of work is online and can screen entrants before they travel.

    The round must eliminate entrants, precede another round, or belong to a hybrid event.
    """
    work = [r for r in rounds if _work_round(r.title)]
    if not work or round_mode(work[0]) is not True:
        return False
    return work[0].eliminator or len(work) > 1 or hybrid


def summary(rounds: list[Round], limit: int = 300) -> str:
    """'Idea Submission (online) → 24-Hour Hackathon (in person)'."""
    parts = []
    for r in rounds:
        if not _work_round(r.title):
            continue
        mode = round_mode(r)
        label = " (online)" if mode is True else " (in person)" if mode is False else ""
        title = re.sub(r"\s+", " ", r.title).strip(" :-–")
        if len(title) > 60:
            title = title[:59].rsplit(" ", 1)[0].rstrip(" :-–(") + "…"
        parts.append(title + label)
    return " → ".join(parts)[:limit]


_ROUNDISH = re.compile(r"\b(?:rounds?|prelim\w*|screening|qualif\w*|submission|shortlist\w*|finale|finals?|stages?)\b", re.I)


def round_sentences(text: str, limit: int = 500) -> str:
    """The sentences of a long description that talk about rounds, for sites that only describe them in prose."""
    text = re.sub(r"[*#>]+", " ", text or "")  # Markdown emphasis and quotes
    found = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if _ROUNDISH.search(s)]
    return " ".join(found)[:limit]


_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_N = r"(\d{1,2}|one|two|three|four|five|six|seven|eight)"
_TO = r"\s*(?:-|–|—|to|and)\s*"
_PEOPLE = r"(?:members?|people|persons?|participants?|students?|individuals?)"
_TEAM_RANGE = re.compile(rf"\bteams?(?:\s+size)?\s*(?:of|:|=|-|is|can be|between)?\s*(?:between\s+)?{_N}{_TO}{_N}\b", re.I)
_RANGE = re.compile(rf"\b{_N}{_TO}{_N}\s*{_PEOPLE}", re.I)
_UP_TO = re.compile(rf"\bteams?(?:\s+size)?\s*(?:of|:)?\s*(?:up\s?to|max(?:imum)?(?:\s+of)?|at most)\s*{_N}\b", re.I)
_AT_LEAST = re.compile(rf"\b(?:min(?:imum)?\.?|at least)\s*(?:of\s+)?{_N}\s*{_PEOPLE}", re.I)
_EXACT = re.compile(rf"\bteams?\s+of\s+{_N}\b(?!{_TO}\w)", re.I)
_SOLO = re.compile(r"\b(?:solo|individuals?)\s*(?:or|and|/)\s*(?:in\s+)?teams?\b|\bindividual participation\b"
                   r"|\bparticipate (?:individually|solo)\b", re.I)


def _n(s: str) -> int:
    return _WORDS.get(s.lower()) or int(s)


def _sane(lo: int, hi: int | None) -> tuple[int, int | None] | None:
    if 1 <= lo <= 10 and (hi is None or lo <= hi <= 10):
        return lo, hi
    return None


def team_from_text(text: str) -> tuple[int, int | None] | None:
    """(min, max) team size from phrases like 'teams of 2–4 members', 'team size: up to 4',
    'minimum 3 members', 'teams of 3'. Max is None when only a minimum is stated. None if nothing is found."""
    if not text:
        return None
    for pat in (_TEAM_RANGE, _RANGE):
        m = pat.search(text)
        if m and (t := _sane(_n(m.group(1)), _n(m.group(2)))):
            return t
    m = _UP_TO.search(text)
    if m and (t := _sane(1, _n(m.group(1)))):
        return t
    m = _AT_LEAST.search(text)
    if m and (t := _sane(_n(m.group(1)), None)):
        return t
    m = _EXACT.search(text)
    if m and (t := _sane(_n(m.group(1)), _n(m.group(1)))):
        return t
    if _SOLO.search(text):
        return 1, None
    return None


def team_label(lo: int, hi: int | None) -> str:
    if hi == 1:
        return "solo only"
    if hi is None:
        return f"team of {lo}+" if lo > 1 else "solo allowed"
    if lo == hi:
        return f"team of {lo}"
    return f"team {lo}–{hi}"


_VOLUNTEER = r"\bvolunteer(?:s|ing)?\b"
_VOLUNTEER_TITLE = re.compile(_VOLUNTEER, re.I)
_AMOUNT = r"(?:₹|\$|INR\s*|Rs\.?\s*)\s*[1-9][\d,]*(?:\.\d+)?"
_STIPEND = r"(?:stipend|honorarium)"
_PAID_ROLE = re.compile(
    rf"\bpaid[ -](?:event\s+)?{_VOLUNTEER}|{_VOLUNTEER}\s*\(paid\)"
    rf"|{_VOLUNTEER}\s+(?:will be|are)\s+paid\b(?:\s+{_AMOUNT})?"
    rf"|{_VOLUNTEER}\s+(?:(?:will\s+)?(?:receive|get|earn)|are offered)\s+(?:an?\s+)?"
    rf"(?:{_STIPEND}\b(?:\s+of\s+{_AMOUNT})?|{_AMOUNT})"
    rf"|{_VOLUNTEER}\s*[:,—–-]\s*{_AMOUNT}", re.I)
_ROLE_PAY_FIELD = re.compile(
    rf"(?:^|[.\n|;•]\s*)(?:an?\s+)?(?:{_STIPEND}|pay(?: rate)?)\s*(?:[:–-]|\b(?:of|is)\b)\s*{_AMOUNT}"
    r"(?:\s*(?:/|per)\s*(?:day|shift|hour))?", re.I)
_NO_PAY = re.compile(
    r"\bunpaid\b|\b(?:no|without|not)\s+(?:a\s+)?(?:pay(?:ment)?|stipend|honorarium|compensation|paid)\b"
    r"|\b(?:paid|stipend(?: of)?)\s*[:–-]?\s*(?:₹|INR|Rs\.?|\$)\s*0\b"
    r"|\b(?:stipend|honorarium|payment)\s+(?:is\s+)?not\b"
    r"|\bpaid (?:in|with) (?:kind|swag|food|meals?|vouchers?|tickets?|merchandise)\b"
    r"|\bpaid (?:only )?(?:for )?(?:travel|expenses?|reimbursements?)\b"
    r"|\b(?:travel|expenses?) (?:reimbursement|allowance) only\b", re.I)


def volunteer_pay(title: str, description: str, perks: str) -> str | None:
    """Return payment evidence, an empty string for an unconfirmed role, or None for other events."""
    role_title = bool(_VOLUNTEER_TITLE.search(title))
    text = "\n".join((title, description, perks))
    offer = _PAID_ROLE.search(text)
    if not role_title and not offer:
        return None
    if _NO_PAY.search(text):
        return ""
    field = _ROLE_PAY_FIELD.search(text) if role_title else None
    evidence = field or offer
    return " ".join(evidence.group().lstrip(".\n|;• ").split()) if evidence else ""
