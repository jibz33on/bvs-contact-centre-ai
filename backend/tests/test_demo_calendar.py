"""Demo slots roll forward with today's date, so the chat never offers a past slot."""

from datetime import date

import pytest

from app.cases.demo_calendar import parse_slot, working_day
from app.chat.slots import earlier_slots, free_slots


def test_slots_follow_the_pinned_test_day():
    assert free_slots() == (
        "Mon 7 Dec, 14:00",
        "Thu 10 Dec, 11:30",
        "Fri 11 Dec, 09:00",
    )


def test_slots_move_forward_with_today(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BVS_DEMO_TODAY", "2027-03-10")  # a Wednesday
    assert free_slots() == (
        "Thu 11 Mar, 14:00",
        "Mon 15 Mar, 11:30",
        "Tue 16 Mar, 09:00",
    )
    assert all(parse_slot(slot).date() > date(2027, 3, 10) for slot in free_slots())


def test_sundays_are_skipped():
    assert working_day(1, date(2026, 12, 5)) == date(2026, 12, 7)  # Sat -> Mon


def test_dates_across_new_year_keep_their_order(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BVS_DEMO_TODAY", "2026-12-30")
    slots = free_slots()
    assert parse_slot(slots[-1]).year == 2027
    assert earlier_slots("Sat 2 Jan, 10:00") == (slots[0],)
