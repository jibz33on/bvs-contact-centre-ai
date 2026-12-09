"""The passport check inside the upload turn: Nova (faked here) reads, the rules decide,
and the customer gets one reply. Good updates the case; problems reach the right team."""

from dataclasses import replace

import pytest

from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from app.chat.schemas import EscalateAction, RequestUploadAction
from app.documents.passport_check import PassportChecker
from app.documents.passport_reader import ReadFailed
from app.documents.passport_rules import PageReading, PrintedFields
from app.documents.upload_gate import IncomingFile
from tests import document_files as files
from tests.passport_samples import GOOD, NO_MRZ, page
from tests.test_chat_upload_turn import PHOTOS, UploadChat

pytestmark = pytest.mark.unit
MARIA = "Maria Santos, BVS-10177"
FRONT = [IncomingFile("front.jpg", files.jpeg())]
BACK = [IncomingFile("back.png", files.png())]


class FakeReader:
    """Answers each read with the next prepared reading (or failure)."""

    def __init__(self, *answers: tuple[PageReading, ...] | Exception) -> None:
        self.answers = list(answers)
        self.file_counts: list[int] = []

    def read(self, upload):
        self.file_counts.append(len(upload))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class CheckingChat(UploadChat):
    def __init__(self, *answers) -> None:
        super().__init__()
        self.storage.download = self._download  # type: ignore[attr-defined]
        self.reader = FakeReader(*answers)
        self.checker = PassportChecker(
            self.reader, self.storage, self.documents, self.repository, "nova-test"
        )

    def _download(self, key: str) -> bytes:
        return files.jpeg()

    def upload(self, upload):
        assert self.session is not None
        return self.service.handle_upload(
            self.session, upload, self.intake, self.checker
        )


def asked_maria(*answers) -> CheckingChat:
    chat = CheckingChat(*answers)
    chat.say(MARIA, "Can I send my passport?")
    return chat


def escalation(reply) -> EscalateAction:
    return next(a for a in reply.actions if isinstance(a, EscalateAction))


def test_a_good_passport_is_confirmed_and_the_case_moves_on() -> None:
    chat = asked_maria((page(),))

    reply = chat.upload(PHOTOS)

    assert reply.reply.startswith("Thanks, Maria. I've checked your passport")
    assert "all in order" in reply.reply and not reply.actions
    case = chat.repository.find("BVS-10177")
    assert case.blocker is None and case.status == "In review"
    (row,) = chat.documents.uploads
    assert row.status == "good"
    assert chat.documents.results[row.id]["outcome"] == "good"


def test_someone_elses_passport_goes_quietly_to_the_visa_team() -> None:
    other = page(replace(GOOD, full_name="AISHA KHAN"), NO_MRZ)
    chat = asked_maria((other,))

    reply = chat.upload(PHOTOS)

    assert "Our team will review it" in reply.reply
    assert "name" not in reply.reply.lower()
    action = escalation(reply)
    assert (action.team, action.priority) == ("Visa team", "High")
    assert reply.actions[0].ticket_number is not None
    assert chat.repository.find("BVS-10177").blocker == "valid passport"


def test_an_expired_passport_is_explained_with_a_button_for_a_renewed_one() -> None:
    expired = page(replace(GOOD, expiry_date=GOOD.date_of_birth), NO_MRZ)
    chat = asked_maria((expired,), (page(),))

    reply = chat.upload(PHOTOS)

    assert "expired or expires within 6 months" in reply.reply
    action = escalation(reply)
    assert (action.team, action.priority) == ("Front desk", "Medium")
    assert RequestUploadAction(ref="BVS-10177", document="passport") in reply.actions
    assert "all in order" in chat.upload(PHOTOS).reply


