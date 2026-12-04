"""Thanks and goodbye get a warm close, not a greeting or a repeated answer."""

from typing import Any
from uuid import uuid4

import pytest

from app.cases.applications import InMemoryApplicationRepository
from app.chat.nova_reply import NovaResponder
from app.chat.schemas import ChatRequest, ChatResponse
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.chat.understanding import understand_with_rules
from app.integrations.bedrock import BedrockModels


class CountingClient:
    """Fails loudly if Nova wording is requested for a closing message."""

    def __init__(self) -> None:
        self.calls = 0

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return {
            "output": {"message": {"role": "assistant", "content": [{"text": "x"}]}},
            "usage": {"inputTokens": 1, "outputTokens": 1},
            "stopReason": "end_turn",
        }


def service(client: CountingClient | None = None) -> ChatService:
    return ChatService(
        InMemorySessionStore(ttl_seconds=60, max_sessions=10),
        history_turns=10,
        repository=InMemoryApplicationRepository(),
        responder=NovaResponder(BedrockModels(client, "fake-pro", None))
        if client
        else None,
    )


def send(chat: ChatService, text: str, session: str | None = None) -> ChatResponse:
    return chat.handle(
        ChatRequest.model_validate(
            {"sessionId": session, "message": text, "clientMessageId": str(uuid4())}
        )
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "message",
    [
        "thanks!",
        "Thank you so much, bye",
        "ok thanks",
        "cheers",
        "bye",
        "Goodbye!",
        "that's all, thank you",
        "perfect, thanks a lot",
        "thanks, have a nice day",
    ],
)
def test_thanks_and_goodbye_are_understood_as_closing(message: str) -> None:
    assert understand_with_rules(message).intent == "closing"


@pytest.mark.unit
@pytest.mark.parametrize(
    "message",
    [
        "thanks, what about the fees?",
        "Thanks, Aisha Khan BVS-10234",
        "thanks but my visa is still late",
        "Hello",
    ],
)
def test_thanks_with_a_real_request_is_not_closing(message: str) -> None:
    assert understand_with_rules(message).intent != "closing"


@pytest.mark.unit
def test_thanks_after_a_status_answer_closes_warmly_without_repeating_it() -> None:
    chat = service()
    status = send(chat, "Omar Haddad, BVS-10102. What is the status?")

    closing = send(chat, "thanks!", str(status.session_id))

    assert closing.reply.startswith("You're welcome, Omar")
    assert "BVS-10102" not in closing.reply
    assert closing.memory.name == "Omar Haddad"
    assert closing.memory.ref == "BVS-10102"
    assert closing.understood is not None
    assert closing.understood.label == "Thanks or goodbye"


@pytest.mark.unit
def test_goodbye_from_a_new_visitor_is_not_a_greeting() -> None:
    reply = send(service(), "thank you so much, bye").reply

    assert not reply.startswith("Hello")
    assert "welcome" in reply.lower()


@pytest.mark.unit
def test_closing_uses_a_fast_warm_template_without_calling_nova() -> None:
    client = CountingClient()
    chat = service(client)
    status = send(chat, "Omar Haddad, BVS-10102. What is the status?")
    calls_before = client.calls

    closing = send(chat, "cheers, bye", str(status.session_id))

    assert client.calls == calls_before
    assert closing.meta.source == "template"
    assert "Omar" in closing.reply
