from contextlib import nullcontext
from dataclasses import asdict, replace
from datetime import date
from unittest.mock import Mock

import pytest

from app.cases.application import Application
from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from app.cases.postgres import PostgresApplicationRepository
from app.cases.seed import seed_demo
from app.integrations.db import DatabaseConfigError
from tests.test_chat_conversation import Chat

EMAIL = "demo+aisha@example.com"
AISHA = replace(APPLICATIONS[0], email=EMAIL)
QUESTION = "What's the email you applied with?"
FIRST_MISS = (
    "I couldn't find an application with that name and email. It may be under a "
    "different email address. Would you like to try another one, or shall I pass "
    "this to our team to find it for you?"
)
WRONG_EMAIL = "another@example.com"


def demo_chat(*applications: Application) -> Chat:
    chat = Chat()
    chat.repository = InMemoryApplicationRepository(applications)
    chat.service._repository = chat.repository
    return chat


def test_email_lookup_returns_reference_and_status_without_a_ticket():
    chat = demo_chat(AISHA)
    _, prompt = chat.say("Check my status", "Aisha Khan, I don't have my reference")
    assert QUESTION in prompt.reply
    nova = Mock()
    chat.service._nova = nova
    chat.service._responder = nova
    answer = chat.send(EMAIL.upper())
    assert answer.memory.ref == AISHA.ref
    assert AISHA.ref in answer.reply and AISHA.status.lower() in answer.reply
    assert not any(action.type == "escalate" for action in answer.actions)
    assert not nova.mock_calls


def start_lookup() -> Chat:
    chat = demo_chat(AISHA)
    chat.say("Check my status", "Aisha Khan, I don't have my reference")
    return chat


def assert_front_desk_enquiry(chat: Chat, opening: str) -> None:
    assert "Which service" in opening
    _, _, _, opened = chat.say(
        "Visa", "Residence visa", "This week", "contact@example.com"
    )
    assert "Front desk" in opened.reply


def test_no_email_continues_to_the_front_desk():
    chat = start_lookup()
    assert_front_desk_enquiry(chat, chat.send("I don't have an email").reply)


def test_first_miss_offers_both_choices_without_nova():
    chat = start_lookup()
    nova = Mock()
    chat.service._nova = nova
    chat.service._responder = nova
    reply = chat.send(WRONG_EMAIL)
    assert reply.reply == FIRST_MISS
    assert [chip.label for chip in reply.chips] == [
        "Try another email",
        "Pass it to the team",
    ]
    assert reply.memory.ref is None and not reply.actions
    assert not nova.mock_calls


def test_retry_chip_asks_for_email_and_finds_a_match():
    chat = start_lookup()
    missed = chat.send(WRONG_EMAIL)
    assert QUESTION in chat.send(missed.chips[0].say).reply
    found = chat.send(EMAIL)
    assert found.memory.ref == AISHA.ref
    assert not any(action.type == "escalate" for action in found.actions)


def test_email_entered_directly_retries_the_lookup():
    chat = start_lookup()
    chat.send(WRONG_EMAIL)
    assert chat.send(EMAIL).memory.ref == AISHA.ref


def test_second_miss_goes_straight_to_the_enquiry():
    chat = start_lookup()
    chat.send(WRONG_EMAIL)
    missed = chat.send("different@example.com")
    assert missed.reply.startswith(
        "I still couldn't find it, so I'll pass this to our team."
    )
    assert "Try another email" not in [chip.label for chip in missed.chips]
    assert_front_desk_enquiry(chat, missed.reply)


def test_pass_to_the_team_continues_without_another_lookup(monkeypatch):
    chat = start_lookup()
    lookup = Mock(wraps=chat.repository.find_by_name_and_email)
    monkeypatch.setattr(chat.repository, "find_by_name_and_email", lookup)
    missed = chat.send(WRONG_EMAIL)
    assert_front_desk_enquiry(chat, chat.send(missed.chips[1].say).reply)
    # The contact email is checked once more in case it finds the case; it doesn't.
    assert lookup.call_args_list[0].args == (AISHA.name, WRONG_EMAIL)


