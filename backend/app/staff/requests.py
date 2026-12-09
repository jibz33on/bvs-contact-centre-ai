"""One small record per chat that asked for something real, for the dashboard.

Holds no message text, names or emails: only when the chat started, its channel, its
first topic and how long the first reply took. Whether it was escalated comes from the
tickets table (a ticket with the same chat session id).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import Engine, text

from app.chat.policy_result import PolicyResult
from app.integrations.db import get_engine

STATUS = "Application status"
MISSING = "Missing documents"
UPLOAD = "Document upload"
APPOINTMENT = "Appointments"
QUESTION = "General questions"
NEW_APPLICATION = "New application"
COMPLAINT = "Complaint"
PERSON = "Speak to a person"

# What the customer asked for, when the intent says so plainly.
_BY_INTENT = {
    "status": STATUS,
    "missing-documents": MISSING,
    "upload": UPLOAD,
    "reschedule": APPOINTMENT,
    "faq": QUESTION,
    "new-enquiry": NEW_APPLICATION,
    "complaint": COMPLAINT,
    "human": PERSON,
}
# Otherwise what the assistant did (e.g. a name typed after "where is my visa?").
_BY_OUTCOME = {
    "status_answer": STATUS,
    "application_lookup": STATUS,
    "missing_documents": MISSING,
    "ask_document": UPLOAD,
    "upload_offer": UPLOAD,
    "walk_in_upload_offer": UPLOAD,
    "upload_received": UPLOAD,
    "upload_rejected": UPLOAD,
    "passport_good": UPLOAD,
    "passport_review": UPLOAD,
    "passport_expiring": UPLOAD,
    "passport_retry": UPLOAD,
    "passport_back_page": UPLOAD,
    "offer_slots": APPOINTMENT,
    "confirm_slot_change": APPOINTMENT,
    "slot_booked": APPOINTMENT,
    "faq_answer": QUESTION,
    "faq_not_found": QUESTION,
    "new_enquiry": NEW_APPLICATION,
    "new_enquiry_explained": NEW_APPLICATION,
    "enquiry_questions": NEW_APPLICATION,
    "enquiry_email": NEW_APPLICATION,
    "escalated": PERSON,
    "already_escalated": PERSON,
    "person_details": PERSON,
}
# Never a request on their own, whatever the intent says.
_NOT_A_REQUEST = frozenset(
    {
        "greeting",
        "closing",
        "come_back_later",
        "small_talk",
        "introduction",
        "nonsense",
        "abuse_boundary",
        "off_topic",
        "not_understood",
        "sensitive_number",
    }
)


def topic_for(result: PolicyResult, has_ticket: bool = False) -> str | None:
    """The topic of a real request, or None for "hi", "bye", nonsense and the like.
    A turn that opened a ticket is always a request: a person has to pick it up."""
    if result.understood.intent == "details" and result.outcome == "status_answer":
        return None  # A name and reference alone get a status reply as a courtesy.
    topic = None
    if result.outcome not in _NOT_A_REQUEST:
        topic = _BY_INTENT.get(result.understood.intent) or _BY_OUTCOME.get(
            result.outcome
        )
    if topic is None and has_ticket:
        return PERSON
    return topic


@dataclass(frozen=True)
class RequestRecord:
    session_id: str
    topic: str
    first_reply_ms: int
    started_at: datetime
    channel: str = "Chat"


class RequestLog(Protocol):
    def record(self, request: RequestRecord) -> None: ...


class InMemoryRequestLog:
    """For tests: keeps the first record per chat, like the database."""

    def __init__(self) -> None:
        self.requests: tuple[RequestRecord, ...] = ()

    def record(self, request: RequestRecord) -> None:
        if all(r.session_id != request.session_id for r in self.requests):
            self.requests = (*self.requests, request)


INSERT = text(
    """
    INSERT INTO chat_requests (session_id, channel, topic, first_reply_ms, started_at)
    VALUES (:session_id, :channel, :topic, :first_reply_ms, :started_at)
    ON CONFLICT (session_id) DO NOTHING
    """
)


class PostgresRequestLog:
    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine

    def record(self, request: RequestRecord) -> None:
        with self._engine().begin() as connection:
            connection.execute(
                INSERT,
                {
                    "session_id": request.session_id,
                    "channel": request.channel,
                    "topic": request.topic,
                    "first_reply_ms": request.first_reply_ms,
                    "started_at": request.started_at.astimezone(UTC),
                },
            )
