"""Conversation moves that are not case work: small talk, introductions and clarifying.

- Small talk ("I am going good") gets a warm reply in kind, then steers to help.
- An introduction ("Hey, my name is Jibin") gets a hello by name, not a reference request.
- A topic without a task ("I need help with my visa") gets one question with options.
"""

import re
from dataclasses import replace
from types import MappingProxyType

from app.chat import templates
from app.chat.identity import plain_name
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import Chip, Understood
from app.chat.understanding import (
    ASKS_HOW,
    COMPLIMENT_WORDS,
    NICE_TO_MEET,
    is_low_mood,
    small_talk_words,
)

DOOR = (
    "Is there anything I can help you with today, maybe an application, "
    "an appointment or a quick question?"
)
PENDING_DOOR = "Whenever you're ready, shall we carry on with your request?"
STEER = (
    "Happy to chat! I'm best at helping with BVS applications, appointments and "
    "questions about our services. What can I do for you today?"
)


def _opening(text: str) -> str:
    words = small_talk_words(text)
    lowered = text.lower().strip()
    if NICE_TO_MEET.search(lowered):
        return "Nice to meet you too!"
    if ASKS_HOW.search(lowered):
        return "I'm doing well, thanks for asking!"
    if is_low_mood(words):
        return "Sorry to hear that, I hope things pick up soon."
    if COMPLIMENT_WORDS.intersection(words) and ("you" in words or "you're" in words):
        return "That's kind of you to say, thank you!"
    return "That's great to hear! Hope your week's going well too."


def small_talk_reply(text: str, round_number: int, has_pending: bool) -> str:
    """The first round answers in kind; later rounds in a row steer to help."""
    if round_number > 1:
        return STEER
    return f"{_opening(text)} {PENDING_DOOR if has_pending else DOOR}"


# --- Introductions ---

INTRODUCTION = re.compile(
    r"\b(?:my name is|my name's|i'm|i am|this is|it's)\s+"
    r"(?P<name>[a-z][a-z'-]+(?:\s+[a-z][a-z'-]+){0,2})\s*[.!]*$",
    re.IGNORECASE,
)
NOT_NAMES = frozenset(
    {
        "good",
        "fine",
        "great",
        "well",
        "ok",
        "okay",
        "here",
        "looking",
        "trying",
        "wondering",
        "not",
        "just",
        "calling",
        "writing",
        "a",
        "the",
        "very",
        "so",
        "back",
        "new",
        "having",
        "still",
        "waiting",
    }
)


def introduced_name(message: str) -> str | None:
    """The name in "Hey, my name is Jibin" or "I'm Jibin Kunjumon" (whole message)."""
    match = INTRODUCTION.search(message.strip())
    if match is None or match["name"].split()[0].lower() in NOT_NAMES:
        return None
    return " ".join(word.title() for word in match["name"].split())


INTRODUCTION_INTENTS = frozenset({"details", "greeting", "unknown"})


def _follow_up_full_name(message: str, introduced_as: str | None) -> str | None:
    """ "Jibin Kunjumon" right after "my name is Jibin"."""
    if introduced_as is None:
        return None
    name = plain_name(message.strip(" .!"))
    if (
        name
        and len(name.split()) > 1
        and name.split()[0].lower() == introduced_as.lower()
    ):
        return " ".join(word.title() for word in name.split())
    return None


def introduce(message: str, turn: Turn) -> PolicyResult | None:
    memory = turn.memory
    if (
        turn.understood.intent not in INTRODUCTION_INTENTS
        or memory.pending is not None
        or memory.candidate_ref is not None
        or memory.no_reference
        or memory.ref is not None
    ):
        return None
    follow_up = (
        _follow_up_full_name(message, memory.introduced_as)
        if memory.name is None
        else None
    )
    said = follow_up or introduced_name(message)
    if said is None:
        return None
    full = plain_name(said) if len(said.split()) > 1 else None
    first = (full or said).split()[0].title()
    memory = replace(
        memory,
        name=memory.name or full,
        introduced_as=None if full else first,
        misunderstood=0,
    )
    reply = (
        f"Thanks, {first}! How can I help you today? I can check an application, move "
        "an appointment or answer a quick question."
        if follow_up
        else _greeting(first)
    )
    understood = Understood(intent="greeting", label="Introduction")
    return Turn(understood, memory).answer(
        "introduction", reply, {"prompt": "how can I help"}, templates.SAMPLE_CHIPS
    )


