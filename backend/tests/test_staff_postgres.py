"""The staff queries against a real PostgreSQL, enabled only for the disposable test database."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.documents.passport_check import PassportChecker
from app.documents.repository import PostgresDocumentRepository
from app.documents.service import DocumentIntake
from app.staff.dashboard import (
    EXPIRED,
    LOCAL,
    NAME,
    UNREADABLE,
    PostgresDashboardSource,
    build,
    window,
)
from app.staff.documents import PostgresStaffDocuments, staff_list
from app.staff.requests import PostgresRequestLog, RequestRecord
from app.tickets.postgres import PostgresTicketRepository
from tests.passport_samples import page
from tests.test_chat_passport_check import FRONT, CheckingChat
from tests.test_chat_walk_in_upload import EXPIRED_PAGE, JOHN
from tests.test_tickets_postgres import SCHEMA, draft, engine  # noqa: F401 - fixture

pytestmark = pytest.mark.integration
TODAY = date(2026, 12, 5)
NOON = datetime(2026, 12, 5, 8, tzinfo=UTC)  # 12:00 in Dubai


def _document(connection, *, status, result, ticket_id=None, ref=None, at=NOON):
    upload_id = uuid4()
    connection.execute(
        text(
            """INSERT INTO documents (id, application_ref, ticket_id, type, s3_key,
            files, extracted_fields, check_status, created_at)
            VALUES (:id, :ref, :ticket, 'passport', 'uploads/x/', '[{"key": "k"}]',
            CAST(:result AS jsonb), :status, :at)"""
        ),
        {
            "id": upload_id,
            "ref": ref,
            "ticket": ticket_id,
            "result": json.dumps(result),
            "status": status,
            "at": at,
        },
    )
    return upload_id


@pytest.fixture
def clean(engine):  # noqa: F811 - the shared fixture
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "TRUNCATE chat_requests, documents, ticket_events, tickets CASCADE"
        )
    return engine


def test_schema_can_be_applied_again_without_losing_requests(clean):
    log = PostgresRequestLog(lambda: clean)
    session = str(uuid4())
    log.record(RequestRecord(session, "Complaint", 120, NOON))
    log.record(RequestRecord(session, "General questions", 5, NOON))  # first one wins
    with clean.begin() as connection:
        connection.exec_driver_sql(SCHEMA.read_text())
        rows = connection.execute(text("SELECT topic FROM chat_requests")).all()
    assert [r.topic for r in rows] == ["Complaint"]


def test_dashboard_counts_requests_tickets_and_one_rejection_per_check(clean):
    log = PostgresRequestLog(lambda: clean)
    tickets = PostgresTicketRepository(lambda: clean)
    escalated = str(uuid4())
    log.record(RequestRecord(str(uuid4()), "Application status", 200, NOON))
    log.record(RequestRecord(escalated, "Complaint", 400, NOON))
    ticket = tickets.save(replace(draft(), session_id=escalated))
    with clean.begin() as connection:
        connection.execute(
            text("UPDATE tickets SET created_at = :at WHERE id = :id"),
            {"at": NOON, "id": ticket.id},
        )
    late = datetime(2026, 12, 5, 21, tzinfo=UTC)  # 01:00 on 6 Dec in Dubai: not today
    log.record(RequestRecord(str(uuid4()), "Complaint", 1, late))
    pair = {"outcome": "expiring", "problem": None, "check_id": "pair"}
    with clean.begin() as connection:
        _document(connection, status="expired", result=pair)
        _document(connection, status="expired", result=pair)  # the back page
        _document(
            connection,
            status="problem",
            result={"outcome": "problem", "problem": "name_mismatch"},
        )
        _document(connection, status="good", result={"outcome": "good"})

    span = window(7, TODAY)
    numbers = build(PostgresDashboardSource(lambda: clean).activity(span), 7, span)

    assert numbers["totals"] == {"requests": 2, "resolvedByAi": 1, "escalated": 1}
    assert numbers["firstReplyMs"] == 300
    assert numbers["categories"] == [{"name": "General", "count": 1}]
    counts = numbers["rejections"]["daily"][-1]["counts"]
    assert (counts[EXPIRED], counts[NAME]) == (1, 1)


def test_documents_list_joins_the_customer_and_ticket_number(clean):
    tickets = PostgresTicketRepository(lambda: clean)
    ticket = tickets.save(draft())
    with clean.begin() as connection:
        ref = connection.execute(text("SELECT ref FROM applications LIMIT 1")).scalar()
        _document(
            connection,
            status="problem",
            ref=ref,
            ticket_id=ticket.id,
            result={
                "outcome": "problem",
                "problem": "name_mismatch",
                "fields": {
                    "passport_number": "P12345678",
                    "date_of_birth": "1990-01-01",
                },
            },
        )
    (shown,) = staff_list(PostgresStaffDocuments(lambda: clean).list())
    assert shown["ticket"] == ticket.number
    assert shown["read"]["passportNumber"] == "P12345678"
    assert shown["read"]["dateOfBirth"] == "1990-01-01"
    if ref:
        assert shown["customer"]


def test_a_walk_in_upload_shows_the_name_they_gave(clean):
    with clean.begin() as connection:
        upload_id = _document(
            connection, status="good", result={"uploader_name": "John Doe"}
        )
    (shown,) = staff_list(PostgresStaffDocuments(lambda: clean).list())
    assert shown["customer"] == "John Doe" and shown["walkIn"]
    assert shown["images"] == [f"/api/staff/documents/{upload_id}/files/0"]


def test_an_image_is_found_by_upload_and_position_only(clean):
    with clean.begin() as connection:
        upload_id = _document(connection, status="good", result={})
    documents = PostgresStaffDocuments(lambda: clean)
    assert documents.image(str(upload_id), 0).key == "k"
    assert documents.image(str(upload_id), 1) is None
    assert documents.image(str(uuid4()), 0) is None
    assert documents.image("not-a-uuid", 0) is None


def test_paired_rejection_uses_check_day_across_dubai_midnight(clean):
    before = datetime(2026, 12, 5, 19, 59, tzinfo=UTC)
    midnight = datetime(2026, 12, 5, 20, tzinfo=UTC)
    result = {
        "outcome": "expiring",
        "check_id": "pair",
        "checked_at": midnight.isoformat(),
    }
    with clean.begin() as connection:
        _document(connection, status="expired", result=result, at=before)
        _document(connection, status="expired", result=result, at=midnight)

    source = PostgresDashboardSource(lambda: clean)
    for period in (7, 30):
        yesterday = window(period, TODAY)
        assert not source.activity(yesterday).rejections
        span = window(period, date(2026, 12, 6))
        numbers = build(source.activity(span), period, span)
        assert len(numbers["rejections"]["daily"]) == period
        assert numbers["rejections"]["daily"][-1]["counts"][EXPIRED] == 1


def test_documents_list_includes_older_uploads_needing_review(clean):
    with clean.begin() as connection:
        oldest = _document(
            connection,
            status="problem",
            result={"outcome": "problem"},
            at=datetime(2026, 12, 4, 8, tzinfo=UTC),
        )
        for _ in range(200):
            _document(connection, status="good", result={"outcome": "good"})

    shown = staff_list(PostgresStaffDocuments(lambda: clean).list())
    assert len(shown) == 200  # bounded: every refresh reads at most 200 rows
    assert shown[0]["id"] == str(oldest)  # an old upload needing review is kept


@pytest.mark.parametrize("first_status", ["expired", "unreadable"])
def test_walk_in_dashboard_counts_escalation_and_passport_rejections(
    clean, first_status
):
    blurry = page(replace(JOHN, expiry_date=None), lines=None)
    first, second = (
        (EXPIRED_PAGE, blurry) if first_status == "expired" else (blurry, EXPIRED_PAGE)
    )
    chat = CheckingChat((first,), (second,), (page(),))
    chat.service._requests = PostgresRequestLog(lambda: clean)
    chat.service._tickets = PostgresTicketRepository(lambda: clean)
    documents = PostgresDocumentRepository(lambda: clean)
    chat.intake = DocumentIntake(chat.storage, documents)
    chat.checker = PassportChecker(
        chat.reader, chat.storage, documents, chat.repository, "nova-test"
    )
    chat.say("I want to upload my passport", "John Doe")

    first_upload = chat.upload(FRONT)

    span = window(7, datetime.now(LOCAL).date())
    source = PostgresDashboardSource(lambda: clean)
    numbers = build(source.activity(span), 7, span)
    assert numbers["totals"] == {"requests": 1, "resolvedByAi": 0, "escalated": 1}
    (shown_first,) = staff_list(PostgresStaffDocuments(lambda: clean).list())
    (front_desk_ticket,) = chat.service._tickets.list()
    assert shown_first["status"] == first_status
    assert (shown_first["id"], shown_first["ticket"]) == (
        str(first_upload.document_id),
        front_desk_ticket.number,
    )
    assert front_desk_ticket.team == "Front desk"

    chat.upload(FRONT)
    reply = chat.upload(FRONT)

    numbers = build(source.activity(span), 7, span)
    assert numbers["totals"] == {"requests": 1, "resolvedByAi": 0, "escalated": 1}
    counts = numbers["rejections"]["daily"][-1]["counts"]
    assert (counts[EXPIRED], counts[UNREADABLE], counts[NAME]) == (1, 1, 1)
    shown = staff_list(PostgresStaffDocuments(lambda: clean).list())
    problem = next(row for row in shown if row["status"] == "problem")
    (ticket,) = chat.service._tickets.list()
    assert problem["walkIn"] and problem["customer"] == "John Doe"
    assert problem["ticket"] == ticket.number
    assert problem["id"] == str(reply.document_id)
