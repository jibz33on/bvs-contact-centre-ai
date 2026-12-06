"""A customer we can't find who is travelling soon: the lookup ticket is High."""

from app.chat.schemas import EscalateAction
from tests.test_natural_conversation import demo_chat

UNKNOWN_EMAIL = "nobody@example.com"


def lookup_ticket(*opening: str) -> EscalateAction:
    chat = demo_chat()
    replies = chat.say(
        *opening,
        "Jibin",
        "Kunjumon",
        "I don't remember",
        UNKNOWN_EMAIL,
        "pass it to the team",
        "visa",
        "visit visa",
        "2 weeks",
        UNKNOWN_EMAIL,
    )
    return next(
        action
        for reply in replies
        for action in reply.actions
        if isinstance(action, EscalateAction)
    )


def test_an_urgent_lookup_is_high_priority_at_the_front_desk():
    ticket = lookup_ticket("I travel next week and my visa isn't ready")
    assert ticket.reason == "case-lookup"
    assert (ticket.priority, ticket.team) == ("High", "Front desk")
    assert "Travelling soon." in ticket.why


def test_a_lookup_without_a_hurry_stays_medium():
    ticket = lookup_ticket("where is my visa?")
    assert ticket.reason == "case-lookup"
    assert (ticket.priority, ticket.team) == ("Medium", "Front desk")
