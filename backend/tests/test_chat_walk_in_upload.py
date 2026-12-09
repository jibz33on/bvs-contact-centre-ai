"""Anyone can have a passport checked: name first, then upload, with no application.

The name they give is what the passport is checked against. Existing customers who
give a reference still upload against their case. Walk-in uploads needing review
reach staff on a linked ticket.
"""

from dataclasses import replace
from datetime import date

import pytest

from app.chat import templates
from app.chat.schemas import RequestUploadAction
from app.chat.upload_turn import MAX_FAILED_UPLOADS
from app.documents.passport_check import PassportChecker
from app.documents.passport_reader import ReadFailed
from app.documents.passport_rules import PrintedFields
from tests.passport_samples import GOOD, mrz, page
from tests.test_chat_passport_check import BACK, FRONT, CheckingChat, escalation
from tests.test_chat_upload_turn import PHOTOS, WORD

pytestmark = pytest.mark.unit

JOHN = replace(GOOD, full_name="JOHN DOE")
JOHN_PAGE = page(JOHN, lines=mrz(surname="DOE", given="JOHN"))
EXPIRED: PrintedFields = replace(JOHN, expiry_date=date(2020, 1, 31))
EXPIRED_PAGE = page(EXPIRED, lines=mrz(surname="DOE", given="JOHN", expiry="200131"))


def walk_in(*answers, name: str = "John Doe") -> tuple[CheckingChat, object]:
    chat = CheckingChat(*answers)
    _, offer = chat.say("I want to upload my passport", name)
    return chat, offer


def upload_button(reply) -> RequestUploadAction | None:
    return next((a for a in reply.actions if isinstance(a, RequestUploadAction)), None)


def test_a_name_without_a_reference_gets_a_passport_upload_button() -> None:
    _, offer = walk_in()

    button = upload_button(offer)
    assert button is not None and button.document == "passport"
    assert offer.reply.startswith("Thanks, John.")
    assert "BVS" in offer.reply  # a customer with a reference can still give it


def test_the_upload_is_checked_against_the_name_given() -> None:
    chat, _ = walk_in((JOHN_PAGE,))

    reply = chat.upload(PHOTOS)

    assert "all in order" in reply.reply
    assert "application" not in reply.reply  # there is no application to move ahead
    (row,) = chat.documents.uploads
    assert row.application_ref is None and row.uploader_name == "John Doe"
    assert row.status == "good"


def test_a_walk_in_problem_opens_a_ticket_and_accepts_contact_email() -> None:
    chat, _ = walk_in((JOHN_PAGE,), name="Sam Taylor")

    reply = chat.upload(PHOTOS)

    assert reply.reply.startswith("Thanks, Sam. I've received your passport")
    assert "get back to you" in reply.reply
    assert templates.ASK_CONTACT_EMAIL in reply.reply
    ticket = chat.service._tickets.get(escalation(reply).ticket_number)
    assert ticket.customer == "Sam Taylor"
    assert ticket.application_ref is None
    assert ticket.session_id == chat.session
    assert ticket.contact_email is None
    (row,) = chat.documents.uploads
    assert row.status == "problem"
    assert chat.documents.results[row.id]["problem"] == "name_mismatch"
    assert chat.documents.tickets == {row.id: ticket.id}

    chat.send("visitor@example.test")

    assert (
        chat.service._tickets.get(ticket.number).contact_email == "visitor@example.test"
    )


@pytest.mark.parametrize("expiry", [date(2020, 1, 31), date(2027, 1, 31)])
def test_expiry_opens_a_linked_front_desk_ticket_and_offers_a_renewed_upload(
    expiry,
) -> None:
    reading = page(replace(JOHN, expiry_date=expiry), lines=None)
    chat, _ = walk_in((reading,), (JOHN_PAGE,))

    reply = chat.upload(PHOTOS)

    assert "expired or expires within 6 months" in reply.reply
    assert upload_button(reply) == RequestUploadAction(ref="", document="passport")
    assert templates.ASK_CONTACT_EMAIL in reply.reply
    ticket = chat.service._tickets.get(escalation(reply).ticket_number)
    assert (ticket.team, ticket.customer, ticket.application_ref) == (
        "Front desk",
        "John Doe",
        None,
    )
    (row,) = chat.documents.uploads
    assert row.status == "expired"
    assert chat.documents.tickets == {row.id: ticket.id}

    assert "all in order" in chat.upload(PHOTOS).reply
    assert [saved.number for saved in chat.service._tickets.list()] == [ticket.number]


