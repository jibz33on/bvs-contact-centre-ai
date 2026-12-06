"""PostgreSQL case storage with an offline demo fallback."""

import logging
from collections.abc import Callable, Mapping
from typing import Any, ParamSpec, TypeVar

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import Engine, text
from sqlalchemy.exc import (
    InterfaceError,
    OperationalError,
    ProgrammingError,
    SQLAlchemyError,
    TimeoutError,
)

from app.cases.applications import Application, InMemoryApplicationRepository
from app.cases.names import names_match
from app.integrations.db import DatabaseConfigError, get_engine

logger = logging.getLogger(__name__)
P = ParamSpec("P")
T = TypeVar("T")

_SELECT = """
    SELECT a.ref, c.full_name AS name, a.service, a.status, a.step, c.email,
           c.phone, a.previous_contacts, a.blocker, a.appointment, a.travel_date,
           a.days_open,
           ARRAY(
               SELECT latest.type FROM (
                   SELECT DISTINCT ON (d.type) d.type, d.check_status
                   FROM documents AS d
                   WHERE d.application_ref = a.ref
                   ORDER BY d.type, d.created_at DESC
               ) AS latest
               WHERE latest.check_status IN ('received', 'problem')
           ) AS documents_received
    FROM applications AS a
    JOIN customers AS c ON c.id = a.customer_id
"""


def _application(row: Mapping[str, Any]) -> Application:
    return Application(
        **{**row, "documents_received": tuple(row["documents_received"] or ())}
    )


class PostgresApplicationRepository:
    email_lookup_enabled = True

    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine
        self._offline = InMemoryApplicationRepository()

    def _with_fallback(
        self,
        operation: Callable[P, T],
        fallback: Callable[P, T],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> T:
        try:
            return operation(*args, **kwargs)
        except ProgrammingError as exc:
            # A deployment may start before the schema is installed.
            if getattr(exc.orig, "sqlstate", None) != "42P01":
                raise RuntimeError("Application database query failed") from None
        except (
            OperationalError,
            InterfaceError,
            TimeoutError,
            BotoCoreError,
            ClientError,
            DatabaseConfigError,
        ):
            pass
        except SQLAlchemyError:
            raise RuntimeError("Application database query failed") from None
        logger.warning("Application database unavailable")
        return fallback(*args, **kwargs)

    def find(self, ref: str) -> Application | None:
        return self._with_fallback(self._find, self._offline.find, ref)

    def _find(self, ref: str) -> Application | None:
        with self._engine().connect() as connection:
            row = (
                connection.execute(text(_SELECT + " WHERE a.ref = :ref"), {"ref": ref})
                .mappings()
                .one_or_none()
            )
            return _application(row) if row is not None else None

    def find_by_name_and_email(self, name: str, email: str) -> tuple[Application, ...]:
        return self._with_fallback(
            self._find_by_name_and_email,
            self._offline.find_by_name_and_email,
            name,
            email,
        )

    def _find_by_name_and_email(self, name: str, email: str) -> tuple[Application, ...]:
        # The exact email narrows it to one customer; the name check (which forgives a
        # one-letter first-name slip) runs here rather than in SQL.
        query = _SELECT + " WHERE lower(c.email) = :email ORDER BY a.ref"
        with self._engine().connect() as connection:
            rows = connection.execute(text(query), {"email": email.lower()}).mappings()
            return tuple(
                application
                for application in (_application(row) for row in rows)
                if names_match(name, application.name)
            )

    def clear_blocker(self, ref: str) -> Application:
        return self._with_fallback(
            self._clear_blocker, self._offline.clear_blocker, ref
        )

    def _clear_blocker(self, ref: str) -> Application:
        query = """
            WITH updated AS (
                UPDATE applications
                SET blocker = NULL,
                    status = CASE WHEN status = 'Documents required'
                                  THEN 'In review' ELSE status END
                WHERE ref = :ref RETURNING *
            )
        """ + _SELECT.replace("FROM applications AS a", "FROM updated AS a")
        with self._engine().begin() as connection:
            row = connection.execute(text(query), {"ref": ref}).mappings().one_or_none()
            if row is None:
                raise KeyError("Application unavailable")
            return _application(row)

    def update_appointment(self, ref: str, slot: str) -> Application:
        return self._with_fallback(
            self._update_appointment, self._offline.update_appointment, ref, slot
        )

    def _update_appointment(self, ref: str, slot: str) -> Application:
        query = """
            WITH updated AS (
                UPDATE applications SET appointment = :slot WHERE ref = :ref RETURNING *
            )
        """ + _SELECT.replace("FROM applications AS a", "FROM updated AS a")
        with self._engine().begin() as connection:
            row = (
                connection.execute(text(query), {"ref": ref, "slot": slot})
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise KeyError("Application unavailable")
            return _application(row)