def test_multiple_applications_offer_a_choice():
    second = replace(AISHA, ref="BVS-12345", service="Visit visa")
    chat = demo_chat(AISHA, second)
    chat.say("Check my status", "Aisha Khan, I don't have my reference")
    choices = chat.send(EMAIL)
    assert choices.memory.ref is None
    assert len(choices.chips) == 2
    answer = chat.send(choices.chips[1].say)
    assert answer.memory.ref == second.ref


def test_name_and_email_are_asked_together_when_the_name_is_unknown(monkeypatch):
    chat = demo_chat(AISHA)
    lookup = Mock(wraps=chat.repository.find_by_name_and_email)
    monkeypatch.setattr(chat.repository, "find_by_name_and_email", lookup)
    prompt, name, answer = chat.say("I don't have a reference", EMAIL, "Aisha Khan")
    assert "full name and the email you applied with" in prompt.reply
    assert "full name" in name.reply
    assert answer.memory.ref == AISHA.ref
    lookup.assert_called_once_with(AISHA.name, EMAIL)


def test_mismatched_name_does_not_reveal_the_application():
    answer = demo_chat(AISHA).say(
        "Check my status", "Omar Haddad, I don't have my reference", EMAIL
    )[-1]
    assert answer.reply == FIRST_MISS
    assert answer.memory.ref is None and not answer.actions
    assert AISHA.name not in answer.reply and AISHA.ref not in answer.reply


def test_valid_reference_bypasses_email_lookup(monkeypatch):
    chat = demo_chat(AISHA)
    lookup = Mock()
    monkeypatch.setattr(chat.repository, "find_by_name_and_email", lookup)
    _, answer = chat.say("Check my status", f"Aisha Khan, {AISHA.ref}")
    assert QUESTION not in answer.reply
    assert answer.memory.ref == AISHA.ref
    lookup.assert_not_called()


def test_reference_found_while_waiting_for_email_bypasses_email_lookup(monkeypatch):
    chat = demo_chat(AISHA)
    lookup = Mock()
    monkeypatch.setattr(chat.repository, "find_by_name_and_email", lookup)
    _, prompt, answer = chat.say(
        "Check my status", "Aisha Khan, I don't have my reference", AISHA.ref
    )
    assert QUESTION in prompt.reply and answer.memory.ref == AISHA.ref
    lookup.assert_not_called()


def test_postgres_fallback_uses_demo_records_and_can_book_a_demo_appointment():
    repo = PostgresApplicationRepository(
        Mock(side_effect=DatabaseConfigError("No database configured"))
    )
    assert repo.find(AISHA.ref) == APPLICATIONS[0]
    assert repo.find_by_name_and_email(AISHA.name, EMAIL) == ()
    assert repo.update_appointment(AISHA.ref, "Thursday").appointment == "Thursday"
    assert repo.find(AISHA.ref).appointment == "Thursday"


def test_a_healthy_database_miss_does_not_return_a_demo_record():
    engine = Mock()
    connection = Mock()
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = (
        None
    )
    engine.connect.return_value = nullcontext(connection)
    repo = PostgresApplicationRepository(lambda: engine)
    assert repo.find(AISHA.ref) is None
    connection.execute.assert_called_once()


def test_name_and_email_can_be_supplied_together():
    _, answer = demo_chat(AISHA).say(
        "I don't have a reference", f"{AISHA.name}, {EMAIL}"
    )
    assert answer.memory.ref == AISHA.ref


def test_repository_reads_fixed_days_open_independent_of_database_date():
    engine = Mock()
    connection = Mock()
    engine.connect.return_value = nullcontext(connection)
    dataset = {app.ref: app for app in APPLICATIONS[:2]}
    database_date = date(2026, 12, 5)
    opened_on = {AISHA.ref: date(2026, 11, 21), APPLICATIONS[1].ref: database_date}

    def execute(query, params):
        row = asdict(dataset[params["ref"]])
        if "CURRENT_DATE" in str(query):
            row["days_open"] = (database_date - opened_on[params["ref"]]).days
        result = Mock()
        result.mappings.return_value.one_or_none.return_value = row
        return result

    connection.execute.side_effect = execute
    repo = PostgresApplicationRepository(lambda: engine)
    assert repo.find(AISHA.ref).days_open == 14
    database_date = date(2026, 12, 20)
    assert repo.find(AISHA.ref).days_open == 14
    assert repo.find(APPLICATIONS[1].ref).days_open is None


