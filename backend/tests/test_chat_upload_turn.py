"""An upload is a chat turn: only accepted while the bot's offer is open (the receptionist
rule), answered truthfully, and handed to the Front desk after 3 failed tries."""

from dataclasses import replace

import pytest

from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from app.chat.schemas import EscalateAction, RequestUploadAction
from app.documents.repository import InMemoryDocumentRepository
from app.documents.service import DocumentIntake
from app.documents.upload_gate import IncomingFile
from tests import document_files as files
from tests.test_chat_conversation import Chat
from tests.test_document_intake import FakeStorage, FlakyRepository

pytestmark = pytest.mark.unit
OMAR = "Omar Haddad, BVS-10102"
AISHA = "Aisha Khan, BVS-10234"
PHOTOS = [
    IncomingFile("front.jpg", files.jpeg()),
    IncomingFile("back.png", files.png()),
]
WORD = [IncomingFile("passport.docx", files.WORD)]


class UploadChat(Chat):
    def __init__(
        self,
        storage: FakeStorage | None = None,
        documents: InMemoryDocumentRepository | None = None,
    ) -> None:
        super().__init__()
        self.storage = storage or FakeStorage()
        self.documents = documents or InMemoryDocumentRepository()
        self.intake = DocumentIntake(self.storage, self.documents)

    def upload(self, upload: list[IncomingFile]):
        assert self.session is not None
        return self.service.handle_upload(self.session, upload, self.intake)


def offered(*messages: str) -> UploadChat:
    chat = UploadChat()
    chat.say(*messages)
    return chat


def test_no_offer_no_upload() -> None:
    chat = offered(OMAR)

    assert chat.upload(PHOTOS) is None
    assert not chat.storage.saved


def test_an_unknown_chat_cannot_upload() -> None:
    chat = UploadChat()
    chat.session = "00000000-0000-0000-0000-000000000000"

    assert chat.upload(PHOTOS) is None


def test_the_offer_tells_the_customer_the_rules() -> None:
    chat = UploadChat()
    _, offer = chat.say(OMAR, "Can I send you my passport?")

    assert "front page" in offer.reply and "back page" in offer.reply
    assert "up to 4 files" in offer.reply
    assert "PDF, PNG or JPEG" in offer.reply and "10 MB" in offer.reply


def test_a_good_upload_is_received_and_closes_the_offer() -> None:
    chat = offered(OMAR, "Can I send you my passport?")

    reply = chat.upload(PHOTOS)

    assert reply is not None
    assert reply.reply == (
        "Thanks, Omar. I've received your passport (2 files) and saved it securely. "
        "Our team will check it and get back to you."
    )
    assert not reply.actions
    assert len(chat.documents.uploads) == 1
    assert chat.upload(PHOTOS) is None  # the offer is closed


def test_a_rejected_upload_explains_and_shows_the_button_again() -> None:
    chat = offered(OMAR, "Can I send you my passport?")

    reply = chat.upload(WORD)

    assert reply is not None
    assert "passport.docx isn't a PDF, PNG or JPEG" in reply.reply
    assert reply.actions == (RequestUploadAction(ref="BVS-10102", document="passport"),)
    assert not chat.storage.saved


def test_three_failed_tries_open_a_front_desk_ticket() -> None:
    chat = offered(OMAR, "Can I send you my passport?")

    first, second, third = (chat.upload(WORD) for _ in range(3))

    assert not any(
        isinstance(a, EscalateAction) for a in first.actions + second.actions
    )
    (ticket,) = [a for a in third.actions if isinstance(a, EscalateAction)]
    assert (ticket.reason, ticket.team) == ("upload-failed", "Front desk")
    assert ticket.ticket_number is not None
    assert "3 tries" in ticket.why
    assert "Front desk" in third.reply


def test_our_own_save_failure_asks_to_retry_and_never_counts_as_a_try() -> None:
    chat = UploadChat(FakeStorage(fail_on=1))
    chat.say(OMAR, "Can I send you my passport?")

    replies = [chat.upload(PHOTOS) for _ in range(3)]

    assert all("couldn't save that just now" in r.reply for r in replies)
    assert all(
        not any(isinstance(a, EscalateAction) for a in r.actions) for r in replies
    )


