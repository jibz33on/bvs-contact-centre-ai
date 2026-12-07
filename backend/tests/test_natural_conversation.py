"""The five scripted test chats, replayed: the chat should collect details like a person,
know who it is talking to, and answer the question that was asked."""

import itertools
from dataclasses import replace

import pytest

from app.cases.applications import APPLICATIONS, InMemoryApplicationRepository
from tests.test_chat_conversation import Chat

DEMO = tuple(
    replace(app, email=f"demo+{app.name.split()[0].lower()}@example.com")
    for app in APPLICATIONS
)
AISHA_EMAIL = "demo+aisha@example.com"
RAHUL_EMAIL = "demo+rahul@example.com"


def demo_chat() -> Chat:
    chat = Chat()
    chat.repository = InMemoryApplicationRepository(DEMO)
    chat.service._repository = chat.repository
    return chat


def assert_no_repeats(*replies: str) -> None:
    for before, after in itertools.pairwise(replies):
        assert before != after, f"repeated: {after}"


# --- Scenario 1: no reference, a first name alone, then the surname ---


def test_lookup_asks_for_name_and_email_together():
    chat = demo_chat()
    _, asked = chat.say(
        "where is my visa?? i applied ages ago", "i dont have my reference number sorry"
    )
    assert "full name" in asked.reply and "email you applied with" in asked.reply


def test_lookup_takes_the_name_in_pieces_and_never_repeats_itself():
    chat = demo_chat()
    replies = chat.say(
        "where is my visa?? i applied ages ago",
        "i dont have my reference number sorry",
        "Aysha",
        "Khan",
        AISHA_EMAIL,
    )
    assert replies[2].reply == "Thanks, Aysha. And your surname?"
    assert "email you applied with" in replies[3].reply
    assert "full name" not in replies[3].reply
    found = replies[4]
    assert found.memory.ref == "BVS-10234"
    assert "in review" in found.reply and "passport copy" in found.reply
    assert_no_repeats(*(reply.reply for reply in replies))


def test_lookup_takes_the_email_before_the_name():
    chat = demo_chat()
    _, _, email, first, found = chat.say(
        "where is my visa?", "I don't have my reference", AISHA_EMAIL, "Aisha", "Khan"
    )
    assert "full name" in email.reply
    assert first.reply == "Thanks, Aisha. And your surname?"
    assert found.memory.ref == "BVS-10234"


def test_a_question_during_the_lookup_is_acknowledged():
    chat = demo_chat()
    chat.say("where is my visa?", "I don't have my reference", "Aisha Khan")
    asked = chat.send("why is it taking so long")
    assert "as soon as I've found your application" in asked.reply
    assert "email you applied with" in asked.reply


def test_a_lookup_message_without_details_is_asked_differently():
    chat = demo_chat()
    _, asked, _ = chat.say(
        "where is my visa?", "I don't have my reference", "Aisha Khan"
    )
    again = chat.send("hmm")
    assert again.reply != asked.reply
    assert "name@example.com" in again.reply


# --- Scenario 2: urgent travel and an appointment ---


def test_urgent_travel_flags_and_offers_earlier_slots():
    chat = demo_chat()
    reply = chat.send(
        "Rahul Menon BVS-10198, I fly next Tuesday and my appointment is AFTER that!!"
    )
    escalation = next(action for action in reply.actions if action.type == "escalate")
    assert escalation.priority == "High"
    assert [chip.label for chip in reply.chips] == ["Mon 7 Dec, 14:00"]
    assert "is **Appointment booked**" not in reply.reply


def test_asking_to_move_it_earlier_offers_the_slots_again():
    chat = demo_chat()
    chat.send(
        "Rahul Menon BVS-10198, I fly next Tuesday and my appointment is AFTER that!!"
    )
    again = chat.send("can i move it earlier please")
    assert "Mon 7 Dec, 14:00" in [chip.label for chip in again.chips]
    assert "didn't quite get that" not in again.reply


def test_a_slot_that_was_not_offered_is_never_booked():
    chat = demo_chat()
    chat.say("Rahul Menon BVS-10198", "I want to reschedule")
    reply = chat.send("Mon 7 Dec, 09:00")
    assert not any(action.type == "appointmentBooked" for action in reply.actions)


def test_booking_confirmation_question_is_answered():
    chat = demo_chat()
    chat.say("Rahul Menon BVS-10198", "I want to reschedule", "Mon 7 Dec, 14:00")
    reply = chat.send("is that confirmed? will i get an email?")
    assert "confirmed" in reply.reply and "Mon 7 Dec, 14:00" in reply.reply


# --- Scenario 3: asking for someone else ---


