"""Demo dates that roll forward with today, so the demo never offers a past slot.

There is no real booking system: slots are worked out from today's date. Working days
are Monday to Saturday, matching the sample opening hours. BVS_DEMO_TODAY (YYYY-MM-DD)
pins "today" for tests and recordings.
"""

import os
from datetime import date, datetime, timedelta

DEMO_TODAY_ENV = "BVS_DEMO_TODAY"
SUNDAY = 6
# A label without a year is read as the nearest such date to today.
HALF_YEAR = timedelta(days=183)


def today() -> date:
    pinned = os.environ.get(DEMO_TODAY_ENV)
    return date.fromisoformat(pinned) if pinned else date.today()


def working_day(n: int, start: date | None = None) -> date:
    """The nth working day after start (1 = the next one), skipping Sundays."""
    day = start or today()
    counted = 0
    while counted < n:
        day += timedelta(days=1)
        if day.weekday() != SUNDAY:
            counted += 1
    return day


def day_label(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def slot_label(day: date, time: str) -> str:
    """ "Mon 7 Dec, 14:00", the way slots and appointments are shown."""
    return f"{day_label(day)}, {time}"


def parse_slot(label: str) -> datetime:
    """Read "Mon 7 Dec, 14:00" back, choosing the year nearest to today."""
    now = today()
    parsed = datetime.strptime(f"{label} {now.year}", "%a %d %b, %H:%M %Y")
    if parsed.date() < now - HALF_YEAR:
        return parsed.replace(year=now.year + 1)
    if parsed.date() > now + HALF_YEAR:
        return parsed.replace(year=now.year - 1)
    return parsed
