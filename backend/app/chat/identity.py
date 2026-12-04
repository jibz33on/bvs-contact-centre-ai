"""Verify a full name and reference before making an application available to policy."""

import re
from dataclasses import dataclass, replace
from typing import Literal

from app.cases.applications import Application, ApplicationRepository
from app.chat.edge_cases import REF, has_wordlike_token
from app.chat.session_store import SessionMemory
from app.chat.understanding import Understanding, understand_with_rules

IdentityProblem = Literal["not-found", "name-mismatch"]
NO_REFERENCE = re.compile(
    r"\b(?:(?:don't|don’t|do not|don't think i|can't|can’t|cannot) (?:have|find|remember|know)"
    r"|(?:lost|forgot|forgotten)|(?:no|without))\s+(?:(?:my|the|an?|application)\s+)*"
    r"(?:application\s+)?reference\b",
    re.IGNORECASE,
)
EXPLICIT_NAME = re.compile(
    r"\bmy name is\s+(.+?)(?=\s+and\b|\s+BVS[-\s]?[0-9]{5}\b|[,.;!?]|$)",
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
        name = _plain_name(candidate)
        if name and reading.intent == "unknown" and not reading.urgent:
            return name
    return None


def _plain_name(candidate: str) -> str | None:
    name = _valid_name(candidate)
    if (
        name
        and _normalize_name(name).replace("’", "'").split()[0] not in SENTENCE_STARTERS
    ):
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
        return _plain_name(understanding.name)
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
        return _plain_name(text)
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


def _capture_details(
    message: str,
    memory: SessionMemory,
    understanding: Understanding,
    has_no_reference_message: bool,
) -> SessionMemory:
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


def resolve_identity(
    message: str,
    memory: SessionMemory,
    understanding: Understanding,
    repository: ApplicationRepository,
) -> Identity:
    has_no_reference_message = bool(NO_REFERENCE.search(message))
    captured = _capture_details(
        message, memory, understanding, has_no_reference_message
    )
    has_new_details = (
        captured.name != memory.name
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
