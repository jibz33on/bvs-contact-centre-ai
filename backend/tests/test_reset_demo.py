"""Exercise the reset against a disposable local PostgreSQL instance."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.cases.reset_demo import ACTIVITY_TABLES, ActivityDependencyError, reset_demo
from app.cases.seed import seed_demo

pytestmark = pytest.mark.integration
INBOX = "demo@example.test"
ID = "00000000-0000-4000-8000-000000000003"


@pytest.fixture
def engine():
    port = os.environ.get("TICKET_TEST_PORT")
    if not port:
        pytest.skip("Requires a disposable local PostgreSQL instance")
    url = f"postgresql+psycopg://postgres@127.0.0.1:{int(port)}/postgres"
    admin = create_engine(url)
    schema = f"reset_test_{uuid4().hex}"
    with admin.begin() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    isolated = create_engine(
        url, connect_args={"options": f"-csearch_path={schema}"}, hide_parameters=True
    )
    try:
        seed_demo(isolated, INBOX)
        assert counts(isolated) == (0, 0, 0, 0)
        with isolated.begin() as connection:
            connection.exec_driver_sql("""
                UPDATE applications SET blocker = NULL WHERE ref = 'BVS-10234';
                INSERT INTO tickets (
                    id, number, application_ref, reason, category, priority, team,
                    status, rule, customer_name, conversation
                ) VALUES (
                    '00000000-0000-4000-8000-000000000001', '1042', 'BVS-10234',
                    'test', 'test', 'Medium', 'Front desk', 'open', 'test',
                    'synthetic customer marker', '["synthetic conversation marker"]'
                );
                INSERT INTO ticket_events (id, ticket_id, text)
                VALUES ('00000000-0000-4000-8000-000000000002',
                        '00000000-0000-4000-8000-000000000001', 'test');
                INSERT INTO documents (id, application_ref, ticket_id, type, s3_key,
                                       check_status, extracted_fields)
                VALUES ('00000000-0000-4000-8000-000000000003', 'BVS-10234',
                        '00000000-0000-4000-8000-000000000001', 'passport',
                        'synthetic storage marker', 'good',
                        '{"test":"synthetic fields marker"}');
                INSERT INTO chat_requests (session_id, topic)
                VALUES ('00000000-0000-4000-8000-000000000004', 'upload');
            """)
        yield isolated
    finally:
        isolated.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()


def counts(engine):
    with engine.connect() as connection:
        return tuple(
            connection.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one()
            for table in ACTIVITY_TABLES
        )


def case_state(engine):
    with engine.connect() as connection:
        customers = connection.exec_driver_sql(
            "SELECT id FROM customers ORDER BY id"
        ).all()
        applications = connection.exec_driver_sql(
            "SELECT ref, customer_id FROM applications ORDER BY ref"
        ).all()
        blocker = connection.exec_driver_sql(
            "SELECT blocker FROM applications WHERE ref = 'BVS-10234'"
        ).scalar_one()
    return customers, applications, blocker


def test_preview_only_lists_activity(engine, capsys):
    before = case_state(engine)
    reset_demo(engine)
    assert counts(engine) == (1, 1, 1, 1)
    assert case_state(engine) == before
    assert capsys.readouterr().out.splitlines() == [
        "documents: 1",
        "ticket_events: 1",
        "tickets: 1",
        "chat_requests: 1",
        "Ticket number: 1042",
        f"Document ID: {ID}",
        "Nothing deleted. Run again with --yes.",
    ]


def test_confirmation_removes_activity_and_restores_blocker(engine, capsys):
    customers, applications, blocker = case_state(engine)
    assert blocker is None
    reset_demo(engine, yes=True, inbox=INBOX)
    assert counts(engine) == (0, 0, 0, 0)
    assert case_state(engine) == (customers, applications, "passport copy")
    output = capsys.readouterr().out
    assert all(f"Removed {table}: 1" in output for table in ACTIVITY_TABLES)
    assert "synthetic" not in output


def test_invalid_seed_inbox_rolls_back_deletes(engine):
    with pytest.raises(ValueError, match="DEMO_INBOX"):
        reset_demo(engine, yes=True)
    assert counts(engine) == (1, 1, 1, 1)
    assert case_state(engine)[2] is None


def test_external_dependency_stops_reset(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE dependent (ticket_id uuid REFERENCES tickets (id))"
        )
    with pytest.raises(ActivityDependencyError):
        reset_demo(engine, yes=True, inbox=INBOX)
    assert counts(engine) == (1, 1, 1, 1)
