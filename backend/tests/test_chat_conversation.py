"""A natural conversation: one-step details, no dead end without a reference, small talk,
clarifying questions and corrections."""

from typing import Any
from uuid import uuid4

import pytest

from app.cases.applications import InMemoryApplicationRepository
from app.chat.enquiry import absorb, next_question, summary
from app.chat.nova_reply import NovaResponder
from app.chat.schemas import (
    AppointmentBookedAction,
    ChatRequest,
    ChatResponse,
    EscalateAction,
)
from app.chat.service import ChatService
from app.chat.session_store import EnquiryState, InMemorySessionStore
from app.integrations.bedrock import BedrockModels

pytestmark = pytest.mark.unit


class CountingClient:
    """Counts Nova wording calls and returns a reply the fact check rejects."""

    def __init__(self) -> None:
        self.calls = 0

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return {
            "output": {"message": {"role": "assistant", "content": [{"text": "x"}]}},
            "usage": {"inputTokens": 1, "outputTokens": 1},
            "stopReason": "end_turn",
        }


class Chat:
    def __init__(self, client: CountingClient | None = None) -> None:
        self.store = InMemorySessionStore(ttl_seconds=60, max_sessions=10)
        self.repository = InMemoryApplicationRepository()
        self.service = ChatService(
            self.store,
            history_turns=10,
            repository=self.repository,
            responder=NovaResponder(BedrockModels(client, "fake-pro", None))
            if client
            else None,
        )
        self.session: str | None = None

    def send(self, text: str) -> ChatResponse:
        response = self.service.handle(
            ChatRequest.model_validate(
                {
                    "sessionId": self.session,
                    "message": text,
                    "clientMessageId": str(uuid4()),
                }
            )
        )
        self.session = str(response.session_id)
        return response

    def say(self, *texts: str) -> tuple[ChatResponse, ...]:
        return tuple(self.send(text) for text in texts)


def escalation(response: ChatResponse) -> EscalateAction:
    action = response.actions[0]
    assert isinstance(action, EscalateAction)
    return action


# --- The user's own transcript -------------------------------------------------------


def test_the_live_transcript_now_reaches_an_enquiry_without_a_dead_end() -> None:
    chat = Chat()
    hello, mood, ask, name, typo, lost, details, email, faq = chat.say(
        "hey",
        "I am going good",
        "I am wondering the status of my application",
        "Jibin Kunjumon",
        "BVS 1234",
        "I don't remember my the reference number",
        "A work visa, about two weeks ago",
        "jibin@example.com",
        "How much does a visit visa cost?",
    )

    assert hello.reply.startswith("Hello")
    assert not mood.reply.startswith("Hello")
    assert mood.understood is not None and mood.understood.intent == "small-talk"
    assert "full name" in ask.reply and "reference" in ask.reply
    assert "confirmation email" in ask.reply
    assert name.reply.startswith("Thanks, Jibin")
    assert "five numbers" in typo.reply and typo.memory.name == "Jibin Kunjumon"
    assert "Which service" in lost.reply
    assert not lost.actions and not details.actions
    assert "email" in details.reply
    ticket = escalation(email)
    assert ticket.reason == "case-lookup" and ticket.team == "Front desk"
    assert ticket.contact_email == "jibin@example.com"
    assert "enquiry" in email.reply and "Front desk" in email.reply
    assert email.memory.ref is None
    assert faq.understood is not None and faq.understood.intent == "faq"
    assert not faq.actions


# --- One-step details and forgiving references ---------------------------------------


@pytest.mark.parametrize(
    "details",
    ["Aisha Khan BVS 10234", "Aisha Khan, bvs10234", "aisha khan BVS-10234"],
)
def test_name_and_reference_in_one_reply_verify(details: str) -> None:
    _, verified = Chat().say("What is the status of my application?", details)

    assert verified.memory.ref == "BVS-10234"
    assert "in review" in verified.reply


def test_a_bare_five_digit_reference_counts_once_a_reference_is_expected() -> None:
    _, _, verified = Chat().say("Check my status", "Aisha Khan", "10234")

    assert verified.memory.ref == "BVS-10234"


def test_a_bare_number_without_a_pending_request_is_not_a_reference() -> None:
    (reply,) = Chat().say("10234")

    assert reply.memory.ref is None