def test_one_photo_with_details_missing_asks_for_the_back_then_reads_both() -> None:
    front_only = page(replace(GOOD, passport_number=None), NO_MRZ)
    back = PageReading("passport", PrintedFields(passport_number=GOOD.passport_number))
    chat = asked_maria((front_only,), (front_only, back))

    first = chat.upload(FRONT)
    second = chat.upload(BACK)

    assert "Could you add the back page?" in first.reply
    assert first.actions == (
        RequestUploadAction(ref="BVS-10177", document="passport", page="back"),
    )
    assert chat.reader.file_counts == [1, 2]  # the back page is read with the front
    assert "all in order" in second.reply
    assert {row.status for row in chat.documents.uploads} == {"good"}


def test_unreadable_asks_again_and_three_tries_reach_the_front_desk() -> None:
    blurry = (PageReading("unreadable"),)
    chat = asked_maria(blurry, blurry, blurry)

    first, second, third = (chat.upload(PHOTOS) for _ in range(3))

    assert "couldn't read that clearly" in first.reply
    assert any(isinstance(a, RequestUploadAction) for a in second.actions)
    action = escalation(third)
    assert (action.reason, action.team) == ("upload-failed", "Front desk")


def test_not_a_passport_says_so() -> None:
    chat = asked_maria((PageReading("emirates-id"),))

    reply = chat.upload(PHOTOS)

    assert "doesn't look like a passport page" in reply.reply


def test_when_nova_fails_the_upload_is_received_and_not_a_try() -> None:
    chat = asked_maria(ReadFailed("timeout"))

    reply = chat.upload(PHOTOS)

    assert "I've received your passport (2 files)" in reply.reply
    assert not any(isinstance(a, RequestUploadAction) for a in reply.actions)
    (row,) = chat.documents.uploads
    assert row.status == "received"


def test_a_passport_sent_on_someones_behalf_is_checked_against_the_case_owner() -> None:
    chat = CheckingChat((page(),))
    chat.say(
        "Hi, I'm Omar, checking for my friend",
        "Her name is Maria Santos, ref BVS-10177",
        "Can I send her passport?",
    )

    reply = chat.upload(PHOTOS)

    assert reply.reply.startswith("Thanks, Omar. I've checked Maria's passport")


def test_after_a_problem_a_new_question_says_it_is_being_reviewed() -> None:
    other = page(replace(GOOD, full_name="AISHA KHAN"), NO_MRZ)
    chat = asked_maria((other,))
    chat.upload(PHOTOS)

    missing = chat.send("Which documents are missing?")

    assert "received" in missing.reply


def test_other_documents_are_not_checked() -> None:
    chat = CheckingChat()
    aisha = next(app for app in APPLICATIONS if app.ref == "BVS-10234")
    chat.repository = InMemoryApplicationRepository([aisha])
    chat.service._repository = chat.repository
    chat.say("Aisha Khan, BVS-10234", "Can I send my Emirates ID?")

    reply = chat.upload(PHOTOS)

    assert chat.reader.file_counts == []
    assert "I've received your Emirates ID" in reply.reply


def test_a_rerouted_ticket_moves_to_the_case_the_passport_is_for() -> None:
    other = page(replace(GOOD, full_name="AISHA KHAN"), NO_MRZ)
    chat = CheckingChat((other,))
    chat.say(
        "Omar Haddad, BVS-10102",
        "I want to talk to a real person",
        "I have a question about my application",
    )
    chat.say(MARIA, "Can I send my passport?")

    chat.upload(PHOTOS)

    (ticket,) = chat.service._tickets.list()
    assert (ticket.application_ref, ticket.team) == ("BVS-10177", "Visa team")


def test_a_front_page_waiting_for_its_back_still_counts_as_missing() -> None:
    front_only = page(replace(GOOD, passport_number=None), NO_MRZ)
    chat = asked_maria((front_only,), (PageReading("unreadable"),))
    chat.upload(FRONT)
    chat.upload(BACK)

    missing = chat.send("Which documents are missing?")

    assert "received" not in missing.reply
    assert any(isinstance(a, RequestUploadAction) for a in missing.actions)


