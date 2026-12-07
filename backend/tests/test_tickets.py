"""Shared tickets and acknowledgement outcomes never depend on browser storage."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.cases.applications import InMemoryApplicationRepository
from app.cases.demo_data import DEMO_APPLICATIONS
from app.chat.schemas import ChatRequest
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.main import app
from app.routes.tickets import get_tickets
from app.tickets.repository import InMemoryTicketRepository


class Sender:
    def __init__(self):
        self.messages = []

    def submit(self, message):
        self.messages.append(message)


def chat(tickets, sender=None, *, known_email=True):
    service = ChatService(
        InMemorySessionStore(60, 10),
        history_turns=10,
        repository=InMemoryApplicationRepository(
            [replace(DEMO_APPLICATIONS[0], email="test@example.test")]
            if known_email
            else []
        ),
        tickets=tickets,
        acknowledgement=sender,
    )
    session = None

    def send(message):
        nonlocal session
        result = service.handle(
            ChatRequest(
                session_id=session,
                client_message_id=uuid4(),
                message=message,
            )
        )
        session = result.session_id
        return result

    return send


def open_ticket(send):
    """A person ticket with no details given: email skipped twice, reason skipped."""
    send("talk to a person")
    send("no")
    send("no")
    return send("no")


def test_ticket_saved_before_email_with_backend_number_and_opening_event():
    tickets, sender = InMemoryTicketRepository(), Sender()
    send = chat(tickets, sender)
    send("Aisha Khan BVS-10234")
    response = send("my visa is late")
    number = response.actions[0].ticket_number
    assert int(number) > 1041
    ticket = tickets.get(number)
    assert ticket.application_ref == "BVS-10234"
    assert ticket.contact_email == "test@example.test"
    assert (ticket.category, ticket.priority, ticket.team, ticket.status) == (
        "Complaints",
        "High",
        "Visa team",
        "Open",
    )
    assert ticket.due_at > ticket.created_at
    assert "Ticket opened from chat → Visa team, High" in [
        e["text"] for e in ticket.events
    ]
    assert sender.messages[0].ticket_number == number
    send("talk to a person again")
    assert len(tickets.list()) == 1
    assert len(sender.messages) == 1


def test_contact_email_updates_existing_ticket_before_sending():
    tickets, sender = InMemoryTicketRepository(), Sender()
    send = chat(tickets, sender)
    response = open_ticket(send)
    number = response.actions[0].ticket_number
    assert not sender.messages
    send("test@example.test")
    assert tickets.get(number).contact_email == "test@example.test"
    assert sender.messages[0].ticket_number == number
    assert len(tickets.list()) == 1


def test_database_failure_does_not_send_email_or_invent_number(caplog):
    class Broken(InMemoryTicketRepository):
        def save(self, draft):
            raise RuntimeError("sensitive details must stay private")

    sender = Sender()
    send = chat(Broken(), sender)
    send("Aisha Khan BVS-10234")
    response = send("my visa is late")
    assert response.reply
    assert all(getattr(a, "ticket_number", None) is None for a in response.actions)
    assert not sender.messages
    assert "ticket persistence failed" in caplog.text
    assert "Aisha" not in caplog.text and "test@example.test" not in caplog.text
    assert "sensitive details" not in caplog.text


def test_ticket_api_masks_emails_in_all_fields_and_saves_staff_actions():
    tickets = InMemoryTicketRepository()
    send = chat(tickets)
    response = open_ticket(send)
    number = response.actions[0].ticket_number
    send("test@example.test")
    app.dependency_overrides[get_tickets] = lambda: tickets
    try:
        with TestClient(app) as client:
            listing = client.get("/api/tickets")
            assert listing.status_code == 200
            assert "test@example.test" not in listing.text
            detail = client.get(f"/api/tickets/{number}")
            assert detail.json()["contactEmail"] == "t•••@example.test"
            assert "test@example.test" not in detail.text
            assert (
                client.patch(f"/api/tickets/{number}", json={"team": "Finance"}).json()[
                    "team"
                ]
                == "Finance"
            )
            closed = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})
            assert closed.json()["status"] == "Resolved"
            assert closed.json()["dueAt"] is None
            assert any(
                "Resolved by Finance" == e["text"] for e in closed.json()["timeline"]
            )
    finally:
        app.dependency_overrides.pop(get_tickets, None)


@pytest.mark.parametrize(
    "sent,expected",
    [
        (True, "Acknowledgement email sent to t•••@example.test"),
        (False, "Acknowledgement email failed"),
    ],
)
def test_acknowledgement_history_records_actual_outcome(sent, expected):
    tickets = InMemoryTicketRepository()
    send = chat(tickets)
    number = open_ticket(send).actions[0].ticket_number
    assert tickets.claim_ack(number)
    tickets.record_ack(number, sent, "test@example.test")
    tickets.record_ack(number, sent, "test@example.test")
    assert [e["text"] for e in tickets.get(number).events].count(expected) == 1
    assert not tickets.claim_ack(number)


def test_ticket_validation_errors_never_echo_email():
    with TestClient(app) as client:
        response = client.patch("/api/tickets/1042", json={"team": "test@example.test"})
    assert response.status_code == 422
    assert "test@example.test" not in response.text


def test_slow_ticket_save_is_bounded_and_never_sends_email():
    import time
    from threading import Event

    from app.tickets.postgres import BoundedTicketRepository

    release, finished = Event(), Event()

    class Slow(InMemoryTicketRepository):
        def save(self, draft):
            try:
                release.wait(1)
                raise TimeoutError("database deadline expired")
            finally:
                finished.set()

    sender = Sender()
    repository = BoundedTicketRepository(Slow(), timeout=0.03)
    send = chat(repository, sender)
    started = time.monotonic()
    response = open_ticket(send)
    elapsed = time.monotonic() - started
    release.set()
    assert finished.wait(1)
    assert elapsed < 0.3
    assert response.reply and not response.actions
    assert not sender.messages


def test_ticket_api_masks_quoted_email_in_staff_reply_conversation_and_history():
    from app.tickets.repository import masked

    address = '"synthetic quoted local"@example.test'
    assert address not in masked(f"Please contact {address}")
    tickets = InMemoryTicketRepository()
    number = open_ticket(chat(tickets)).actions[0].ticket_number
    app.dependency_overrides[get_tickets] = lambda: tickets
    try:
        with TestClient(app) as client:
            changed = client.patch(
                f"/api/tickets/{number}", json={"reply": f"Please contact {address}"}
            )
            detail = client.get(f"/api/tickets/{number}")
            listing = client.get("/api/tickets")
            for response in (changed, detail, listing):
                assert response.status_code == 200
                assert address not in response.text
                assert "s•••@example.test" in response.text
    finally:
        app.dependency_overrides.pop(get_tickets, None)


def test_list_keeps_newest_200_and_detail_keeps_older_ticket():
    tickets = InMemoryTicketRepository()
    for _ in range(205):
        open_ticket(chat(tickets))
    listed = tickets.list()
    assert len(listed) == 200
    assert [int(t.number) for t in listed] == list(range(1246, 1046, -1))
    assert tickets.get("1042") is not None


def test_ticket_read_and_write_limits_are_separate():
    from app.chat.rate_limit import SlidingWindowRateLimiter
    from app.routes.tickets import get_read_limiter, get_write_limiter

    app.dependency_overrides[get_tickets] = InMemoryTicketRepository
    app.dependency_overrides[get_read_limiter] = lambda: reads
    app.dependency_overrides[get_write_limiter] = lambda: writes
    reads = SlidingWindowRateLimiter(3, 60)
    writes = SlidingWindowRateLimiter(1, 60)
    try:
        with TestClient(app) as client:
            assert (
                client.patch(
                    "/api/tickets/1042", json={"status": "Resolved"}
                ).status_code
                == 404
            )
            blocked = client.patch("/api/tickets/1042", json={"status": "Resolved"})
            assert blocked.status_code == 429
            assert int(blocked.headers["Retry-After"]) > 0
            assert client.get("/api/tickets").status_code == 200
            assert client.get("/api/tickets/1042").status_code == 404
            assert client.get("/api/tickets").status_code == 200
            assert client.get("/api/tickets/1042").status_code == 429
    finally:
        for dependency in (get_tickets, get_read_limiter, get_write_limiter):
            app.dependency_overrides.pop(dependency, None)