def test_a_name_beside_a_mistyped_reference_is_kept() -> None:
    _, typo = Chat().say("Check my status", "Jibin Kunjumon BVS 1234")

    assert typo.memory.name == "Jibin Kunjumon"
    assert typo.memory.pending == "status"
    assert "five numbers" in typo.reply


def test_a_reference_already_given_is_not_asked_for_again() -> None:
    (ask,) = Chat().say("What's the status of BVS-10234?")

    assert "full name" in ask.reply
    assert "confirmation email" not in ask.reply


def test_unknown_details_offer_an_enquiry_instead_of_a_dead_end() -> None:
    chat = Chat()
    failed = chat.send("Jibin Kunjumon, BVS-99999. Status please")
    chip = next(chip for chip in failed.chips if chip.label == "Open an enquiry")

    lost = chat.send(chip.say)

    assert "enquiry" in failed.reply
    assert "service" in lost.reply and not lost.actions


# --- The enquiry when there is no reference ------------------------------------------


def start_enquiry(chat: Chat) -> ChatResponse:
    chat.say("Aisha Khan, I don't have my reference")
    return chat.send("Residence visa, last month, I need an update")


def test_without_a_name_the_enquiry_asks_for_it_with_the_other_questions() -> None:
    (lost,) = Chat().say("I lost my reference")

    assert "full name" in lost.reply


def test_declining_to_share_an_email_still_opens_the_enquiry() -> None:
    chat = Chat()
    start_enquiry(chat)

    declined = chat.send("I'd rather not")

    ticket = escalation(declined)
    assert ticket.reason == "case-lookup" and ticket.contact_email is None
    assert (
        "ticket number" in declined.reply and "here in the chat" not in declined.reply
    )


def test_an_invalid_email_is_asked_for_again_without_a_ticket() -> None:
    chat = Chat()
    start_enquiry(chat)

    retry = chat.send("aisha at example")

    assert not retry.actions and "email" in retry.reply


def test_the_email_is_masked_in_the_saved_history() -> None:
    chat = Chat()
    start_enquiry(chat)
    chat.send("aisha.khan@example.com")

    session = chat.store.get(str(chat.session))
    assert session is not None
    assert all("aisha.khan@example.com" not in turn.text for turn in session.turns)


def test_a_general_question_mid_enquiry_is_answered_and_the_enquiry_continues() -> None:
    chat = Chat()
    chat.say("Aisha Khan, I don't have my reference")

    faq, details = chat.say(
        "How much does a visit visa cost?",
        "Residence visa, applied in May, I need an update",
    )

    assert faq.understood is not None and faq.understood.intent == "faq"
    assert "email" in details.reply and not details.actions


def test_a_reference_found_mid_enquiry_verifies_and_ends_the_enquiry() -> None:
    chat = Chat()
    chat.say("Aisha Khan, I don't have my reference")

    found = chat.send("Oh wait, found it: BVS-10234")

    assert found.memory.ref == "BVS-10234"
    assert not any(isinstance(action, EscalateAction) for action in found.actions)


# --- Small talk ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "opening"),
    [
        ("I am going good", "That's great to hear"),
        ("I'm good thanks, how are you?", "I'm doing well"),
        ("how's it going", "I'm doing well"),
        ("you're very helpful", "That's kind of you"),
    ],
)
def test_small_talk_gets_a_warm_reply_that_leaves_the_door_open(
    message: str, opening: str
) -> None:
    (reply,) = Chat().say(message)

    assert reply.reply.startswith(opening)
    assert reply.reply.endswith("?")
    assert not reply.actions


@pytest.mark.parametrize(
    "message", ["Good morning", "I'm fine with that slot", "ok", "thanks, bye"]
)
def test_other_messages_are_not_small_talk(message: str) -> None:
    (reply,) = Chat().say(message)

    assert reply.understood is None or reply.understood.intent != "small-talk"


def test_a_second_round_of_small_talk_steers_to_help() -> None:
    first, second = Chat().say("I'm good", "how are you?")

    assert second.reply != first.reply
    assert second.chips


def test_small_talk_keeps_the_pending_request() -> None:
    _, chat_back, reference = Chat().say("Check my status", "I'm good", "Aisha Khan")

    assert chat_back.memory.pending == "status"
    assert reference.reply.startswith("Thanks, Aisha")


def test_small_talk_never_waits_for_nova() -> None:
    client = CountingClient()
    chat = Chat(client)

    chat.send("I am going good")

    assert client.calls == 0


# --- Clarifying questions ------------------------------------------------------------


