"""Registration fees come from each source's own fee fields."""
import json
from datetime import datetime, timezone

import pytest

from radar import state as st, web
from radar.models import Event
from radar.sources import luma, meetup, unstop

NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


@pytest.mark.parametrize("ticket, expected", [
    ({"is_free": True}, ""),
    ({}, ""),
    ({"is_free": False, "price": {"cents": 50000, "currency": "inr", "is_flexible": False}}, "₹500"),
    ({"is_free": False, "price": {"cents": 100000, "currency": "usd"}, "max_price": {"cents": 200000}}, "from $1,000"),
    ({"is_free": False, "price": {"cents": 50000, "currency": "inr", "is_flexible": True}}, "from ₹500"),
    ({"is_free": False, "price": None}, "paid"),
    ({"is_free": False, "price": {"cents": None, "currency": "inr"}}, "paid"),
])
def test_luma_fee(ticket, expected):
    assert luma._fee(ticket) == expected


@pytest.mark.parametrize("item, expected", [
    ({"isPaid": False, "payment_services": []}, ""),
    ({"isPaid": True, "payment_services": [{"amount": 300, "required": 1}]}, "₹300"),
    ({"isPaid": True, "payment_services": [{"amount": 400, "required": 1}, {"amount": 300, "required": 1}]}, "from ₹300"),
    ({"isPaid": True, "payment_services": [{"amount": 99, "required": 0}]}, ""),
    ({"isPaid": True}, "paid"),
    ({"isPaid": True, "payment_services": "broken"}, ""),
])
def test_unstop_fee(item, expected):
    assert unstop._fee(item) == expected


@pytest.mark.parametrize("settings, expected", [
    ({"amount": 1000, "currency": "INR"}, "₹1,000"),
    ({"amount": 0, "currency": "INR"}, ""),
    (None, ""),
])
def test_meetup_fee(settings, expected):
    event = {"id": "1", "title": "Workshop", "eventUrl": "https://www.meetup.com/g/events/1/", "feeSettings": settings}
    payload = {"props": {"pageProps": {"__APOLLO_STATE__": {"Event:1": event}}}}
    page = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script>'
    assert meetup.parse(page)[0].fee == expected


def event(source, fee=""):
    return Event(source=source, native_id="f", title="Hack", url="https://luma.com/f", city="Bengaluru",
                 mode="offline", fee=fee, start=datetime(2026, 12, 20, tzinfo=timezone.utc))


def test_fee_reaches_the_catalog_and_is_cleared_when_dropped(cfg):
    ev = event("luma", "₹500")
    rec = st.new_record(ev, "2026-12-17")
    state = st.empty()
    state["events"] = {ev.id: rec}
    assert web.build_catalog(state, cfg, NOW)["events"][0]["fee"] == "₹500"
    st.refresh(rec, event("luma"), "2026-12-18")
    assert web.build_catalog(state, cfg, NOW)["events"][0]["fee"] == ""


def test_duplicate_listing_supplies_a_missing_fee():
    primary, dup = event("devpost"), event("unstop", "₹300")
    st.absorb(primary, dup)
    assert primary.fee == "₹300"
    st.absorb(primary, event("luma", "₹999"))
    assert primary.fee == "₹300"
