"""'I'll come back later' is a polite goodbye, never a status question."""

import pytest

from app.chat.understanding import understand, understand_with_rules
from tests.test_natural_conversation import demo_chat


@pytest.mark.parametrize(
    "message",
    [
        "I will get back to you when I get a new passport",
        "I'll send it later",
        "ok I will renew it and come back",
        "I'll upload it once I have the new one",
        "Thanks, I'll come back later",
    ],
)
def test_coming_back_later_is_read_as_a_goodbye(message):
    assert understand_with_rules(message).intent == "closing"


@pytest.mark.parametrize(
    "message",
    [
        "will I get my visa back later?",
        "I'll be back in Dubai tomorrow, can I move my appointment",
        "when I get my visa can I travel",
        "what is my status",
    ],
)
def test_questions_are_not_read_as_coming_back_later(message):
    assert understand_with_rules(message).intent != "closing"


class _NovaSaysStatus:
    def classify(self, message, history):
        raise AssertionError("the model should not be asked")


def test_coming_back_later_never_reaches_the_model():
    reading = understand(
        "I will get back to you when I get a new passport", (), _NovaSaysStatus()
    )
    assert reading.intent == "closing"


def test_after_an_expired_passport_the_reply_says_to_come_back_and_upload():
    chat = demo_chat()
    chat.say("Rahul Menon BVS-10198", "Can I send my passport?")
    reply = chat.send("I will get back to you when I get a new passport")
    assert reply.reply == (
        "No problem, Rahul. When you have your new passport, just come back and "
        "upload it here. Take care."
    )
    assert "appointment" not in reply.reply


def test_coming_back_later_with_nothing_waiting_is_a_plain_goodbye():
    chat = demo_chat()
    chat.say("Rahul Menon BVS-10198")
    reply = chat.send("ok I'll get back to you later")
    assert reply.reply == "No problem, Rahul. Come back any time. Take care."