def test_a_nova_failure_keeps_earlier_strikes() -> None:
    blurry = (PageReading("unreadable"),)
    chat = asked_maria(blurry, blurry, ReadFailed("timeout"))
    chat.upload(PHOTOS)
    chat.upload(PHOTOS)

    chat.upload(PHOTOS)

    memory = chat.service._store.get(chat.session).memory
    assert len(memory.upload_failures) == 2


def test_the_reply_shows_the_ticket_as_it_was_saved() -> None:
    other = page(replace(GOOD, full_name="AISHA KHAN"), NO_MRZ)
    chat = CheckingChat((other,))
    chat.say(MARIA, "I fly in 2 days and my appointment is after that!!")
    chat.send("Can I send my passport?")

    reply = chat.upload(PHOTOS)

    (ticket,) = chat.service._tickets.list()
    action = escalation(reply)
    assert (action.reason, action.team, action.priority) == (
        ticket.reason,
        ticket.team,
        ticket.priority,
    )


def test_a_problem_upload_is_linked_to_its_ticket() -> None:
    other = page(replace(GOOD, full_name="AISHA KHAN"), NO_MRZ)
    chat = asked_maria((other,))

    reply = chat.upload(PHOTOS)

    (row,) = chat.documents.uploads
    ticket = chat.service._tickets.get(escalation(reply).ticket_number)
    assert chat.documents.tickets == {row.id: ticket.id}


def test_a_good_upload_has_no_ticket_link() -> None:
    chat = asked_maria((page(),))

    chat.upload(PHOTOS)

    assert chat.documents.tickets == {}


def test_front_and_back_pages_share_one_check_id() -> None:
    front_only = page(replace(GOOD, passport_number=None), NO_MRZ)
    chat = asked_maria((front_only,), (page(),))

    chat.upload(FRONT)
    chat.upload(BACK)

    front, back = chat.documents.uploads
    assert chat.documents.results[front.id]["check_id"] == str(front.id)
    assert chat.documents.results[back.id]["check_id"] == str(front.id)


def complaint_then_passport(*answers) -> CheckingChat:
    chat = CheckingChat(*answers)
    chat.say(
        MARIA,
        "I want to talk to a real person",
        "This is unacceptable, my visa is late",
    )
    chat.send("Can I send my passport?")
    return chat


def test_an_upload_in_a_chat_with_a_ticket_is_linked_to_that_ticket() -> None:
    chat = complaint_then_passport((page(),))
    (ticket,) = chat.service._tickets.list()

    chat.upload(PHOTOS)

    (row,) = chat.documents.uploads
    assert chat.documents.tickets == {row.id: ticket.id}


def test_a_failed_check_in_a_chat_with_a_ticket_is_noted_on_that_ticket() -> None:
    chat = complaint_then_passport(ReadFailed("timeout"))
    (before,) = chat.service._tickets.list()

    reply = chat.upload(PHOTOS)

    assert "I've received your passport" in reply.reply
    (after,) = chat.service._tickets.list()
    assert (after.team, after.reason) == (before.team, before.reason)
    events = [event["text"] for event in after.events]
    assert any("Automatic passport check failed" in text for text in events)
    (row,) = chat.documents.uploads
    assert chat.documents.tickets == {row.id: after.id}


def test_a_failed_check_without_a_ticket_opens_one_for_the_front_desk() -> None:
    chat = asked_maria(ReadFailed("timeout"))

    reply = chat.upload(PHOTOS)

    assert "I've received your passport (2 files)" in reply.reply
    (ticket,) = chat.service._tickets.list()
    assert (ticket.team, ticket.category) == ("Front desk", "Document check")
    assert "automatic check failed" in ticket.why.lower()
    (row,) = chat.documents.uploads
    assert chat.documents.tickets == {row.id: ticket.id}
