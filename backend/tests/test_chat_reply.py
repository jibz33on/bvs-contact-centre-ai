"""Stage 4: Nova Pro words the reply; Python checks it and falls back to the template.

No AWS calls: a fake Bedrock client returns whatever reply text a test needs.
"""

from collections.abc import Callable
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from botocore.exceptions import ReadTimeoutError

from app.cases.applications import InMemoryApplicationRepository
from app.chat.nova_reply import NovaResponder
from app.chat.reply_check import is_grounded
from app.chat.schemas import ChatRequest, ChatResponse
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.config import Settings
from app.integrations.bedrock import BedrockModels
from app.routes import chat

AISHA = "Aisha Khan, BVS-10234. What's my status?"
GOOD_AISHA_REPLY = (
    "Thanks, Aisha. Your residence visa (**BVS-10234**) is **in review**. There's just "
    "one thing holding it up: we still need a copy of your passport."
)


class FakeReplyClient:
    """Returns a scripted reply (or raises) and records every request it receives."""

    def __init__(self, reply: str | Callable[[dict[str, Any]], str]) -> None:
        self._reply = reply
        self.calls: list[dict[str, Any]] = []

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        text = self._reply(kwargs) if callable(self._reply) else self._reply
        return {
            "output": {"message": {"role": "assistant", "content": [{"text": text}]}},
            "usage": {"inputTokens": 900, "outputTokens": 60},
            "stopReason": "end_turn",
        }


class FailingClient:
    def __init__(self, error: Exception) -> None:
        self._error = error
        self.calls = 0

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        raise self._error


def make_service(client: Any | None) -> ChatService:
    responder = (
        NovaResponder(BedrockModels(client, "fake-pro", None))
        if client is not None
        else None
    )
    return ChatService(
        InMemorySessionStore(ttl_seconds=60, max_sessions=10),
        history_turns=10,
        repository=InMemoryApplicationRepository(),
        responder=responder,
    )


def send(
    service: ChatService, message: str, session_id: str | None = None
) -> ChatResponse:
    return service.handle(
        ChatRequest.model_validate(
            {
                "sessionId": session_id,
                "message": message,
                "clientMessageId": str(uuid4()),
            }
        )
    )


@pytest.mark.unit
def test_nova_reply_is_used_when_it_keeps_every_fact() -> None:
    service = make_service(FakeReplyClient(GOOD_AISHA_REPLY))

    response = send(service, AISHA)

    assert response.reply == GOOD_AISHA_REPLY
    assert response.meta.source == "nova"
    assert response.meta.model_id == "fake-pro"
    assert response.meta.fallback is False


@pytest.mark.unit
def test_without_a_responder_the_template_reply_is_unchanged() -> None:
    response = send(make_service(None), AISHA)

    assert "**BVS-10234** is **In review**" in response.reply
    assert response.meta.source == "template"
    assert response.meta.fallback is False


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_reply",
    [
        pytest.param("Thanks, Aisha. Your visa is in review.", id="drops-reference"),
        pytest.param(
            "Thanks, Aisha. **BVS-10234** is **approved**! We need your passport copy.",
            id="wrong-status",
        ),
        pytest.param(
            "Thanks, Aisha. **BVS-10234** is **in review**.", id="drops-blocker"
        ),
        pytest.param(
            "Thanks, Aisha. **BVS-10234** is **in review**, waiting for your passport "
            "copy. It should be done in 3 days.",
            id="invents-a-number",
        ),
        pytest.param(
            "Thanks, Aisha. **BVS-10235** is **in review**, waiting for your passport copy.",
            id="wrong-reference",
        ),
        pytest.param("", id="empty"),
        pytest.param(
            "DRAFT REPLY: Thanks, Aisha. **BVS-10234** is **in review**, passport copy.",
            id="leaks-the-prompt",
        ),
    ],
)
def test_a_reply_that_changes_the_facts_falls_back_to_the_template(
    bad_reply: str,
) -> None:
    response = send(make_service(FakeReplyClient(bad_reply)), AISHA)

    assert "**BVS-10234** is **In review**" in response.reply
    assert response.meta.source == "template"
    assert response.meta.fallback is True


@pytest.mark.unit
@pytest.mark.parametrize(
    "error",
    [
        pytest.param(ReadTimeoutError(endpoint_url="https://bedrock"), id="timeout"),
        pytest.param(RuntimeError("unexpected"), id="unexpected-error"),
    ],
)
def test_nova_failure_still_answers_with_the_template(error: Exception) -> None:
    client = FailingClient(error)

    response = send(make_service(client), AISHA)

    assert client.calls == 1
    assert "**BVS-10234** is **In review**" in response.reply
    assert response.meta.source == "template"
    assert response.meta.fallback is True


