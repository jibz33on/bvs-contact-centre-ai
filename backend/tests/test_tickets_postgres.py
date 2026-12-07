"""PostgreSQL transaction tests, enabled only for the disposable local test database."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from app.chat.schemas import EscalateAction
from app.tickets.postgres import BoundedTicketRepository, PostgresTicketRepository
from app.tickets.repository import TicketDraft

pytestmark = pytest.mark.integration
SCHEMA = Path(__file__).parents[1] / "app/cases/schema.sql"


@pytest.fixture
def engine():
    port = os.environ.get("TICKET_TEST_PORT")
    if not port:
        pytest.skip("Requires the disposable local PostgreSQL container")
    engine = create_engine(
        f"postgresql+psycopg://postgres@127.0.0.1:{int(port)}/postgres",
        hide_parameters=True,
    )
    with engine.begin() as connection:
        connection.exec_driver_sql(SCHEMA.read_text())
    yield engine
    engine.dispose()


def draft(**overrides):
    return TicketDraft(
        session_id=str(uuid4()),
        customer="Synthetic Visitor",
        application_ref=None,
        contact_email="test@example.test",
        conversation=[{"from": "customer", "text": "test@example.test"}],
        action=EscalateAction(
            reason="human",
            category="General",
            priority="Medium",
            team="Front desk",
            rule="Customer requested staff",
            why="Customer requested staff",
            next_action="Reply in the chat",
        ),
        **overrides,
    )


def test_migration_preserves_tickets_and_aligns_sequence_above_existing_numbers(engine):
    repo = PostgresTicketRepository(lambda: engine)
    ticket = repo.save(draft())
    historical_number = str(int(ticket.number) + 500)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE tickets SET number = :number WHERE id = :id"),
            {"number": historical_number, "id": ticket.id},
        )
        connection.exec_driver_sql(SCHEMA.read_text())
        connection.exec_driver_sql(SCHEMA.read_text())
    assert repo.get(historical_number) is not None
    assert int(repo.save(draft()).number) > int(historical_number)


def test_concurrent_same_chat_creates_one_row_and_one_opening_event(engine):
    repo = PostgresTicketRepository(lambda: engine)
    request = draft(send_ack=True)
    with ThreadPoolExecutor(max_workers=4) as workers:
        tickets = list(workers.map(lambda _: repo.save(request), range(4)))
    assert len({ticket.number for ticket in tickets}) == 1
    with ThreadPoolExecutor(max_workers=4) as workers:
        assert (
            sum(workers.map(lambda _: repo.claim_ack(tickets[0].number), range(4))) == 1
        )
    stored = repo.get(tickets[0].number)
    assert len(stored.events) == 1
    assert "test@example.test" not in str(stored.view())


def test_contact_staff_actions_and_ack_history_survive_repository_recreation(engine):
    repo = PostgresTicketRepository(lambda: engine)
    number = repo.save(draft()).number
    assert repo.set_contact(number, "later@example.test", send_ack=True).ack_requested
    assert repo.claim_ack(number)
    repo.record_ack(number, False, "later@example.test")
    repo.record_ack(number, True, "later@example.test")
    other_computer = PostgresTicketRepository(lambda: engine)
    ticket = other_computer.update(number, "Finance", None)
    assert ticket.team == "Finance"
    assert ticket.contact_email == "later@example.test"
    ticket = other_computer.update(number, None, "Resolved")
    assert ticket.status == "Resolved" and ticket.due_at is None
    assert [event["text"] for event in ticket.events].count(
        "Acknowledgement email failed"
    ) == 1
    assert not any("email sent" in event["text"] for event in ticket.events)
    assert "later@example.test" not in str(ticket.view())


def test_successful_acknowledgement_is_masked_in_database_history(engine):
    repo = PostgresTicketRepository(lambda: engine)
    ticket = repo.save(draft(send_ack=True))
    assert repo.claim_ack(ticket.number)
    repo.record_ack(ticket.number, True, "test@example.test")
    assert any(
        event["text"] == "Acknowledgement email sent to t•••@example.test"
        for event in repo.get(ticket.number).events
    )


def test_timeout_rolls_back_late_write(engine):
    done = Event()

    class Slow(PostgresTicketRepository):
        def _event(self, connection, ticket_id, message, key=None):
            connection.execute(text("SELECT pg_sleep(0.15)"))
            return super()._event(connection, ticket_id, message, key)

        def save(self, request):
            try:
                return super().save(request)
            finally:
                done.set()

    repo = BoundedTicketRepository(Slow(lambda: engine), timeout=0.03)
    request = draft(send_ack=True)
    with pytest.raises(TimeoutError):
        repo.save(request)
    assert done.wait(3)
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM tickets WHERE chat_session_id = :id"),
                {"id": request.session_id},
            ).scalar_one()
            == 0
        )


def test_commit_timeout_does_not_send_and_explicit_retry_recovers_ticket(engine):
    import time

    from sqlalchemy import event

    from tests.test_tickets import Sender, chat

    finished = Event()

    class Observed(PostgresTicketRepository):
        def save(self, request):
            try:
                return super().save(request)
            finally:
                finished.set()

    def slow_commit(connection):
        time.sleep(0.4)

    event.listen(engine, "commit", slow_commit)
    sender = Sender()
    repository = BoundedTicketRepository(Observed(lambda: engine), timeout=0.15)
    send = chat(repository, sender, known_email=False)
    try:
        send("Aisha Khan, I don't have my reference")
        send("Residence visa, last month, I need an update")
        response = send("test@example.test")
        assert not response.actions and not sender.messages
        assert finished.wait(3)
    finally:
        event.remove(engine, "commit", slow_commit)
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT number, acknowledgement_state FROM tickets WHERE chat_session_id = :id"
            ),
            {"id": str(response.session_id)},
        ).one()
    assert row.acknowledgement_state == "ready"
    # The committed number is recovered, and only the confirmed retry schedules email.
    recovered = send("test@example.test")
    assert recovered.actions[0].ticket_number == row.number
    assert len(sender.messages) == 1
    assert sender.messages[0].ticket_number == row.number


def test_handoff_retry_preserves_staff_reassignment_and_resolution(engine):
    repo = PostgresTicketRepository(lambda: engine)
    request = draft()
    ticket = repo.save(request)
    repo.update(ticket.number, "Finance", None)
    retried = repo.save(request)
    assert retried.number == ticket.number and retried.team == "Finance"
    repo.update(ticket.number, None, "Resolved")
    retried = repo.save(request)
    assert retried.status == "Resolved" and retried.due_at is None
    assert (
        len(
            [
                event
                for event in retried.events
                if event["text"].startswith("Ticket opened")
            ]
        )
        == 1
    )


def test_overlapping_transactions_keep_revisions_monotonic(engine):
    from contextlib import contextmanager

    started, release = Event(), Event()
    repo = PostgresTicketRepository(lambda: engine)
    number = repo.save(draft()).number

    class EarlierTransaction(PostgresTicketRepository):
        @contextmanager
        def _transaction(self):
            with super()._transaction() as connection:
                started.set()
                assert release.wait(3)
                yield connection

    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(
            EarlierTransaction(lambda: engine).set_contact, number, "later@example.test"
        )
        try:
            assert started.wait(3)
            reassigned = repo.update(number, "Finance", None)
        finally:
            release.set()
        later = pending.result(timeout=3)
    assert later.updated_at > reassigned.updated_at
    assert later.team == "Finance"


def test_status_email_note_is_masked_and_bumps_revision(engine):
    repo = PostgresTicketRepository(lambda: engine)
    ticket = repo.save(draft())
    repo.add_event(ticket.number, "Status email sent to t•••@example.test")
    repo.add_event("999999", "ignored for an unknown ticket")
    saved = repo.get(ticket.number)
    assert saved.events[-1]["text"] == "Status email sent to t•••@example.test"
    assert saved.updated_at > ticket.updated_at
