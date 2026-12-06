"""Staff Documents list and dashboard numbers: safe to show, honest, and complete."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routes import staff
from app.staff import dashboard as dashboard_module
from app.staff.dashboard import (
    EXPIRED,
    NAME,
    Activity,
    CheckCount,
    RequestCount,
    TicketCount,
    build,
    staff_dashboard,
    window,
)
from app.staff.documents import DocumentRow, mask_number, staff_list, view

TODAY = date(2026, 12, 5)
READ = {
    "outcome": "problem",
    "problem": "name_mismatch",
    "notes": ["Name differs from the case"],
    "check_id": "front-1",
    "model": "nova-test",
    "fields": {
        "full_name": "AISHA KHAN",
        "passport_number": "P12345678",
        "nationality": "Utopian",
        "nationality_code": "UTO",
        "date_of_birth": "1990-01-02",
        "expiry_date": "2031-03-04",
    },
}


def row(status: str = "problem", hour: int = 10, **changes) -> DocumentRow:
    values = {
        "id": f"{status}-{hour}",
        "document": "passport",
        "status": status,
        "received_at": datetime(2026, 12, 5, hour, tzinfo=UTC),
        "files": 1,
        "application_ref": "BVS-10177",
        "customer": "Maria Santos",
        "ticket_number": "1052",
        "result": READ,
    }
    return DocumentRow(**{**values, **changes})


# --- Documents ---


def test_passport_numbers_are_masked_at_both_ends():
    assert mask_number("P12345678") == "P1•••78"
    assert mask_number("1234") == "•••"
    assert mask_number(None) is None


def test_a_document_view_never_carries_the_birth_date_or_storage_details():
    shown = view(row())
    text = repr(shown)
    assert "1990-01-02" not in text and "P12345678" not in text
    assert "s3" not in text.lower() and "key" not in text.lower()
    assert shown["read"] == {
        "fullName": "AISHA KHAN",
        "passportNumber": "P1•••78",
        "nationality": "Utopian",
        "expiryDate": "2031-03-04",
    }


def test_a_problem_shows_why_and_the_suggested_next_step_and_its_ticket():
    shown = view(row())
    assert shown["statusLabel"] == "Needs a person" and shown["needsPerson"]
    assert shown["reason"] == "Name differs from the case"
    assert shown["nextStep"] == "Check the passport against the application"
    assert shown["ticket"] == "1052" and shown["checkId"] == "front-1"


def test_an_unchecked_upload_asks_for_a_hand_check():
    shown = view(row("received", result={}, ticket_number=None))
    assert shown["read"] is None and shown["needsPerson"]
    assert shown["nextStep"] == "Check the document by hand."


def test_wrong_document_asks_for_a_passport_instead_of_a_clearer_photo():
    shown = view(row(status="unreadable", result={"outcome": "wrong_document"}))
    assert shown["statusLabel"] == shown["reason"] == "Not a passport"
    assert shown["nextStep"] == "Ask the customer to send a passport page."


def test_the_list_puts_documents_needing_a_person_first_then_newest():
    rows = [row("good", 12), row("problem", 9), row("expired", 11), row("good", 8)]
    assert [v["id"] for v in staff_list(rows)] == [
        "expired-11",
        "problem-9",
        "good-12",
        "good-8",
    ]


# --- Dashboard ---


def test_the_window_uses_dubai_midnight():
    start, end = window(7, TODAY).bounds()
    assert start == datetime(2026, 11, 28, 20, tzinfo=UTC)
    assert end == datetime(2026, 12, 5, 20, tzinfo=UTC)


def test_an_empty_dashboard_has_every_day_and_no_made_up_numbers():
    numbers = build(Activity(), 7, window(7, TODAY))
    assert numbers["daily"][0]["date"] == "2026-11-29"
    assert numbers["to"] == "2026-12-05" and len(numbers["daily"]) == 7
    assert numbers["totals"] == {"requests": 0, "resolvedByAi": 0, "escalated": 0}
    assert numbers["firstReplyMs"] is None
    assert numbers["topics"] == [] and numbers["categories"] == []


def test_requests_split_into_resolved_by_ai_and_escalated():
    activity = Activity(
        requests=(
            RequestCount(TODAY, "Application status", False, 3, 900, 3),
            RequestCount(TODAY, "General questions", False, 1, 100, 1),
            RequestCount(TODAY, "Complaint", True, 2, 1000, 2),
            RequestCount(date(2026, 1, 1), "Complaint", True, 9),  # outside the window
        ),
        tickets=(TicketCount(TODAY, "Complaints", 2),),
    )
    numbers = build(activity, 7, window(7, TODAY))
    assert numbers["totals"] == {"requests": 6, "resolvedByAi": 4, "escalated": 2}
    assert numbers["daily"][-1] == {
        "date": "2026-12-05",
        "chat": 6,
        "resolvedByAi": 4,
        "escalated": 2,
    }
    assert numbers["topics"][0] == {"name": "Application status", "count": 3}
    assert numbers["categories"] == [{"name": "Complaints", "count": 2}]
    assert numbers["channels"]["phone"] == {"connected": False, "requests": None}
    assert numbers["channels"]["chat"]["requests"] == 6


def test_first_reply_is_the_average_over_measured_chats():
    activity = Activity(requests=(RequestCount(TODAY, "Complaint", True, 2, 3000, 2),))
    assert build(activity, 7, window(7, TODAY))["firstReplyMs"] == 1500


def test_rejections_are_counted_by_reason_per_day():
    activity = Activity(
        rejections=(
            CheckCount(TODAY, "expiring", None, 2),
            CheckCount(TODAY, "problem", "name_mismatch", 1),
        )
    )
    today = build(activity, 7, window(7, TODAY))["rejections"]["daily"][-1]
    assert today["counts"][EXPIRED] == 2 and today["counts"][NAME] == 1


def test_dashboard_today_uses_dubai_with_a_date_override(monkeypatch):
    class ClockDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 5, 20, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(dashboard_module, "datetime", ClockDateTime)
    monkeypatch.delenv("BVS_DEMO_TODAY", raising=False)
    assert dashboard_module.dashboard_today() == date(2026, 12, 6)
    monkeypatch.setenv("BVS_DEMO_TODAY", "2026-12-05")
    assert dashboard_module.dashboard_today() == TODAY


def test_the_dashboard_ends_on_the_demo_today():
    class Empty:
        def activity(self, span):
            return Activity()

    numbers = staff_dashboard(Empty(), 30, today=lambda: TODAY)
    assert (numbers["from"], numbers["to"]) == ("2026-11-06", "2026-12-05")


# --- API ---


class Broken:
    def list(self):
        raise RuntimeError("password=secret")

    def activity(self, span):
        raise RuntimeError("password=secret")


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_the_documents_api_lists_masked_rows(client):
    class Rows:
        def list(self):
            return [row()]

    app.dependency_overrides[staff.get_staff_documents] = Rows
    response = client.get("/api/staff/documents")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()[0]["read"]["passportNumber"] == "P1•••78"


def test_the_dashboard_api_accepts_only_7_or_30_days(client):
    class Empty:
        def activity(self, span):
            return Activity()

    app.dependency_overrides[staff.get_dashboard_source] = Empty
    assert client.get("/api/staff/dashboard?days=30").json()["days"] == 30
    assert client.get("/api/staff/dashboard?days=9").status_code == 422


def test_database_errors_become_fixed_messages(client):
    app.dependency_overrides[staff.get_staff_documents] = Broken
    app.dependency_overrides[staff.get_dashboard_source] = Broken
    for path in ("/api/staff/documents", "/api/staff/dashboard"):
        response = client.get(path)
        assert response.status_code == 503 and "secret" not in response.text