def _greeting(first_name: str) -> str:
    return (
        f"Nice to meet you, {first_name}! I can check an application, move an "
        "appointment or answer a quick question. How can I help you today?"
    )


# --- Clarifying a topic without a task ---

# A message is vague when it names a topic but no task: "visa help", "I have a visa
# problem". "How much is a visa?" or "renew my visa" name a task and are answered.
TOPICS = (
    ("emirates id", re.compile(r"\bemirates\s*id\b|\beid\b")),
    ("attestation", re.compile(r"\battest\w*")),
    ("appointment", re.compile(r"\bappointments?\b")),
    ("visa", re.compile(r"\bvisas?\b")),
    ("passport", re.compile(r"\bpassports?\b")),
    ("documents", re.compile(r"\bdocuments?\b")),
    ("application", re.compile(r"\bapplications?\b")),
)
TASK_WORDS = re.compile(
    r"\b(?:status|check\w*|track\w*|apply\w*|applied|submit\w*|renew\w*|cost\w*"
    r"|fees?|price\w*|much|long|process\w*|requir\w*|bring|need(?:ed)? for|book\w*"
    r"|reschedul\w*|cancel\w*|move|missing|upload\w*|ready|approv\w*|refus\w*"
    r"|reject\w*|update|news|progress|waiting|late|delay\w*|refund|pay\w*|start\w*"
    r"|new|family|work|visit|golden|student|residence|tourist|open|hours|where|when"
    r"|collect\w*|lost|expir\w*|referenc\w*|ref|don't|dont|not|myself)\b"
)
MAX_VAGUE_WORDS = 10
DISPLAY = {"emirates id": "Emirates ID"}
CHECK = Chip(label="Check my application", say="I want to check my application status")
NEW = Chip(label="Start a new application", say="I want to start a new application")
OPTIONS = MappingProxyType(
    {
        "visa": (
            CHECK,
            Chip(label="Apply for a visa", say="I want to apply for a visa"),
            Chip(label="Renew my visa", say="How do I renew my visa?"),
            templates.PERSON,
        ),
        "attestation": (
            CHECK,
            Chip(
                label="Get a document attested", say="How do I get my degree attested?"
            ),
            templates.PERSON,
        ),
        "appointment": (
            Chip(
                label="Move my appointment", say="I want to reschedule my appointment"
            ),
            CHECK,
            templates.PERSON,
        ),
        "documents": (
            Chip(label="What's missing?", say="Which documents are missing?"),
            CHECK,
            templates.PERSON,
        ),
    }
)
DEFAULT_OPTIONS = (CHECK, NEW, templates.PERSON)


def topic(message: str) -> str | None:
    """The topic of a vague request, or None when it names a task or no topic."""
    text = message.lower()
    if len(text.split()) > MAX_VAGUE_WORDS or TASK_WORDS.search(text):
        return None
    return next((name for name, pattern in TOPICS if pattern.search(text)), None)


def clarify(turn: Turn, subject: str) -> PolicyResult:
    key = "documents" if subject.startswith("document") else subject
    options = OPTIONS.get(key, DEFAULT_OPTIONS)
    turn = replace(
        turn,
        understood=Understood(intent="unknown", label="Needs a little more detail"),
        memory=replace(turn.memory, misunderstood=0, was_nonsense=False),
    )
    return turn.answer(
        "clarify",
        f"Happy to help with your {DISPLAY.get(subject, subject)}. What would you like to do?",
        {"topic": subject, "prompt": "which option"},
        options,
    )
