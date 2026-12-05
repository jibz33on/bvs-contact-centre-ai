"""Open demo staff APIs. Every returned string is email-masked at the boundary."""

import logging
from functools import lru_cache
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.chat.rate_limit import SlidingWindowRateLimiter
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


Repository = Annotated[TicketRepository, Depends(get_tickets)]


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
    number: str, body: TicketUpdate, repository: Repository
) -> dict[str, Any]:
    try:
        ticket = repository.update(number, body.team, body.status, body.reply)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise unavailable() from None
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket.view()