@pytest.mark.unit
def test_escalation_reply_must_keep_the_team_and_leave_the_reply_time_to_the_contact_line() -> (
    None
):
    complaint = "Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!"
    warm = (
        "I completely understand your frustration, Aisha. Your residence visa is **in review**, but "
        "it has been on hold for 14 days because we're still missing your passport copy. "
        "I've flagged this as high priority with our Visa team."
    )
    no_team = warm.replace("our Visa team", "the right people")
    repeats_time = f"{warm} Someone will reply within 2 hours."

    good = send(make_service(FakeReplyClient(warm)), complaint)
    bad = send(make_service(FakeReplyClient(no_team)), complaint)
    twice = send(make_service(FakeReplyClient(repeats_time)), complaint)

    assert good.meta.source == "nova"
    assert [a.type for a in good.actions] == ["escalate", "requestUpload"]
    assert bad.meta.source == "template" and twice.meta.source == "template"
    contact = "A person will contact you within 2 hours at a•••@example.com."
    assert good.reply.endswith(f"\n\n{contact}") and bad.reply.endswith(contact)
    assert good.reply.count("within 2 hours") == 1


@pytest.mark.unit
def test_nova_is_given_the_decision_draft_mood_and_voice_guide() -> None:
    client = FakeReplyClient(GOOD_AISHA_REPLY)

    send(make_service(client), "Aisha Khan, BVS-10234. What's my status?!")

    request = client.calls[0]
    system = "\n".join(block["text"] for block in request["system"])
    assert "Voice" in system
    assert "Decision: status_answer" in system
    assert "Customer first name: Aisha" in system
    assert "frustrated" in system
    assert "**BVS-10234** is **In review**" in system  # the draft to reword
    assert request["messages"][-1]["role"] == "user"
    assert "What's my status?!" in request["messages"][-1]["content"][-1]["text"]


@pytest.mark.unit
def test_history_sent_to_nova_alternates_and_includes_the_previous_nova_reply() -> None:
    client = FakeReplyClient(
        lambda req: (
            GOOD_AISHA_REPLY
            if "BVS-10234" in req["messages"][-1]["content"][-1]["text"]
            else "Happy to check that for you. Could I have your full name, please?"
        )
    )
    service = make_service(client)
    first = send(service, "I want to check my status")

    send(service, AISHA, str(first.session_id))

    messages = client.calls[0]["messages"]
    roles = [m["role"] for m in messages]
    assert roles == ["user", "assistant", "user"]
    assert messages[1]["content"][0]["text"] == first.reply


@pytest.mark.unit
def test_sensitive_number_warning_stays_exact_and_nova_never_sees_the_number() -> None:
    client = FakeReplyClient(GOOD_AISHA_REPLY)

    response = send(
        make_service(client), "aisha khan BVS-10234 my passport is N12345678, status?"
    )

    assert response.reply.startswith(
        "For your security, please don't share card or ID numbers in this chat."
    )
    assert response.reply.endswith(GOOD_AISHA_REPLY)
    sent = str(client.calls[0])
    assert "N12345678" not in sent


@pytest.mark.unit
def test_a_number_only_message_gets_the_warning_without_calling_nova() -> None:
    client = FakeReplyClient(GOOD_AISHA_REPLY)

    response = send(make_service(client), "4111 1111 1111 1111")

    assert client.calls == []
    assert response.reply == (
        "For your security, please don't share card or ID numbers in this chat."
    )


@pytest.mark.unit
def test_draft_numbers_may_be_reformatted_but_not_invented() -> None:
    draft = "Sample fees: visit visa AED 350, residence visa AED 1,100."

    assert is_grounded(
        "A visit visa is AED 350 and a residence visa AED 1100.", draft, {}
    )
    assert not is_grounded(
        "A visit visa is AED 300 and a residence visa AED 1,100.", draft, {}
    )
    assert not is_grounded("A visit visa is AED 350.", draft, {})  # dropped a fee


@pytest.mark.unit
def test_faq_source_line_is_kept_word_for_word_after_the_nova_wording() -> None:
    client = FakeReplyClient(lambda req: _faq_body(req))

    response = send(make_service(client), "How much does a visit visa cost?")

    assert response.meta.source == "nova"
    assert "\n\nSource: FAQ · " in response.reply
    assert response.reply.endswith("(sample content)")


def _faq_body(request: dict[str, Any]) -> str:
    system = request["system"][0]["text"]
    draft = system.split("DRAFT REPLY:\n", 1)[1]
    return "Good question. " + draft


