"""After "I want a person": collect name, email and what it's about, then hand over.

Staff should never open an empty ticket. The chat asks for what it doesn't already
know: name and email together, then the reason. Email is required, so it is asked a
second time if missing; after that the chat moves on without it. Name and reason are
never pushed. The ticket itself is opened by the policy once this returns Ready.
"""

import re
from dataclasses import dataclass, replace

from app.cases.applications import Application
from app.chat import templates
from app.chat.edge_cases import EMAIL, HUMAN_REQUEST
from app.chat.identity import lookup_name
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import Understood
from app.chat.session_store import PersonIntake, SessionMemory
from app.chat.understanding import Understanding

MAX_EMAIL_ASKS = 2
LABEL = "Wants a person"
DETAILS_LABEL = "Customer details"
# "Can I talk to someone about my refund?" already says what it's about.
REASON_CLAUSE = re.compile(
    r"\b(?:about|regarding|concerning|because)\s+\w", re.IGNORECASE
)
EMAIL_WORDS = re.compile(r"\b(?:and\s+)?(?:my\s+)?e-?mail(?:\s+is|:)?", re.IGNORECASE)
NAME_WORDS = re.compile(
    r"^(?:hi|hello|hey)?[\s,]*(?:i'?m|i am|this is)\s+", re.IGNORECASE
)
# A message that is clearly about something else is handled normally, never lost.
OTHER_REQUESTS = frozenset(
    {"status", "reschedule", "missing-documents", "upload", "faq", "complaint"}
)
# fmt: off
SKIPS = frozenset({
    "no", "nope", "no thanks", "no thank you", "skip", "nothing", "none", "n/a",
    "rather not", "i'd rather not", "i'd rather not say", "id rather not say",
    "prefer not to say", "i prefer not to say", "not now", "just a person",
})
# fmt: on


@dataclass(frozen=True)
class Ready:
    """Everything gathered: the policy opens the ticket now."""

    memory: SessionMemory
    intake: PersonIntake


def _plain(message: str) -> str:
    return " ".join(message.lower().replace("’", "'").strip(" .!?").split())


def _first_name(memory: SessionMemory) -> str | None:
    if memory.name:
        return memory.name.split()[0].title()
    return memory.introduced_as


def _ask(memory: SessionMemory, intake: PersonIntake, reply: str) -> PolicyResult:
    turn = Turn(
        Understood(intent="human", label=LABEL),
        replace(memory, person_intake=intake),
    )
    prompt = "contact email" if intake.asking == "contact" else "what it's about"
    return turn.answer("person_details", reply, {"prompt": prompt})


def _after_contact(
    memory: SessionMemory, intake: PersonIntake, opening: str
) -> PolicyResult | Ready:
    if intake.reason is not None:
        return Ready(memory, intake)
    asking = replace(intake, asking="reason")
    first = _first_name(memory)
    reply = (
        templates.new_enquiry_ask_service(first, opening)
        if intake.new_enquiry
        else templates.person_ask_reason(first, opening)
    )
    return _ask(memory, asking, reply)


def start(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    application: Application | None,
    *,
    new_enquiry: bool = False,
) -> PolicyResult | Ready:
    """The first "I want a person" (or "yes" to the Front desk offer for a new
    customer): ask only for what isn't known yet."""
    intake = PersonIntake(
        email=application.email if application else None,
        reason=message if REASON_CLAUSE.search(message) else None,
        urgent=understanding.urgent,
        new_enquiry=new_enquiry,
    )
    if intake.email is None:
        return _ask(memory, intake, templates.person_ask_contact(_first_name(memory)))
    return _after_contact(memory, intake, "Of course")


def _name_in(message: str) -> str | None:
    text = EMAIL.sub(" ", message)
    text = NAME_WORDS.sub("", EMAIL_WORDS.sub(" ", text).strip(" ,.;:"))
    return lookup_name(text.strip(" ,.;:"), None) if text.strip(" ,.;:") else None


def _is_something_else(reading: Understanding) -> bool:
    return bool(reading.ref or reading.urgent or reading.intent in OTHER_REQUESTS)


def _contact_answer(
    message: str, reading: Understanding, memory: SessionMemory, intake: PersonIntake
) -> PolicyResult | Ready | SessionMemory:
    if not EMAIL.search(message) and _is_something_else(reading):
        return replace(memory, person_intake=None)
    name = _name_in(message)
    if name and memory.name is None:
        memory = replace(memory, name=name)
    email = EMAIL.search(message)
    if email:
        return _after_contact(memory, replace(intake, email=email[0]), "Thanks")
    if intake.email_asks < MAX_EMAIL_ASKS:
        again = replace(intake, email_asks=intake.email_asks + 1)
        reply = templates.person_email_again(_first_name(memory) if name else None)
        return _ask(memory, again, reply)
    return _after_contact(memory, intake, "No problem")


def _reason_answer(
    message: str, memory: SessionMemory, intake: PersonIntake, reading: Understanding
) -> Ready:
    email = EMAIL.search(message)
    if email and intake.email is None:
        intake = replace(intake, email=email[0])
        message = EMAIL.sub(" ", message)
    text = " ".join(message.split()).strip(" ,.;:")
    skipped = not text or _plain(text) in SKIPS or bool(HUMAN_REQUEST.search(text))
    return Ready(
        memory,
        replace(
            intake,
            reason=None if skipped else text,
            urgent=intake.urgent or reading.urgent,
            complaint=reading.intent == "complaint",
        ),
    )


def continue_intake(
    message: str, reading: Understanding, memory: SessionMemory
) -> PolicyResult | Ready | SessionMemory:
    """The customer's answer to the last question; nothing here loops forever.

    Memory comes back (questions dropped) when the message is about something else,
    like a reference or urgent travel, so the normal policy answers it instead."""
    intake = memory.person_intake
    assert intake is not None
    if intake.asking == "contact":
        return _contact_answer(message, reading, memory, intake)
    return _reason_answer(message, memory, intake, reading)
