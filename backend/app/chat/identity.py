"""Verify a full name and reference before making an application available to policy."""

import re
from dataclasses import dataclass, replace
from typing import Literal

from app.cases.applications import Application, ApplicationRepository
from app.chat.edge_cases import REF, REFERENCE_ATTEMPT, has_wordlike_token
from app.chat.session_store import SessionMemory
from app.chat.understanding import Understanding, understand_with_rules

IdentityProblem = Literal["not-found", "name-mismatch"]
# Customers name the reference many ways: "reference number", "ref", "application
# number", "BVS number". All of them mean the same missing reference.
NO_REFERENCE = re.compile(
    r"\b(?:(?:don't|don’t|dont|do not|don't think i|can't|can’t|cant|cannot|"
    r"couldn't|couldn’t) (?:have|find|remember|recall|know)"
    r"|(?:lost|forgot|forgotten|misplaced)|(?:no|without))\s+"
    r"(?:(?:my|the|an?|application|bvs)\s+)*"
    r"(?:reference(?:\s+(?:number|no\.?|code))?|ref(?:\s+(?:number|no\.?))?"
    r"|(?:application|bvs|tracking|case)\s+(?:number|no\.?|id|code))\b",
    re.IGNORECASE,
)
# Answers to "what's your reference?" that mean the customer doesn't have it.
NO_REFERENCE_REPLY = re.compile(
    r"(?:(?:actually|sorry|um+|oh|well|ok(?:ay)?|honestly|no)[,\s]+)*(?:i\s+)?(?:don'?t|do not|can'?t|cannot|couldn'?t)\s+"
    r"(?:have|find|remember|know|recall)(?:\s+(?:it|that|one|this))?"
    r"(?:\s+(?:sorry|unfortunately|right now|now|with me|handy))*"
    r"|(?:(?:actually|sorry|um+|oh|well|honestly)[,\s]+)*"
    r"(?:no idea|not sure|i lost it|lost it|i forgot|forgot it|i don'?t know)",
    re.IGNORECASE,
)
EXPLICIT_NAME = re.compile(
    r"\b(?:my|her|his|their) (?:full )?name is\s+(.+?)(?=\s+and\b|\s+BVS[-\s]?[0-9]{5}\b|[,.;!?]|$)",
    re.IGNORECASE,
)
FULL_NAME = re.compile(
    r"[^\W\d_]+(?:[-'’][^\W\d_]+)*(?:\s+[^\W\d_]+(?:[-'’][^\W\d_]+)*)+"
)

NON_NAME_REPLIES = frozenset(
    {
        "no idea",
        "not sure",
        "not now",
        "i don't know",
        "i dont know",
        "i do not know",
        "i'm not sure",
        "i am not sure",
        "i have no idea",
        "no clue",
        "yes",
        "yes please",
        "no",
        "no thanks",
        "ok",
        "okay",
        "sure",
        "what",
    }
)
SENTENCE_STARTERS = frozenset(
    {
        "i",
        "i'm",
        "its",
        "it's",
        "we",
        "you",
        "it",
        "this",
        "that",
        "they",
        "what",
        "why",
        "how",
        "can",
        "could",
        "would",
        "please",
        "my",
        "reference",
        "ref",
        "application",
        "is",
        "about",
        "for",
        "no",
        "not",
        "the",
        "me",
        "news",
    }
)
DETAIL_PUNCTUATION = " \t\r\n,.;!?"


@dataclass(frozen=True)
class Identity:
    memory: SessionMemory
    application: Application | None = None
    problem: IdentityProblem | None = None
    has_new_details: bool = False


def _normalize_name(name: str) -> str:
    return " ".join(name.casefold().split())


def _valid_name(candidate: str) -> str | None:
    name = " ".join(candidate.split())
    normalized = _normalize_name(name).replace("’", "'")
    if (
        FULL_NAME.fullmatch(name)
        and normalized not in NON_NAME_REPLIES
        and has_wordlike_token(name.split())
    ):
        return name
    return None


