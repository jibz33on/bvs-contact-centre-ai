"""A verified customer can ask to send a document, and the chat offers the right upload."""

import pytest

from app.chat.document_request import blocker_document, document_named
from app.chat.schemas import RequestUploadAction
from app.chat.understanding import understand_with_rules
from tests.test_chat_policy import conversation

pytestmark = pytest.mark.unit
OMAR = "Omar Haddad, BVS-10102"
AISHA = "Aisha Khan, BVS-10234"


@pytest.mark.parametrize(
    "message",
    [
        "Can I send you my passport?",
        "I want to upload my passport",
        "here's my passport",
        "Here is my Emirates ID",
        "Where do I attach my Emirates ID?",
        "I have my passport ready",
        "I'd like to send a document",
        "can I send it for her?",
    ],
)
def test_rules_understand_a_wish_to_send_a_document(message: str) -> None:
    assert understand_with_rules(message).intent == "upload"


@pytest.mark.parametrize(
    "message",
    [
        "Which document should I upload?",
        "Which documents are missing from my file?",
        "What else do you need?",
    ],
)
def test_questions_about_what_is_needed_stay_missing_documents(message: str) -> None:
    assert understand_with_rules(message).intent == "missing-documents"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("my passport", "passport"),
        ("a copy of my visa", "visa-copy"),
        ("Emirates ID", "emirates-id"),
        ("my EID", "emirates-id"),
        ("my passport for the visa application", "passport"),
        ("a document", None),
    ],
)
def test_document_named_reads_the_document_type(text: str, kind: str | None) -> None:
    assert document_named(text) == kind


@pytest.mark.parametrize(
    ("blocker", "kind"),
    [("passport copy", "passport"), ("valid passport", "passport"), (None, None)],
)
def test_blocker_document_maps_the_waiting_document(
    blocker: str | None, kind: str | None
) -> None:
    assert blocker_document(blocker) == kind


def test_customer_with_nothing_missing_can_still_upload_a_passport() -> None:
    _, offer = conversation(OMAR, "Can I send you my passport?")

    assert offer.outcome == "upload_offer"
    assert offer.actions == (RequestUploadAction(ref="BVS-10102", document="passport"),)
    assert "passport" in offer.reply
    assert "nothing is missing" not in offer.reply


def test_upload_wish_before_identifying_is_offered_after_verifying() -> None:
    asked, name, offer = conversation(
        "Hi, I want to upload my passport", "Omar Haddad", "BVS-10102"
    )

    assert asked.outcome == "ask_for_name" and asked.memory.pending == "upload"
    assert asked.reply.startswith("Sure. So I attach it to the right application,")
    assert asked.memory.upload_document == "passport"
    assert name.outcome == "walk_in_upload_offer"  # button now, a reference still works
    assert offer.outcome == "upload_offer"
    assert offer.actions == (RequestUploadAction(ref="BVS-10102", document="passport"),)
    assert offer.memory.pending is None and offer.memory.upload_document is None


def test_upload_wish_with_details_in_one_message() -> None:
    (offer,) = conversation("Omar Haddad, BVS-10102. Can I upload my passport?")

    assert offer.outcome == "upload_offer"
    assert offer.actions == (RequestUploadAction(ref="BVS-10102", document="passport"),)


def test_asks_which_document_when_none_is_named_or_missing() -> None:
    _, asked, offer = conversation(OMAR, "I'd like to send a document", "My passport")

    assert asked.outcome == "ask_document"
    assert asked.memory.pending == "upload"
    assert not asked.actions
    assert [chip.label for chip in asked.chips] == [
        "Passport",
        "Visa copy",
        "Emirates ID",
    ]
    assert offer.outcome == "upload_offer"
    assert offer.actions == (RequestUploadAction(ref="BVS-10102", document="passport"),)


def test_answering_the_document_question_with_emirates_id() -> None:
    *_, offer = conversation(OMAR, "I want to upload a document", "Emirates ID")

    assert offer.actions == (
        RequestUploadAction(ref="BVS-10102", document="emirates-id"),
    )


def test_unnamed_document_defaults_to_the_one_the_application_is_waiting_for() -> None:
    _, offer = conversation(AISHA, "Can I send it?")

    assert offer.outcome == "upload_offer"
    assert offer.reply.startswith("Yes")
    assert "**passport copy**" in offer.reply
    assert offer.actions == (RequestUploadAction(ref="BVS-10234", document="passport"),)


def test_another_document_is_accepted_and_the_missing_one_is_mentioned() -> None:
    _, offer = conversation(AISHA, "Can I upload my Emirates ID?")

    assert offer.actions == (
        RequestUploadAction(ref="BVS-10234", document="emirates-id"),
    )
    assert "Emirates ID" in offer.reply
    assert "**passport copy**" in offer.reply


@pytest.mark.parametrize(
    "message",
    [
        "Aisha Khan, BVS-10234. Status please",
        "Maria Santos, BVS-10177. Status please",
    ],
)
def test_status_upload_action_carries_the_document_type(message: str) -> None:
    (status,) = conversation(message)

    assert len(status.actions) == 1
    assert status.actions[0].document == "passport"


def test_reworded_upload_offer_must_keep_the_document() -> None:
    from app.chat.reply_check import is_grounded

    draft = (
        "Yes, you can upload your Emirates ID here, and I'll check it straight away:"
    )
    facts = {"ref": "BVS-10102", "document": "Emirates ID"}

    assert is_grounded(
        "Sure, send your Emirates ID here.", draft, facts, "upload_offer"
    )
    assert not is_grounded("Sure, send it here.", draft, facts, "upload_offer")