@pytest.mark.unit
def test_the_arabic_language_handoff_is_never_reworded() -> None:
    client = FakeReplyClient("Hello!")

    response = send(make_service(client), "مرحبا، أريد معرفة حالة طلبي")

    assert client.calls == []
    assert response.meta.source == "template"
    assert "عذراً" in response.reply


@pytest.mark.unit
def test_a_name_prompt_that_forgets_to_ask_for_the_name_falls_back() -> None:
    client = FakeReplyClient("Happy to check that for you!")

    response = send(make_service(client), "I want to check my status!")

    assert response.meta.fallback is True
    assert "full name" in response.reply


@pytest.mark.unit
def test_disabled_reply_wording_never_creates_a_bedrock_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(_env_file=None, chat_reply_enabled=False)
    boto_client = Mock(side_effect=AssertionError("must not create client"))
    monkeypatch.setattr(chat, "get_settings", lambda: settings)
    monkeypatch.setattr("app.integrations.bedrock.boto3.client", boto_client)
    chat.get_chat_responder.cache_clear()
    try:
        assert chat.get_chat_responder() is None
    finally:
        chat.get_chat_responder.cache_clear()


@pytest.mark.unit
def test_reply_client_uses_nova_pro_with_lite_fallback_and_one_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None, chat_reply_enabled=True, chat_reply_timeout_seconds=7
    )
    boto_client = Mock()
    monkeypatch.setattr(chat, "get_settings", lambda: settings)
    monkeypatch.setattr("app.integrations.bedrock.boto3.client", boto_client)
    chat.get_chat_responder.cache_clear()
    try:
        responder = chat.get_chat_responder()
        assert responder is not None
        assert responder.models._model_ids == (
            "amazon.nova-pro-v1:0",
            "amazon.nova-lite-v1:0",
        )
        config = boto_client.call_args.kwargs["config"]
        assert config.read_timeout == 7
        assert config.retries["total_max_attempts"] == 1
    finally:
        chat.get_chat_responder.cache_clear()


@pytest.mark.unit
def test_reference_checks_allow_the_verified_ref_and_ignore_the_format_example() -> (
    None
):
    complaint_draft = (
        "I'm sorry for the delay, Aisha. I've passed this to our Visa team."
    )
    facts = {"ref": "BVS-10234", "team": "Visa team"}
    ask = "What's your application reference? It looks like BVS-12345."

    assert is_grounded(
        "Sorry, Aisha. **BVS-10234** is now with our Visa team.", complaint_draft, facts
    )
    assert not is_grounded(
        "Sorry, Aisha. **BVS-99999** is now with our Visa team.", complaint_draft, facts
    )
    assert is_grounded(
        "And your reference? It starts with BVS and five numbers.",
        ask,
        {},
        "ask_for_reference",
    )


STATUS_DRAFT = (
    "Thanks, Aisha. Your residence visa application **BVS-10234** is **In review**, "
    "but it is waiting for your **passport copy**."
)
STATUS_FACTS = {
    "ref": "BVS-10234",
    "service": "Residence visa",
    "status": "In review",
    "blocker": "passport copy",
}


@pytest.mark.unit
@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(
            "Aisha, **BVS-10234** is not **in review**; your passport copy is fine.",
            id="negated-status",
        ),
        pytest.param(
            "Your residence visa **BVS-10234** is **in review** and your passport copy "
            "is no longer needed.",
            id="negated-blocker",
        ),
        pytest.param(
            "Your residence visa **BVS-10234** is **in review**. Send your passport copy "
            "and it will be approved.",
            id="promises-approval",
        ),
        pytest.param(
            "Your residence visa **BVS-10234** is **in review**. We received your "
            "passport copy.",
            id="claims-receipt",
        ),
        pytest.param(
            "Your visit visa **BVS-10234** is **in review**, waiting for your passport copy.",
            id="wrong-service",
        ),
        pytest.param(
            "Your residence visa **BVS-10234** is **in review**, waiting for your passport "
            "copy. It takes about three weeks.",
            id="spelled-out-number",
        ),
        pytest.param(
            "Your residence visa **BVS-102345** is **in review**, waiting for your "
            "passport copy.",
            id="six-digit-reference",
        ),
    ],
)
def test_reworded_status_cannot_negate_or_add_claims(reply: str) -> None:
    assert not is_grounded(reply, STATUS_DRAFT, STATUS_FACTS, "status_answer")


