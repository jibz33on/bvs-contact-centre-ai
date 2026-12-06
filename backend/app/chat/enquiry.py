"""Help a customer who has no usable reference, without a dead end.

Like a good agent, the chat gets to know the request before handing it on: the full
name if it isn't known, which service, what kind (work visa, degree attestation...),
roughly when they applied and what they need. One question at a time, with tappable
options, skipping anything already said. It sums up what it heard, asks for an email,
and the Front desk gets an enquiry with that summary. This handoff leaves case details
locked. General questions are answered at any point.
"""

import re
from dataclasses import dataclass, replace
from typing import Literal

from app.chat import templates
from app.chat.edge_cases import EMAIL, REF, short_reply
from app.chat.identity import NO_REFERENCE, plain_name
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import Chip, ContactEmailAction, Understood
from app.chat.session_store import EnquiryState, SessionMemory
from app.chat.triage import TriageResult, reply_within
from app.chat.understanding import Understanding

# --- Reading the details: service, kind, when and need ---

Detail = Literal["service", "kind", "applied", "need"]
MAX_ANSWER_CHARS = 60
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Question:
    detail: Detail
    text: str
    chips: tuple[Chip, ...]


def _chips(*labels: str) -> tuple[Chip, ...]:
    return tuple(Chip(label=label, say=label) for label in labels)


SERVICES = (
    ("visa", re.compile(r"\bvisas?\b|\bresiden(?:ce|cy)\b")),
    ("attestation", re.compile(r"\battest\w*")),
    ("Emirates ID", re.compile(r"\bemirates\s*id\b|\beid\b")),
)
SERVICE_LABELS = {
    "visa": "a visa",
    "attestation": "an attestation",
    "Emirates ID": "an Emirates ID",
}
KINDS: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "visa": (
        ("a work visa", re.compile(r"\b(?:work|employment|job|employer)\b")),
        ("a visit visa", re.compile(r"\b(?:visit|tourist|tourism|holiday)\b")),
        ("a residence visa", re.compile(r"\bresiden\w*")),
        (
            "a family visa",
            re.compile(
                r"\b(?:family|spouse|wife|husband|child|children|dependents?|parents?)\b"
            ),
        ),
        ("a student visa", re.compile(r"\bstud(?:y|ent)\b")),
        ("a golden visa", re.compile(r"\bgolden\b")),
    ),
    "attestation": (
        (
            "attestation for a degree",
            re.compile(r"\b(?:degree|diploma|university|transcripts?)\b"),
        ),
        ("attestation for a marriage certificate", re.compile(r"\bmarriage\b")),
        ("attestation for a birth certificate", re.compile(r"\bbirth\b")),
        (
            "attestation for a company document",
            re.compile(r"\b(?:company|commercial|invoice|trade)\b"),
        ),
    ),
    "Emirates ID": (
        ("a new Emirates ID", re.compile(r"\b(?:new|first)\b")),
        ("an Emirates ID renewal", re.compile(r"\brenew\w*")),
        (
            "an Emirates ID replacement",
            re.compile(r"\b(?:lost|replace\w*|damaged|stolen)\b"),
        ),
    ),
}
KIND_QUESTIONS = {
    "visa": Question(
        "kind",
        "What kind of visa is it?",
        _chips("Work visa", "Visit visa", "Residence visa", "Family visa"),
    ),
    "attestation": Question(
        "kind",
        "Which document is being attested?",
        _chips(
            "Degree", "Marriage certificate", "Birth certificate", "Company document"
        ),
    ),
    "Emirates ID": Question(
        "kind",
        "Is it a new Emirates ID, a renewal or a replacement?",
        _chips("New", "Renewal", "Replacement"),
    ),
}
SERVICE_QUESTION = Question(
    "service", "Which service was it for?", _chips("Visa", "Attestation", "Emirates ID")
)
APPLIED_QUESTION = Question(
    "applied",
    "Roughly when did you apply?",
    _chips("This week", "A few weeks ago", "Over a month ago"),
)
NEED_QUESTION = Question(
    "need",
    "And what can our team help you with on it?",
    _chips(
        "An update on progress",
        "A missing document",
        "An appointment",
        "Something else",
    ),
)
MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november"
    "|december"
)
APPLIED = re.compile(
    r"\b(?:(?:about|around|roughly|nearly|almost|over|more than|less than|just over"
    r"|maybe)\s+)?"
    r"(?:(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|a few|few"
    r"|a couple of|couple of|\d{1,2})\s+(?:days?|weeks?|months?|years?)(?:\s+ago)?"
    r"|(?:last|this|past)\s+(?:week|month|year)|yesterday|today|recently"
    rf"|(?:in|since|early|late|mid|end of|beginning of)\s+(?:{MONTHS}))\b"
)
NEEDS = (
    (
        "an update on progress",
        re.compile(
            r"\b(?:status|update|progress|news|taking (?:so |too )?long|delay\w*|late"
            r"|waiting|stuck|how long)\b"
        ),
    ),
    ("help with a document", re.compile(r"\b(?:documents?|missing|upload\w*|photo)\b")),
    (
        "help with an appointment",
        re.compile(r"\b(?:appointment|slot|reschedul\w*|book\w*)\b"),
    ),
    ("a payment question", re.compile(r"\b(?:pay\w*|fees?|refund|charge\w*)\b")),
)
NON_ANSWERS = frozenset(
    {"yes", "no", "ok", "okay", "sure", "yep", "yeah", "nope", "hmm", "what", "?"}
)
UNSURE = frozenset(
    {
        "not sure",
        "no idea",
        "i don't know",
        "i dont know",
        "don't know",
        "dont know",
        "idk",
        "can't remember",
        "i can't remember",
        "i'm not sure",
        "im not sure",
    }
)


