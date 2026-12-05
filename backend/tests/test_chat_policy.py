"""Exercise policy outcomes, private identity state, and the fixture-backed case rules."""

from dataclasses import replace
from typing import get_args

import pytest

from app.cases.applications import (
    APPLICATIONS,
    Application,
    InMemoryApplicationRepository,
)
from app.chat import templates
from app.chat.nova_reply import is_fixed
from app.chat.policy import PolicyResult, decide, free_slots
from app.chat.schemas import (
    AppointmentBookedAction,
    EscalateAction,
    RequestUploadAction,
    Team,
)
from app.chat.session_store import SessionMemory
from app.chat.triage import triage
from app.chat.understanding import understand_with_rules

pytestmark = pytest.mark.unit
AISHA_CASE = "Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!"


def conversation(
    *messages: str, repository: InMemoryApplicationRepository | None = None
) -> tuple[PolicyResult, ...]:
    repository = (
        repository if repository is not None else InMemoryApplicationRepository()
    )
    memory = SessionMemory()
    turns = []
    for message in messages:
        result = decide(message, understand_with_rules(message), memory, repository)
        assert result.outcome and result.facts
        memory = result.memory
        turns.append(result)
    return tuple(turns)


def assert_case_is_private(turn: PolicyResult) -> None:
    assert turn.memory.ref is None
    assert turn.understood.ref is None
    assert not turn.memory.offered_slots
    assert (
        not {"ref", "service", "status", "blocker", "appointment", "available_slots"}
        & turn.facts.keys()
    )
    assert all(isinstance(action, EscalateAction) for action in turn.actions)


@pytest.mark.parametrize("name", ["Omar Haddad", "Aisha Khan"])
@pytest.mark.parametrize("order", ["name-first", "reference-first", "together"])
def test_verifies_only_matching_pairs_in_all_input_orders(
    name: str, order: str
) -> None:
    ref = "Status of BVS-10102"
    messages = {
        "name-first": ("I want to check my status", name, ref),
        "reference-first": (ref, name),
        "together": (f"{name}, BVS-10102. Status please",),
    }

    *unverified, final = conversation(*messages[order])

    for turn in unverified:
        assert_case_is_private(turn)
    if name == "Omar Haddad":
        assert final.outcome == "status_answer"
        assert final.memory.ref == "BVS-10102"
        assert final.facts["status"] == "Approved"
    else:
        assert final.outcome == "name_mismatch"
        assert_case_is_private(final)


def test_pending_status_waits_for_a_matching_name_and_reference() -> None:
    first, name, status = conversation(
        "I want to check my status", "Aisha Khan", "BVS-10234"
    )

    assert first.outcome == "ask_for_name" and first.memory.pending == "status"
    assert name.outcome == "ask_for_reference"
    assert_case_is_private(name)
    assert status.memory.pending is None and status.facts["blocker"] == "passport copy"
    assert status.actions == (
        RequestUploadAction(ref="BVS-10234", document="passport copy"),
    )


def test_unknown_reference_and_mismatch_have_identical_public_prompts() -> None:
    _, unknown = conversation("My name is Omar Haddad", "Status of BVS-99999")
    _, mismatch = conversation("My name is Omar Haddad", "Status of BVS-10234")

    assert unknown.outcome == "ref_not_found"
    assert mismatch.outcome == "name_mismatch"
    assert unknown.reply == mismatch.reply
    assert unknown.chips == mismatch.chips
    assert_case_is_private(unknown)
    assert_case_is_private(mismatch)


class LookupRecordingRepository(InMemoryApplicationRepository):
    def __init__(self, count: int) -> None:
        seed = APPLICATIONS[0]
        super().__init__(
            replace(seed, ref=f"BVS-{10000 + index}") for index in range(count)
        )
        self.lookups: list[str] = []

    def find(self, ref: str) -> Application | None:
        self.lookups.append(ref)
        return super().find(ref)


