"""Application records and an in-memory repository for tests and offline use."""

from collections.abc import Iterable
from dataclasses import replace
from threading import Lock
from typing import Protocol

from app.cases.application import Application
from app.cases.demo_data import DEMO_APPLICATIONS as APPLICATIONS


class ApplicationRepository(Protocol):
    @property
    def email_lookup_enabled(self) -> bool: ...

    def find_by_name_and_email(
        self, name: str, email: str
    ) -> tuple[Application, ...]: ...

    def find(self, ref: str) -> Application | None: ...
    def update_appointment(self, ref: str, slot: str) -> Application: ...


class InMemoryApplicationRepository:
    def __init__(self, applications: Iterable[Application] = APPLICATIONS) -> None:
        self._applications = {app.ref: app for app in applications}
        self._lock = Lock()
        self._email_lookup_enabled = any(
            "•••" not in app.email for app in self._applications.values()
        )

    @property
    def email_lookup_enabled(self) -> bool:
        return self._email_lookup_enabled

    def find_by_name_and_email(self, name: str, email: str) -> tuple[Application, ...]:
        normalized_name = " ".join(name.lower().split())
        with self._lock:
            return tuple(
                app
                for app in self._applications.values()
                if app.email.lower() == email.lower()
                and " ".join(app.name.lower().split()) == normalized_name
            )

    def find(self, ref: str) -> Application | None:
        with self._lock:
            return self._applications.get(ref)

    def update_appointment(self, ref: str, slot: str) -> Application:
        with self._lock:
            updated = replace(self._applications[ref], appointment=slot)
            self._applications[ref] = updated
            return updated