@pytest.mark.unit
def test_a_slot_on_another_weekday_is_rejected() -> None:
    draft = "These slots are free at the service centre:"
    facts = {
        "ref": "BVS-10102",
        "available_slots": "Thu 10 Dec 11:30\nFri 11 Dec 09:00",
    }

    assert is_grounded(
        "Free slots: Thu 10 Dec 11:30 or Fri 11 Dec 09:00.", draft, facts
    )
    assert not is_grounded("Free slots: Tue 10 Dec 11:30.", draft, facts)


@pytest.mark.unit
def test_a_cut_off_nova_reply_falls_back() -> None:
    class CutOffClient(FakeReplyClient):
        def converse(self, **kwargs: Any) -> dict[str, Any]:
            return {**super().converse(**kwargs), "stopReason": "max_tokens"}

    response = send(make_service(CutOffClient(GOOD_AISHA_REPLY)), AISHA)

    assert response.meta.source == "template"
    assert response.meta.fallback is True


@pytest.mark.unit
def test_faq_answers_may_leave_out_numbers_but_never_add_one() -> None:
    draft = (
        "A free zone company usually takes 3 to 7 working days once documents are "
        "complete; mainland usually 2 to 4 weeks."
    )
    facts = {"faq_title": "Company formation", "faq_answer": draft}
    free_zone_only = "A free zone company usually takes 3 to 7 working days."

    assert is_grounded(free_zone_only, draft, facts, "faq_answer")
    assert not is_grounded(
        free_zone_only + " Usually 10 days.", draft, facts, "faq_answer"
    )
    assert not is_grounded(free_zone_only, draft, facts, "status_answer")


@pytest.mark.unit
def test_new_enquiry_offer_is_worded_once_and_the_source_line_ends_the_reply() -> None:
    client = FakeReplyClient(
        "Happy to help with degree attestation. Bring your original degree certificate, "
        "a copy of your passport and your university transcript; it usually takes 3 to 5 "
        "working days. Shall I put you through to our Front desk to get started?"
    )

    response = send(make_service(client), "How do I get my degree attested?")

    assert response.meta.source == "nova"
    assert response.reply.count("Front desk") == 1
    assert response.reply.endswith("Source: FAQ · Degree attestation (sample content)")


@pytest.mark.unit
def test_new_enquiry_reply_that_drops_the_front_desk_offer_falls_back() -> None:
    client = FakeReplyClient("Happy to help with degree attestation.")

    response = send(make_service(client), "How do I get my degree attested?")

    assert response.meta.fallback is True
    assert "Front desk" in response.reply


APPROVED_DRAFT = (
    "Thanks, Omar. Your visit visa application **BVS-10102** is **Approved**. "
    "The visa will be emailed within 24 hours."
)
APPROVED_FACTS = {"ref": "BVS-10102", "service": "Visit visa", "status": "Approved"}
APPROVED_SAID = "Great news, Omar! Your visit visa (**BVS-10102**) is **approved**."


@pytest.mark.unit
def test_a_follow_up_may_leave_out_facts_the_previous_reply_just_stated() -> None:
    follow_up = "The visa will be emailed to you within 24 hours, Omar."

    assert is_grounded(
        follow_up, APPROVED_DRAFT, APPROVED_FACTS, "status_answer", APPROVED_SAID
    )
    assert not is_grounded(follow_up, APPROVED_DRAFT, APPROVED_FACTS, "status_answer")


@pytest.mark.unit
@pytest.mark.parametrize(
    "reply",
    [
        pytest.param("Your visa is not approved yet, Omar.", id="negates"),
        pytest.param("It will be emailed within 48 hours.", id="changes-number"),
        pytest.param("**BVS-10103** will be emailed within 24 hours.", id="other-ref"),
        pytest.param("Your visa is **rejected**.", id="new-claim"),
    ],
)
def test_a_follow_up_still_cannot_contradict_or_invent(reply: str) -> None:
    assert not is_grounded(
        reply, APPROVED_DRAFT, APPROVED_FACTS, "status_answer", APPROVED_SAID
    )


@pytest.mark.unit
def test_service_passes_the_previous_reply_so_a_short_follow_up_is_kept() -> None:
    client = FakeReplyClient(
        lambda req: (
            APPROVED_SAID
            if len(req["messages"]) == 1
            else "The visa will be emailed to you within 24 hours, Omar."
        )
    )
    service = make_service(client)
    first = send(service, "Omar Haddad, BVS-10102. What is the status?")

    follow_up = send(service, "Any update on my visa?", str(first.session_id))

    assert follow_up.meta.source == "nova"
    assert follow_up.reply == "The visa will be emailed to you within 24 hours, Omar."
