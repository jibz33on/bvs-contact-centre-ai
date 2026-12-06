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
    # Document types whose newest upload is with our team: saved but not checked, or a
    # problem staff are reviewing. A good one clears the blocker instead; one that is
    # expired, unreadable or still waiting for its back page is still missing.
    documents_received: tuple[str, ...] = ()