def _name_next_to_reference(message: str) -> str | None:
    match = REF.search(message)
    if match is None:
        return None
    # A sentence boundary separates the customer's details from the request.
    before = re.split(
        r"[.!?,;:\n]", message[: match.start()].rstrip(DETAIL_PUNCTUATION)
    )[-1]
    after = re.split(r"[.!?,;:\n]", message[match.end() :].lstrip(" \t,;:"))[0]
    for candidate, is_before in ((before, True), (after, False)):
        reading = understand_with_rules(candidate)
        if reading.intent != "unknown":
            # Demo records have two-part names. Limit the fallback to the words
            # immediately next to the reference when a request has no separator.
            parts = candidate.split()
            if len(parts) < 3:
                continue
            candidate = " ".join(parts[-2:] if is_before else parts[:2])
            reading = understand_with_rules(candidate)
        name = plain_name(candidate)
        if name and reading.intent == "unknown" and not reading.urgent:
            return name
    return None


def plain_name(candidate: str) -> str | None:
    name = _valid_name(candidate)
    if (
        name
        and _normalize_name(name).replace("’", "'").split()[0] not in SENTENCE_STARTERS
    ):
        return name
    return None


def name_beside_bad_reference(message: str) -> str | None:
    """The name in "Jibin Kunjumon BVS 1234" or "ok check mine: Jibin Kunjumon BVS
    1234", so a typo in the reference doesn't lose the name."""
    text = REFERENCE_ATTEMPT.sub(" ", message).strip(DETAIL_PUNCTUATION)
    name = plain_name(text)
    if name:
        return name
    attempt = REFERENCE_ATTEMPT.search(message)
    if attempt is None:
        return None
    before = re.split(
        r"[.!?,;:\n]", message[: attempt.start()].rstrip(DETAIL_PUNCTUATION)
    )[-1]
    words = before.split()
    for candidate in (before, " ".join(words[-2:])):
        name = plain_name(candidate.strip())
        if name and understand_with_rules(name).intent == "unknown":
            return name
    return None


def _submitted_name(
    message: str,
    memory: SessionMemory,
    understanding: Understanding,
    has_no_reference_message: bool,
) -> str | None:
    explicit = EXPLICIT_NAME.search(message)
    if explicit:
        return _valid_name(explicit[1])
    if understanding.ref:
        paired_name = _name_next_to_reference(message)
        if paired_name is not None:
            return paired_name
    text = message.strip(DETAIL_PUNCTUATION)
    if understanding.name and _normalize_name(text) != _normalize_name(
        understanding.name
    ):
        return _valid_name(understanding.name)
    if understanding.name and memory.name is None and memory.pending:
        # A grounded name can be labelled details by Nova rather than unknown.
        return plain_name(understanding.name)
    if (
        memory.name is None
        and memory.pending
        and (
            understanding.intent == "unknown"
            or (
                understanding.source == "nova"
                and understand_with_rules(message).intent == "unknown"
            )
        )
        and not has_no_reference_message
    ):
        return plain_name(text)
    return None


def verified_application(
    memory: SessionMemory, repository: ApplicationRepository
) -> Application | None:
    if memory.name is None or memory.ref is None:
        return None
    application = repository.find(memory.ref)
    if application and _normalize_name(memory.name) == _normalize_name(
        application.name
    ):
        return application
    return None


# One name word, alone or after "it's", "I'm", "my surname is" and the like.
SINGLE_NAME = re.compile(
    r"^(?:(?:hi|hello|hey)\s+)?"
    r"(?:(?:it'?s|i'?m|i am|this is|my (?:first |last |sur)?name is|surname(?: is)?"
    r"|last name(?: is)?)\s+)?"
    r"(?P<word>[^\W\d_]{2,}(?:[-'][^\W\d_]+)?)$",
    re.IGNORECASE,
)


def single_name_word(message: str) -> str | None:
    text = REF.sub(" ", message).replace("’", "'").strip(DETAIL_PUNCTUATION)
    match = SINGLE_NAME.fullmatch(" ".join(text.split()))
    if match is None:
        return None
    word = match["word"]
    if (
        word.casefold() in NON_NAME_REPLIES
        or word.casefold() in SENTENCE_STARTERS
        or not has_wordlike_token([word])  # "asdf" is keyboard noise, not a name
        or understand_with_rules(word).intent != "unknown"
    ):
        return None
    return word.title()


def _with_name_part(message: str, memory: SessionMemory) -> SessionMemory:
    """A first name alone is kept until the surname comes; then they make the name.

    "Its Aisha" while we wait for a full name keeps "Aisha" and the chat asks for the
    surname; "Khan" (or "Khan, BVS-10234") then completes "Aisha Khan"."""
    if memory.name is not None or memory.pending is None:
        return memory
    word = single_name_word(message)
    if word is None:
        return memory
    first = memory.introduced_as
    if first and word.casefold() != first.casefold():
        return replace(memory, name=f"{first} {word}")
    return replace(memory, introduced_as=word)


