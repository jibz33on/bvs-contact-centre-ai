"""Open demo staff APIs. Every returned string is email-masked at the boundary."""

import logging
from functools import lru_cache
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.chat.schemas import Team
from app.tickets.postgres import BoundedTicketRepository, PostgresTicketRepository
from app.tickets.repository import TicketRepository


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/tickets", tags=["tickets"], dependencies=[Depends(prevent_caching)]
)
logger = logging.getLogger(__name__)


@lru_cache
def get_tickets() -> TicketRepository:
    return BoundedTicketRepository(PostgresTicketRepository())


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


Repository = Annotated[TicketRepository, Depends(get_tickets)]


def unavailable() -> HTTPException:
    logger.warning("ticket persistence failed reason=unavailable")
    return HTTPException(503, "Tickets are temporarily unavailable")


@router.get("")
def list_tickets(repository: Repository) -> list[dict[str, Any]]:
    try:
        return [ticket.view() for ticket in repository.list()]
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None


@router.get("/{number}")
def get_ticket(number: str, repository: Repository) -> dict[str, Any]:
    try:
        ticket = repository.get(number)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket.view()


@router.patch("/{number}")
def update_ticket(
    number: str, body: TicketUpdate, repository: Repository
) -> dict[str, Any]:
    try:
        ticket = repository.update(number, body.team, body.status, body.reply)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket.view()