def test_the_result_keeps_the_evidence_and_the_name_given() -> None:
    chat, _ = walk_in((JOHN_PAGE,))

    chat.upload(PHOTOS)

    (row,) = chat.documents.uploads
    result = chat.documents.results[row.id]
    assert result["uploader_name"] == "John Doe"
    assert result["evidence"]["mrz"] == "passed"
    assert result["evidence"]["fields"]["full_name"] == "match"
    assert result["fields"]["date_of_birth"] == GOOD.date_of_birth.isoformat()


def test_a_reference_given_after_the_name_moves_the_upload_to_the_case() -> None:
    chat = CheckingChat((page(),))
    chat.say("I want to upload my passport", "Maria Santos", "BVS-10177")

    chat.upload(PHOTOS)

    (row,) = chat.documents.uploads
    assert row.application_ref == "BVS-10177"
    assert chat.repository.find("BVS-10177").blocker is None


def test_without_a_name_there_is_still_no_upload() -> None:
    chat = CheckingChat((JOHN_PAGE,))
    chat.say("I want to upload my passport")

    assert chat.upload(PHOTOS) is None


def test_an_existing_customer_with_a_reference_is_unchanged() -> None:
    chat = CheckingChat((page(),))
    _, offer = chat.say("I want to upload my passport", "Maria Santos, BVS-10177")

    assert upload_button(offer).ref == "BVS-10177"
    reply = chat.upload(PHOTOS)
    assert "application can now move ahead" in reply.reply


@pytest.mark.parametrize("back_page", [False, True])
def test_our_failed_check_on_a_walk_in_opens_a_ticket(back_page: bool) -> None:
    failure = ReadFailed("timeout")
    if back_page:
        front = page(replace(JOHN, passport_number=None), lines=None)
        chat, _ = walk_in((front,), failure)
        assert upload_button(chat.upload(FRONT)).page == "back"
    else:
        chat, _ = walk_in(failure)

    reply = chat.upload(BACK if back_page else PHOTOS)

    assert "get back to you" in reply.reply
    assert templates.ASK_CONTACT_EMAIL in reply.reply
    ticket = chat.service._tickets.get(escalation(reply).ticket_number)
    assert (ticket.customer, ticket.application_ref, ticket.team) == (
        "John Doe",
        None,
        "Front desk",
    )
    assert chat.documents.tickets == {
        row.id: ticket.id for row in chat.documents.uploads
    }
    chat.send("No thanks")
    assert chat.service._tickets.get(ticket.number).contact_email is None


def test_first_unreadable_walk_in_upload_opens_a_ticket_and_keeps_retrying() -> None:
    blurry = page(replace(JOHN, date_of_birth=None, expiry_date=None), lines=None)
    chat, _ = walk_in(*([(blurry,)] * (MAX_FAILED_UPLOADS + 1)))

    reply = chat.upload(FRONT)

    assert "clearer photo" in reply.reply
    assert upload_button(reply) == RequestUploadAction(ref="", document="passport")
    assert templates.ASK_CONTACT_EMAIL in reply.reply
    ticket = chat.service._tickets.get(escalation(reply).ticket_number)
    assert (ticket.team, ticket.customer, ticket.application_ref) == (
        "Front desk",
        "John Doe",
        None,
    )
    assert "clearer photo" in ticket.next_action.lower()

    for _ in range(MAX_FAILED_UPLOADS):
        reply = chat.upload(FRONT)
        assert "clearer photo" in reply.reply
        assert upload_button(reply) == RequestUploadAction(ref="", document="passport")
        assert templates.ASK_CONTACT_EMAIL not in reply.reply

    assert [saved.number for saved in chat.service._tickets.list()] == [ticket.number]
    assert all(row.status == "unreadable" for row in chat.documents.uploads)
    assert chat.documents.tickets == {
        row.id: ticket.id for row in chat.documents.uploads
    }


