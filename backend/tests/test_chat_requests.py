"""Each chat that asks for something real is saved once for the dashboard."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.chat import service as chat_service
from app.chat.schemas import ChatRequest, ChatResponse
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.staff.requests import (
    APPOINTMENT,
    PERSON,
    QUESTION,
    STATUS,
    InMemoryRequestLog,
)
from app.tickets.repository import InMemoryTicketRepository


class SteppingClock:
    """Each reading is 0.25 s after the last, so a turn takes a known time."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        self.now += 0.25
        return self.now


class BrokenLog:
    def record(self, request: object) -> None:
        raise RuntimeError("database down")


def chat_with(log: object) -> tuple[ChatService, list[str]]:
    service = ChatService(
        InMemorySessionStore(ttl_seconds=60, max_sessions=10),
        history_turns=10,
        tickets=InMemoryTicketRepository(),
        requests=log,
        clock=SteppingClock(),
    )
    return service, []


def send(service: ChatService, session: list[str], text: str) -> ChatResponse:
    response = service.handle(
        ChatRequest.model_validate(
            {
                "sessionId": session[0] if session else None,
                "message": text,
                "clientMessageId": str(uuid4()),
            }
        )
    )
    session[:] = [str(response.session_id)]
    return response


def test_greetings_and_goodbyes_are_not_requests():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    for text in ("hi", "thanks, bye"):
        send(service, session, text)
    assert log.requests == ()


def test_identity_details_without_a_request_do_not_count():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    send(service, session, "hi")
    send(service, session, "Aisha Khan, BVS-10234")
    assert log.requests == ()
    send(service, session, "What is the status of my application?")
    assert [r.topic for r in log.requests] == [STATUS]


def test_a_chat_is_saved_once_with_its_first_topic():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    send(service, session, "hello")
    send(service, session, "how much is a visit visa?")
    send(service, session, "Aisha Khan BVS-10234, what is my status?")
    assert [r.topic for r in log.requests] == [QUESTION]
    assert log.requests[0].session_id == session[0]
    assert log.requests[0].channel == "Chat"


def test_first_reply_time_is_measured_for_the_request_turn():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    send(service, session, "I want to reschedule my appointment")
    assert log.requests[0].topic == APPOINTMENT
    assert log.requests[0].first_reply_ms == 250


def test_started_at_is_request_arrival_even_if_reply_crosses_midnight(monkeypatch):
    arrival = datetime(2026, 12, 5, 19, 59, 59, tzinfo=UTC)
    current = arrival

    class ClockDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return current.astimezone(tz)

    class Clock(SteppingClock):
        def __call__(self):
            nonlocal current
            current += timedelta(seconds=2)
            return super().__call__()

    monkeypatch.setattr(chat_service, "datetime", ClockDateTime)
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    service._clock = Clock()
    send(service, session, "Where is my visa?")
    assert log.requests[0].started_at == arrival


def test_a_name_given_for_a_status_question_counts_as_status():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    send(service, session, "where is my visa?")
    assert [r.topic for r in log.requests] == [STATUS]


def test_asking_for_a_person_is_a_request():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    reply = send(service, session, "I want to talk to a real person")
    assert any(action.type == "escalate" for action in reply.actions)
    assert [r.topic for r in log.requests] == [PERSON]


def test_a_failed_save_never_breaks_the_reply_and_is_tried_again():
    service, session = chat_with(BrokenLog())
    reply = send(service, session, "how much is a visit visa?")
    assert "Fees" in reply.reply
    log = InMemoryRequestLog()
    service._requests = log
    send(service, session, "and how long does it take?")
    assert [r.topic for r in log.requests] == [QUESTION]


def test_no_message_text_is_saved():
    log = InMemoryRequestLog()
    service, session = chat_with(log)
    send(service, session, "how much is a visit visa? my email is a@b.com")
    saved = log.requests[0]
    assert "a@b.com" not in repr(saved) and "visit" not in repr(saved)