def test_an_ambiguous_visa_request_gets_one_question_with_options() -> None:
    (reply,) = Chat().say("I need help with my visa")

    assert reply.reply.count("?") == 1 and "visa" in reply.reply
    assert [chip.label for chip in reply.chips] == [
        "Check my application",
        "Apply for a visa",
        "Renew my visa",
        "Talk to a person",
    ]
    assert not reply.actions


def test_each_clarifying_option_routes_deterministically() -> None:
    (reply,) = Chat().say("I need help with my visa")
    says = {chip.label: chip.say for chip in reply.chips}

    check, apply, renew = (
        Chat().send(says[label])
        for label in ("Check my application", "Apply for a visa", "Renew my visa")
    )

    assert check.understood is not None and check.understood.intent == "status"
    assert apply.understood is not None and apply.understood.intent == "new-enquiry"
    assert renew.understood is not None and renew.understood.intent == "faq"


# --- Corrections ---------------------------------------------------------------------


def test_a_slot_can_be_picked_by_its_day() -> None:
    _, booked = Chat().say("Rahul Menon, BVS-10198. Can I reschedule?", "Friday please")

    assert isinstance(booked.actions[0], AppointmentBookedAction)
    assert booked.actions[0].slot == "Fri 11 Dec, 09:00"


def test_changing_a_booked_slot_asks_once_then_moves_it() -> None:
    chat = Chat()
    chat.say("Rahul Menon, BVS-10198. Can I reschedule?", "Fri 11 Dec, 09:00")

    check, moved = chat.say("Actually, can I do Thursday instead?", "Yes")

    assert check.reply.startswith("Just to check")
    assert [chip.label for chip in check.chips] == ["Yes", "No"]
    assert not check.actions
    assert chat.repository.find("BVS-10198").appointment == "Thu 10 Dec, 11:30"  # type: ignore[union-attr]
    assert isinstance(moved.actions[0], AppointmentBookedAction)


def test_saying_no_to_a_slot_change_keeps_the_booking() -> None:
    chat = Chat()
    chat.say("Rahul Menon, BVS-10198. Can I reschedule?", "Fri 11 Dec, 09:00")

    _, kept = chat.say("Can I do Thursday instead?", "No")

    assert not kept.actions and "Fri 11 Dec, 09:00" in kept.reply
    assert chat.repository.find("BVS-10198").appointment == "Fri 11 Dec, 09:00"  # type: ignore[union-attr]


# --- The fast templates used when Nova wording is on ----------------------------------


def test_the_fast_prompt_asks_for_name_and_reference_together() -> None:
    chat = Chat(CountingClient())

    ask = chat.send("What is the status of my application?")

    assert "full name" in ask.reply and "reference" in ask.reply
    assert "confirmation email" in ask.reply and ask.meta.source == "template"


def test_the_fast_prompt_asks_only_for_the_name_when_the_reference_is_known() -> None:
    chat = Chat(CountingClient())

    ask = chat.send("What's the status of BVS-10234?")

    assert "full name" in ask.reply and "reference" not in ask.reply


# --- Found in the live replay ---------------------------------------------------------


def test_enquiry_questions_are_never_reworded_by_nova() -> None:
    client = CountingClient()
    chat = Chat(client)
    chat.send("Aisha Khan, I don't have my reference")
    calls = client.calls

    ask = chat.send("Residence visa, applied in May, I need an update")

    assert client.calls == calls
    assert ask.reply.endswith("what's the best email for our team to reach you on?")


def test_a_decline_nova_labels_as_details_still_opens_the_enquiry() -> None:
    from app.chat.enquiry import OpenEnquiry, continue_enquiry
    from app.chat.session_store import EnquiryState, SessionMemory
    from app.chat.understanding import Understanding

    step = continue_enquiry(
        "I'd rather not",
        Understanding("details", source="nova"),
        SessionMemory(name="Aisha Khan", enquiry=EnquiryState(asking="email")),
    )

    assert isinstance(step, OpenEnquiry) and step.email is None


# --- Introductions and the enquiry without a reference ---


def labels(response: object) -> list[str]:
    return [chip.label for chip in response.chips]  # type: ignore[attr-defined]


# --- Introductions ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "message", ["Hey my name is Jibin", "hi, I'm Jibin", "Hello, this is Jibin"]
)
def test_an_introduction_gets_a_greeting_by_name_not_a_reference_request(
    message: str,
) -> None:
    (reply,) = Chat().say(message)

    assert reply.reply.startswith("Nice to meet you, Jibin!")
    assert "reference" not in reply.reply
    assert reply.reply.endswith("?")