def test_no_reference_handoff_never_exposes_candidates_or_unlocks_case_actions() -> (
    None
):
    public_offers = []
    for count in (0, 1, 2):
        repository = LookupRecordingRepository(count)

        name, offer, handoff, status, slots, booking, missing = conversation(
            "My name is Aisha Khan",
            "I don't have my reference",
            "I want to talk to a person",
            "What is my status?",
            "Can I reschedule my appointment?",
            free_slots()[0],
            "Which documents are missing?",
            repository=repository,
        )

        assert not repository.lookups
        assert name.outcome == "introduction"
        assert offer.outcome == "enquiry_questions"
        public_offers.append((offer.reply, offer.chips, offer.facts))
        assert handoff.actions[0].type == "escalate"
        assert handoff.actions[0].reason == "human"
        assert handoff.actions[0].team == "Front desk"
        for turn in (offer, handoff, status, slots, booking, missing):
            assert_case_is_private(turn)
            assert "BVS-" not in turn.reply
        assert all(
            not turn.actions for turn in (offer, status, slots, booking, missing)
        )
    assert all(offer == public_offers[0] for offer in public_offers)


def test_no_reference_request_without_name_asks_for_it_in_the_enquiry() -> None:
    first, details = conversation("I don't have a reference", "Aisha Khan, visa, May")

    assert first.outcome == "enquiry_questions" and "full name" in first.reply
    assert details.outcome == "enquiry_questions" and "kind of visa" in details.reply
    assert details.memory.name == "Aisha Khan"
    assert_case_is_private(details)


def test_booking_persists_an_immutable_update_and_filters_the_new_current_slot() -> (
    None
):
    repository = InMemoryApplicationRepository()
    before = repository.find("BVS-10198")

    offer, picked, status, next_offer = conversation(
        "Rahul Menon, BVS-10198. Can I reschedule my appointment?",
        free_slots()[0].lower(),
        "Status of BVS-10198",
        "Can I move my appointment?",
        repository=repository,
    )

    assert offer.memory.offered_slots == free_slots()
    assert "confirmation email" not in picked.reply
    assert picked.understood.label == f"Picked a slot · {free_slots()[0]}"
    assert picked.actions == (
        AppointmentBookedAction(ref="BVS-10198", slot=free_slots()[0]),
    )
    assert not picked.memory.offered_slots and picked.memory.misunderstood == 0
    assert status.facts["appointment"] == free_slots()[0]
    assert next_offer.memory.offered_slots == free_slots()[1:]
    assert before is not None and before.appointment == "Tue 8 Dec, 10:00"


def test_long_delay_escalates_and_follow_up_does_not_emit_a_second_action() -> None:
    first, follow_up = conversation(AISHA_CASE, "I want to talk to a person")

    assert first.outcome == "escalated"
    action, upload = first.actions
    assert isinstance(action, EscalateAction)
    assert (action.reason, action.priority, action.team, action.category) == (
        "complaint",
        "High",
        "Visa team",
        "Complaints",
    )
    assert action.rule == "Complaint + delay over 10 days → High"
    assert upload == RequestUploadAction(ref="BVS-10234", document="passport copy")
    assert all(
        part in f"{first.reply} {first.footer}"
        for part in ("I'm sorry", "14 days", "passport copy", "within 2 hours")
    )
    assert first.memory.escalation is not None
    assert follow_up.outcome == "already_escalated"
    assert "Visa team" in follow_up.reply and not follow_up.actions
    assert "#" not in first.reply + follow_up.reply


def test_complaint_resumes_after_verification() -> None:
    first, last = conversation(
        "My visa is late, this is terrible", "Aisha Khan, BVS-10234"
    )

    assert first.memory.pending == "complaint" and not first.actions
    assert last.outcome == "escalated"
    assert last.actions[0].type == "escalate" and last.actions[0].reason == "complaint"


