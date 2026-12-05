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
    assert AISHA.ref in answer.reply and AISHA.status in answer.reply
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
    assert chat.send(missed.chips[0].say).reply == QUESTION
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
    lookup.assert_called_once_with(AISHA.name, WRONG_EMAIL)


def test_multiple_applications_offer_a_choice():
    second = replace(AISHA, ref="BVS-12345", service="Visit visa")
    chat = demo_chat(AISHA, second)
    chat.say("Check my status", "Aisha Khan, I don't have my reference")
    choices = chat.send(EMAIL)
    assert choices.memory.ref is None
    assert len(choices.chips) == 2
    answer = chat.send(choices.chips[1].say)
    assert answer.memory.ref == second.ref


def test_email_is_asked_first_even_when_the_name_is_unknown(monkeypatch):
    chat = demo_chat(AISHA)
    lookup = Mock(wraps=chat.repository.find_by_name_and_email)
    monkeypatch.setattr(chat.repository, "find_by_name_and_email", lookup)
    prompt, name, answer = chat.say("I don't have a reference", EMAIL, "Aisha Khan")
    assert QUESTION in prompt.reply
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
    chat.say("Check my status", "ALisha khan", "I can't remember", EMAIL)
    found = chat.send(correction)
    assert found.memory.ref == "BVS-10234"
    assert found.memory.name == "Aisha Khan"


def test_wrong_name_retry_hands_over_without_restarting():
    chat = demo_chat(AISHA)
    chat.say("Check my status", "ALisha khan", "I can't remember", EMAIL)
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
    chat.say("Check my status", "ALisha khan", "I can't remember", "Its Aisha")
    assert chat.send(EMAIL).memory.ref == AISHA.ref


def test_name_after_handover_keeps_team_question_progress():
    chat = start_lookup()
    chat.say(WRONG_EMAIL, "different@example.com", "Visa")
    before = chat.service._store.get(chat.session).memory.enquiry
    chat.send("Aisha Khan?")
    after = chat.service._store.get(chat.session).memory.enquiry
    assert after == before