def test_a_full_name_introduction_is_remembered_for_the_next_request() -> None:
    hello, ask = Chat().say("Hi, I'm Jibin Kunjumon", "Can you check my status?")

    assert hello.reply.startswith("Nice to meet you, Jibin!")
    assert hello.memory.name == "Jibin Kunjumon"
    assert ask.reply.startswith("Thanks, Jibin. And your application reference?")


# --- A real conversation before the ticket ---------------------------------------------


def test_the_enquiry_asks_one_question_at_a_time_with_options() -> None:
    chat = Chat()
    chat.send("Hi, I'm Jibin Kunjumon")

    service, kind, applied, need, email, done = chat.say(
        "I don't know my application reference",
        "visa",
        "Work",
        "about two weeks ago",
        "An update on progress",
        "jibin@example.com",
    )

    assert "Which service" in service.reply
    assert labels(service) == ["Visa", "Attestation", "Emirates ID"]
    assert "What kind of visa" in kind.reply
    assert labels(kind) == ["Work visa", "Visit visa", "Residence visa", "Family visa"]
    assert "when did you apply" in applied.reply
    assert "help you with" in need.reply
    assert "An update on progress" in labels(need)
    assert (
        "So that's a work visa, applied about two weeks ago, and you'd like an update "
        "on progress." in email.reply
    )
    assert "email" in email.reply and not email.actions
    (ticket,) = done.actions
    assert isinstance(ticket, EscalateAction) and ticket.reason == "case-lookup"
    assert "work visa" in ticket.why and "two weeks ago" in ticket.why
    assert "update on progress" in ticket.why


def test_what_they_first_asked_for_is_not_asked_again() -> None:
    chat = Chat()
    chat.say("Check my status", "Jibin Kunjumon", "I don't have my reference")

    email = chat.send("work visa, last week")

    assert "you'd like an update on progress" in email.reply
    assert "help you with" not in email.reply


def test_details_already_given_are_not_asked_again() -> None:
    chat = Chat()
    chat.send("Aisha Khan, I don't have my reference")

    need = chat.send("A work visa, about two weeks ago")

    assert "help you with" in need.reply
    assert "kind of visa" not in need.reply and "when" not in need.reply


def test_everything_in_one_message_goes_straight_to_the_email() -> None:
    chat = Chat()
    chat.send("Aisha Khan, I don't have my reference")

    email = chat.send("Residence visa, applied last month, I need an update")

    assert "email" in email.reply
    assert "a residence visa, applied last month" in email.reply


def test_the_trigger_message_counts_towards_the_answers() -> None:
    (first,) = Chat().say("Aisha Khan. I lost my reference for my work visa")

    assert "when did you apply" in first.reply


def test_an_attestation_asks_which_document() -> None:
    chat = Chat()
    chat.send("Aisha Khan, I don't have my reference")

    kind = chat.send("attestation")

    assert "Which document" in kind.reply
    assert "Degree" in labels(kind)


def test_an_unsure_answer_is_accepted_and_the_enquiry_moves_on() -> None:
    chat = Chat()
    chat.say("Aisha Khan, I don't have my reference", "work visa")

    need = chat.send("not sure")

    assert "help you with" in need.reply


def test_a_bare_yes_does_not_count_as_an_answer() -> None:
    chat = Chat()
    chat.send("Aisha Khan, I don't have my reference")

    again = chat.send("yes")

    assert "Which service" in again.reply and not again.actions


def test_without_a_name_the_enquiry_asks_for_it_first() -> None:
    first, service = Chat().say("I lost my reference", "Jibin Kunjumon")

    assert "full name" in first.reply
    assert service.memory.name == "Jibin Kunjumon"
    assert "Which service" in service.reply


# --- The parsing on its own ------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "my spouse visa, applied in May",
            ("visa", "a family visa", "in May", None),
        ),
        (
            "emirates id renewal, 3 weeks ago",
            ("Emirates ID", "an Emirates ID renewal", "3 weeks ago", None),
        ),
        (
            "degree attestation, it's missing a document",
            ("attestation", "attestation for a degree", None, "help with a document"),
        ),
    ],
)
def test_free_text_fills_the_matching_details(
    text: str, expected: tuple[str | None, ...]
) -> None:
    state = absorb(EnquiryState(), text, asked=None)

    assert (state.service, state.kind, state.applied, state.need) == expected