def test_after_receiving_the_missing_passport_the_chat_says_so() -> None:
    chat = offered(AISHA, "Can I send it?")
    chat.upload(PHOTOS)

    missing, status = chat.say("Which documents are missing?", "What's my status?")

    for reply in (missing, status):
        assert "received your **passport copy**" in reply.reply
        assert "checking it" in reply.reply
        assert not reply.actions


def test_a_decline_closes_the_offer() -> None:
    chat = offered(OMAR, "Can I send you my passport?", "I don't want to upload it")

    assert chat.upload(PHOTOS) is None


# --- Gaps found by the Codex piece 1 test ---


def test_switching_to_another_case_closes_the_old_offer() -> None:
    chat = offered(AISHA, "Can I send it?", OMAR)

    assert chat.upload(PHOTOS) is None
    assert not chat.storage.saved


def test_an_upload_on_behalf_names_whose_document_arrived() -> None:
    chat = offered(
        "hello, I'm Omar. I'm checking for my sister",
        "her name is Aisha Khan, ref BVS 10234",
        "can I send her passport?",
    )

    reply = chat.upload(PHOTOS)

    assert reply.reply.startswith("Thanks, Omar. I've received Aisha's passport")


def test_a_database_failure_asks_to_retry_and_is_not_a_try() -> None:
    chat = UploadChat(documents=FlakyRepository(failures=99))
    chat.say(OMAR, "Can I send you my passport?")

    replies = [chat.upload(PHOTOS) for _ in range(3)]

    assert all("couldn't save that just now" in r.reply for r in replies)
    assert all(r.actions[0].type == "requestUpload" for r in replies)
    assert not any(isinstance(a, EscalateAction) for r in replies for a in r.actions)


def test_a_new_chat_knows_a_document_received_earlier() -> None:
    aisha = next(app for app in APPLICATIONS if app.ref == "BVS-10234")
    chat = UploadChat()
    chat.repository = InMemoryApplicationRepository(
        [replace(aisha, documents_received=("passport",))]
    )
    chat.service._repository = chat.repository

    _, missing = chat.say(AISHA, "Which documents are missing?")

    assert "received your **passport copy**" in missing.reply
    assert not missing.actions


def test_a_received_passport_belongs_only_to_its_own_case() -> None:
    chat = offered(AISHA, "Can I send it?")
    chat.upload(PHOTOS)

    _, missing = chat.say("Maria Santos, BVS-10177", "Which documents are missing?")

    assert "received" not in missing.reply
    assert any(action.type == "requestUpload" for action in missing.actions)


FRONT = [IncomingFile("front.jpg", files.jpeg())]


def test_one_passport_photo_offers_to_add_the_back_page() -> None:
    chat = offered(AISHA, "Can I send my passport?")

    reply = chat.upload(FRONT)

    assert reply.reply.startswith("Thanks, Aisha. I've received your passport (1 file)")
    assert "back page too" in reply.reply
    assert reply.actions == (
        RequestUploadAction(ref="BVS-10234", document="passport", page="back"),
    )


def test_the_back_page_is_received_and_not_asked_for_again() -> None:
    chat = offered(AISHA, "Can I send my passport?")
    chat.upload(FRONT)

    reply = chat.upload([IncomingFile("back.png", files.png())])

    assert "received the back page of your passport" in reply.reply
    assert not reply.actions
    assert chat.upload(FRONT) is None  # the offer is closed now
    assert len(chat.documents.uploads) == 2


def test_a_passport_pdf_or_two_photos_needs_no_back_page_button() -> None:
    for upload in ([IncomingFile("passport.pdf", files.pdf())], PHOTOS):
        chat = offered(AISHA, "Can I send my passport?")

        reply = chat.upload(upload)

        assert "back page" not in reply.reply
        assert not reply.actions


def test_only_a_passport_gets_the_back_page_button() -> None:
    chat = offered(AISHA, "Can I send my Emirates ID?")

    reply = chat.upload(FRONT)

    assert "back page" not in reply.reply
    assert not reply.actions
