"""When staff resolve a ticket, the customer gets one short status email."""

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.schemas import EscalateAction
from app.config import Settings
from app.integrations.status_update import (
    StatusUpdate,
    status_update_for,
    status_update_sender,
)
from app.main import app
from app.routes.tickets import get_status_sender, get_tickets, get_write_limiter
from app.tickets.repository import InMemoryTicketRepository, TicketDraft

CARD = "4111 1111 1111 1111"


class FakeSender:
    def __init__(self):
        self.messages = []

    def submit(self, message):
        self.messages.append(message)


def draft(**overrides):
    values = {
        "session_id": str(uuid4()),
        "customer": "Rahul Menon",
        "application_ref": "BVS-10198",
        "contact_email": "test@example.test",
        "conversation": [{"from": "customer", "text": "Can I send my passport?"}],
        "action": EscalateAction(
            reason="document-check",
            category="Document check",
            priority="Medium",
            team="Front desk",
            rule="Passport expired",
            why="Passport expired",
            next_action="Help the customer send a valid passport",
        ),
    }
    return TicketDraft(**{**values, **overrides})


def events(tickets, number):
    return [event["text"] for event in tickets.get(number).events]


@pytest.fixture
def api():
    tickets, sender = InMemoryTicketRepository(), FakeSender()
    app.dependency_overrides[get_tickets] = lambda: tickets
    app.dependency_overrides[get_status_sender] = lambda: sender
    writes = SlidingWindowRateLimiter(limit=100, window_seconds=60)
    app.dependency_overrides[get_write_limiter] = lambda: writes
    try:
        with TestClient(app) as client:
            yield client, tickets, sender
    finally:
        app.dependency_overrides.pop(get_tickets, None)
        app.dependency_overrides.pop(get_status_sender, None)
        app.dependency_overrides.pop(get_write_limiter, None)


def test_status_update_carries_ticket_details_and_hides_private_fields():
    tickets = InMemoryTicketRepository()
    number = tickets.save(draft()).number
    ticket = tickets.update(number, None, None, f"Fixed. Card {CARD} not needed.")

    message = status_update_for(ticket)

    assert message.email == "test@example.test"
    assert message.first_name == "Rahul"
    assert message.ticket_number == number
    assert message.subject == ticket.subject
    assert message.application_ref == "BVS-10198"
    assert message.team == "Front desk"
    assert message.staff_message.startswith("Fixed.")
    assert CARD not in message.staff_message
    assert "test@example.test" not in repr(message)
    assert "Rahul" not in repr(message)


def test_status_update_uses_empty_strings_and_a_neutral_greeting_when_unknown():
    tickets = InMemoryTicketRepository()
    ticket = tickets.save(draft(customer="Website visitor", application_ref=None))

    message = status_update_for(ticket)

    assert message.first_name == "there"
    assert message.application_ref == ""
    assert message.staff_message == ""


def test_no_status_update_without_contact_email():
    tickets = InMemoryTicketRepository()
    ticket = tickets.save(draft(contact_email=None))

    assert status_update_for(ticket) is None


def test_resolving_sends_one_status_email_with_the_last_staff_reply(api):
    client, tickets, sender = api
    number = tickets.save(draft()).number
    client.patch(f"/api/tickets/{number}", json={"reply": "First note"})
    client.patch(f"/api/tickets/{number}", json={"reply": "Your new slot is booked."})

    response = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})
    again = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})

    assert response.status_code == 200 and again.status_code == 200
    assert len(sender.messages) == 1
    assert sender.messages[0].staff_message == "Your new slot is booked."


def test_team_change_and_reply_send_no_status_email(api):
    client, tickets, sender = api
    number = tickets.save(draft()).number

    client.patch(f"/api/tickets/{number}", json={"team": "Finance"})
    client.patch(f"/api/tickets/{number}", json={"reply": "Looking into it"})

    assert sender.messages == []


def test_resolving_without_email_records_not_sent_on_the_timeline(api):
    client, tickets, sender = api
    number = tickets.save(draft(contact_email=None)).number

    response = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})

    assert sender.messages == []
    assert "Status email not sent: no email on file" in [
        event["text"] for event in response.json()["timeline"]
    ]


def test_resolving_with_email_switched_off_records_not_sent(api):
    client, tickets, _ = api
    app.dependency_overrides[get_status_sender] = lambda: None
    number = tickets.save(draft()).number

    response = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})

    assert response.json()["status"] == "Resolved"
    assert "Status email not sent: email sending is off" in [
        event["text"] for event in response.json()["timeline"]
    ]


def test_timeline_failure_never_blocks_the_resolve(api, caplog):
    client, tickets, _ = api
    number = tickets.save(draft(contact_email=None)).number

    def broken(number, text):
        raise RuntimeError("database down")

    tickets.add_event = broken
    response = client.patch(f"/api/tickets/{number}", json={"status": "Resolved"})

    assert response.status_code == 200
    assert response.json()["status"] == "Resolved"
    assert "status email event failed" in caplog.text


@pytest.mark.parametrize(
    "sent,expected",
    [
        (True, "Status email sent to t•••@example.test"),
        (False, "Status email not sent"),
    ],
)
def test_delivery_outcome_is_recorded_masked(sent, expected):
    from app.routes.tickets import record_status_outcome

    tickets = InMemoryTicketRepository()
    ticket = tickets.save(draft())
    message = status_update_for(ticket)

    record_status_outcome(tickets, message, sent)

    assert expected in events(tickets, ticket.number)
    assert "test@example.test" not in str(tickets.get(ticket.number).view())


def test_unconfigured_status_url_disables_sender():
    settings = Settings(n8n_status_webhook_url="", n8n_webhook_secret="secret")
    assert status_update_sender(settings) is None


def test_status_url_without_secret_fails_closed():
    settings = Settings(
        n8n_status_webhook_url="http://n8n:5678/webhook/bvs-status-update",
        n8n_webhook_secret="",
    )
    assert status_update_sender(settings) is None


def test_worker_posts_the_agreed_fields_with_the_shared_secret(monkeypatch):
    import app.integrations.acknowledgement as module

    calls = []

    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "n8n" and timeout == 3

        def request(self, method, path, body, headers):
            calls.append((method, path, json.loads(body), headers))

        def getresponse(self):
            return type(
                "Response",
                (),
                {"status": 200, "read": lambda self, limit: b'{"success":true}'},
            )()

        def close(self):
            pass

    monkeypatch.setattr(module, "HTTPConnection", Connection)
    outcomes = []
    sender = status_update_sender(
        Settings(
            n8n_status_webhook_url="http://n8n:5678/webhook/bvs-status-update",
            n8n_webhook_secret="test-secret",
        ),
        lambda message, sent: outcomes.append(sent),
    )
    message = StatusUpdate(
        "customer@example.test", "Rahul", "1049", "Passport check", "", "Front desk", ""
    )

    sender.submit(message)
    sender._queue.join()
    sender._results.join()

    method, path, payload, headers = calls[0]
    assert method == "POST" and path == "/webhook/bvs-status-update"
    assert payload == {
        "email": "customer@example.test",
        "first_name": "Rahul",
        "ticket_number": "1049",
        "subject": "Passport check",
        "application_ref": "",
        "team": "Front desk",
        "staff_message": "",
    }
    assert headers[module.HEADER_NAME] == "test-secret"
    assert outcomes == [True]