def _capture_details(
    message: str,
    memory: SessionMemory,
    understanding: Understanding,
    has_no_reference_message: bool,
) -> SessionMemory:
    memory = _with_name_part(message, memory)
    submitted_name = _submitted_name(
        message, memory, understanding, has_no_reference_message
    )
    name = submitted_name or memory.name
    entered_ref = understanding.ref
    is_name_changed = (
        name is not None
        and memory.name is not None
        and _normalize_name(name) != _normalize_name(memory.name)
    )
    has_no_reference = not entered_ref and has_no_reference_message
    if (
        is_name_changed
        or has_no_reference
        or (entered_ref and entered_ref != memory.ref)
    ):
        # An open slot belongs to the previously verified pair.
        candidate = entered_ref or (
            None if memory.ref or has_no_reference else memory.candidate_ref
        )
        return replace(
            memory,
            name=name,
            ref=None,
            candidate_ref=candidate,
            offered_slots=(),
            no_reference="reported"
            if has_no_reference or (memory.no_reference and not entered_ref)
            else None,
        )
    return replace(memory, name=name)


def _is_awaiting_reference(memory: SessionMemory) -> bool:
    """A name is known and the reference isn't verified: asked for, or not found."""
    return memory.pending is not None and memory.name is not None and memory.ref is None


def resolve_identity(
    message: str,
    memory: SessionMemory,
    understanding: Understanding,
    repository: ApplicationRepository,
) -> Identity:
    has_no_reference_message = bool(NO_REFERENCE.search(message)) or (
        _is_awaiting_reference(memory)
        and NO_REFERENCE_REPLY.fullmatch(message.strip(" .!,").replace("’", "'"))
        is not None
    )
    captured = _capture_details(
        message, memory, understanding, has_no_reference_message
    )
    has_new_details = (
        captured.name != memory.name
        or captured.introduced_as != memory.introduced_as
        or understanding.ref is not None
        or has_no_reference_message
    )
    if captured.ref:
        application = verified_application(captured, repository)
        if application:
            return Identity(
                replace(captured, name=application.name),
                application,
                has_new_details=has_new_details,
            )
        captured = replace(captured, ref=None, candidate_ref=None, offered_slots=())
    if not (captured.name and captured.candidate_ref and has_new_details):
        return Identity(captured, has_new_details=has_new_details)
    application = repository.find(captured.candidate_ref)
    if application is None:
        return Identity(captured, problem="not-found", has_new_details=True)
    if _normalize_name(captured.name) != _normalize_name(application.name):
        return Identity(captured, problem="name-mismatch", has_new_details=True)
    verified = replace(
        captured, name=application.name, ref=application.ref, candidate_ref=None
    )
    return Identity(verified, application, has_new_details=True)


BARE_REFERENCE = re.compile(r"(?<![\w-])([0-9]{5})(?![\w-])")


def forgive_reference(message: str, memory: SessionMemory) -> str:
    """Read one bare five-digit number as BVS-xxxxx when a reference is expected.

    "bvs 10234" and "BVS10234" already match REF. A bare number only counts while a
    case request is pending and no reference is verified, so "10234" alone is not a
    reference at the start of a chat."""
    if memory.pending is None or memory.ref is not None:
        return message
    if REF.search(message) or REFERENCE_ATTEMPT.search(message):
        return message
    numbers = BARE_REFERENCE.findall(message)
    if len(numbers) != 1:
        return message
    return BARE_REFERENCE.sub(lambda match: f"BVS-{match[1]}", message)


def lookup_name(message: str, previous: str | None) -> str | None:
    """Read an explicit correction, retaining the surname for a first name."""
    text = message.strip(DETAIL_PUNCTUATION)
    explicit = re.match(r"^(?:my name is|it['’]?s)\s+(.+)$", text, re.IGNORECASE)
    candidate = explicit[1] if explicit else text
    full = plain_name(candidate)
    if full:
        return full
    if (
        explicit
        and re.fullmatch(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", candidate)
        and previous
        and len(previous.split()) > 1
    ):
        return candidate + " " + " ".join(previous.split()[1:])
    return None