def test_seed_writes_the_fixed_days_open_and_preserves_null():
    engine = Mock()
    connection = Mock()
    engine.begin.return_value = nullcontext(connection)
    seed_demo(engine, "demo@example.com")
    rows = {
        call.args[1]["ref"]: (str(call.args[0]), call.args[1]["days_open"])
        for call in connection.execute.call_args_list
        if "INSERT INTO applications" in str(call.args[0])
    }
    assert rows[AISHA.ref][1] == 14
    assert rows[APPLICATIONS[1].ref][1] is None
    assert all("days_open = EXCLUDED.days_open" in sql for sql, _ in rows.values())


@pytest.mark.parametrize(
    "correction",
    ["Its Aisha", "It's Aisha Khan", "Aisha Khan?", "my name is Aisha Khan!"],
)
def test_correct_name_reuses_email(correction):
    chat = demo_chat(AISHA)
    chat.say("Check my status", "Amina khan", "I can't remember", EMAIL)
    found = chat.send(correction)
    assert found.memory.ref == "BVS-10234"
    assert found.memory.name == "Aisha Khan"


def test_wrong_name_retry_hands_over_without_restarting():
    chat = demo_chat(AISHA)
    chat.say("Check my status", "Amina khan", "I can't remember", EMAIL)
    missed = chat.send("Its Maria")
    assert missed.reply.startswith(
        "I still couldn't find it, so I'll pass this to our team."
    )
    answer = chat.send("Aisha khan?")
    assert QUESTION not in answer.reply
    assert answer.memory.ref is None
    assert (
        chat.service._store.get(str(answer.session_id)).memory.application_lookup
        is None
    )


def test_name_correction_before_email_is_retained():
    chat = demo_chat(AISHA)
    chat.say("Check my status", "Amina khan", "I can't remember", "Its Aisha")
    assert chat.send(EMAIL).memory.ref == AISHA.ref


def test_name_after_handover_keeps_team_question_progress():
    chat = start_lookup()
    chat.say(WRONG_EMAIL, "different@example.com", "Visa")
    before = chat.service._store.get(chat.session).memory.enquiry
    chat.send("Aisha Khan?")
    after = chat.service._store.get(chat.session).memory.enquiry
    assert after == before


# --- Fix 1: every common way of saying "I don't have my reference" ---


@pytest.mark.parametrize(
    "message",
    [
        "I can't remember my application number",
        "I forgot my reference number",
        "I don't have my BVS number",
        "I lost my ref number",
        "I can't recall my reference",
        "I dont know my application number",
    ],
)
def test_no_reference_phrasings_go_straight_to_the_email_question(message):
    chat = demo_chat(AISHA)
    _, _, asked = chat.say("Check my status", "Aisha Khan", message)
    assert QUESTION in asked.reply


@pytest.mark.parametrize(
    "message", ["I want a refund", "My application number is BVS-10234"]
)
def test_no_reference_phrasing_does_not_catch_other_messages(message):
    from app.chat.identity import NO_REFERENCE

    assert NO_REFERENCE.search(message) is None


# --- Fix 2: forgive a small first-name typo when the email matches exactly ---


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Aisha Khan", True),
        ("aisha  KHAN", True),
        ("Alisha Khan", True),
        ("Aysha Khan", True),
        ("Aish Khan", True),
        ("Amina Khan", False),
        ("Aisha Kahn", False),
        ("John Smith", False),
        ("Aisha", False),
    ],
)
def test_close_name_rules(typed, expected):
    from app.cases.names import names_match

    assert names_match(typed, "Aisha Khan") is expected


def test_short_first_names_must_match_exactly():
    from app.cases.names import names_match

    assert names_match("Li Wei", "Li Wei")
    assert not names_match("Lu Wei", "Li Wei")


def test_typo_in_first_name_is_found_with_the_exact_email():
    chat = demo_chat(AISHA)
    chat.say("Check my status", "Alisha Khan, I don't have my reference")
    found = chat.send(EMAIL)
    assert found.memory.ref == AISHA.ref
    assert found.memory.name == "Aisha Khan"


def test_wrong_person_with_the_right_email_is_not_found():
    chat = demo_chat(AISHA)
    chat.say("Check my status", "John Smith, I don't have my reference")
    assert chat.send(EMAIL).reply == FIRST_MISS