def _clean(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").strip(" .!?,").split())


def _first(patterns: tuple[tuple[str, re.Pattern[str]], ...], text: str) -> str | None:
    return next((label for label, pattern in patterns if pattern.search(text)), None)


def _applied(text: str) -> str | None:
    match = APPLIED.search(text)
    if match is None:
        return None
    phrase = " ".join(
        word.title() if re.fullmatch(MONTHS, word) else word
        for word in match[0].split()
    )
    if re.search(r"(?:days?|weeks?|months?|years?)$", phrase) and not re.match(
        r"(?:last|this|past) ", phrase
    ):
        phrase += " ago"
    return phrase


def _detected(state: EnquiryState, text: str) -> EnquiryState:
    service = _first(SERVICES, text) or state.service
    kind = _first(KINDS.get(service or "", ()), text)
    return replace(
        state,
        service=service,
        kind=kind or (state.kind if service == state.service else None),
        applied=_applied(text) or state.applied,
        need=_first(NEEDS, text) or state.need,
    )


def _in_their_words(state: EnquiryState, asked: Detail, answer: str) -> EnquiryState:
    is_unsure = answer in UNSURE
    match asked:
        case "service":
            return replace(state, service=UNKNOWN if is_unsure else answer)
        case "kind":
            label = SERVICE_LABELS.get(state.service or "", "an application")
            return replace(state, kind=label if is_unsure else f"{label} ({answer})")
        case "applied":
            return replace(state, applied=UNKNOWN if is_unsure else answer)
        case "need":
            need = "help finding it" if is_unsure else answer
            return replace(
                state, need=need if need.startswith("help") else f"help with {need}"
            )


def absorb(state: EnquiryState, text: str, asked: Detail | None) -> EnquiryState:
    """Fill every detail the text mentions; keep an unmatched answer in their words."""
    lowered = _clean(text)
    updated = _detected(state, lowered)
    if asked is None or getattr(updated, asked) is not None:
        return updated
    if not lowered or lowered in NON_ANSWERS:
        return updated
    return _in_their_words(updated, asked, lowered[:MAX_ANSWER_CHARS])


def next_question(state: EnquiryState) -> Question | None:
    if state.service is None:
        return SERVICE_QUESTION
    if state.kind is None and state.service in KIND_QUESTIONS:
        return KIND_QUESTIONS[state.service]
    if state.applied is None:
        return APPLIED_QUESTION
    if state.need is None:
        return NEED_QUESTION
    return None


def summary(state: EnquiryState) -> str:
    """'a work visa, applied about two weeks ago, and you'd like an update on progress'."""
    service = state.service or UNKNOWN
    thing = (
        state.kind
        or SERVICE_LABELS.get(service)
        or ("an application" if service == UNKNOWN else service)
    )
    applied = (
        "not sure when you applied"
        if state.applied in (None, UNKNOWN)
        else f"applied {state.applied}"
    )
    return f"{thing}, {applied}, and you'd like {state.need or 'some help with it'}"


# --- The conversation ---

EMAIL_DECLINES = frozenset(
    {
        "no",
        "no thanks",
        "nope",
        "no email",
        "skip",
        "not now",
        "rather not",
        "i'd rather not",
        "i would rather not",
        "prefer not",
        "i'd prefer not",
        "i'd prefer not to",
        "i don't have one",
        "i dont have one",
        "i don't have an email",
    }
)
# Messages that are clearly something else, answered normally while the enquiry waits.
OTHER_REQUESTS = frozenset(
    {
        "human",
        "closing",
        "greeting",
        "small-talk",
        "unsupported-language",
        "off-topic",
        "abusive",
        "nonsense",
        "reschedule",
        "missing-documents",
        "upload",
    }
)
# What the customer asked for before saying they have no reference.
NEED_FROM_PENDING = {
    "status": "an update on progress",
    "missing-documents": "help with a document",
    "upload": "help with a document",
    "reschedule": "help with an appointment",
    "complaint": "help with a delay",
    "urgent-travel": "an urgent update",
}
ENQUIRY_LABEL = "Enquiry without a reference"
ASK_EMAIL = "Last thing: what's the best email for our team to reach you on?"


@dataclass(frozen=True)
class OpenEnquiry:
    """Policy opens the Front desk enquiry with this memory, email and summary."""

    memory: SessionMemory
    email: str | None
    why: str
    urgent: bool = False


def _first_name(name: str | None) -> str | None:
    parts = name.split(maxsplit=1) if name else ()
    return parts[0].title() if parts else None


def _turn(memory: SessionMemory, state: EnquiryState) -> Turn:
    return Turn(
        Understood(intent="details", label=ENQUIRY_LABEL),
        replace(memory, enquiry=state, misunderstood=0, nonsense_count=0),
    )


def _ask(
    memory: SessionMemory,
    state: EnquiryState,
    reply: str,
    chips: tuple[Chip, ...] = (),
) -> PolicyResult:
    return _turn(memory, state).answer(
        "enquiry_questions", reply, {"prompt": state.asking}, chips
    )


def _next(memory: SessionMemory, state: EnquiryState, opening: str) -> PolicyResult:
    question = next_question(state)
    if question is None:
        first = _first_name(memory.name)
        thanks = f"Thanks, {first}." if first else "Thanks."
        reply = f"{thanks} So that's {summary(state)}. {ASK_EMAIL}"
        return _turn(memory, replace(state, asking="email")).answer(
            "enquiry_email", reply, {"prompt": "contact email"}
        )
    state = replace(state, asking=question.detail)
    return _ask(memory, state, f"{opening} {question.text}".strip(), question.chips)


def draft(memory: SessionMemory, message: str) -> EnquiryState:
    state = EnquiryState(need=NEED_FROM_PENDING.get(memory.pending or ""))
    return absorb(state, NO_REFERENCE.sub(" ", message), asked=None)


def start(turn: Turn, message: str) -> PolicyResult:
    """Begin with what the customer already said, then ask for what's missing."""
    return resume(turn.memory, draft(turn.memory, message))


def resume(
    memory: SessionMemory, state: EnquiryState, *, opening: str | None = None
) -> PolicyResult:
    first = _first_name(memory.name)
    if first is None:
        hello = f", {memory.introduced_as}" if memory.introduced_as else ""
        return _ask(
            memory,
            replace(state, asking="name"),
            f"{opening or f'No problem{hello}, we can find it another way.'} "
            "First, what's your full name?",
        )
    return _next(
        memory,
        state,
        f"No problem, {first}, we can find it another way. A few quick questions "
        "so our team can track it down."
        if opening is None
        else opening,
    )


def _acknowledge(before: EnquiryState, after: EnquiryState) -> str:
    if after.kind and after.kind != before.kind and "(" not in after.kind:
        return f"Got it, {after.kind}."
    if after.service != before.service:
        return "Got it."
    return "Thanks."


def _answer_name(
    message: str, memory: SessionMemory, state: EnquiryState
) -> PolicyResult:
    head, _, rest = message.partition(",")
    details = absorb(state, message, asked=None)
    # "A few weeks ago" or "an update please" are details, never a name.
    is_detail = absorb(state, head, asked=None) != state
    name = None if is_detail else plain_name(head.strip(" ."))
    if name is None:
        opening = "Got it." if details != state else "Sorry, I didn't catch that."
        return _ask(
            memory, details, f"{opening} And your full name, first and last, please?"
        )
    memory = replace(memory, name=name)
    state = absorb(state, rest, asked=None)
    return _next(memory, state, f"Thanks, {_first_name(name)}.")


def declines_email(message: str, understanding: Understanding) -> bool:
    """Nova may label "I'd rather not" as details, so read the words themselves too."""
    plain = " ".join(message.lower().replace("’", "'").strip(" .!?").split())
    return (
        understanding.answer == "no"
        or plain in EMAIL_DECLINES
        or short_reply(message, understanding) in EMAIL_DECLINES
    )


def _is_other_request(message: str, understanding: Understanding) -> bool:
    return (
        understanding.intent in OTHER_REQUESTS
        or message.rstrip().endswith("?")
        or (understanding.intent == "complaint" and understanding.frustrated)
    )


def _open(memory: SessionMemory, state: EnquiryState, email: str | None) -> OpenEnquiry:
    told = summary(state).replace("you'd like", "they'd like")
    told = re.sub(r"\byou applied\b", "they applied", told)
    urgent = state.need == NEED_FROM_PENDING["urgent-travel"]
    soon = " Travelling soon." if urgent else ""
    return OpenEnquiry(
        replace(memory, enquiry=None),
        email,
        f"No reference. {told[0].upper()}{told[1:]}.{soon}",
        urgent,
    )


def _ask_email_again(memory: SessionMemory, state: EnquiryState) -> PolicyResult:
    return _turn(memory, state).answer(
        "enquiry_email",
        "That doesn't look like an email address. Could you check it? If you'd rather "
        "not share one, just say so.",
        {"prompt": "contact email"},
    )


def continue_enquiry(
    message: str, understanding: Understanding, memory: SessionMemory
) -> PolicyResult | OpenEnquiry | SessionMemory:
    """The next enquiry step, or the memory for the normal policy to use."""
    state = memory.enquiry
    if state is None:
        return memory
    if understanding.ref or REF.search(message):
        return replace(memory, enquiry=None)  # a reference after all: verify it
    email = EMAIL.search(message)
    if state.asking == "email":
        if email:
            return _open(memory, state, email[0])
        if declines_email(message, understanding):
            return _open(memory, state, None)
        if _is_other_request(message, understanding):
            return memory
        return _ask_email_again(memory, state)
    if _is_other_request(message, understanding):
        return memory
    if email:
        return _open(memory, state, email[0])
    if state.asking == "name":
        return _answer_name(message, memory, state)
    updated = absorb(state, message, asked=state.asking)
    if updated == state:
        return _next(memory, state, "Sorry, I didn't quite catch that.")
    return _next(memory, updated, _acknowledge(state, updated))


def opened(name: str | None, result: TriageResult, has_email: bool) -> str:
    first = _first_name(name)
    when = reply_within(result.priority)
    if has_email:
        head = (
            f"Thanks{', ' + first if first else ''}. I've opened an enquiry with our "
            f"{result.team}. They'll use what you've shared to find your application "
            f"and email you {when}."
        )
    else:
        head = (
            f"No problem. I've opened an enquiry with our {result.team}. If you contact "
            "us again, just mention your ticket number, shown at the top of this chat."
        )
    return (
        f"{head} In the meantime, I'm happy to help with anything else, like fees, "
        "documents or opening hours."
    )


def answer_contact_question(
    message: str, understanding: Understanding, memory: SessionMemory
) -> PolicyResult | SessionMemory:
    """The reply to "What's the best email to reach you on?" after a ticket opened.

    An email goes on the ticket; "no thanks" is fine; anything else is a new message
    for the normal policy, so the customer is never stuck on the question."""
    if memory.escalation is None:
        return memory
    email = EMAIL.search(message)
    # An email typed later, unasked, still belongs on the open ticket.
    if not memory.awaiting_contact_email and not email:
        return memory
    memory = replace(memory, awaiting_contact_email=False)
    priority = memory.escalation.priority
    facts = {"team": memory.escalation.team}
    turn = Turn(Understood(intent="details", label="Customer details"), memory)
    if email:
        return turn.answer(
            "contact_email",
            templates.contact_thanks(priority, email[0]),
            facts,
            actions=(ContactEmailAction(email=email[0]),),
        )
    if declines_email(message, understanding):
        return turn.answer("contact_email", templates.NO_CONTACT_EMAIL, facts)
    return memory