@pytest.mark.parametrize(
    ("messages", "reason", "priority", "team"),
    [
        (("I want to talk to a person",), "human", "Medium", "Front desk"),
        (
            ("purple elephant", "banana keyboard", "orange table", "green window"),
            "not-understood",
            "Low",
            "Front desk",
        ),
        (("أريد أن أعرف حالة طلبي",), "unsupported-language", "Medium", "Front desk"),
        (
            ("I fly on Saturday, any news on BVS-10311?",),
            "urgent-travel",
            "High",
            "Visa team",
        ),
    ],
)
def test_handoffs_use_the_expected_rules_without_disclosing_case_details(
    messages: tuple[str, ...], reason: str, priority: str, team: str
) -> None:
    *earlier, final = conversation(*messages)

    assert_case_is_private(final)
    action = final.actions[0]
    assert isinstance(action, EscalateAction)
    assert (action.reason, action.priority, action.team) == (reason, priority, team)
    if earlier:
        assert earlier[0].outcome == "not_understood"
        assert earlier[0].memory.misunderstood == 1 and not earlier[0].actions
    if reason == "unsupported-language":
        assert "Arabic" in action.next_action and "Arabic" in final.understood.label


def test_verified_urgent_travel_can_include_the_actual_application_status() -> None:
    (turn,) = conversation("Yusuf Rahman, BVS-10311. I fly on Saturday, any news?")

    assert turn.actions[0].type == "escalate"
    assert turn.actions[0].priority == "High"
    assert "**awaiting a decision from the embassy**" in turn.reply


@pytest.mark.parametrize(
    ("message", "outcome", "fragment"),
    [
        ("Hello", "greeting", "How can I help you today?"),
        (
            "What documents do I need for degree attestation?",
            "faq_answer",
            "Source: FAQ · Degree attestation",
        ),
        ("How much does a visit visa cost?", "faq_answer", "Sample fees:"),
        (
            "Maria Santos, BVS-10177. Status please",
            "status_answer",
            "**valid passport**",
        ),
        (
            "Omar Haddad, BVS-10102. Which documents are missing?",
            "missing_documents",
            "nothing is missing",
        ),
        (
            "Aisha Khan, BVS-10234. Which documents are missing?",
            "missing_documents",
            "**passport copy**",
        ),
    ],
)
def test_returns_grounded_template_replies(
    message: str, outcome: str, fragment: str
) -> None:
    (turn,) = conversation(message)

    assert turn.outcome == outcome
    assert fragment in turn.reply
    assert all(action.type != "escalate" for action in turn.actions)
    assert all(chip.label and chip.say for chip in turn.chips)


def test_faq_intent_without_match_falls_back_to_menu() -> None:
    turn = decide(
        "Could you help?",
        replace(understand_with_rules("fees"), confidence=None),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )

    assert turn.outcome == "faq_not_found"
    assert "don't have an answer" in turn.reply


def test_reference_only_urgent_travel_takes_precedence_over_a_lower_handoff() -> None:
    human, urgent, repeated = conversation(
        "I want to talk to a person",
        "I fly on Saturday, BVS-10311",
        "I fly on Saturday, BVS-10311",
    )

    assert human.memory.escalation and human.memory.escalation.priority == "Medium"
    assert urgent.actions[0].type == "escalate"
    assert urgent.actions[0].reason == "urgent-travel"
    assert urgent.actions[0].priority == "High"
    assert_case_is_private(urgent)
    assert repeated.outcome == "already_escalated" and not repeated.actions


def test_affirmative_only_accepts_an_immediately_preceding_offer() -> None:
    offered, faq, answer = conversation(
        "Aisha Khan, I don't have my reference",
        "How much does a visit visa cost?",
        "yes",
    )

    assert offered.outcome == "enquiry_questions"
    assert faq.outcome == "faq_answer"
    assert answer.outcome == "enquiry_questions" and not answer.actions