def test_the_summary_reads_naturally() -> None:
    state = EnquiryState(
        service="visa",
        kind="a work visa",
        applied="about two weeks ago",
        need="an update on progress",
    )

    assert next_question(state) is None
    assert summary(state) == (
        "a work visa, applied about two weeks ago, and you'd like an update on progress"
    )


# --- Found in the live replay (round 2) --------------------------------------------------


def test_a_full_name_after_an_introduction_is_captured() -> None:
    _, full, lost = Chat().say(
        "Hey my name is Jibin",
        "Jibin kunjumon",
        "I don't know my application reference",
    )

    assert full.memory.name == "Jibin Kunjumon"
    assert full.reply.startswith("Thanks, Jibin!")
    assert "full name" not in lost.reply and "Which service" in lost.reply


def test_a_new_enquiry_label_mid_enquiry_is_still_an_answer() -> None:
    from app.chat.enquiry import continue_enquiry
    from app.chat.policy_result import PolicyResult
    from app.chat.session_store import EnquiryState, SessionMemory
    from app.chat.understanding import Understanding

    step = continue_enquiry(
        "visa",
        Understanding("new-enquiry", source="nova"),
        SessionMemory(name="Jibin Kunjumon", enquiry=EnquiryState(asking="service")),
    )

    assert isinstance(step, PolicyResult) and "kind of visa" in step.reply


@pytest.mark.parametrize("answer", ["A few weeks ago", "visa", "an update please"])
def test_details_are_never_taken_as_a_name(answer: str) -> None:
    chat = Chat()
    chat.send("I lost my reference")

    again = chat.send(answer)

    assert again.memory.name is None and "full name" in again.reply


@pytest.mark.parametrize("answer", ["I don't have it", "I can't find it", "no idea"])
def test_not_having_it_after_the_reference_question_starts_the_enquiry(
    answer: str,
) -> None:
    *_, lost = Chat().say("Hi, I'm Jibin Kunjumon", "Can you check my status?", answer)

    assert "Which service" in lost.reply


# --- Never make up an answer (found in the Codex audit) ------------------------------

HOURS = (
    "Service centres are open Monday to Saturday, 8:00 to 20:00. This chat is "
    "available 24/7.\n\nSource: FAQ · Opening hours (sample content)"
)
EID = (
    "To renew an Emirates ID, upload your passport, visa and a photo, then book a "
    "biometrics slot. Processing usually takes about 5 working days.\n\nSource: FAQ · "
    "Emirates ID renewal (sample content)"
)
FEES = (
    "Sample fees: visit visa AED 350, residence visa AED 1,100, document attestation "
    "AED 150 per document. Your exact fee is shown before you pay.\n\nSource: FAQ · "
    "Fees (sample content)"
)


@pytest.mark.parametrize(
    ("reply", "draft"),
    [
        (
            (
                "Good morning! The office is open Monday to Saturday, 8:00 to 20:00. "
                "Yes, you can send a scan from your phone."
            ),
            HOURS,
        ),
        (
            (
                "To renew, upload your passport, visa and a photo, then book a "
                "biometrics slot. Unfortunately, your dad can't come in with you."
            ),
            EID,
        ),
        (
            "A PDF from your phone is fine. Just make sure it's clear and legible.",
            HOURS,
        ),
    ],
)
def test_an_faq_reply_that_adds_its_own_claims_is_rejected(
    reply: str, draft: str
) -> None:
    from app.chat.reply_check import is_grounded

    assert not is_grounded(reply, draft, {"faq_title": "x"}, "faq_answer")


@pytest.mark.parametrize(
    ("reply", "draft"),
    [
        (
            ("It's AED 350 for a visit visa. Your exact fee is shown before you pay."),
            FEES,
        ),
        (
            (
                "Good morning! Our service centres are open Monday to Saturday, from "
                "8:00 to 20:00, and this chat is available 24/7."
            ),
            HOURS,
        ),
    ],
)
def test_a_warm_faq_reply_that_keeps_to_the_faq_is_kept(reply: str, draft: str) -> None:
    from app.chat.reply_check import is_grounded

    assert is_grounded(reply, draft, {"faq_title": "x"}, "faq_answer")


