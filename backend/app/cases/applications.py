"""Immutable application data and the in-memory repository used by the demo."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from threading import Lock
from typing import Protocol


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


APPLICATIONS = (
    Application(
        ref="BVS-10234",
        name="Aisha Khan",
        service="Residence visa",
        status="In review",
        step=2,
        blocker="passport copy",
        email="a•••@example.com",
        phone="+971 5• ••• ••12",
        days_open=14,
        previous_contacts=2,
    ),
    Application(
        ref="BVS-10102",
        name="Omar Haddad",
        service="Visit visa",
        status="Approved",
        step=3,
        email="o•••@example.com",
        phone="+971 5• ••• ••48",
        previous_contacts=1,
    ),
    Application(
        ref="BVS-10198",
        name="Rahul Menon",
        service="Degree attestation",
        status="Appointment booked",
        step=1,
        appointment="Tue 8 Dec, 10:00",
        email="r•••@example.com",
        phone="+971 5• ••• ••07",
        previous_contacts=3,
    ),
    Application(
        ref="BVS-10177",
        name="Maria Santos",
        service="Document attestation",
        status="Documents required",
        step=1,
        blocker="valid passport",
        email="m•••@example.com",
        phone="+971 5• ••• ••90",
        previous_contacts=1,
    ),
    Application(
        ref="BVS-10311",
        name="Yusuf Rahman",
        service="Visit visa",
        status="Awaiting embassy decision",
        step=2,
        travel_date="Sat 5 Dec",
        email="y•••@example.com",
        phone="+971 5• ••• ••33",
        previous_contacts=0,
    ),
    Application(
        ref="BVS-10155",
        name="Li Wei",
        service="Visit visa",
        status="In review",
        step=2,
        email="l•••@example.com",
        phone="+971 5• ••• ••61",
        previous_contacts=2,
    ),
    Application(
        ref="BVS-10090",
        name="Fatima Noor",
        service="Emirates ID renewal",
        status="Biometrics booked",
        step=1,
        email="f•••@example.com",
        phone="+971 5• ••• ••25",
        previous_contacts=1,
    ),
    Application(
        ref="BVS-10031",
        name="Sara Ali",
        service="Residence visa",
        status="Refund pending",
        step=3,
        email="s•••@example.com",
        phone="+971 5• ••• ••74",
        previous_contacts=4,
    ),
)


class ApplicationRepository(Protocol):
    def find(self, ref: str) -> Application | None: ...
    def update_appointment(self, ref: str, slot: str) -> Application: ...


class InMemoryApplicationRepository:
    def __init__(self, applications: Iterable[Application] = APPLICATIONS) -> None:
        self._applications = {app.ref: app for app in applications}
        self._lock = Lock()

    def find(self, ref: str) -> Application | None:
        with self._lock:
            return self._applications.get(ref)

    def update_appointment(self, ref: str, slot: str) -> Application:
        with self._lock:
            updated = replace(self._applications[ref], appointment=slot)
            self._applications[ref] = updated
            return updated
