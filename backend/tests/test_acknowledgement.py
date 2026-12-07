"""Acknowledgements are optional side effects of ticket creation, never chat decisions."""

from dataclasses import replace
from uuid import uuid4

import pytest

from app.cases.applications import InMemoryApplicationRepository
from app.cases.demo_data import DEMO_APPLICATIONS
from app.chat.schemas import ChatRequest
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.config import Settings
from app.integrations.acknowledgement import acknowledgement_sender

pytestmark = pytest.mark.unit


class FakeSender:
    def __init__(self, fail=False):
        self.messages = []
        self.fail = fail

    def submit(self, message):
        self.messages.append(message)
        if self.fail:
            raise RuntimeError("private sender failure")


def conversation(sender, *, known_email=True):
    application = replace(DEMO_APPLICATIONS[0], email="customer@example.test")
    repository = InMemoryApplicationRepository([application] if known_email else [])
    service = ChatService(
        InMemorySessionStore(ttl_seconds=60, max_sessions=10),
        history_turns=10,
        repository=repository,
        acknowledgement=sender,
    )
    session = None

    def send(message, message_id=None):
        nonlocal session
        response = service.handle(
            ChatRequest(
                session_id=session,
                message=message,
                client_message_id=message_id or uuid4(),
            )
        )
        session = response.session_id
        return response

    return send


def test_known_customer_gets_one_acknowledgement_even_on_retries():
    sender = FakeSender()
    send = conversation(sender)
    send("Aisha Khan BVS-10234")
    message_id = uuid4()
    result = send("My visa is late, I want to complain", message_id)
    assert any(action.type == "escalate" for action in result.actions)
    send("My visa is late, I want to complain", message_id)
    send("I want to complain again")
    assert len(sender.messages) == 1
    message = sender.messages[0]
    assert message.email == "customer@example.test"
    assert message.first_name == "Aisha"
    assert message.topic == "Complaints"
    assert message.team == "Visa team"
    assert message.reply_time == "2 hours"


def test_email_given_before_a_person_ticket_is_acknowledged_once():
    sender = FakeSender()
    send = conversation(sender, known_email=False)
    send("My name is Neha Dutt")
    send("talk to a person")
    asked = send("customer@example.test")
    assert not asked.actions and not sender.messages
    ticket = send("I need help with my attestation")
    assert any(action.type == "escalate" for action in ticket.actions)
    assert len(sender.messages) == 1
    assert sender.messages[0].email == "customer@example.test"
    send("customer@example.test")
    assert len(sender.messages) == 1


def test_no_reference_enquiry_with_email_triggers_acknowledgement():
    sender = FakeSender()
    send = conversation(sender, known_email=False)
    send("Aisha Khan, I don't have my reference")
    send("Residence visa, last month, I need an update")
    result = send("customer@example.test")
    assert any(action.type == "escalate" for action in result.actions)
    assert len(sender.messages) == 1


def test_declining_email_does_not_send():
    sender = FakeSender()
    send = conversation(sender, known_email=False)
    send("talk to a person")
    send("no thanks")
    assert not sender.messages


def test_unconfigured_url_disables_sender():
    settings = Settings(_env_file=None, n8n_ack_webhook_url="")
    assert acknowledgement_sender(settings) is None
    send = conversation(None)
    send("Aisha Khan BVS-10234")
    assert send("My visa is late").reply


def test_sender_failure_keeps_chat_working_and_logs_no_private_data(caplog):
    sender = FakeSender(fail=True)
    send = conversation(sender)
    send("Aisha Khan BVS-10234")
    result = send("My visa is late")
    assert result.reply and result.actions
    send("My visa is late")
    assert len(sender.messages) == 1
    assert "acknowledgement" in caplog.text
    assert "customer@example.test" not in caplog.text
    assert "Aisha" not in caplog.text
    assert "private sender failure" not in caplog.text


def test_configured_url_without_secret_fails_closed():
    settings = Settings(
        _env_file=None,
        n8n_ack_webhook_url="http://localhost:5678/webhook/bvs-acknowledgement",
        n8n_webhook_secret="",
    )
    assert acknowledgement_sender(settings) is None