# --- Fix 3: say so when the details belong to someone else ---

OTHER_PERSON = "Just to check, you're asking about Omar Haddad's application."


def test_introduced_as_one_person_then_another_persons_details_is_noted():
    chat = demo_chat(*APPLICATIONS)
    _, answer = chat.say(
        "Hi I am Aisha",
        "Omar Haddad, BVS-10102. What is the status of my application?",
    )
    assert answer.reply.startswith(OTHER_PERSON)
    assert answer.memory.ref == "BVS-10102"
    assert "approved" in answer.reply.lower()


def test_same_person_gets_no_note():
    chat = demo_chat(*APPLICATIONS)
    _, answer = chat.say(
        "Hi I am Omar",
        "Omar Haddad, BVS-10102. What is the status of my application?",
    )
    assert "Just to check" not in answer.reply


def test_note_is_said_once():
    chat = demo_chat(*APPLICATIONS)
    chat.say(
        "Hi I am Aisha",
        "Omar Haddad, BVS-10102. What is the status of my application?",
    )
    assert "Just to check" not in chat.send("Is there anything missing?").reply


# --- Fix 4: a first name alone gets a surname question ---

SURNAME = "What's your surname?"


@pytest.mark.parametrize("first", ["Its Aisha", "It's Aisha", "I'm Aisha"])
def test_first_name_alone_asks_for_the_surname(first):
    chat = demo_chat(AISHA)
    _, asked = chat.say("I need an update on my visa", first)
    assert asked.reply.startswith("Thanks, Aisha.")
    assert SURNAME in asked.reply


def test_surname_completes_the_name():
    chat = demo_chat(AISHA)
    _, _, answer = chat.say("I need an update on my visa", "Its Aisha", "Khan")
    assert answer.memory.name == "Aisha Khan"
    assert "reference" in answer.reply


def test_introduced_first_name_asks_for_the_surname_with_a_case_request():
    chat = demo_chat(AISHA)
    _, asked = chat.say("Hi I am Aisha", "I need an update on my visa")
    assert SURNAME in asked.reply


def test_surname_and_reference_together_verify():
    chat = demo_chat(AISHA)
    chat.say("I need an update on my visa", "Its Aisha")
    answer = chat.send("Khan, BVS-10234")
    assert answer.memory.ref == AISHA.ref


def test_a_typo_email_is_not_treated_as_an_id_number():
    chat = start_lookup()

    reply = chat.send("demo@+aisha@example.com")

    assert "card or ID numbers" not in reply.reply
    assert "doesn't look quite right" in reply.reply
    fixed = chat.send(EMAIL)
    assert fixed.memory.ref == AISHA.ref


@pytest.mark.parametrize(
    "answer", ["Check again", "try again", "Another email", "Yes", "search again"]
)
def test_retry_words_ask_for_the_email_again_and_never_become_a_name(answer):
    chat = start_lookup()
    chat.send(WRONG_EMAIL)

    again = chat.send(answer)

    assert QUESTION in again.reply
    assert again.memory.name == "Aisha Khan"
    assert not any(action.type == "escalate" for action in again.actions)
    found = chat.send(EMAIL)
    assert found.memory.ref == AISHA.ref


def test_a_matching_email_during_the_team_questions_finds_the_application():
    chat = start_lookup()
    chat.send(WRONG_EMAIL)
    chat.send("Pass it to the team")

    found = chat.send(f"its {EMAIL}")

    assert found.memory.ref == AISHA.ref
    assert AISHA.ref in found.reply
    assert not any(action.type == "escalate" for action in found.actions)


def test_after_the_hand_over_the_customer_is_told_a_reference_still_works():
    chat = start_lookup()
    chat.send(WRONG_EMAIL)
    chat.send("Pass it to the team")
    chat.say("Residence visa", "This week", "contact@example.com")

    asked = chat.send("What is my application status?")

    assert "already with our" in asked.reply
    assert "starts with BVS" in asked.reply


def test_part_of_a_mistyped_email_is_never_hidden_as_an_id_number():
    from app.chat.edge_cases import redact_sensitive_numbers

    assert redact_sensitive_numbers("jibz33on@+yusuf@gmail.com") == (
        "jibz33on@+yusuf@gmail.com"
    )
    assert redact_sensitive_numbers("passport AB1234567") == "passport [removed]"
