"""Application record returned by the case repositories."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Application:
    ref: str
    name: str
    service: str
    status: str
    step: int
    email: str
    phone: str
    previous_contacts: int
    blocker: str | None = None
    appointment: str | None = None
    travel_date: str | None = None
    days_open: int | None = None
    # Document types the customer sent that are saved but not yet checked.
    documents_received: tuple[str, ...] = ()
