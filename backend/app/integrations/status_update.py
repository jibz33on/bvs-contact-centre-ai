"""The "your ticket is resolved" email: what the n8n status workflow receives.

All fields are strings ("" when unknown) so the workflow never meets a null. The
staff message is the last staff reply, already email-masked when it was saved, with
card-like numbers masked again here before it leaves the system.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from app.chat.edge_cases import redact_sensitive_numbers
from app.config import Settings
from app.integrations.acknowledgement import webhook_sender
from app.tickets.repository import Ticket, masked

UNKNOWN_CUSTOMER = "Website visitor"
NEUTRAL_GREETING = "there"


@dataclass(frozen=True)
class StatusUpdate:
    email: str = field(repr=False)
    first_name: str = field(repr=False)
    ticket_number: str
    subject: str
    application_ref: str
    team: str
    staff_message: str = field(repr=False)


class StatusUpdateSender(Protocol):
    def submit(self, message: StatusUpdate) -> None: ...


def _first_name(customer: str) -> str:
    words = customer.split()
    if not words or customer == UNKNOWN_CUSTOMER:
        return NEUTRAL_GREETING
    return words[0]


def _last_staff_reply(ticket: Ticket) -> str:
    replies = [m["text"] for m in ticket.conversation if m.get("from") == "agent"]
    return redact_sensitive_numbers(masked(replies[-1])) if replies else ""


def status_update_for(ticket: Ticket) -> StatusUpdate | None:
    """None when the customer gave no email: there is nobody to tell."""
    if not ticket.contact_email:
        return None
    return StatusUpdate(
        email=ticket.contact_email,
        first_name=_first_name(ticket.customer),
        ticket_number=ticket.number,
        subject=masked(ticket.subject),
        application_ref=ticket.application_ref or "",
        team=ticket.team,
        staff_message=_last_staff_reply(ticket),
    )


def status_update_sender(
    settings: Settings,
    on_result: Callable[[StatusUpdate, bool], None] | None = None,
) -> StatusUpdateSender | None:
    return webhook_sender(
        settings.n8n_status_webhook_url, settings, "status email", on_result
    )