def test_worker_posts_only_email_fields_with_short_timeout(monkeypatch):
    import json

    import app.integrations.acknowledgement as module

    calls = []

    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "localhost"
            assert timeout == 3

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
    sender = module.WebhookSender(
        "http://localhost:5678/webhook/bvs-acknowledgement", "test-secret"
    )
    message = module.Acknowledgement(
        "customer@example.test", "Aisha", "Complaints", "Visa team", "2 hours", "1042"
    )
    sender.submit(message)
    sender._queue.join()
    sender._results.join()
    assert len(calls) == 1
    method, path, payload, headers = calls[0]
    assert method == "POST" and path == "/webhook/bvs-acknowledgement"
    assert payload == {
        "email": message.email,
        "first_name": "Aisha",
        "topic": "Complaints",
        "team": "Visa team",
        "reply_time": "2 hours",
        "ticket_number": "1042",
    }
    assert headers[module.HEADER_NAME] == "test-secret"
    assert message.email not in repr(message)


def test_worker_failure_is_redacted_and_worker_continues(monkeypatch, caplog):
    import app.integrations.acknowledgement as module

    def fail(self, message):
        raise RuntimeError("private payload must stay hidden")

    monkeypatch.setattr(module.WebhookSender, "_send", fail)
    sender = module.WebhookSender(
        "http://localhost:5678/webhook/bvs-acknowledgement", "test-secret"
    )
    sender.submit(
        module.Acknowledgement(
            "customer@example.test", "Aisha", "General", "Front desk", "4 hours", "1042"
        )
    )
    sender._queue.join()
    sender._results.join()
    assert "reason=webhook" in caplog.text
    assert "private payload" not in caplog.text
    assert "customer@example.test" not in caplog.text


@pytest.mark.parametrize("confirmed", [True, False])
def test_webhook_confirmation_updates_ticket_history(monkeypatch, confirmed):
    import json

    import app.integrations.acknowledgement as module
    from app.tickets.repository import InMemoryTicketRepository
    from tests.test_tickets import chat

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            class Response:
                status = 200

                def read(self, limit):
                    return json.dumps({"success": confirmed}).encode()

            return Response()

        def close(self):
            pass

    monkeypatch.setattr(module, "HTTPConnection", Connection)
    tickets = InMemoryTicketRepository()
    sender = module.WebhookSender(
        "http://localhost:5678/webhook/bvs-acknowledgement",
        "test-secret",
        lambda message, sent: tickets.record_ack(
            message.ticket_number, sent, message.email
        ),
        lambda message: tickets.claim_ack(message.ticket_number),
    )
    send = chat(tickets, sender)
    send("Aisha Khan BVS-10234")
    response = send("my visa is late")
    sender._queue.join()
    sender._results.join()
    ticket = tickets.get(response.actions[0].ticket_number)
    assert ticket.ack_state == ("sent" if confirmed else "failed")
    assert any(
        ("email sent" if confirmed else "email failed") in event["text"]
        for event in ticket.events
    )
    assert all("test@example.test" not in event["text"] for event in ticket.events)


def test_full_delivery_queue_records_failure_without_blocking_chat(monkeypatch):
    import time
    from queue import Full
    from threading import Event

    import app.integrations.acknowledgement as module

    started, release = Event(), Event()

    def result(message, sent):
        assert sent is False
        started.set()
        release.wait(1)

    sender = module.WebhookSender(
        "http://localhost:5678/webhook/bvs-acknowledgement", "test-secret", result
    )

    def full(message):
        raise Full

    monkeypatch.setattr(sender._queue, "put_nowait", full)
    before = time.monotonic()
    sender.submit(
        module.Acknowledgement(
            "test@example.test", "Synthetic", "General", "Front desk", "4 hours", "1042"
        )
    )
    elapsed = time.monotonic() - before
    try:
        assert elapsed < 0.2
        assert started.wait(1)
    finally:
        release.set()
        sender._results.join()
