"""Request and response shapes for POST /api/chat.

JSON keys are camelCase to match the React app's TypeScript types (frontend/src/store/types.ts);
Python code uses snake_case. The request only carries the new message: everything the assistant
remembers (name, verified reference, history) stays on the server, so a client cannot forge it.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from app.chat.document_request import DocumentKind

MAX_MESSAGE_CHARS = 500  # same limit as the chat input box

EscalationReason = Literal[
    "complaint",
    "urgent-travel",
    "human",
    "unsupported-language",
    "not-understood",
    "new-enquiry",
    "case-lookup",
    "upload-failed",
    "document-check",
]


CaseIntent = Literal[
    "status",
    "missing-documents",
    "upload",
    "reschedule",
    "complaint",
    "details",
    "urgent-travel",
]
Priority = Literal["High", "Medium", "Low"]
# Tickets go to one of three teams; anything that is not visas or money starts at the Front desk.
Team = Literal["Visa team", "Front desk", "Finance"]


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
        frozen=True,
    )


class ChatRequest(CamelModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID | None = None
    message: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS
        ),
    ]
    # A retry of the same message (e.g. after a network error) sends the same ID and gets the same reply.
    client_message_id: UUID


class Understood(CamelModel):
    """What the assistant understood from the customer's message (shown under it in the chat)."""

    intent: str
    label: str
    ref: str | None = None
    urgent: bool = False
    frustrated: bool = False


class MemoryOut(CamelModel):
    """What the assistant has captured so far, for the case strip at the top of the chat."""

    name: str | None = None
    ref: str | None = None
    pending: CaseIntent | None = None
    offered_slots: tuple[str, ...] = ()


class Chip(CamelModel):
    """A suggested reply the customer can tap."""

    label: str
    say: str


class EscalateAction(CamelModel):
    type: Literal["escalate"] = "escalate"
    reason: EscalationReason
    category: str
    priority: Priority
    team: Team
    rule: str
    why: str
    next_action: str
    ticket_number: str | None = None
    created_at: str | None = None
    due_at: str | None = None
    # Only for an enquiry without a reference: how the Front desk can reach the customer.
    contact_email: str | None = None


class ContactEmailAction(CamelModel):
    """The customer gave an email after a ticket was opened: put it on that ticket."""

    type: Literal["contactEmail"] = "contactEmail"
    email: str


class AppointmentBookedAction(CamelModel):
    type: Literal["appointmentBooked"] = "appointmentBooked"
    ref: str
    slot: str


class RequestUploadAction(CamelModel):
    """Show the customer an upload for this document on this verified application."""

    type: Literal["requestUpload"] = "requestUpload"
    ref: str
    document: DocumentKind
    # "back" after one passport photo: the button reads "Add back page".
    page: Literal["back"] | None = None


ChatAction = Annotated[
    EscalateAction | AppointmentBookedAction | RequestUploadAction | ContactEmailAction,
    Field(discriminator="type"),
]


class ReplyMeta(CamelModel):
    """How the reply was produced. Never contains customer data."""

    source: Literal["nova", "template"]
    understood_by: Literal["nova", "rules"] = "rules"
    model_id: str | None = None
    fallback: bool = False
    latency_ms: int = 0
    # True when the request's session was unknown or expired, so the chat started over.
    new_session: bool = False


class ChatResponse(CamelModel):
    session_id: UUID
    reply: str
    understood: Understood | None = None
    memory: MemoryOut = MemoryOut()
    chips: tuple[Chip, ...] = ()
    actions: tuple[ChatAction, ...] = ()
    meta: ReplyMeta
    # Only on upload replies: the saved upload, so the chat can link to it for staff.
    document_id: UUID | None = None
