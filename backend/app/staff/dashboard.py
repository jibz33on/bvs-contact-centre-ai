"""The staff dashboard's numbers, all from saved records: chats, tickets and checks.

Days are Dubai days (the business's local time); timestamps stay UTC in the database.
The database groups and counts; this module fills empty days and shapes the response.
"""

import os
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, text

from app.cases.demo_calendar import DEMO_TODAY_ENV
from app.integrations.db import get_engine

TIMEZONE = "Asia/Dubai"
LOCAL = ZoneInfo(TIMEZONE)
Period = Literal[7, 30]
PERIODS: tuple[Period, ...] = (7, 30)

EXPIRED = "Expired or expiring"
UNREADABLE = "Unreadable"
WRONG_DOCUMENT = "Not a passport"
NAME = "Name mismatch"
DETAILS = "Details don't match"
NUMBER = "Number missing"
COVERED = "Covered fields"
REJECTION_REASONS = (
    EXPIRED,
    UNREADABLE,
    WRONG_DOCUMENT,
    NAME,
    DETAILS,
    NUMBER,
    COVERED,
)
_BY_PROBLEM = {
    "name_mismatch": NAME,
    "mrz_mismatch": DETAILS,
    "page_mismatch": DETAILS,
    "missing_number": NUMBER,
    "covered_fields": COVERED,
}
_BY_OUTCOME = {
    "expiring": EXPIRED,
    "unreadable": UNREADABLE,
    "wrong_document": WRONG_DOCUMENT,
}


def rejection_reason(outcome: str | None, problem: str | None) -> str:
    return _BY_PROBLEM.get(problem or "") or _BY_OUTCOME.get(outcome or "", DETAILS)


@dataclass(frozen=True)
class Window:
    first: date
    last: date

    @property
    def days(self) -> tuple[date, ...]:
        count = (self.last - self.first).days + 1
        return tuple(self.first + timedelta(days=i) for i in range(count))

    def bounds(self) -> tuple[datetime, datetime]:
        """From the first day's local midnight up to (not including) the next day's."""
        start = datetime.combine(self.first, time(), LOCAL)
        end = datetime.combine(self.last + timedelta(days=1), time(), LOCAL)
        return start.astimezone(UTC), end.astimezone(UTC)


def window(days: Period, today: date) -> Window:
    return Window(today - timedelta(days=days - 1), today)


def dashboard_today() -> date:
    pinned = os.environ.get(DEMO_TODAY_ENV)
    return date.fromisoformat(pinned) if pinned else datetime.now(LOCAL).date()


@dataclass(frozen=True)
class RequestCount:
    day: date
    topic: str
    escalated: bool
    count: int
    reply_ms_total: int = 0
    replies: int = 0


@dataclass(frozen=True)
class TicketCount:
    day: date
    category: str
    count: int


@dataclass(frozen=True)
class CheckCount:
    """Failed checks: pages checked together count once."""

    day: date
    outcome: str | None
    problem: str | None
    count: int


@dataclass(frozen=True)
class Activity:
    requests: tuple[RequestCount, ...] = ()
    tickets: tuple[TicketCount, ...] = ()
    rejections: tuple[CheckCount, ...] = ()