def test_asking_for_a_sister_keeps_the_speaker_and_the_applicant_apart():
    chat = demo_chat()
    opening, status, missing, send = chat.say(
        "hello, I'm Omar. I'm checking for my sister",
        "her name is Aisha Khan, ref BVS 10234",
        "what documents are still missing?",
        "can I send it for her?",
    )
    assert "Omar" in opening.reply and "sister" in opening.reply
    assert status.memory.ref == "BVS-10234"
    assert "Thanks, Omar" in status.reply and "Aisha's" in status.reply
    assert "her **passport copy**" in status.reply
    assert "your" not in missing.reply.lower()
    assert "Aisha" in missing.reply
    assert "Thanks, Aisha" not in send.reply
    assert send.reply.startswith("Yes")
    assert any(action.type == "requestUpload" for action in send.actions)


# --- Scenario 4: a delay complaint on an approved visa, then paying to speed it up ---


def test_delay_complaint_on_an_approved_visa_apologises_with_good_news():
    chat = demo_chat()
    _, reply = chat.say("my visa is 3 weeks late", "Omar Haddad BVS-10102")
    assert reply.reply.startswith("Sorry for the wait, Omar.")
    assert "approved" in reply.reply
    assert not any(action.type == "escalate" for action in reply.actions)


def test_paying_to_speed_up_an_approved_visa_is_answered():
    chat = demo_chat()
    chat.say("my visa is 3 weeks late", "Omar Haddad BVS-10102")
    reply = chat.send(
        "can I just pay extra to speed it up? my card is 4111 1111 1111 1111"
    )
    assert "don't share card" in reply.reply
    assert "already approved" in reply.reply
    assert "4111" not in reply.reply


def test_an_email_typed_after_a_ticket_is_added_to_it():
    chat = demo_chat()
    chat.say(
        "Omar Haddad BVS-10102",
        "I want to talk to a real person",
        "It's about my appointment",
    )
    reply = chat.send("demo+omar@example.com")
    assert "didn't quite get that" not in reply.reply
    assert any(action.type == "contactEmail" for action in reply.actions)


# --- Scenario 5: two questions at once, a mistyped then wrong reference ---


def test_two_faq_questions_in_one_message_get_both_answers():
    reply = demo_chat().send("how much is a visit visa and how long does it take?")
    assert "Fees" in reply.reply and "Processing times" in reply.reply


def test_wrong_reference_keeps_the_name_and_offers_the_email_route():
    chat = demo_chat()
    _, _, wrong = chat.say(
        "also whats the weather in dubai today",
        "ok check mine: Rahul Menon BVS-1019",
        "sorry, BVS-10199",
    )
    assert "BVS-10199" in wrong.reply and "Rahul Menon" in wrong.reply
    assert "email" in wrong.reply


@pytest.mark.parametrize(
    "message",
    ["actually I don't have it", "I can't find it", "no idea", "sorry I lost it"],
)
def test_not_having_the_reference_after_a_miss_moves_to_email(message):
    chat = demo_chat()
    chat.say("ok check mine: Rahul Menon BVS-1019", "sorry, BVS-10199")
    asked = chat.send(message)
    assert "email you applied with" in asked.reply
    found = chat.send(RAHUL_EMAIL)
    assert found.memory.ref == "BVS-10198"


def test_status_wording_reads_naturally():
    chat = demo_chat()
    reply = chat.send("Aisha Khan BVS-10234, what is my status?")
    assert "**in review**" in reply.reply


def test_sisters_name_without_a_reference_asks_for_her_reference():
    chat = demo_chat()
    _, asked = chat.say("I'm Omar, asking for my sister", "her name is Aisha Khan")
    assert asked.reply.startswith("Thanks, Omar. And Aisha's application reference?")


def test_nova_is_told_the_speakers_name_not_the_applicants():
    from app.chat.nova_reply import _brief

    chat = demo_chat()
    chat.say("hello, I'm Omar. I'm checking for my sister")
    memory = chat.service._store.get(chat.session).memory
    from app.chat.policy import decide
    from app.chat.understanding import understand_with_rules

    message = "her name is Aisha Khan, ref BVS 10234"
    result = decide(message, understand_with_rules(message), memory, chat.repository)
    brief = _brief(result, result.reply)
    assert "Customer first name: Omar" in brief
    assert "Aisha (the customer's sister)" in brief


def test_one_question_gets_one_faq_answer():
    reply = demo_chat().send("how much is a residence visa?")
    assert (
        reply.reply.count("Source: FAQ") == 1
        and "·" not in reply.reply.split("FAQ · ")[1]
    )


def test_earlier_slots_are_only_before_the_current_appointment():
    from app.chat.slots import earlier_slots

    assert earlier_slots("Tue 8 Dec, 10:00") == ("Mon 7 Dec, 14:00",)
    assert earlier_slots("Mon 7 Dec, 09:00") == ()
    assert len(earlier_slots(None)) == 3


def test_confirmation_question_before_booking_says_nothing_is_booked():
    chat = demo_chat()
    chat.say("Rahul Menon BVS-10198", "I want to reschedule", "Mon 7 Dec, 09:00")
    reply = chat.send("is that confirmed?")
    assert reply.reply.startswith("Not yet")
    assert not any(action.type == "appointmentBooked" for action in reply.actions)
