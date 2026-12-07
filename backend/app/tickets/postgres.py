"""Atomic ticket writes with an approximately two-second caller deadline."""

import json
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict
from threading import BoundedSemaphore
from typing import Any, TypeVar
from uuid import uuid4

from sqlalchemy import Engine, text

from app.chat.templates import mask_email
from app.integrations.db import get_engine
from app.tickets.repository import (
    UPGRADING_REASONS,
    Ticket,
    TicketDraft,
    TicketRepository,
    masked,
    new_ticket,
)

DEADLINE: ContextVar[float] = ContextVar("ticket_deadline", default=float("inf"))
T = TypeVar("T")

_SELECT = """SELECT t.*, COALESCE((
    SELECT jsonb_agg(jsonb_build_object('text', e.text, 'at', e.created_at)
                     ORDER BY e.created_at, e.id)
    FROM ticket_events e WHERE e.ticket_id = t.id
), '[]'::jsonb) AS events FROM tickets t"""


def _record(row: Any, claimed: bool = False) -> Ticket:
    return Ticket(
        id=str(row["id"]),
        number=row["number"],
        session_id=str(row["chat_session_id"]) if row["chat_session_id"] else None,
        application_ref=row["application_ref"],
        contact_email=row["contact_email"],
        reason=row["reason"],
        category=row["category"],
        priority=row["priority"],
        team=row["team"],
        status=row["status"],
        rule=row["rule"],
        subject=row["subject"],
        customer=row["customer_name"],
        why=row["why"],
        next_action=row["next_action"],
        due_at=row["due_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        conversation=row["conversation"],
        events=tuple(row["events"]),
        ack_state=row["acknowledgement_state"],
        ack_requested=claimed,
    )


class PostgresTicketRepository:
    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine

    @contextmanager
    def _transaction(self) -> Iterator[Any]:
        with self._engine().begin() as connection:
            if time.monotonic() >= DEADLINE.get():
                raise TimeoutError("Ticket deadline expired")
            connection.execute(
                text(
                    "SELECT set_config('statement_timeout', '1200', true), set_config('lock_timeout', '300', true)"
                )
            )
            yield connection
            # A caller that timed out must not initiate a late commit.
            if time.monotonic() >= DEADLINE.get():
                raise TimeoutError("Ticket deadline expired")

    def _get(
        self, connection: Any, number: str, claimed: bool = False
    ) -> Ticket | None:
        row = (
            connection.execute(
                text(_SELECT + " WHERE t.number = :number"), {"number": number}
            )
            .mappings()
            .one_or_none()
        )
        return _record(row, claimed) if row else None

    def _event(
        self, connection: Any, ticket_id: str, message: str, key: str | None = None
    ) -> None:
        connection.execute(
            text("""INSERT INTO ticket_events (id, ticket_id, text, event_key)
            VALUES (:id, :ticket_id, :message, :key)
            ON CONFLICT (ticket_id, event_key) DO NOTHING"""),
            {
                "id": uuid4(),
                "ticket_id": ticket_id,
                "message": masked(message),
                "key": key,
            },
        )

    def _prepare_ack(self, connection: Any, number: str, enabled: bool) -> bool:
        if not enabled:
            return False
        return (
            connection.execute(
                text("""UPDATE tickets SET acknowledgement_state = 'ready'
            WHERE number = :number AND acknowledgement_state IN ('not-sent', 'ready')
            RETURNING number"""),
                {"number": number},
            ).scalar_one_or_none()
            is not None
        )

    def save(self, draft: TicketDraft) -> Ticket:
        ticket = new_ticket(draft, "0")
        params = asdict(ticket)
        params["conversation"] = json.dumps(ticket.conversation)
        with self._transaction() as connection:
            number = connection.execute(
                text("""INSERT INTO tickets (
                id, number, chat_session_id, application_ref, contact_email, reason, category,
                priority, team, status, rule, subject, customer_name, why, next_action,
                due_at, created_at, updated_at, conversation
            ) VALUES (
                :id, nextval('ticket_number_seq')::text, :session_id, :application_ref,
                :contact_email, :reason, :category, :priority, :team, :status, :rule,
                :subject, :customer, :why, :next_action, :due_at, :created_at, :updated_at,
                CAST(:conversation AS jsonb)
            ) ON CONFLICT (chat_session_id) DO UPDATE SET
                contact_email = COALESCE(tickets.contact_email, EXCLUDED.contact_email),
                updated_at = CASE WHEN tickets.contact_email IS NULL AND EXCLUDED.contact_email IS NOT NULL
                    THEN GREATEST(tickets.updated_at + INTERVAL '1 microsecond', clock_timestamp())
                    ELSE tickets.updated_at END
            RETURNING number"""),
                params,
            ).scalar_one()
            stored_id = connection.execute(
                text("SELECT id FROM tickets WHERE number = :number"),
                {"number": number},
            ).scalar_one()
            self._event(connection, stored_id, ticket.events[0]["text"], "opened")
            upgraded = connection.execute(
                text("""UPDATE tickets SET reason = :reason,
                application_ref = COALESCE(:application_ref, application_ref),
                category = :category, priority = :priority, team = :team,
                rule = :rule, why = :why, next_action = :next_action,
                due_at = LEAST(due_at, :due_at),
                updated_at = GREATEST(updated_at + INTERVAL '1 microsecond', clock_timestamp())
                WHERE number = :number AND :reason IN ('urgent-travel', 'document-check')
                AND reason <> 'urgent-travel' AND status = 'Open' RETURNING id"""),
                {**params, "number": number},
            ).scalar_one_or_none()
            if upgraded:
                self._event(
                    connection,
                    stored_id,
                    f"{UPGRADING_REASONS[ticket.reason]} → {ticket.team}, "
                    f"{ticket.priority}",
                    "urgent-upgrade" if ticket.reason == "urgent-travel" else None,
                )

            claimed = self._prepare_ack(connection, number, draft.send_ack)
            return self._get(connection, number, claimed)

    def set_contact(self, number: str, email: str, send_ack: bool = False) -> Ticket:
        with self._transaction() as connection:
            ticket_id = connection.execute(
                text("""UPDATE tickets SET contact_email = :email,
                updated_at = GREATEST(updated_at + INTERVAL '1 microsecond', clock_timestamp()) WHERE number = :number RETURNING id"""),
                {"number": number, "email": email},
            ).scalar_one()
            self._event(connection, ticket_id, "Contact email provided")
            claimed = self._prepare_ack(connection, number, send_ack)
            return self._get(connection, number, claimed)

    def list(self) -> list[Ticket]:
        with self._transaction() as connection:
            rows = (
                connection.execute(
                    text(
                        _SELECT + " ORDER BY t.created_at DESC, t.number DESC LIMIT 200"
                    )
                )
                .mappings()
                .all()
            )
            return [_record(row) for row in rows]

    def get(self, number: str) -> Ticket | None:
        with self._transaction() as connection:
            return self._get(connection, number)

    def update(
        self,
        number: str,
        team: str | None,
        status: str | None,
        reply: str | None = None,
    ) -> Ticket | None:
        with self._transaction() as connection:
            row = (
                connection.execute(
                    text("SELECT * FROM tickets WHERE number = :number FOR UPDATE"),
                    {"number": number},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            target_team = team or row["team"]
            if team and team != row["team"]:
                self._event(
                    connection, row["id"], f"Reassigned from {row['team']} to {team}"
                )
            if status == "Resolved" and row["status"] != "Resolved":
                self._event(connection, row["id"], f"Resolved by {target_team}")
            conversation = row["conversation"]
            next_action = "None" if status == "Resolved" else row["next_action"]
            if reply:
                self._event(connection, row["id"], f"Reply recorded by {target_team}")
                conversation = [*conversation, {"from": "agent", "text": masked(reply)}]
                status = "Waiting on customer"
                next_action = "Respond to the staff reply"
            connection.execute(
                text("""UPDATE tickets SET team = :team, status = :status,
                due_at = :due_at, next_action = :next_action, conversation = CAST(:conversation AS jsonb),
                updated_at = GREATEST(updated_at + INTERVAL '1 microsecond', clock_timestamp()) WHERE number = :number"""),
                {
                    "team": target_team,
                    "status": status or row["status"],
                    "number": number,
                    "due_at": None if status else row["due_at"],
                    "next_action": next_action,
                    "conversation": json.dumps(conversation),
                },
            )
            return self._get(connection, number)

    def claim_ack(self, number: str) -> bool:
        with self._transaction() as connection:
            return (
                connection.execute(
                    text("""UPDATE tickets SET acknowledgement_state = 'sending'
                WHERE number = :number AND acknowledgement_state IN ('not-sent', 'ready')
                RETURNING number"""),
                    {"number": number},
                ).scalar_one_or_none()
                is not None
            )

    def add_event(self, number: str, message: str) -> None:
        with self._transaction() as connection:
            ticket_id = connection.execute(
                text("""UPDATE tickets SET
                updated_at = GREATEST(updated_at + INTERVAL '1 microsecond', clock_timestamp())
                WHERE number = :number RETURNING id"""),
                {"number": number},
            ).scalar_one_or_none()
            if ticket_id:
                self._event(connection, ticket_id, message)

    def record_ack(self, number: str, sent: bool, email: str) -> None:
        with self._transaction() as connection:
            ticket_id = connection.execute(
                text("""UPDATE tickets SET acknowledgement_state = :state,
                updated_at = GREATEST(updated_at + INTERVAL '1 microsecond', clock_timestamp()) WHERE number = :number AND (acknowledgement_state = 'sending'
                OR (:failed AND acknowledgement_state = 'ready')) RETURNING id"""),
                {
                    "state": "sent" if sent else "failed",
                    "number": number,
                    "failed": not sent,
                },
            ).scalar_one_or_none()
            if ticket_id:
                message = (
                    f"Acknowledgement email sent to {mask_email(email)}"
                    if sent
                    else "Acknowledgement email failed"
                )
                self._event(connection, ticket_id, message, "acknowledgement")


class BoundedTicketRepository:
    """Wait at most two seconds; admit no backlog when all database workers are busy.

    Slow connection setup can outlive a caller. The transaction checks its deadline
    before writing and before commit, and the small worker limit bounds resource use.
    """

    def __init__(self, repository: TicketRepository, timeout: float = 2.0) -> None:
        self._repository = repository
        self._timeout = timeout
        self._slots = BoundedSemaphore(4)
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tickets")

    def _call(self, operation: Callable[..., T], *args: Any) -> T:
        if not self._slots.acquire(blocking=False):
            raise TimeoutError("Ticket database busy")
        deadline = time.monotonic() + self._timeout

        def run() -> T:
            token = DEADLINE.set(deadline)
            try:
                return operation(*args)
            finally:
                DEADLINE.reset(token)
                self._slots.release()

        try:
            future = self._executor.submit(run)
        except Exception:
            self._slots.release()
            raise
        try:
            return future.result(timeout=self._timeout)
        except FutureTimeout:
            raise TimeoutError("Ticket database deadline expired") from None

    def save(self, draft: TicketDraft) -> Ticket:
        return self._call(self._repository.save, draft)

    def set_contact(self, number: str, email: str, send_ack: bool = False) -> Ticket:
        return self._call(self._repository.set_contact, number, email, send_ack)

    def list(self) -> list[Ticket]:
        return self._call(self._repository.list)

    def get(self, number: str) -> Ticket | None:
        return self._call(self._repository.get, number)

    def update(
        self,
        number: str,
        team: str | None,
        status: str | None,
        reply: str | None = None,
    ) -> Ticket | None:
        return self._call(self._repository.update, number, team, status, reply)

    def claim_ack(self, number: str) -> bool:
        return self._call(self._repository.claim_ack, number)

    def record_ack(self, number: str, sent: bool, email: str) -> None:
        self._call(self._repository.record_ack, number, sent, email)

    def add_event(self, number: str, message: str) -> None:
        self._call(self._repository.add_event, number, message)
