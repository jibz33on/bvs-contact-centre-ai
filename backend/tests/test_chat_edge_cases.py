"""Regression scenarios for the edge-case table in app.chat.edge_cases."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.cases.applications import InMemoryApplicationRepository
from app.chat import service, templates
from app.chat.policy import free_slots
from app.chat.schemas import EscalateAction
from app.chat.session_store import InMemorySessionStore
from tests.conftest import RATE_LIMIT, FakeClock
from tests.test_chat_api import conversation, send
from tests.test_chat_policy import assert_case_is_private
from tests.test_chat_policy import (
    conversation as policy_conversation,
)

pytestmark = pytest.mark.unit


def test_too_many_messages_get_429_with_retry_after(client: TestClient) -> None:
    for _ in range(RATE_LIMIT):
        assert send(client, "Hello").status_code == 200

    response = send(client, "Hello")

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert response.json()["detail"]["code"] == "rate_limited"


def test_unknown_reference_and_mismatch_get_the_same_reply(client: TestClient) -> None:
    unknown = conversation(client, "Omar Haddad, BVS-99999. Status please")[-1]
    mismatch = conversation(client, "Omar Haddad, BVS-10234. Status please")[-1]

    assert unknown.reply == mismatch.reply
    assert unknown.memory.ref is mismatch.memory.ref is None
    assert unknown.actions == mismatch.actions == ()


def test_no_reference_enquiry_leaves_case_access_blocked(
    client: TestClient, store: InMemorySessionStore
) -> None:
    questions, handoff, status = conversation(
        client,
        "Aisha Khan, I don't have my reference",
        "I want to talk to a person",
        "Status please",
    )

    assert "service" in questions.reply and not questions.actions
    assert handoff.actions[0].type == "escalate"
    assert handoff.actions[0].reason == "human"
    assert status.memory.ref is None and not status.actions
    assert "BVS-" not in status.reply and "passport copy" not in status.reply
    session = store.get(str(status.session_id))
    assert session is not None and session.memory.ref is None


def test_no_reference_enquiry_collects_details_then_email_and_stays_locked(
    client: TestClient,
) -> None:
    questions, details, email = conversation(
        client,
        "Aisha Khan, I don't have my reference",
        "Residence visa, last month",
        "aisha@example.com",
    )

    assert not questions.actions and not details.actions
    (action,) = email.actions
    assert isinstance(action, EscalateAction)
    assert action.reason == "case-lookup" and action.team == "Front desk"
    assert action.contact_email == "aisha@example.com"
    assert all(turn.memory.ref is None for turn in (questions, details, email))
    assert "passport copy" not in email.reply


@pytest.mark.parametrize("answer", ["no", "No, thanks!", "not now"])
def test_declining_the_email_still_opens_the_enquiry_without_a_miss(
    client: TestClient, store: InMemorySessionStore, answer: str
) -> None:
    *_, declined = conversation(
        client,
        "Aisha Khan, I don't have my reference",
        "Residence visa, last month, I need an update",
        answer,
    )

    (action,) = declined.actions
    assert isinstance(action, EscalateAction) and action.contact_email is None
    session = store.get(str(declined.session_id))
    assert session is not None and session.memory.misunderstood == 0


def test_a_pure_insult_gets_a_boundary_but_an_angry_complaint_is_handled(
    client: TestClient,
) -> None:
    _, boundary, complaint = conversation(
        client,
        "Status of BVS-10234",
        "You are a fucking idiot!",
        "Aisha Khan, BVS-10234. Fuck, my visa is late!",
    )

    assert "respectful" in boundary.reply
    assert not boundary.actions and boundary.memory.name is None
    escalation = complaint.actions[0]
    assert escalation.type == "escalate"
    assert escalation.reason == "complaint" and escalation.priority == "High"
    assert complaint.memory.ref == "BVS-10234"


@pytest.mark.parametrize("name", ["AISHA KHAN", "aisha  khan", "Aisha Khan"])
def test_lowercase_full_name_is_accepted(client: TestClient, name: str) -> None:
    _, entered, verified = conversation(
        client, "I want to check my status", name, "BVS-10234"
    )

    assert entered.memory.ref is None
    assert verified.memory.ref == "BVS-10234"
    assert verified.reply.startswith("Thanks, Aisha. ")
    assert "**passport copy**" in verified.reply


def test_repeated_nonsense_never_escalates_and_closes_politely() -> None:
    requested, first, second, third, fourth = policy_conversation(
        "Status of BVS-10102", "asdf", "QWERTY", "aaaaaa", "bcdf"
    )

    assert requested.outcome == "ask_for_name"
    assert "For example, Aisha Khan" in first.reply
    assert second.reply == (
        "I'm not able to help with that. When you're ready, just tell me what you need."
    )
    labels = ["Use Aisha's details", "Check a status", "Move an appointment", "Fees"]
    assert [chip.label for chip in second.chips] == labels
    for turn in (third, fourth):
        assert turn.reply == templates.CHAT_CLOSED
        assert not turn.chips
    for turn in (first, second, third, fourth):
        assert_case_is_private(turn)
        assert turn.memory.name is None and turn.memory.escalation is None
        assert not turn.actions


def test_four_unclear_real_sentences_trigger_a_handoff_when_waiting_for_a_name() -> (
    None
):
    _, retry, *_, handoff = policy_conversation(
        "Status of BVS-10102",
        "I have no clue what you mean",
        "I am trying to work it out",
        "it is hard to say",
        "I really cannot explain",
    )

    assert retry.reply == "I need your full name to look this up."
    assert retry.memory.name is None and retry.memory.misunderstood == 1
    assert handoff.outcome == "escalated" and handoff.memory.misunderstood == 4
    (action,) = handoff.actions
    assert isinstance(action, EscalateAction) and action.reason == "not-understood"


def test_first_name_only_asks_just_for_the_surname(client: TestClient) -> None:
    _, first_name, complete = conversation(
        client, "Status of BVS-10234", "Aisha", "Aisha Khan"
    )

    # The reference is already in hand, so only the surname is asked for.
    assert first_name.reply == "Thanks, Aisha. What's your surname?"
    assert first_name.memory.name is first_name.memory.ref is None
    assert complete.memory.ref == "BVS-10234"


def test_surname_alone_completes_the_name_with_a_reference_in_hand(
    client: TestClient,
) -> None:
    *_, complete = conversation(client, "Status of BVS-10234", "Aisha", "Khan")

    assert complete.memory.ref == "BVS-10234"
    assert complete.memory.name == "Aisha Khan"


@pytest.mark.parametrize("malformed", ["BVS-1023", "BVS 102345", "bvs10234x"])
def test_malformed_reference_prompts_again_without_losing_name_or_pending(
    client: TestClient, store: InMemorySessionStore, malformed: str
) -> None:
    _, typo = conversation(client, "My name is aisha khan. Status please.", malformed)

    assert typo.reply.startswith("Thanks, Aisha. That reference")
    assert "BVS-12345" in typo.reply and "confirmation email" in typo.reply
    assert typo.memory.name == "aisha khan" and typo.memory.pending == "status"
    assert not typo.actions and typo.memory.ref is None
    session = store.get(str(typo.session_id))
    assert session is not None and not session.memory.misunderstood
    corrected = send(client, "BVS-10234", str(typo.session_id))
    assert corrected.json()["memory"]["ref"] == "BVS-10234"


def test_arabic_is_handed_to_an_arabic_speaking_agent(client: TestClient) -> None:
    (response,) = conversation(client, "أريد أن أعرف حالة طلبي")

    assert response.understood and response.understood.intent == "unsupported-language"
    (action,) = response.actions
    assert isinstance(action, EscalateAction)
    assert action.reason == "unsupported-language"
    assert action.next_action == "Reply in Arabic"


@pytest.mark.parametrize(
    ("message", "faq"),
    [
        ("I want to apply for a work visa", None),
        ("how do I get my degree attested", "Source: FAQ · Degree attestation"),
        ("new application", None),
    ],
)
def test_new_enquiry_offers_a_front_desk_handoff_without_identity(
    client: TestClient, message: str, faq: str | None
) -> None:
    (offered,) = conversation(client, message)

    assert offered.understood and offered.understood.intent == "new-enquiry"
    assert offered.reply.endswith(
        "Would you like me to connect you with our Front desk to get started?"
    )
    assert offered.memory.name is offered.memory.ref is None and not offered.actions
    if faq:
        assert faq in offered.reply


@pytest.mark.parametrize(
    "answer", ["Yes", "Talk to a person", "I want to talk to a person"]
)
def test_accepting_new_enquiry_collects_details_then_hands_to_the_front_desk(
    answer: str,
) -> None:
    _, accepted, contact, service, repeated = policy_conversation(
        "new application",
        answer,
        "Rahul Menon, rahul@example.test",
        "A visit visa for the UK",
        "Talk to a person",
    )

    assert not accepted.actions and "email" in accepted.reply
    assert not contact.actions and "service" in contact.reply
    (action,) = service.actions
    assert isinstance(action, EscalateAction)
    assert (action.reason, action.category, action.team, action.priority) == (
        "new-enquiry",
        "New enquiry",
        "Front desk",
        "Medium",
    )
    assert service.memory.ref is None and not repeated.actions


def test_declining_new_enquiry_creates_no_ticket(client: TestClient) -> None:
    _, declined, explicit = conversation(
        client, "new application", "No", "Talk to a person"
    )

    assert declined.reply == "No problem. Just ask if you have any other questions."
    assert declined.memory.name is declined.memory.ref is None and not declined.actions
    assert not explicit.actions and "email" in explicit.reply


def test_off_topic_replies_show_starter_chips_without_escalating(
    client: TestClient,
) -> None:
    for result in conversation(
        client, "what's the weather", "tell me a joke", "what's the weather"
    ):
        assert result.reply == (
            "I can only help with BVS applications, appointments and questions about our services. "
            "What can I help you with?"
        )
        assert len(result.chips) == 4 and not result.actions


@pytest.mark.parametrize(
    ("prefix", "number"),
    [
        ("", "4111 1111 1111 1111"),
        ("", "4111-1111-1111-1111"),
        ("", "٤١١١ ١١١١ ١١١١ ١١١١"),
        ("", "12345678"),
        ("", "N12345678"),
        ("", "AB-123456"),
        ("BVS ", "4111 1111 1111 1111"),
    ],
)
@pytest.mark.parametrize("with_request", [True, False])
def test_sensitive_numbers_are_redacted_before_history_and_understanding(
    client: TestClient,
    store: InMemorySessionStore,
    monkeypatch: pytest.MonkeyPatch,
    prefix: str,
    number: str,
    with_request: bool,
) -> None:
    understand = Mock(wraps=service.understand_with_rules)
    monkeypatch.setattr(service, "understand_with_rules", understand)
    raw = (
        f"aisha khan BVS-10234 my passport is {prefix}{number}, what's my status?"
        if with_request
        else number
    )
    (result,) = conversation(client, raw)
    calls = [call.args[0] for call in understand.call_args_list]
    warning = templates.SENSITIVE_NUMBER_WARNING
    if with_request:
        expected = policy_conversation("aisha khan BVS-10234. What's my status?")[0]
        assert result.memory.ref == "BVS-10234" and result.memory.name == "Aisha Khan"
        assert result.reply == f"{warning}\n\n{expected.reply}"
        assert result.actions == expected.actions and calls
    else:
        assert result.reply == warning
        assert not calls and not result.actions
    session = store.get(str(result.session_id))
    assert session is not None
    assert session.turns[0].text == raw.replace(number, "[removed]")
    assert all(number not in message for message in calls)


@pytest.mark.parametrize(
    "message",
    [
        "rahul menon, BVS-10198. can I reschedule?",
        "BVS-10198, RAHUL MENON. can I reschedule?",
        "can I reschedule? rahul menon, BVS-10198",
        "can I reschedule rahul menon BVS-10198",
        "BVS-10198 rahul menon can I reschedule",
    ],
)
def test_name_beside_reference_in_a_longer_message_verifies(
    client: TestClient, message: str
) -> None:
    (result,) = conversation(client, message)

    assert result.memory.ref == "BVS-10198" and result.memory.name == "Rahul Menon"
    assert len(result.memory.offered_slots) == 3


def test_verified_case_strip_uses_the_official_name(client: TestClient) -> None:
    (result,) = conversation(client, "bvs10234 aisha  khan")

    assert result.memory.ref == "BVS-10234"
    assert result.memory.name == "Aisha Khan"


def test_reference_only_urgent_travel_escalates_without_case_details(
    client: TestClient,
) -> None:
    urgent, identity, status = conversation(
        client,
        "I fly on Saturday, any news on BVS-10311?",
        "Yusuf Rahman",
        "Status please",
    )

    assert urgent.actions[0].type == "escalate"
    assert urgent.actions[0].reason == "urgent-travel"
    assert urgent.actions[0].priority == "High"
    assert urgent.memory.ref is None
    assert urgent.understood is not None and urgent.understood.ref is None
    assert "awaiting a decision from the embassy" not in urgent.reply
    assert identity.memory.ref == "BVS-10311"
    assert "**awaiting a decision from the embassy**" in status.reply


def test_new_and_expired_sessions_have_no_previous_customer_identity(
    client: TestClient, clock: FakeClock
) -> None:
    (verified,) = conversation(
        client, "Rahul Menon, BVS-10198. Can I reschedule my appointment?"
    )
    assert verified.memory.ref == "BVS-10198"
    clock.now += 61

    expired = send(client, "Status please", str(verified.session_id)).json()
    fresh = send(client, "Hello").json()

    assert expired["sessionId"] != str(verified.session_id)
    for turn in (expired, fresh):
        assert turn["meta"]["newSession"] is True
        assert turn["memory"]["name"] is None and turn["memory"]["ref"] is None
        assert turn["memory"]["offeredSlots"] == []
    assert "full name" in expired["reply"]
    assert "How can I help you today?" in fresh["reply"]


@pytest.mark.parametrize("change", ["My name is Omar Haddad", "Status of BVS-99999"])
def test_identity_change_invalidates_old_pair_and_slots(change: str) -> None:
    repository = InMemoryApplicationRepository()

    offer, changed, stale, status, recovered = policy_conversation(
        "Rahul Menon, BVS-10198. Can I reschedule my appointment?",
        change,
        free_slots()[0],
        "Status please",
        "Omar Haddad, BVS-10102",
        repository=repository,
    )

    assert offer.memory.offered_slots == free_slots()
    for unverified in (changed, stale, status):
        assert_case_is_private(unverified)
        assert not unverified.actions
    app = repository.find("BVS-10198")
    assert app is not None and app.appointment == "Tue 8 Dec, 10:00"
    assert recovered.outcome == "status_answer"
    assert recovered.facts["status"] == "Approved"