def test_repeated_rejected_walk_in_uploads_reach_front_desk() -> None:
    chat, _ = walk_in()

    for _ in range(MAX_FAILED_UPLOADS - 1):
        assert upload_button(chat.upload(WORD)) is not None
        assert not chat.service._tickets.list()

    reply = chat.upload(WORD)

    assert escalation(reply).reason == "upload-failed"
    assert templates.ASK_CONTACT_EMAIL in reply.reply
    (ticket,) = chat.service._tickets.list()
    assert (ticket.customer, ticket.application_ref) == ("John Doe", None)
    assert not chat.documents.uploads


def test_checker_without_a_case_never_touches_applications() -> None:
    chat, _ = walk_in((JOHN_PAGE,), name="Maria Santos Fake")

    chat.upload(PHOTOS)

    assert chat.repository.find("BVS-10177").blocker is not None
    assert isinstance(chat.checker, PassportChecker)


def test_a_misread_date_the_mrz_proves_is_corrected_and_recorded() -> None:
    # The page reading takes the issue year (2022) for the expiry; the MRZ says 2032.
    misread = page(
        replace(JOHN, expiry_date=date(2022, 1, 31)),
        lines=mrz(surname="DOE", given="JOHN"),
    )
    chat, _ = walk_in((misread,))

    reply = chat.upload(PHOTOS)

    assert "all in order" in reply.reply
    (row,) = chat.documents.uploads
    result = chat.documents.results[row.id]
    assert result["fields"]["expiry_date"] == "2032-01-31"
    assert result["evidence"]["corrected"] == {"expiry_date": "2022-01-31"}


def test_covered_passport_number_opens_a_review_and_stays_blank() -> None:
    reading = replace(JOHN_PAGE, visibility={"passport_number": "covered"})
    chat, _ = walk_in((reading,))

    reply = chat.upload(FRONT)

    assert escalation(reply).team == "Front desk"
    assert "get back to you" in reply.reply
    (row,) = chat.documents.uploads
    assert chat.documents.tickets
    result = chat.documents.results[row.id]
    assert result["problem"] == "covered_fields"
    assert result["notes"] == ["Covered: passport number"]
    assert result["fields"]["passport_number"] is None
    assert result["evidence"]["visibility"] == {"passport_number": "covered"}
    assert "passport_number" not in result["evidence"]["mrz_values"]


def test_explicitly_unreadable_number_names_the_field_and_requests_a_clearer_photo() -> (
    None
):
    reading = replace(JOHN_PAGE, visibility={"passport_number": "unreadable"})
    chat, _ = walk_in((reading,))

    reply = chat.upload(FRONT)

    assert "couldn't read: passport number" in reply.reply
    assert "clearer photo" in reply.reply
    assert upload_button(reply).page is None
    assert escalation(reply).team == "Front desk"


def test_mixed_covered_and_unreadable_fields_keep_both_reasons() -> None:
    reading = replace(
        JOHN_PAGE,
        visibility={
            "passport_number": "covered",
            "expiry_date": "unreadable",
            "mrz": "covered",
        },
    )
    chat, _ = walk_in((reading,))

    reply = chat.upload(FRONT)

    assert "couldn't read: expiry date" in reply.reply
    assert upload_button(reply) == RequestUploadAction(ref="", document="passport")
    assert escalation(reply).team == "Front desk"
    (row,) = chat.documents.uploads
    result = chat.documents.results[row.id]
    assert result["notes"] == [
        "Covered: passport number",
        "Covered: passport code",
        "Not readable: expiry date",
    ]
    assert result["fields"]["nationality"] == GOOD.nationality
    assert result["evidence"]["mrz"] == "not_found"
    assert result["evidence"]["mrz_values"] == {}