def test_an_rejected_faq_reply_admits_it_may_not_answer_and_offers_a_person() -> None:
    from app.chat.nova_reply import NovaResponder
    from app.chat.policy import decide
    from app.chat.understanding import understand_with_rules

    class Inventing:
        def converse(self, **kwargs: Any) -> dict[str, Any]:
            text = "Yes, you can send a scan from your phone, any format works."
            return {
                "output": {
                    "message": {"role": "assistant", "content": [{"text": text}]}
                },
                "usage": {"inputTokens": 1, "outputTokens": 1},
                "stopReason": "end_turn",
            }

    from app.chat.session_store import SessionMemory

    message = "What time do you open, and can I send a scan from my phone?"
    result = decide(
        message,
        understand_with_rules(message),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )
    worded = NovaResponder(BedrockModels(Inventing(), "fake", None)).phrase(
        result, (), message
    )

    assert worded.reply_fallback and "scan" not in worded.reply
    assert "our team" in worded.reply and "Source: FAQ" in worded.reply


# --- Asking for a person always works (found in the Codex audit) ---------------------


@pytest.mark.parametrize(
    "memory_fields",
    [
        {"name": "Nabil Faris", "pending": "status"},
        {"name": "Aisha Khan", "enquiry": EnquiryState(asking="kind", service="visa")},
        {},
    ],
)
@pytest.mark.parametrize("label", ["complaint", "details", "status"])
def test_asking_for_a_person_hands_over_whatever_the_bot_was_waiting_for(
    memory_fields: dict[str, Any], label: str
) -> None:
    from app.chat.policy import decide
    from app.chat.session_store import SessionMemory
    from app.chat.understanding import Understanding

    result = decide(
        "Look, I want to complain about this. Can I speak to a person?",
        Understanding(label, source="nova"),  # type: ignore[arg-type]
        SessionMemory(**memory_fields),
        InMemoryApplicationRepository(),
    )

    # Whatever the bot was waiting for is dropped: the hand-over starts at once, either
    # as a ticket (an enquiry already said what it's about) or by asking for contact details.
    if result.actions:
        (action,) = result.actions
        assert isinstance(action, EscalateAction) and action.team == "Front desk"
    else:
        assert result.outcome == "person_details" and "email" in result.reply
        assert result.memory.pending is None and result.memory.person_intake
    assert result.memory.ref is None


# --- Vague requests get one question (found in the Codex audit) ----------------------


@pytest.mark.parametrize(
    "message",
    [
        "visa help",
        "visa",
        "I have a visa problem",
        "something about my visa",
        "can you help me with my visa?",
        "I need help with my visa",
    ],
)
def test_a_vague_visa_request_gets_one_question_with_options(message: str) -> None:
    (reply,) = Chat().say(message)

    assert "What would you like to do?" in reply.reply
    assert "Renew my visa" in [chip.label for chip in reply.chips]


@pytest.mark.parametrize(
    "message",
    [
        "How much does a visit visa cost?",
        "What's the status of my visa application?",
        "I applied for a visa last week",
        "How do I renew my visa?",
        "My visa was refused, what can I do?",
        "what documents do I need for a visit visa",
        "Aisha Khan BVS-10234 visa",
    ],
)
def test_a_visa_request_with_a_task_is_answered_directly(message: str) -> None:
    (reply,) = Chat().say(message)

    assert "What would you like to do?" not in reply.reply


def test_nova_labelling_a_vague_request_as_a_question_still_gets_options() -> None:
    from app.chat.policy import decide
    from app.chat.session_store import SessionMemory
    from app.chat.understanding import Understanding

    result = decide(
        "I have a visa problem",
        Understanding("faq", source="nova"),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )

    assert result.outcome == "clarify"


def test_a_case_reply_cannot_add_a_payment_claim() -> None:
    from app.chat.reply_check import is_grounded

    draft = "Thanks, Fatima. Your emirates id renewal **BVS-10090** is **Biometrics booked**."
    facts = {
        "ref": "BVS-10090",
        "status": "Biometrics booked",
        "service": "Emirates ID renewal",
    }
    reply = (
        "Thanks, Fatima. Your Emirates ID renewal (**BVS-10090**) is **Biometrics "
        "booked**. No further payment is needed at this stage."
    )

    assert not is_grounded(reply, draft, facts, "status_answer")


def test_saying_you_have_no_application_is_not_a_vague_request() -> None:
    (reply,) = Chat().say("Mine's Nabil Faris. I don't have an application myself.")

    assert "What would you like to do?" not in reply.reply
