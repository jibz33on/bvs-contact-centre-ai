"""Open demo staff APIs. Every returned string is email-masked at the boundary."""

import logging
from functools import lru_cache
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.schemas import Team
from app.chat.templates import mask_email
from app.config import get_settings
from app.integrations.status_update import (
    StatusUpdate,
    StatusUpdateSender,
    status_update_for,
    status_update_sender,
)
from app.tickets.postgres import BoundedTicketRepository, PostgresTicketRepository
from app.tickets.repository import Ticket, TicketRepository

NOT_SENT = "Status email not sent"
NO_EMAIL = f"{NOT_SENT}: no email on file"
SWITCHED_OFF = f"{NOT_SENT}: email sending is off"


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/tickets", tags=["tickets"], dependencies=[Depends(prevent_caching)]
)
logger = logging.getLogger(__name__)


@lru_cache
def get_tickets() -> TicketRepository:
    return BoundedTicketRepository(PostgresTicketRepository())


def _enforce_limit(request: Request, limiter: SlidingWindowRateLimiter) -> None:
    retry_after = limiter.check(request.client.host if request.client else "unknown")
    if retry_after is not None:
        raise HTTPException(
            429,
            detail={
                "code": "rate_limited",
                "message": "Too many requests. Please wait a moment.",
            },
            headers={"Retry-After": str(max(1, round(retry_after)))},
        )


@lru_cache
def get_read_limiter() -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(limit=120, window_seconds=60)


@lru_cache
def get_write_limiter() -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(limit=10, window_seconds=60)


def limit_reads(
    request: Request,
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_read_limiter)],
) -> None:
    _enforce_limit(request, limiter)


def limit_writes(
    request: Request,
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_write_limiter)],
) -> None:
    _enforce_limit(request, limiter)


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team: Team | None = None
    status: Literal["Resolved"] | None = None
    reply: str | None = Field(default=None, min_length=1, max_length=5000)

    @model_validator(mode="after")
    def has_update(self):
        if (
            sum(value is not None for value in (self.team, self.status, self.reply))
            != 1
        ):
            raise ValueError("Choose one ticket update")
        return self


def record_status_outcome(
    tickets: TicketRepository, message: StatusUpdate, sent: bool
) -> None:
    text = f"Status email sent to {mask_email(message.email)}" if sent else NOT_SENT
    tickets.add_event(message.ticket_number, text)


@lru_cache
def get_status_sender() -> StatusUpdateSender | None:
    return status_update_sender(
        get_settings(),
        lambda message, sent: record_status_outcome(get_tickets(), message, sent),
    )


Repository = Annotated[TicketRepository, Depends(get_tickets)]
StatusSender = Annotated[StatusUpdateSender | None, Depends(get_status_sender)]


def unavailable() -> HTTPException:
    logger.warning("ticket persistence failed reason=unavailable")
    return HTTPException(503, "Tickets are temporarily unavailable")


@router.get("", dependencies=[Depends(limit_reads)])
def list_tickets(repository: Repository) -> list[dict[str, Any]]:
    try:
        return [ticket.view() for ticket in repository.list()]
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None


@router.get("/{number}", dependencies=[Depends(limit_reads)])
def get_ticket(number: str, repository: Repository) -> dict[str, Any]:
    try:
        ticket = repository.get(number)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket.view()


@router.patch("/{number}", dependencies=[Depends(limit_writes)])
def update_ticket(
    number: str, body: TicketUpdate, repository: Repository, status_sender: StatusSender
) -> dict[str, Any]:
    try:
        before = repository.get(number) if body.status == "Resolved" else None
        ticket = repository.update(number, body.team, body.status, body.reply)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    if before is not None and before.status != "Resolved":
        ticket = _tell_customer(ticket, repository, status_sender)
    return ticket.view()


def _tell_customer(
    ticket: Ticket, repository: TicketRepository, sender: StatusUpdateSender | None
) -> Ticket:
    """Queue the resolved email, or say on the timeline why none was sent. The
    ticket stays resolved either way: email is a courtesy, not part of the action."""
    message = status_update_for(ticket)
    if message is not None and sender is not None:
        sender.submit(message)  # the outcome reaches the timeline when n8n answers
        return ticket
    try:
        repository.add_event(
            ticket.number, NO_EMAIL if message is None else SWITCHED_OFF
        )
        return repository.get(ticket.number) or ticket
    except Exception:  # noqa: BLE001 - the resolve is saved; only the note is lost
        logger.warning("status email event failed reason=database")
        return ticket
