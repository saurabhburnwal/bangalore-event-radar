"""Conservative evidence of a charge to an entrant or applicant."""
from __future__ import annotations

import re

from .util import format_fee

_SENTENCE = re.compile(r"\n+|•|(?<!\bRs\.)(?<=[.!?])\s+", re.I)
_LABEL = (r"\b(?:(?:registration|entry|participation|application|training|enrol[l]?ment|"
          r"rsvp|confirmation|finale?|round \d+)\s+)?fees?\b|\bsecurity deposit\b")
# Keep waivers and shared negations ("no registration and entry fee") with the charge.
_CLAUSE = re.compile(
    r"\||[,;](?!\d|\s*(?:(?:which is |is )?(?:optional|waived|not |sponsored|covered|free(?: for|\W?$)|"
    r"refund|reimburs)|if desired))|(?<=\d)\s+and\s+|"
    r"\s+\(?(?:includes?|including|with(?= (?:[\w-]+ ){1,3}included\b))\s+|"
    rf"\s+(?:but|however|whereas|and(?!\s+(?:{_LABEL})))\s+", re.I)
_EXCLUDE = re.compile(
    r"\b(?:no|not|never|without|waive[ds]?|waiver|optional(?:ly)?|voluntary|if desired|can choose|"
    r"(?:may|can|might) (?:pay|apply|be charged)|(?:we|they|organizers?|company) (?:will )?pay|"
    r"receive[sd]?|sponsored|covered|free|(?<!non-)(?<!non )refund(?:s|ed|ing)?|reimburs\w*|"
    r"scholarships?|tuition|referral|certif\w*|t[- ]?shirts?|food|lunch|cancellation|transaction|"
    r"accommodations?|lodging|merch(?:andise)?|api|credits?|cloud usage|"
    r"fines?|penalt(?:y|ies)|late fee|sponsors?|stipends?|awards?|prizes?|worth|travel allowances?)\b|n['’]t\b", re.I)
_HEADING = re.compile(rf"^([ \t]*(?:{_LABEL})[ \t]*[:=–—-]?)\s*\n", re.I | re.M)
# Only accept a currency-less number immediately after "pay" in a payment instruction.
_MONEY = re.compile(r"(?:(?P<currency>₹|\bRs\.?|\bINR|\$|\bUSD)|(?<=\bpay ))\s*"
                    r"(?P<amount>\d+(?:,\d+)*(?:\.\d{1,2})?)\b", re.I)
# "Registration fee : 79 per member" names an amount without a currency.
_BARE = re.compile(rf"(?:{_LABEL})\s*(?:is|of|[:=–—-])?\s*(?P<amount>[1-9]\d*(?:,\d+)*)\s*(?:/-|/|per|each)\s*"
                   r"(?:-\s*)?(?:(?:per|each)\s+)?(?:team|member|participant|person|head|student|candidate)\b", re.I)
_BEFORE = re.compile(
    rf"(?:(?:{_LABEL})\s*(?:(?:is|of|will be|amount)\s*)?[:=–—-]?|"
    r"\b(?:must|have to|need to|required to|shall) pay(?: a| the)?|"
    r"\b(?:finale?|registration|entry)\s*[:=–—-]?|"
    r"\b(?:registration|entry|participation|tickets?)\s*(?:costs?|charges?|price)\s*[:=–—-]?)\s*$", re.I)
_AFTER = re.compile(
    rf"^\s*(?:/-)?\s*(?:(?:{_LABEL})|(?:is )?payable (?:on|upon|after|for|by)\b|"
    r"(?:to confirm|upon confirmation|per (?:team|member|participant))\b|"
    r"(?:is )?(?:required|mandatory) (?:for|on|upon)\b)", re.I)
_PAYMENT = re.compile(r"\bpay(?: a| the)?\s*$", re.I)
_PURPOSE = re.compile(r"^\s+(?:if selected|to (?:register|participate|enter)|"
                      r"for (?:the )?(?:finale?|round|registration|entry))\b", re.I)
_REQUIRED = re.compile(
    rf"(?:{_LABEL})\s+(?:is |are )?(?:required|mandatory|compulsory|payable|applies|applicable)\b|"
    rf"\b(?:must|have to|required to|please) pay (?:(?:an?|the) )?(?:{_LABEL})|"
    r"\bpaid (?:registration|entry|participation|finale|final round)\b", re.I)


def text_fee(*texts: str) -> tuple[str, str]:
    """Keep the sentence as evidence, but match payment and amount in the same clause."""
    unknown = ""
    for text in texts:
        if not text:
            continue
        for raw in _SENTENCE.split(_HEADING.sub(r"\1 ", text)):
            sentence = " ".join(raw.split())
            for part in _CLAUSE.split(sentence):
                if _EXCLUDE.search(part):
                    continue
                for match in _MONEY.finditer(part):
                    before, after = part[:match.start()], part[match.end():]
                    if not (_BEFORE.search(before) or _AFTER.search(after)
                            or (_PAYMENT.search(before) and _PURPOSE.search(after))):
                        continue
                    currency = "USD" if (match["currency"] or "").upper() in ("USD", "$") else "INR"
                    fee = format_fee(float(match["amount"].replace(",", "")), currency)
                    if fee:
                        start = max(0, sentence.find(part) + match.end() - 160)
                        return fee, sentence[start:start + 160]
                if bare := _BARE.search(part):
                    return format_fee(float(bare["amount"].replace(",", "")), "INR"), part.strip()[:160]
                if not unknown and _REQUIRED.search(part.strip()) and not re.search(r"\b(?:free|nil|zero|0)\b", part, re.I):
                    unknown = sentence[:160]
    return ("paid", unknown) if unknown else ("", "")