def _ranked(counts: Counter[str]) -> list[dict[str, Any]]:
    return [
        {"name": name, "count": count}
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _daily_requests(window: Window, requests: Iterable[RequestCount]):
    totals = {day: Counter() for day in window.days}
    for r in requests:
        if r.day in totals:
            totals[r.day]["chat"] += r.count
            totals[r.day]["escalated" if r.escalated else "resolvedByAi"] += r.count
    return [
        {
            "date": day.isoformat(),
            "chat": c["chat"],
            "resolvedByAi": c["resolvedByAi"],
            "escalated": c["escalated"],
        }
        for day, c in totals.items()
    ]


def _daily_rejections(window: Window, checks: Iterable[CheckCount]):
    per_day = {day: Counter() for day in window.days}
    for check in checks:
        if check.day in per_day:
            per_day[check.day][rejection_reason(check.outcome, check.problem)] += (
                check.count
            )
    return [
        {
            "date": day.isoformat(),
            "counts": {reason: counts[reason] for reason in REJECTION_REASONS},
        }
        for day, counts in per_day.items()
    ]


def build(activity: Activity, period: Period, window: Window) -> dict[str, Any]:
    days = set(window.days)
    inside = [r for r in activity.requests if r.day in days]
    daily = _daily_requests(window, inside)
    requests = sum(d["chat"] for d in daily)
    replies = sum(r.replies for r in inside)
    reply_ms = sum(r.reply_ms_total for r in inside)
    topics: Counter[str] = Counter()
    for r in inside:
        topics[r.topic] += r.count
    categories: Counter[str] = Counter()
    for t in activity.tickets:
        if t.day in days:
            categories[t.category] += t.count
    return {
        "days": period,
        "from": window.first.isoformat(),
        "to": window.last.isoformat(),
        "timezone": TIMEZONE,
        "daily": daily,
        "totals": {
            "requests": requests,
            "resolvedByAi": sum(d["resolvedByAi"] for d in daily),
            "escalated": sum(d["escalated"] for d in daily),
        },
        "channels": {
            "chat": {"connected": True, "requests": requests},
            "phone": {"connected": False, "requests": None},
            "email": {"connected": False, "requests": None},
        },
        "categories": _ranked(categories),
        "topics": _ranked(topics),
        "rejections": {
            "reasons": list(REJECTION_REASONS),
            "daily": _daily_rejections(window, activity.rejections),
        },
        "firstReplyMs": round(reply_ms / replies) if replies else None,
    }


class DashboardSource(Protocol):
    def activity(self, window: Window) -> Activity: ...


_LOCAL_DAY = "(({column} AT TIME ZONE '" + TIMEZONE + "')::date)"
_CHECKED_AT = (
    "coalesce(cast(extracted_fields->>'checked_at' AS timestamptz), created_at)"
)

REQUESTS = text(
    f"""
    SELECT {_LOCAL_DAY.format(column="r.started_at")} AS day, r.topic,
           EXISTS (SELECT 1 FROM tickets t WHERE t.chat_session_id = r.session_id)
               AS escalated,
           count(*) AS n,
           coalesce(sum(r.first_reply_ms), 0) AS reply_ms_total,
           count(r.first_reply_ms) AS replies
    FROM chat_requests r
    WHERE r.started_at >= :start AND r.started_at < :end
    GROUP BY 1, 2, 3
    """
)
TICKETS = text(
    f"""
    SELECT {_LOCAL_DAY.format(column="created_at")} AS day, category, count(*) AS n
    FROM tickets
    WHERE created_at >= :start AND created_at < :end
    GROUP BY 1, 2
    """
)
REJECTIONS = text(
    f"""
    WITH checks AS (
        SELECT DISTINCT ON (coalesce(extracted_fields->>'check_id', id::text))
               {_CHECKED_AT} AS checked_at, extracted_fields->>'outcome' AS outcome,
               extracted_fields->>'problem' AS problem
        FROM documents
        WHERE check_status IN ('problem', 'expired', 'unreadable')
          AND extracted_fields ? 'outcome'
          AND {_CHECKED_AT} >= :start AND {_CHECKED_AT} < :end
        ORDER BY coalesce(extracted_fields->>'check_id', id::text), checked_at DESC
    )
    SELECT {_LOCAL_DAY.format(column="checked_at")} AS day, outcome, problem,
           count(*) AS n
    FROM checks
    GROUP BY 1, 2, 3
    """
)


class PostgresDashboardSource:
    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine

    def activity(self, window: Window) -> Activity:
        start, end = window.bounds()
        params = {"start": start, "end": end}
        with self._engine().connect() as connection:
            requests = connection.execute(REQUESTS, params).mappings().all()
            tickets = connection.execute(TICKETS, params).mappings().all()
            checks = connection.execute(REJECTIONS, params).mappings().all()
        return Activity(
            requests=tuple(
                RequestCount(
                    r["day"],
                    r["topic"],
                    r["escalated"],
                    r["n"],
                    r["reply_ms_total"],
                    r["replies"],
                )
                for r in requests
            ),
            tickets=tuple(
                TicketCount(t["day"], t["category"], t["n"]) for t in tickets
            ),
            rejections=tuple(
                CheckCount(c["day"], c["outcome"], c["problem"], c["n"]) for c in checks
            ),
        )


def staff_dashboard(
    source: DashboardSource,
    period: Period,
    today: Callable[[], date] = dashboard_today,
) -> dict[str, Any]:
    span = window(period, today())
    return build(source.activity(span), period, span)