def test_upload_wish_without_a_reference_is_remembered_in_the_enquiry() -> None:
    from app.chat.enquiry import NEED_FROM_PENDING, OTHER_REQUESTS

    assert NEED_FROM_PENDING["upload"] == "help with a document"
    assert "upload" in OTHER_REQUESTS


def test_nova_is_told_what_an_upload_request_is() -> None:
    from app.chat.prompts import UNDERSTANDING_PROMPT

    assert "- upload:" in UNDERSTANDING_PROMPT


# --- Gaps found by the Codex conversation test ---


@pytest.mark.parametrize(
    "message",
    [
        "I don't want to upload my passport.",
        "I do not want to send my Emirates ID",
        "I won't upload it now",
    ],
)
def test_a_decline_is_acknowledged_without_an_upload(message: str) -> None:
    _, declined = conversation(OMAR, message)

    assert declined.outcome == "upload_declined"
    assert not declined.actions
    assert declined.reply.startswith("No problem")
    assert declined.memory.pending is None
    assert declined.memory.upload_document is None


@pytest.mark.parametrize("answer", ["no", "not now", "No thanks", "never mind"])
def test_a_short_no_to_which_document_cancels_the_upload(answer: str) -> None:
    *_, declined = conversation(OMAR, "I'd like to send a document", answer)

    assert declined.outcome == "upload_declined"
    assert not declined.actions
    assert declined.memory.pending is None


def test_a_status_question_beats_a_pending_upload_question() -> None:
    *_, status = conversation(
        OMAR,
        "I'd like to send a document",
        "Actually, what's the status of my passport?",
    )

    assert status.outcome == "status_answer"
    assert not any(isinstance(a, RequestUploadAction) for a in status.actions)
    assert status.memory.pending is None


@pytest.mark.parametrize(
    "message",
    [
        "I've got the passport copy, where does it go?",
        "I have my Emirates ID, where do I put it?",
        "how do I send it? it's my passport",
    ],
)
def test_asking_where_a_named_document_goes_is_an_upload(message: str) -> None:
    assert understand_with_rules(message).intent == "upload"


def test_where_does_it_go_without_a_document_is_not_an_upload() -> None:
    assert understand_with_rules("where does it go?").intent != "upload"


@pytest.mark.parametrize("customer", [OMAR, AISHA])
def test_an_unsupported_document_is_named_honestly(customer: str) -> None:
    _, asked = conversation(customer, "Can I upload my driver's licence?")

    assert asked.outcome == "ask_document"
    assert not asked.actions
    assert "Happy to take it" not in asked.reply
    assert "passport, visa copy or Emirates ID" in asked.reply
    assert "our team" in asked.reply
    assert "Talk to a person" in [chip.label for chip in asked.chips]


# --- Nova rewording found by the Codex live test ---


@pytest.mark.parametrize(
    "messages",
    [
        (OMAR, "Can I send you my passport?"),
        (OMAR, "I'd like to send a document"),
        (OMAR, "I don't want to upload my passport."),
        (OMAR, "Which documents are missing?"),
        (AISHA, "Which documents are missing?"),
        (OMAR, "Can I upload my driver's licence?"),
    ],
)
def test_document_replies_keep_their_exact_wording(messages: tuple[str, ...]) -> None:
    from app.chat.nova_reply import is_fixed

    *_, last = conversation(*messages)

    assert is_fixed(last)


STATUS_DRAFT = (
    "Thanks, Omar. Your visit visa application **BVS-10102** is **approved**. "
    "The visa will be emailed within 24 hours."
)
STATUS_FACTS = {"ref": "BVS-10102", "status": "approved", "service": "Visit visa"}


@pytest.mark.parametrize(
    "link",
    [
        "[here](https://example.com)",
        "[here](link)",
        "www.bvsglobal.com",
        "bvs.ae/upload",
    ],
)
def test_a_reply_with_a_link_the_draft_never_gave_is_rejected(link: str) -> None:
    from app.chat.reply_check import is_grounded

    reply = (
        f"Great news, Omar: your visit visa (**BVS-10102**) is **approved** and will be "
        f"emailed within 24 hours. More at {link}."
    )

    assert not is_grounded(reply, STATUS_DRAFT, STATUS_FACTS, "status_answer")


@pytest.mark.parametrize(
    "claim",
    [
        "I've got your passport.",
        "We have your passport copy now.",
        "Thanks for sending your passport.",
    ],
)
def test_a_reply_claiming_a_document_arrived_is_rejected(claim: str) -> None:
    from app.chat.reply_check import is_grounded

    reply = (
        f"{claim} Your visit visa (**BVS-10102**) is **approved** and will be emailed "
        "within 24 hours."
    )

    assert not is_grounded(reply, STATUS_DRAFT, STATUS_FACTS, "status_answer")


def test_a_reply_naming_a_different_status_is_rejected() -> None:
    from app.chat.reply_check import is_grounded

    reply = (
        "Thanks, Omar. We're still reviewing things, but your visit visa "
        "(**BVS-10102**) is **approved** and will be emailed within 24 hours."
    )

    assert not is_grounded(reply, STATUS_DRAFT, STATUS_FACTS, "status_answer")


def test_a_faithful_status_rewording_is_still_accepted() -> None:
    from app.chat.reply_check import is_grounded

    reply = (
        "Good news, Omar! Your visit visa (**BVS-10102**) is **approved**, and it will "
        "be emailed to you within 24 hours."
    )

    assert is_grounded(reply, STATUS_DRAFT, STATUS_FACTS, "status_answer")
