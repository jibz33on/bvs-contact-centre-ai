"""Where chat sessions live between messages.

A session is the server's memory of one conversation: the recent turns that are sent to the
model, and the facts captured so far. Sessions are immutable values: every change saves a new
copy. The in-memory store is enough for the single-process demo; sessions are lost when the
server restarts, and the chat starts over. A Postgres store can replace it behind the same
SessionStore interface.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.cases.application import Application
from app.chat.document_request import DocumentKind
from app.chat.schemas import CaseIntent, ChatResponse, EscalationReason, Priority, Team

Role = Literal["customer", "assistant"]
NoReferenceState = Literal["reported"]
Asking = Literal["name", "service", "kind", "applied", "need", "email"]


@dataclass(frozen=True)
class ChatTurn:
    role: Role
    text: str


@dataclass(frozen=True)
class Escalation:
    reason: EscalationReason
    team: Team
    priority: Priority


@dataclass(frozen=True)
class EnquiryState:
    """What a customer without a reference has told us, and what we're asking next."""

    asking: Asking = "service"
    service: str | None = None
    kind: str | None = None
    applied: str | None = None
    need: str | None = None


@dataclass(frozen=True)
class ApplicationLookup:
    enquiry: EnquiryState
    email: str | None = None
    choices: tuple[Application, ...] = ()
    email_retry: bool = False
    # A first name given on its own, waiting for the surname.
    first_name: str | None = None
    # Messages in a row that gave none of the details asked for.
    misses: int = 0


PersonAsking = Literal["contact", "reason"]


@dataclass(frozen=True)
class PersonIntake:
    """A customer asked for a person: what we have so far, before the ticket opens."""

    asking: PersonAsking = "contact"
    email: str | None = field(default=None, repr=False)
    # The customer's own words about what it's about, used for routing and for staff.
    reason: str | None = field(default=None, repr=False)
    urgent: bool = False
    complaint: bool = False
    email_asks: int = 1
    # A new customer starting a service: asked which one, and the Front desk opens it.
    new_enquiry: bool = False


@dataclass(frozen=True)
class FrontPage:
    """The upload a back page belongs to, so both are read together."""

    upload_id: str
    keys: tuple[str, ...]


@dataclass(frozen=True)
class UploadOffer:
    """The receptionist's note: this chat may upload this document for this application."""

    ref: str
    document: DocumentKind
    # Open again after one passport photo, just for its back page.
    is_back_page: bool = False
    front: FrontPage | None = None
    # A passport check for someone without an application (ref is ""): checked against
    # the name they gave, never linked to a case, never a ticket.
    walk_in_name: str | None = None


@dataclass(frozen=True)
class SessionMemory:
    name: str | None = None
    ref: str | None = None
    pending: CaseIntent | None = None
    offered_slots: tuple[str, ...] = ()
    misunderstood: int = 0
    escalation: Escalation | None = None
    # Only verified references go into ref. This one can wait privately for a name.
    candidate_ref: str | None = None
    no_reference: NoReferenceState | None = None
    nonsense_count: int = 0
    new_enquiry_offered: bool = False
    # A customer without a usable reference: what they've told us and what we're asking.
    enquiry: EnquiryState | None = None
    application_lookup: ApplicationLookup | None = None
    lookup_finished: bool = False
    small_talk: int = 0
    # A first name the customer introduced themselves with, used only for wording.
    introduced_as: str | None = None
    booked_slot: str | None = None
    # A different slot the customer asked for after booking, waiting for a yes or no.
    slot_change: str | None = None
    # A ticket was just opened and the chat asked for an email to reach the customer.
    awaiting_contact_email: bool = False
    # Collecting name, email and reason after "I want a person", before the ticket.
    person_intake: PersonIntake | None = None
    # Asking about someone else's application ("for my sister"), and the speaker's name.
    asking_for: str | None = None
    speaker: str | None = None
    # The document a customer said they want to send, kept until the upload is offered.
    upload_document: DocumentKind | None = None
    # Open while the bot's upload button is showing; only then is a file accepted.
    upload_offer: UploadOffer | None = None
    # Why each upload in a row was rejected; 3 open a Front desk ticket.
    upload_failures: tuple[str, ...] = ()
    # Uploads saved in this chat, kept with their case so one never counts for another.
    documents_received: tuple[UploadOffer, ...] = ()


@dataclass(frozen=True)
class ChatSession:
    id: str
    turns: tuple[ChatTurn, ...] = ()
    memory: SessionMemory = field(default_factory=SessionMemory)
    # The last message handled, so a retried request gets the same reply instead of a new turn.
    last_message_id: str | None = None
    last_response: ChatResponse | None = None
    # Permanent ticket number, assigned only after a successful database commit.
    ticket_number: str | None = None
    acknowledgement_submitted: bool = False
    # Set once this chat is saved as a real request for the dashboard.
    request_logged: bool = False


class SessionStore(Protocol):
    def get(self, session_id: str) -> ChatSession | None: ...
    def save(self, session: ChatSession) -> None: ...


@dataclass(frozen=True)
class _Entry:
    session: ChatSession
    last_used: float


class InMemorySessionStore:
    """Sessions in a dict, forgotten after `ttl_seconds` without activity. At most `max_sessions`
    are kept (the least recently used goes first), so memory use has a fixed ceiling."""

    def __init__(
        self,
        ttl_seconds: float,
        max_sessions: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._clock = clock
        self._entries: dict[str, _Entry] = {}
        self._lock = threading.Lock()  # FastAPI runs sync endpoints on a thread pool

    def get(self, session_id: str) -> ChatSession | None:
        with self._lock:
            now = self._clock()
            entry = self._entries.get(session_id)
            if entry is None:
                return None
            if now - entry.last_used > self._ttl:
                del self._entries[session_id]
                return None
            self._entries[session_id] = _Entry(entry.session, now)
            return entry.session

    def save(self, session: ChatSession) -> None:
        with self._lock:
            now = self._clock()
            self._drop_expired(now)
            if session.id not in self._entries and len(self._entries) >= self._max:
                oldest = min(
                    self._entries, key=lambda key: self._entries[key].last_used
                )
                del self._entries[oldest]
            self._entries[session.id] = _Entry(session, now)

    def _drop_expired(self, now: float) -> None:
        expired = [
            key
            for key, entry in self._entries.items()
            if now - entry.last_used > self._ttl
        ]
        for key in expired:
            del self._entries[key]
