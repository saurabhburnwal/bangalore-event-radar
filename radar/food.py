"""Detect events that say they give food, drinks, or both.

Named items count by themselves. Food: snacks, pizza, biryani, and the meals lunch, dinner,
breakfast and brunch (a bare "1:00 - Lunch" in an agenda is enough). Drinks: tea, coffee, chai,
coke, juice, beverages, drinks. Refreshments count as both.
Words that are also topics (food, meals) only count when the same sentence says they are given:
free, provided, included, served, sponsored, or when they sit next to another food or drink word.
Anything followed by "break", "time", "hour" or "session" never counts ("Lunch break",
"Coffee break"), and neither does a negation ("no food", "bring your own lunch").
"""
from __future__ import annotations

import re

FOOD = "food"
DRINKS = "drinks"
BOTH = "both"

_NOT_A_BREAK = r"(?!\s*(?:break|breaks|time|hour|hours|slot|session|recess|interval|rush)\b)"
_NOT_A_TOPIC = r"(?!\s*(?:delivery|tech|waste|security|industry|systems?|processing|safety|supply|startups?|apps?|ordering|chain)\b)"
_NOT_A_VENUE = r"(?!\s*(?:shop|shops|house|roasters?|chat|chats|estate|plantation|machine|table)\b)"

_FOOD_NAMED = re.compile(
    r"\b(?:snacks?|pizzas?|biryani|catering|buffet|breakfast|brunch|lunch|dinner|free\s+(?:food|meals?))\b" + _NOT_A_BREAK,
    re.I,
)
_DRINK_NAMED = re.compile(
    r"\b(?:beverages?|(?:soft|cold)\s+drinks?|drinks|coke|pepsi|juices?"
    rf"|(?:tea|coffee|chai){_NOT_A_VENUE}|free\s+(?:tea|coffee|chai|drinks?))\b" + _NOT_A_BREAK,
    re.I,
)
_BOTH_NAMED = re.compile(r"\brefreshments?\b" + _NOT_A_BREAK, re.I)
# Could be a topic: needs a "given" cue in the same sentence.
_FOOD_CUED = re.compile(rf"\b(?:food{_NOT_A_TOPIC}|meals?)\b" + _NOT_A_BREAK, re.I)

_GIVEN = re.compile(
    r"\b(?:free|complimentary|provided?|provides|providing|included?|includes|serve[sd]?|serving|sponsored|catered"
    r"|courtesy|on the house|arranged|supplied|offered|offering|vouchers?|coupons?"
    r"|will be (?:given|available|there)|available for)\b",
    re.I,
)
_COMPANION = r"(?:food|meals?|drinks?|beverages?|snacks?|refreshments?|tea|coffee|swag|goodies|merch)"
_PAIR_AFTER = re.compile(rf"^\s*(?:,|and|&|\+|/)\s*{_COMPANION}\b", re.I)
_PAIR_BEFORE = re.compile(rf"\b{_COMPANION}\s*(?:,|and|&|\+|/)\s*$", re.I)
_NEGATED_BEFORE = re.compile(r"\b(?:no|not|without|own|byo)\W+(?:\w+\W+){0,2}$", re.I)
_NEGATED_AFTER = re.compile(
    r"^\W*(?:\w+\W+){0,3}?(?:not\s+(?:be\s+)?(?:provided|included|served|available)|at\s+(?:your|own)|own\s+cost"
    r"|extra|paid|chargeable|for\s+yourself)\b",
    re.I,
)
_SEGMENTS = re.compile(r"[.;!?\n\r•|]+| / ")


def _negated(seg: str, m: re.Match[str]) -> bool:
    return bool(_NEGATED_BEFORE.search(seg[max(0, m.start() - 30):m.start()]) or _NEGATED_AFTER.match(seg[m.end():m.end() + 40]))


def _given(seg: str, m: re.Match[str]) -> bool:
    window = seg[max(0, m.start() - 60):m.end() + 60]
    return bool(
        _GIVEN.search(window)
        or _PAIR_AFTER.match(seg[m.end():m.end() + 24])
        or _PAIR_BEFORE.search(seg[max(0, m.start() - 24):m.start()])
    )


def _kinds(text: str, need_given: bool) -> set[str]:
    found: set[str] = set()
    for seg in _SEGMENTS.split(text or ""):
        for pattern, kinds in ((_FOOD_NAMED, {FOOD}), (_DRINK_NAMED, {DRINKS}), (_BOTH_NAMED, {FOOD, DRINKS})):
            if any(not _negated(seg, m) for m in pattern.finditer(seg)):
                found |= kinds
        if any(not _negated(seg, m) and (not need_given or _given(seg, m)) for m in _FOOD_CUED.finditer(seg)):
            found.add(FOOD)
    return found


def food_drink(*texts: str, perks: str = "") -> str:
    """"food", "drinks", "both", or "" when nothing is said about either.

    `perks` is a list of rewards, so a bare "Food" there counts; the other texts need a cue for it.
    """
    found = _kinds(perks, need_given=False)
    for text in texts:
        found |= _kinds(text, need_given=True)
    if found >= {FOOD, DRINKS}:
        return BOTH
    return FOOD if FOOD in found else DRINKS if DRINKS in found else ""
