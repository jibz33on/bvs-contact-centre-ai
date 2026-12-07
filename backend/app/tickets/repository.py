"""Ticket records, masked views and an isolated repository for offline tests."""

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from threading import Lock
from types import MappingProxyType
from typing import Any, Protocol
from uuid import uuid4

from app.chat.schemas import EscalateAction
from app.chat.templates import mask_email
from app.chat.triage import REPLY_HOURS

TICKET_EMAIL = re.compile(
    r"""(?:"(?:[^"\\]|\\.)+"|[\w.!#$%&'*+/=?^`{|}~-]+)"""
    r"@(?:[\w-]+(?:\.[\w-]+)+|\[[^\]\s]+\])"
)


def masked(text: str) -> str:
    return TICKET_EMAIL.sub(lambda match: mask_email(match[0]), text)


def public_value(value: Any) -> Any:
    if isinstance(value, str):
        return masked(value)
    if isinstance(value, list):
        return [public_value(item) for item in value]
    if isinstance(value, dict):
        return {key: public_value(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class TicketDraft:
    session_id: str
    action: EscalateAction = field(repr=False)
    customer: str = field(repr=False)
    application_ref: str | None
    contact_email: str | None = field(repr=False)
    conversation: list[dict[str, str]] = field(repr=False)
    send_ack: bool = False


@dataclass(frozen=True)
class Ticket:
    id: str
    number: str
    session_id: str | None
    application_ref: str | None
    contact_email: str | None = field(repr=False)
    reason: str
    category: str
    priority: str
    team: str
    status: str
    rule: str
    subject: str
    customer: str = field(repr=False)
    why: str = field(repr=False)
    next_action: str
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime
    conversation: list[dict[str, str]] = field(default_factory=list, repr=False)
    events: tuple[dict[str, str], ...] = ()
    ack_state: str = "not-sent"
    ack_requested: bool = False

    def view(self) -> dict[str, Any]:
        return public_value(
            {
                "id": self.number,
                "persistent": True,
                "subject": self.subject,
                "customer": self.customer,
                "channel": "Chat",
                **({"ref": self.application_ref} if self.application_ref else {}),
                "category": self.category,
                "priority": self.priority,
                "team": self.team,
                "status": self.status,
                "dueAt": self.due_at.astimezone(UTC).isoformat()
                if self.due_at
                else None,
                "createdAt": self.created_at.astimezone(UTC).isoformat(),
                "revision": self.updated_at.astimezone(UTC).isoformat(),
                "nextAction": self.next_action,
                "confidence": None,
                "reason": self.why,
                "rule": self.rule,
                "conversation": self.conversation,
                "timeline": list(self.events),
                **(
                    {"contactEmail": mask_email(self.contact_email)}
                    if self.contact_email
                    else {}
                ),
            }
        )


# A later, more specific handoff re-routes an open chat ticket (one per chat), unless
# it is already urgent travel. Values are the event text.
UPGRADING_REASONS = MappingProxyType(
    {"urgent-travel": "Urgent travel", "document-check": "Passport check"}
)


def new_ticket(draft: TicketDraft, number: str) -> Ticket:
    now = datetime.now(UTC)
    action = draft.action
    subjects = {
        "complaint": "Complaint from chat",
        "urgent-travel": "Urgent travel enquiry",
        "human": "Customer asked for a person",
        "unsupported-language": "Message in Arabic",
        "not-understood": "Chat the assistant could not understand",
        "new-enquiry": "New enquiry from chat",
        "case-lookup": "Find an application (no reference)",
        "upload-failed": "Customer couldn't upload a document",
        "document-check": "Passport needs a person to check",
    }
    return Ticket(
        id=str(uuid4()),
        number=number,
        session_id=draft.session_id,
        application_ref=draft.application_ref,
        contact_email=draft.contact_email,
        reason=action.reason,
        category=action.category,
        priority=action.priority,
        team=action.team,
        status="Open",
        rule=action.rule,
        subject=subjects[action.reason],
        customer=draft.customer,
        why=action.why,
        next_action=action.next_action,
        due_at=now + timedelta(hours=REPLY_HOURS[action.priority]),
        created_at=now,
        updated_at=now,
        conversation=draft.conversation,
        events=(
            {
                "text": f"Ticket opened from chat → {action.team}, {action.priority}",
                "at": now.isoformat(),
            },
        ),
    )


class TicketRepository(Protocol):
    def save(self, draft: TicketDraft) -> Ticket: ...
    def set_contact(
        self, number: str, email: str, send_ack: bool = False
    ) -> Ticket: ...
    def list(self) -> list[Ticket]: ...
    def get(self, number: str) -> Ticket | None: ...
    def update(
        self,
        number: str,
        team: str | None,
        status: str | None,
        reply: str | None = None,
    ) -> Ticket | None: ...
    def claim_ack(self, number: str) -> bool: ...
    def record_ack(self, number: str, sent: bool, email: str) -> None: ...
    def add_event(self, number: str, message: str) -> None: ...


class InMemoryTicketRepository:
    def __init__(self) -> None:
        self._tickets: dict[str, Ticket] = {}
        self._lock = Lock()
        self._next_number = 1042

    def _prepare_ack(self, ticket: Ticket, enabled: bool) -> Ticket:
        claimed = enabled and ticket.ack_state in {"not-sent", "ready"}
        return replace(
            ticket,
            ack_state="ready" if claimed else ticket.ack_state,
            ack_requested=claimed,
        )

    def save(self, draft: TicketDraft) -> Ticket:
        with self._lock:
            existing = next(
                (t for t in self._tickets.values() if t.session_id == draft.session_id),
                None,
            )
            if existing:
                ticket = existing
                if existing.contact_email is None and draft.contact_email is not None:
                    ticket = replace(
                        existing,
                        contact_email=draft.contact_email,
                        updated_at=max(
                            datetime.now(UTC),
                            existing.updated_at + timedelta(microseconds=1),
                        ),
                    )
                if (
                    draft.action.reason in UPGRADING_REASONS
                    and existing.reason != "urgent-travel"
                    and existing.status == "Open"
                ):
                    action = draft.action
                    now = datetime.now(UTC)
                    ticket = replace(
                        existing,
                        application_ref=draft.application_ref
                        or existing.application_ref,
                        reason=action.reason,
                        category=action.category,
                        priority=action.priority,
                        team=action.team,
                        rule=action.rule,
                        why=action.why,
                        next_action=action.next_action,
                        due_at=min(
                            existing.due_at,
                            now + timedelta(hours=REPLY_HOURS[action.priority]),
                        )
                        if existing.due_at
                        else None,
                        updated_at=max(
                            now, existing.updated_at + timedelta(microseconds=1)
                        ),
                        events=(
                            *existing.events,
                            {
                                "text": f"{UPGRADING_REASONS[action.reason]} → "
                                f"{action.team}, {action.priority}",
                                "at": now.isoformat(),
                            },
                        ),
                    )

            else:
                ticket = new_ticket(draft, str(self._next_number))
                self._next_number += 1
            ticket = self._prepare_ack(ticket, draft.send_ack)
            self._tickets[ticket.number] = ticket
            return ticket

    def set_contact(self, number: str, email: str, send_ack: bool = False) -> Ticket:
        with self._lock:
            ticket = self._tickets[number]
            ticket = self._prepare_ack(
                replace(ticket, contact_email=email, updated_at=datetime.now(UTC)),
                send_ack,
            )
            now = datetime.now(UTC)
            ticket = replace(
                ticket,
                events=(
                    *ticket.events,
                    {"text": "Contact email provided", "at": now.isoformat()},
                ),
            )
            self._tickets[number] = ticket
            return ticket

    def list(self) -> list[Ticket]:
        with self._lock:
            return sorted(
                self._tickets.values(),
                key=lambda ticket: (ticket.created_at, int(ticket.number)),
                reverse=True,
            )[:200]

    def get(self, number: str) -> Ticket | None:
        with self._lock:
            return self._tickets.get(number)

    def update(
        self,
        number: str,
        team: str | None,
        status: str | None,
        reply: str | None = None,
    ) -> Ticket | None:
        with self._lock:
            ticket = self._tickets.get(number)
            if ticket is None:
                return None
            now = datetime.now(UTC)
            events = list(ticket.events)
            if team and team != ticket.team:
                events.append(
                    {
                        "text": f"Reassigned from {ticket.team} to {team}",
                        "at": now.isoformat(),
                    }
                )
            if status == "Resolved" and ticket.status != "Resolved":
                events.append(
                    {
                        "text": f"Resolved by {team or ticket.team}",
                        "at": now.isoformat(),
                    }
                )
            conversation = ticket.conversation
            if reply:
                events.append(
                    {
                        "text": f"Reply recorded by {team or ticket.team}",
                        "at": now.isoformat(),
                    }
                )
                conversation = [*conversation, {"from": "agent", "text": masked(reply)}]
                status = "Waiting on customer"
            ticket = replace(
                ticket,
                team=team or ticket.team,
                status=status or ticket.status,
                due_at=None if status else ticket.due_at,
                updated_at=now,
                next_action="None" if status == "Resolved" else ticket.next_action,
                events=tuple(events),
                conversation=conversation,
            )
            self._tickets[number] = ticket
            return ticket

    def claim_ack(self, number: str) -> bool:
        with self._lock:
            ticket = self._tickets[number]
            if ticket.ack_state not in {"not-sent", "ready"}:
                return False
            self._tickets[number] = replace(
                ticket, ack_state="sending", ack_requested=False
            )
            return True

    def add_event(self, number: str, message: str) -> None:
        with self._lock:
            ticket = self._tickets.get(number)
            if ticket is None:
                return
            now = datetime.now(UTC)
            self._tickets[number] = replace(
                ticket,
                updated_at=now,
                events=(
                    *ticket.events,
                    {"text": masked(message), "at": now.isoformat()},
                ),
            )

    def record_ack(self, number: str, sent: bool, email: str) -> None:
        with self._lock:
            ticket = self._tickets[number]
            if ticket.ack_state not in ({"sending"} if sent else {"ready", "sending"}):
                return
            now = datetime.now(UTC)
            text = (
                f"Acknowledgement email sent to {mask_email(email)}"
                if sent
                else "Acknowledgement email failed"
            )
            self._tickets[number] = replace(
                ticket,
                ack_state="sent" if sent else "failed",
                updated_at=now,
                events=(*ticket.events, {"text": text, "at": now.isoformat()}),
            )
