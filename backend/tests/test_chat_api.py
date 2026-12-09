"""POST /api/chat: input validation, sessions, retries and rate limiting. No AWS calls."""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from app.chat.policy import free_slots
from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.schemas import ChatResponse
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.main import app
from app.routes import chat
from tests.conftest import RATE_LIMIT, FakeClock

pytestmark = pytest.mark.unit


def send(
    client: TestClient,
    message: str,
    session_id: str | None = None,
    message_id: str | None = None,
) -> Response:
    return client.post(
        "/api/chat",
        json={
            "sessionId": session_id,
            "message": message,
            "clientMessageId": message_id or str(uuid4()),
        },
    )


def test_first_message_creates_a_session_and_returns_a_reply(
    client: TestClient,
) -> None:
    response = send(client, "Hello")

    assert response.status_code == 200
    body = response.json()
    UUID(body["sessionId"])  # a real UUID
    assert body["reply"]
    assert body["meta"]["newSession"] is True
    assert body["meta"]["source"] == "template"


def test_response_uses_the_frontend_camel_case_contract(client: TestClient) -> None:
    body = send(client, "Hello").json()

    assert set(body) == {
        "sessionId",
        "reply",
        "understood",
        "memory",
        "chips",
        "actions",
        "meta",
        "documentId",
    }
    assert body["documentId"] is None  # only upload replies carry one
    assert set(body["memory"]) == {"name", "ref", "pending", "offeredSlots"}
    assert [chip["label"] for chip in body["chips"]] == [
        "Use Aisha's details",
        "Check a status",
        "Move an appointment",
        "Fees",
    ]
    assert body["actions"] == []


def test_follow_up_message_continues_the_same_session(
    client: TestClient, store: InMemorySessionStore
) -> None:
    session_id = send(client, "Hello").json()["sessionId"]

    body = send(client, "I want to check my status", session_id).json()

    assert body["sessionId"] == session_id
    assert body["meta"]["newSession"] is False
    session = store.get(session_id)
    assert session is not None
    assert [t.role for t in session.turns] == [
        "customer",
        "assistant",
        "customer",
        "assistant",
    ]
    assert session.turns[2].text == "I want to check my status"


def test_unknown_session_starts_a_fresh_one(client: TestClient) -> None:
    stale = str(uuid4())

    body = send(client, "Hello again", stale).json()

    assert body["sessionId"] != stale
    assert body["meta"]["newSession"] is True


def test_retried_message_returns_the_same_reply_without_repeating_the_turn(
    client: TestClient, store: InMemorySessionStore
) -> None:
    session_id = send(client, "Hello").json()["sessionId"]
    message_id = str(uuid4())

    first = send(client, "Status please", session_id, message_id).json()
    retry = send(client, "Status please", session_id, message_id).json()

    assert retry == first
    session = store.get(session_id)
    assert session is not None
    assert len(session.turns) == 4


def test_message_is_trimmed_before_it_is_stored(
    client: TestClient, store: InMemorySessionStore
) -> None:
    session_id = send(client, "   Hello there   ").json()["sessionId"]

    session = store.get(session_id)
    assert session is not None
    assert session.turns[0].text == "Hello there"


@pytest.mark.parametrize("message", ["", "    ", "x" * 501])
def test_rejects_empty_or_too_long_messages(client: TestClient, message: str) -> None:
    assert send(client, message).status_code == 422


def test_rejects_unknown_fields(client: TestClient) -> None:
    response = client.post(
        "/api/chat",
        json={
            "message": "Hi",
            "clientMessageId": str(uuid4()),
            "memory": {"ref": "BVS-10102"},
        },
    )

    assert response.status_code == 422


def test_rejects_a_malformed_session_id(client: TestClient) -> None:
    assert send(client, "Hi", session_id="not-a-uuid").status_code == 422