def test_only_greetings_start_with_hello() -> None:
    (greeting,) = conversation("Hello")
    (complaint,) = conversation(AISHA_CASE)
    (faq,) = conversation("How much does a visit visa cost?")

    assert greeting.reply.startswith("Hello!")
    assert greeting.reply.endswith("How can I help you today?")
    assert "full name" not in greeting.reply
    assert complaint.reply.startswith("I'm sorry for the delay")
    assert faq.reply.startswith("Sample fees:")
    assert "confirmation" not in complaint.reply


def test_greeting_during_a_lookup_keeps_the_pending_request() -> None:
    initial, greeting, verified = conversation(
        "Status of BVS-10102", "Hello", "Omar Haddad"
    )

    assert initial.memory.pending == "status"
    assert greeting.outcome == "greeting"
    assert greeting.memory.pending == "status"
    assert "How can I help you today?" in greeting.reply
    assert "full name" not in greeting.reply
    assert verified.outcome == "status_answer" and verified.memory.ref == "BVS-10102"


def test_nonsense_neither_adds_to_nor_resets_the_unclear_count() -> None:
    _, first_miss, nonsense, next_miss, _, handoff = conversation(
        "Status of BVS-10102",
        "no idea",
        "qwerty",
        "not sure",
        "I don't know",
        "it is hard to say",
    )

    assert first_miss.memory.misunderstood == nonsense.memory.misunderstood == 1
    assert next_miss.memory.misunderstood == 2
    assert not nonsense.actions
    (action,) = handoff.actions
    assert isinstance(action, EscalateAction) and action.reason == "not-understood"


def test_mixed_nonsense_and_unclear_messages_still_close_politely() -> None:
    *_, closed = conversation(
        "asdf", "purple elephant", "qwerty", "banana keyboard", "zxcvb"
    )

    assert closed.reply == templates.CHAT_CLOSED
    assert not closed.actions


def test_repeated_abuse_without_a_request_stays_at_the_boundary() -> None:
    _, boundary, repeat = conversation("Status of BVS-10102", "you idiot", "fuck you")

    assert boundary.outcome == repeat.outcome == "abuse_boundary"
    assert "respectful" in boundary.reply
    for turn in (boundary, repeat):
        assert_case_is_private(turn)
        assert not turn.actions and turn.memory.name is None
        assert turn.memory.misunderstood == 0 and turn.memory.escalation is None


def test_an_insult_that_mentions_a_person_is_not_a_handoff_request() -> None:
    (turn,) = conversation("You're a stupid person.")

    assert turn.outcome == "abuse_boundary" and not turn.actions


def test_explicitly_introducing_a_lowercase_full_name_still_verifies() -> None:
    _, verified = conversation("Status of BVS-10102", "my name is omar haddad")

    assert verified.outcome == "status_answer" and verified.memory.ref == "BVS-10102"


def test_an_unprompted_bare_phrase_is_not_captured_as_a_name() -> None:
    (turn,) = conversation("Purple Elephant")

    assert turn.outcome == "not_understood" and turn.memory.name is None


@pytest.mark.parametrize("text", ["no idea BVS-10234", "BVS-10234 asdf qwerty"])
def test_adding_a_reference_does_not_turn_noise_into_a_name(text: str) -> None:
    (turn,) = conversation(text)

    assert turn.outcome == "ask_for_name"
    assert turn.memory.name is None
    assert_case_is_private(turn)


@pytest.mark.parametrize(
    ("message", "details", "opening"),
    [
        (
            "I want to reschedule my appointment",
            "rahul menon BVS-10198",
            "Thanks, Rahul. ",
        ),
        ("My visa is late", "AISHA  KHAN BVS-10234", "I'm sorry for the delay, Aisha."),
    ],
)
def test_other_personalized_replies_capitalize_the_first_name(
    message: str, details: str, opening: str
) -> None:
    _, result = conversation(message, details)

    assert result.reply.startswith(opening)


def test_only_three_teams_take_tickets() -> None:
    assert set(get_args(Team)) == {"Visa team", "Front desk", "Finance"}


