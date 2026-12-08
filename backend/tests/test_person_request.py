"""Asking for a person: collect name, email and what it's about, then open one ticket.

Email is required (asked twice at most); name and reason are optional. Without an email
the ticket still opens, High priority, flagged for a reply in the chat. The reason
picks the team and priority with the existing triage rules.
"""

from dataclasses import replace
from uuid import uuid4

from app.cases.applications import InMemoryApplicationRepository
from app.cases.demo_data import DEMO_APPLICATIONS
from app.chat.schemas import ChatRequest
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.tickets.repository import InMemoryTicketRepository

EMAIL = "rahul@example.test"


class Sender:
    def __init__(self):
        self.messages = []

    def submit(self, message):
        self.messages.append(message)


def chat():
    tickets, sender = InMemoryTicketRepository(), Sender()
    application = replace(DEMO_APPLICATIONS[0], email="test@example.test")
    service = ChatService(
        InMemorySessionStore(60, 10),
        history_turns=10,
        repository=InMemoryApplicationRepository([application]),
        tickets=tickets,
        acknowledgement=sender,
    )
    session = None

    def send(message):
        nonlocal session
        result = service.handle(
            ChatRequest(session_id=session, client_message_id=uuid4(), message=message)
        )
        session = result.session_id
        return result

    return send, tickets, sender, application


def only_ticket(tickets):
    listed = tickets.list()
    assert len(listed) == 1
    return listed[0]


def test_person_request_asks_for_name_and_email_before_any_ticket():
    send, tickets, _, _ = chat()

    reply = send("I want to speak to a person")

    assert "name" in reply.reply and "email" in reply.reply
    assert tickets.list() == []
    assert not any(action.type == "escalate" for action in reply.actions)


def test_name_email_and_reason_open_one_ticket_with_context():
    send, tickets, sender, _ = chat()
    send("I want to speak to a person")

    asked = send(f"Rahul Menon, {EMAIL}")
    assert "what it's about" in asked.reply
    assert tickets.list() == []

    done = send("I need help choosing the right attestation service")

    ticket = only_ticket(tickets)
    assert ticket.customer == "Rahul Menon"
    assert ticket.contact_email == EMAIL
    assert "choosing the right attestation service" in ticket.why
    assert ticket.team == "Front desk" and ticket.priority == "Medium"
    assert done.actions[0].type == "escalate"
    assert len(sender.messages) == 1 and sender.messages[0].first_name == "Rahul"


def test_payment_reason_goes_to_finance():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")
    send(f"Rahul Menon, {EMAIL}")

    send("I was charged twice for my visa")

    ticket = only_ticket(tickets)
    assert ticket.team == "Finance"


def test_urgent_reason_goes_to_the_visa_team_at_high():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")
    send(f"Rahul Menon, {EMAIL}")

    send("My appointment got cancelled and I fly tomorrow")

    ticket = only_ticket(tickets)
    assert ticket.priority == "High" and ticket.team == "Visa team"


def test_complaint_reason_uses_complaint_triage():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")
    send(f"Rahul Menon, {EMAIL}")

    send("This is unacceptable, my visa is late")

    assert only_ticket(tickets).category == "Complaints"


def test_reason_in_the_first_message_is_not_asked_again():
    send, tickets, _, _ = chat()
    first = send("I want to speak to someone about my refund")
    assert "email" in first.reply

    send(f"Rahul Menon, {EMAIL}")

    ticket = only_ticket(tickets)
    assert ticket.team == "Finance"
    assert "about my refund" in ticket.why


def test_email_is_asked_a_second_time_and_said_to_be_needed():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")

    again = send("Rahul Menon")

    assert "need" in again.reply and "email" in again.reply
    assert tickets.list() == []


def test_no_email_after_two_asks_still_opens_a_high_ticket_for_the_chat():
    send, tickets, sender, _ = chat()
    send("I want to speak to a person")
    send("no")
    asked = send("no thanks")
    assert "what it's about" in asked.reply

    done = send("I need help with my documents")

    ticket = only_ticket(tickets)
    assert ticket.contact_email is None
    assert ticket.priority == "High"
    assert "chat" in ticket.next_action.lower()
    assert "no contact details" in ticket.rule.lower()
    assert "chat" in done.reply and "email" in done.reply
    assert sender.messages == []


def test_skipping_the_reason_still_opens_the_ticket():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")
    send(f"Rahul Menon, {EMAIL}")

    send("I'd rather not say")

    ticket = only_ticket(tickets)
    assert ticket.team == "Front desk"
    assert ticket.why == "Customer asked to speak to a person."


def test_verified_customer_is_only_asked_what_it_is_about(monkeypatch):
    send, tickets, sender, application = chat()
    send(f"{application.name} {application.ref}")

    asked = send("I want to speak to a person")
    assert "what it's about" in asked.reply
    assert "email" not in asked.reply

    send("I need to change the name on my application")

    ticket = only_ticket(tickets)
    assert ticket.contact_email == "test@example.test"
    assert ticket.application_ref == application.ref
    assert sender.messages and sender.messages[0].email == "test@example.test"


def test_known_name_is_not_asked_again():
    send, _, _, _ = chat()
    send("Hi, I'm Rahul")

    asked = send("I want to speak to a person")

    assert "email" in asked.reply
    assert "name" not in asked.reply


def test_asking_again_after_the_ticket_does_not_start_over():
    send, tickets, _, _ = chat()
    send("I want to speak to a person")
    send(f"Rahul Menon, {EMAIL}")
    send("I need help choosing a service")

    again = send("I want to speak to a person")

    assert "already with our" in again.reply
    assert len(tickets.list()) == 1


def test_new_enquiry_asks_name_email_and_service_before_any_ticket():
    send, tickets, _, _ = chat()
    offer = send("I want to apply for a visit visa")
    assert "Front desk" in offer.reply

    asked = send("sure")

    assert "name" in asked.reply and "email" in asked.reply
    assert tickets.list() == []
    assert not any(action.type == "escalate" for action in asked.actions)


def test_new_enquiry_asks_which_service_then_opens_a_front_desk_ticket():
    send, tickets, sender, _ = chat()
    send("I want to apply for a visit visa")
    send("sure")

    asked = send(f"Rahul Menon, {EMAIL}")
    assert "service" in asked.reply and "country" in asked.reply
    assert tickets.list() == []

    done = send("A visit visa for the UK")

    ticket = only_ticket(tickets)
    assert ticket.team == "Front desk" and ticket.category == "New enquiry"
    assert ticket.customer == "Rahul Menon"
    assert ticket.contact_email == EMAIL
    assert "visit visa for the UK" in ticket.why
    assert done.actions[0].type == "escalate"
    assert len(sender.messages) == 1


def test_new_enquiry_declined_opens_nothing():
    send, tickets, _, _ = chat()
    send("I want to apply for a visit visa")

    send("no thanks")

    assert tickets.list() == []


def test_how_does_this_work_explains_before_offering_the_desk():
    send, _, _, _ = chat()

    reply = send("I am new to this. How does this work?")

    assert "check an existing application" in reply.reply