def conversation(client: TestClient, *messages: str) -> tuple[ChatResponse, ...]:
    turns = []
    session_id = None
    for message in messages:
        response = send(client, message, session_id)
        assert response.status_code == 200
        turn = ChatResponse.model_validate(response.json())
        assert turn.meta.source == "template"
        if session_id:
            assert str(turn.session_id) == session_id
        session_id = str(turn.session_id)
        turns.append(turn)
    return tuple(turns)


@pytest.mark.parametrize("name", ["Omar Haddad", "Aisha Khan"])
@pytest.mark.parametrize("order", ["name-first", "reference-first", "together"])
def test_pair_is_required_in_each_input_order(
    client: TestClient, name: str, order: str
) -> None:
    reference = "Status of BVS-10102"
    messages = {
        "name-first": ("I want to check my status", name, reference),
        "reference-first": (reference, name),
        "together": (f"{name}, BVS-10102. Status please",),
    }

    *unverified, final = conversation(client, *messages[order])

    assert all(
        turn.memory.ref is None and "Approved" not in turn.reply for turn in unverified
    )
    assert all(not turn.actions for turn in unverified)
    if name == "Omar Haddad":
        assert final.memory.ref == "BVS-10102"
        assert "**approved**" in final.reply
    else:
        assert final.memory.ref is None
        assert "Approved" not in final.reply
        assert not final.actions


def test_status_resumes_after_name_then_reference(client: TestClient) -> None:
    first, name, last = conversation(
        client, "I want to check my status", "Aisha Khan", "BVS-10234"
    )

    assert "full name" in first.reply and first.memory.pending == "status"
    assert "reference" in name.reply and name.memory.ref is None
    assert last.memory.pending is None
    assert "**passport copy**" in last.reply
    assert last.actions[0].model_dump() == {
        "type": "requestUpload",
        "ref": "BVS-10234",
        "document": "passport",
        "page": None,
    }


def test_no_reference_handoff_cannot_offer_appointment_slots(
    client: TestClient,
) -> None:
    _, _, turn = conversation(
        client,
        "Rahul Menon, I don't have a reference",
        "I want to talk to a person",
        "Move my appointment",
    )

    assert turn.memory.ref is None and not turn.memory.offered_slots
    assert not turn.actions
    assert "Tue 8 Dec" not in turn.reply


