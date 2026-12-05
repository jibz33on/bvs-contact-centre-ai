from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import Mock

from app.cases.application import Application
from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from app.cases.postgres import PostgresApplicationRepository
from app.integrations.db import DatabaseConfigError
from tests.test_chat_conversation import Chat

EMAIL = "demo+aisha@example.com"
AISHA = replace(APPLICATIONS[0], email=EMAIL)
QUESTION = "What's the email you applied with?"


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


def test_nonmatch_and_no_email_continue_to_the_front_desk():
    for email in ("another@example.com", "I don't have an email"):
        chat = demo_chat(AISHA)
        chat.say("Check my status", "Aisha Khan, I don't have my reference")
        answer = chat.send(email)
        assert AISHA.ref not in answer.reply and answer.memory.ref is None
        assert "Which service" in answer.reply
        _, _, _, opened = chat.say(
            "Visa", "Residence visa", "This week", "contact@example.com"
        )
        assert "Front desk" in opened.reply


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
    assert "couldn't find an application with those details" in answer.reply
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
