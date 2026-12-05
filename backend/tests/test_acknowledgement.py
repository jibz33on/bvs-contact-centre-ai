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


def test_contact_email_after_ticket_triggers_acknowledgement():
    sender = FakeSender()
    send = conversation(sender, known_email=False)
    send("My name is Neha Dutt")
    ticket = send("talk to a person")
    assert any(action.type == "escalate" for action in ticket.actions)
    assert not sender.messages
    response = send("customer@example.test")
    assert any(action.type == "contactEmail" for action in response.actions)
    assert len(sender.messages) == 1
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
            return type("Response", (), {"status": 200})()

        def close(self):
            pass

    monkeypatch.setattr(module, "HTTPConnection", Connection)
    sender = module.WebhookSender(
        "http://localhost:5678/webhook/bvs-acknowledgement", "test-secret"
    )
    message = module.Acknowledgement(
        "customer@example.test", "Aisha", "Complaints", "Visa team", "2 hours"
    )
    sender.submit(message)
    sender._queue.join()
    assert len(calls) == 1
    method, path, payload, headers = calls[0]
    assert method == "POST" and path == "/webhook/bvs-acknowledgement"
    assert payload == {
        "email": message.email,
        "first_name": "Aisha",
        "topic": "Complaints",
        "team": "Visa team",
        "reply_time": "2 hours",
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
            "customer@example.test", "Aisha", "General", "Front desk", "4 hours"
        )
    )
    sender._queue.join()
    assert "reason=webhook" in caplog.text
    assert "private payload" not in caplog.text
    assert "customer@example.test" not in caplog.text