def test_no_reference_reply_is_identical_for_zero_one_or_multiple_matches(
    client: TestClient, store: InMemorySessionStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def use_repository(repository: InMemoryApplicationRepository) -> None:
        service = ChatService(store, history_turns=10, repository=repository)
        limiter = SlidingWindowRateLimiter(limit=RATE_LIMIT, window_seconds=60)
        monkeypatch.setitem(
            app.dependency_overrides, chat.get_chat_service, lambda: service
        )
        monkeypatch.setitem(
            app.dependency_overrides, chat.get_rate_limiter, lambda: limiter
        )

    seed = APPLICATIONS[0]
    offers = []
    for count in (0, 1, 2):
        use_repository(
            InMemoryApplicationRepository(
                replace(seed, ref=f"BVS-{10000 + index}") for index in range(count)
            )
        )

        offer, _, slot = conversation(
            client,
            "Aisha Khan, I don't have my reference",
            "I want to talk to a person",
            free_slots()[0],
        )

        offers.append((offer.reply, offer.chips, offer.actions))
        assert slot.memory.ref is None
        assert not slot.memory.offered_slots and not slot.actions
        assert "appointment for" not in slot.reply
    assert all(offer == offers[0] for offer in offers)


def test_verification_gates_slots_and_booking_updates_the_case(
    client: TestClient, clock: FakeClock
) -> None:
    first, offer, booking = conversation(
        client,
        "Can I reschedule my appointment? My reference is BVS-10198",
        "Rahul Menon",
        free_slots()[0],
    )
    assert not first.memory.offered_slots
    assert offer.memory.offered_slots == free_slots()
    assert booking.understood is not None
    assert booking.understood.label == f"Picked a slot · {free_slots()[0]}"
    assert not booking.memory.offered_slots
    assert booking.actions[0].type == "appointmentBooked"

    # Reset the test limiter before asking for the persisted status.
    app.dependency_overrides[chat.get_rate_limiter] = lambda: SlidingWindowRateLimiter(
        3, 60, clock
    )
    status = send(client, "Status of BVS-10198", str(booking.session_id))

    assert status.status_code == 200
    assert free_slots()[0] in status.json()["reply"]


def test_complaint_handoff_serializes_triage_and_does_not_repeat(
    client: TestClient,
) -> None:
    response = send(
        client, "Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!"
    )
    body = response.json()
    repeated = send(client, "I want to talk to a person", body["sessionId"]).json()

    assert response.status_code == 200
    escalation, upload = body["actions"]
    assert set(escalation) == {
        "type",
        "reason",
        "category",
        "priority",
        "team",
        "rule",
        "why",
        "nextAction",
        "contactEmail",
        "ticketNumber",
        "createdAt",
        "dueAt",
    }
    assert escalation["contactEmail"] is None
    assert escalation["priority"] == "High" and escalation["team"] == "Visa team"
    assert upload == {
        "type": "requestUpload",
        "ref": "BVS-10234",
        "document": "passport",
        "page": None,
    }
    assert "within 2 hours" in body["reply"] and "#" not in body["reply"]
    assert "Visa team" in repeated["reply"] and repeated["actions"] == []


@pytest.mark.parametrize(
    ("label", "ref", "fragment"),
    [
        ("Check a status", "BVS-10102", "**approved**"),
        ("Move an appointment", "BVS-10198", "These slots are free"),
    ],
)
def test_starter_case_chips_answer_in_one_turn(
    client: TestClient, label: str, ref: str, fragment: str
) -> None:
    (greeting,) = conversation(client, "Hello")
    chip = next(chip for chip in greeting.chips if chip.label == label)

    reply = send(client, chip.say, str(greeting.session_id))
    body = ChatResponse.model_validate(reply.json())

    assert body.memory.ref == ref
    assert fragment in body.reply and "full name" not in body.reply


@pytest.mark.parametrize(
    "answer",
    ["no idea", "Not Sure", "I don't know", "I’m not sure.", "yes", "no", "ok", "what"],
)
def test_non_names_are_rejected_and_the_name_prompt_is_repeated(
    client: TestClient, answer: str
) -> None:
    _, retry, verified = conversation(
        client, "Status of BVS-10102", answer, "Omar Haddad"
    )

    assert retry.memory.name is None and retry.memory.ref is None
    assert retry.memory.pending == "status"
    assert "full name" in retry.reply and not retry.actions
    assert verified.memory.ref == "BVS-10102"


@pytest.mark.parametrize(
    "details",
    [
        ("aisha khan", "BVS-10234"),
        ("aisha khan BVS-10234",),
        ("bvs-10234 aisha khan",),
    ],
)
def test_lowercase_name_formats_verify_a_pending_status_request(
    client: TestClient, details: tuple[str, ...]
) -> None:
    asked, *intermediate, verified = conversation(
        client, "I want to check my status", *details
    )

    assert "full name" in asked.reply
    assert all(turn.memory.ref is None and not turn.actions for turn in intermediate)
    assert verified.memory.ref == "BVS-10234"
    assert "passport copy" in verified.reply
    assert verified.actions[0].type == "requestUpload"


@pytest.mark.parametrize("details", ["aisha khan bvs 10234", "BVS-10234 AISHA KHAN"])
def test_lowercase_or_uppercase_pairs_also_verify_in_a_fresh_session(
    client: TestClient, details: str
) -> None:
    (verified,) = conversation(client, details)

    assert verified.memory.ref == "BVS-10234"
    assert "passport copy" in verified.reply