@pytest.mark.parametrize(
    ("ref", "team"),
    [
        ("BVS-10234", "Visa team"),
        ("BVS-10177", "Front desk"),
        ("BVS-10198", "Front desk"),
    ],
)
def test_a_complaint_goes_to_the_visa_team_for_visas_and_the_front_desk_otherwise(
    ref: str, team: str
) -> None:
    application = next(app for app in APPLICATIONS if app.ref == ref)

    assert triage("complaint", "this is taking too long", application).team == team


def test_three_unclear_messages_get_three_easier_tries_before_a_person() -> None:
    first, second, third, handoff = conversation(
        "purple elephant", "banana keyboard", "orange table", "green window"
    )

    assert first.reply.startswith("Sorry, I didn't quite get that.")
    assert 'For example: "Where is my visa?"' in second.reply
    assert third.reply.startswith("I'm trying to understand, but I can't quite get it.")
    assert [chip.label for chip in third.chips] == [
        "Visa status",
        "Documents",
        "Appointment",
        "Complaint or refund",
        "Talk to a person",
    ]
    assert not first.actions and not second.actions and not third.actions
    (action,) = handoff.actions
    assert isinstance(action, EscalateAction)
    assert (action.reason, action.team, action.priority) == (
        "not-understood",
        "Front desk",
        "Low",
    )
    assert action.rule == "Not understood after 3 tries → Front desk, Low"
    assert "could not understand" in action.why


def test_a_topic_chip_after_the_third_try_gets_help_without_a_ticket() -> None:
    *_, third, picked = conversation(
        "purple elephant",
        "banana keyboard",
        "orange table",
        "I want to make a complaint",
    )

    assert third.chips[3].say == "I want to make a complaint"
    assert picked.memory.misunderstood == 0
    assert all(action.type != "escalate" for action in picked.actions)


def test_the_last_tries_and_the_goodbye_are_sent_word_for_word() -> None:
    *_, rephrase, options = conversation(
        "purple elephant", "banana keyboard", "orange table"
    )
    *_, closed = conversation("asdf", "qwerty", "zxcvb")

    assert all(is_fixed(result) for result in (rephrase, options, closed))


def test_a_ticket_for_a_known_customer_says_how_they_will_be_contacted() -> None:
    (complaint,) = conversation(AISHA_CASE)

    assert complaint.footer == (
        "A person will contact you within 2 hours at a•••@example.com."
    )
    assert not complaint.memory.awaiting_contact_email


def test_a_ticket_without_an_email_asks_for_one() -> None:
    (handoff,) = conversation("I want to talk to a person")

    assert handoff.footer == (
        "A person will contact you within 4 hours. What's the best email to reach you on?"
    )
    assert handoff.memory.awaiting_contact_email


def test_an_email_after_the_question_goes_on_the_ticket() -> None:
    _, thanks = conversation("I want to talk to a person", "it's sam.lee@example.com")

    assert thanks.reply == (
        "Thanks. A person will contact you within 4 hours at s•••@example.com."
    )
    assert [(a.type, getattr(a, "email", None)) for a in thanks.actions] == [
        ("contactEmail", "sam.lee@example.com")
    ]
    assert not thanks.memory.awaiting_contact_email


def test_no_email_is_fine_and_the_ticket_number_is_the_way_back() -> None:
    _, declined = conversation("I want to talk to a person", "no thanks")

    assert declined.reply == templates.NO_CONTACT_EMAIL
    assert not declined.actions and not declined.memory.awaiting_contact_email


def test_another_question_instead_of_an_email_is_simply_answered() -> None:
    _, answered = conversation(
        "I want to talk to a person", "How much does a visit visa cost?"
    )

    assert answered.outcome == "faq_answer"
    assert not answered.memory.awaiting_contact_email


def test_the_reply_time_is_said_once_in_the_contact_line_not_by_the_ai() -> None:
    (handoff,) = conversation("I want to talk to a person")

    assert "reply_within" not in handoff.facts
    assert "within 4 hours" in handoff.footer and "within" not in handoff.reply
