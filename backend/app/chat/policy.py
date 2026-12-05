"""Decide what chat can answer or do from verified facts and session state."""

from dataclasses import replace
from typing import cast, get_args

from app.cases.applications import Application, ApplicationRepository
from app.chat import conversation, edge_cases, enquiry, templates
from app.chat.enquiry import OpenEnquiry
from app.chat.identity import (
    Identity,
    IdentityProblem,
    lookup_name,
    name_beside_bad_reference,
    plain_name,
    resolve_identity,
)
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import (
    CaseIntent,
    Chip,
    EscalateAction,
    EscalationReason,
    RequestUploadAction,
    Understood,
)
from app.chat.session_store import ApplicationLookup, Escalation, SessionMemory
from app.chat.slots import FREE_SLOTS, handle_slot_reply
from app.chat.triage import reply_within, triage
from app.chat.understanding import INTENT_LABELS, Understanding
from app.knowledge.faq import match_faq

__all__ = ["FREE_SLOTS", "PolicyResult", "decide"]
CASE_INTENTS = get_args(CaseIntent)
# Ticket replies that end with how a person will contact the customer. The others already
# say it: an Arabic speaker continues this chat, an urgent caller without a name is asked
# for one, and an enquiry has just asked for an email.
CONTACT_LINE_REASONS = frozenset(
    {"complaint", "urgent-travel", "human", "new-enquiry", "not-understood"}
)


LOOKUP_EMAIL = "What's the email you applied with?"
LOOKUP_NOT_FOUND = (
    "I couldn't find an application with that name and email. It may be under a "
    "different email address. Would you like to try another one, or shall I pass "
    "this to our team to find it for you?"
)
TRY_ANOTHER_EMAIL = "Try another email"
PASS_TO_TEAM = "Pass it to the team"


def decide(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult:
    understanding = _person_first(message, understanding, memory)
    contact = enquiry.answer_contact_question(message, understanding, memory)
    if isinstance(contact, PolicyResult):
        return contact
    memory = contact
    if edge_cases.has_malformed_reference(message):
        return _malformed_reference(message, understanding, memory, repository)
    booking = handle_slot_reply(message, understanding, memory, repository)
    if isinstance(booking, PolicyResult):
        return booking
    step = enquiry.continue_enquiry(message, understanding, booking)
    if isinstance(step, PolicyResult):
        return step
    if isinstance(step, OpenEnquiry):
        return _open_enquiry(message, understanding, step)
    memory = step

    reply = edge_cases.interpret_reply(message, understanding, memory)
    if isinstance(reply, PolicyResult):
        return _verify_edge_details(message, understanding, reply, repository)
    understanding, memory, handoff_reason = reply
    if handoff_reason is not None:
        if understanding.source == "nova":
            memory = resolve_identity(message, memory, understanding, repository).memory
        turn = Turn(
            Understood(
                intent=understanding.intent, label=INTENT_LABELS[understanding.intent]
            ),
            memory,
        )
        return _escalate(message, turn, handoff_reason, None)

    identity = resolve_identity(message, memory, understanding, repository)
    updated = edge_cases.track_misses(
        identity.memory, understanding, identity.has_new_details
    )
    intent = (
        "details"
        if understanding.intent == "unknown" and identity.has_new_details
        else understanding.intent
    )
    turn = Turn(
        Understood(
            intent=intent,
            label=INTENT_LABELS[intent],
            ref=updated.ref if identity.has_new_details else None,
            urgent=understanding.urgent,
            frustrated=understanding.frustrated,
        ),
        updated,
    )
    return _note_other_person(_route(message, turn, identity, repository), memory)


def _note_other_person(result: PolicyResult, before: SessionMemory) -> PolicyResult:
    """Say so when verified details belong to someone other than who introduced
    themselves ("I am Aisha", then Omar's name and reference). People often ask for a
    family member, so the case is still shown; the chat just shows it noticed."""
    introduced = before.introduced_as
    application_name = result.memory.name
    if not (introduced and application_name and result.memory.ref):
        return result
    if application_name.split()[0].casefold() == introduced.casefold():
        return result
    return replace(
        result,
        header=f"Just to check, you're asking about {application_name}'s application.",
        memory=replace(result.memory, introduced_as=None),
    )


def _person_first(
    message: str, understanding: Understanding, memory: SessionMemory
) -> Understanding:
    """ "Can I speak to a person?" always wins, whatever the bot was waiting for.

    Only a complaint about an already verified case keeps its own triage."""
    if understanding.intent in ("human", "unsupported-language"):
        return understanding
    if not edge_cases.HUMAN_REQUEST.search(message):
        return understanding
    if understanding.intent == "complaint" and memory.ref is not None:
        return understanding
    return replace(understanding, intent="human")


def _malformed_reference(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult:
    """Explain the format kindly, keeping a name typed beside the mistyped reference."""
    if memory.name is None:
        memory = replace(memory, name=name_beside_bad_reference(message))
    if memory.pending is None and memory.name is not None:
        memory = replace(memory, pending=_case_intent(understanding.intent) or "status")
    return edge_cases.malformed_reference_reply(message, memory)


def _open_enquiry(
    message: str, understanding: Understanding, step: OpenEnquiry
) -> PolicyResult:
    turn = Turn(Understood(intent="details", label=enquiry.ENQUIRY_LABEL), step.memory)
    return _escalate(
        message, turn, "case-lookup", None, contact=step.email, why=step.why
    )


def _verify_edge_details(
    message: str,
    understanding: Understanding,
    reply: PolicyResult,
    repository: ApplicationRepository,
) -> PolicyResult:
    if understanding.source != "nova":
        return reply
    # A model edge label must not preserve a previous customer's verification.
    identity = resolve_identity(message, reply.memory, understanding, repository)
    return replace(reply, memory=identity.memory)


def _route(
    message: str, turn: Turn, identity: Identity, repository: ApplicationRepository
) -> PolicyResult:
    if identity.problem:
        return _identity_error(turn, identity.problem)
    subject = conversation.topic(message)
    if (
        subject
        and identity.application is None
        and turn.memory.pending is None
        and turn.understood.intent in ("unknown", "faq", "status", "details")
    ):
        return conversation.clarify(turn, subject)
    if _is_anonymous_urgent_request(turn):
        urgent = replace(turn, memory=replace(turn.memory, pending="status"))
        return _escalate(message, urgent, "urgent-travel", None)

    introduced = (
        conversation.introduce(message, turn) if identity.application is None else None
    )
    if introduced is not None:
        return introduced
    intent = _active_intent(turn, identity.has_new_details)
    case_intent = _case_intent(intent)
    if case_intent and identity.application is None:
        return _request_identity(message, turn, case_intent, repository)
    if intent not in (
        "greeting",
        "closing",
        "small-talk",
    ) and not _is_verification_handoff(turn.memory, intent):
        turn = replace(turn, memory=replace(turn.memory, pending=None))
    return _handle(message, turn, intent, identity.application)


def _identity_error(turn: Turn, problem: IdentityProblem) -> PolicyResult:
    pending = turn.memory.pending or _case_intent(turn.understood.intent)
    return replace(turn, memory=replace(turn.memory, pending=pending)).answer(
        "ref_not_found" if problem == "not-found" else "name_mismatch",
        templates.INVALID_DETAILS,
        {"verification": "failed"},
        (templates.ENQUIRY, templates.PERSON),
    )


def _is_anonymous_urgent_request(turn: Turn) -> bool:
    return (
        turn.understood.urgent
        and turn.understood.intent in ("status", "details")
        and turn.memory.name is None
        and turn.memory.candidate_ref is not None
    )


def _active_intent(turn: Turn, has_new_details: bool) -> str:
    intent, pending = turn.understood.intent, turn.memory.pending
    if pending and (
        intent == "details"
        or (intent == "greeting" and has_new_details)
        or edge_cases.should_retry_name(turn)
    ):
        intent = pending
    if turn.understood.urgent and intent in ("status", "details"):
        return "urgent-travel"
    return intent


def _case_intent(intent: str) -> CaseIntent | None:
    return cast(CaseIntent, intent) if intent in CASE_INTENTS else None


def _is_verification_handoff(memory: SessionMemory, intent: str) -> bool:
    return memory.no_reference is not None and intent in (
        "human",
        "unsupported-language",
    )


def _request_identity(
    message: str, turn: Turn, pending: CaseIntent, repository: ApplicationRepository
) -> PolicyResult:
    turn = replace(turn, memory=replace(turn.memory, pending=pending))
    has_name = turn.memory.name is not None
    if turn.memory.no_reference:
        if turn.memory.escalation is not None:
            return _escalate("", turn, "case-lookup", None)  # already with the team
        if repository.email_lookup_enabled and not turn.memory.lookup_finished:
            lookup = ApplicationLookup(enquiry.draft(turn.memory, message))
            return _lookup_turn(replace(turn.memory, application_lookup=lookup)).answer(
                "application_lookup",
                LOOKUP_EMAIL,
                {},
            )
        if turn.memory.lookup_finished and turn.memory.enquiry is not None:
            return enquiry.resume(turn.memory, turn.memory.enquiry, opening="")
        return enquiry.start(turn, message)
    if not has_name and turn.memory.introduced_as:
        return turn.answer(
            "ask_for_surname",
            templates.ask_for_surname(
                turn.memory.introduced_as, turn.memory.candidate_ref is not None
            ),
            {"prompt": "surname"},
        )
    if not has_name and turn.understood.intent == "unknown":
        return edge_cases.retry_name(turn)
    return turn.answer(
        "ask_for_reference" if has_name else "ask_for_name",
        templates.ask_for_details(
            turn.memory.name,
            turn.memory.candidate_ref is not None,
            pending == "complaint",
        ),
        {"prompt": "application reference" if has_name else "full name"},
        (templates.AISHA,),
    )


def _lookup_turn(memory: SessionMemory) -> Turn:
    return Turn(Understood(intent="details", label=INTENT_LABELS["details"]), memory)


def continue_application_lookup(
    message: str,
    reading: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult | None:
    """Complete email verification without passing contact details to Nova."""
    lookup = memory.application_lookup
    if lookup is None or reading.ref or edge_cases.has_malformed_reference(message):
        return None
    turn = _lookup_turn(memory)
    if lookup.choices:
        if reading.intent in enquiry.OTHER_REQUESTS or reading.intent == "faq":
            return None
        answer = message.strip().rstrip(".")
        for number, application in enumerate(lookup.choices, start=1):
            if answer in (str(number), f"Option {number}"):
                return _finish_lookup(turn, application)
        return _lookup_choices(turn, lookup.choices)

    supplied_email = edge_cases.EMAIL.search(message)
    corrected_name = (
        lookup_name(message, memory.name) if supplied_email is None else None
    )
    if lookup.email_retry and supplied_email is None:
        answer = message.strip(" .!?").casefold()
        if answer == PASS_TO_TEAM.casefold():
            return enquiry.resume(
                replace(memory, application_lookup=None, lookup_finished=True),
                lookup.enquiry,
            )
        if answer == TRY_ANOTHER_EMAIL.casefold():
            return turn.answer("application_lookup", LOOKUP_EMAIL, {})

    if enquiry.declines_email(message, reading) or (
        supplied_email is None
        and message.strip(" .!").lower()
        in {"i have no email", "i don't have email", "i didn't apply with an email"}
    ):
        return enquiry.resume(
            replace(memory, application_lookup=None, lookup_finished=True),
            lookup.enquiry,
        )
    if supplied_email is None and (
        reading.intent in enquiry.OTHER_REQUESTS or reading.intent == "faq"
    ):
        return None
    if corrected_name:
        memory = replace(memory, name=corrected_name)
        turn = _lookup_turn(memory)
    if lookup.email_retry and supplied_email is None and corrected_name is None:
        return turn.answer("application_lookup", LOOKUP_EMAIL, {})
    email = supplied_email[0] if supplied_email else lookup.email
    if email is None:
        return turn.answer("application_lookup", LOOKUP_EMAIL, {})
    if corrected_name:
        name = corrected_name
    elif lookup.email_retry:
        name = memory.name
    elif supplied_email:
        name_text = message[: supplied_email.start()]
        name = plain_name(name_text.strip(" ,.;:")) or memory.name
    else:
        name = memory.name or plain_name(message.strip(" ."))
    if name is None:
        return _lookup_turn(
            replace(memory, application_lookup=replace(lookup, email=email))
        ).answer(
            "application_lookup",
            "What's your full name as it appears on the application?",
            {},
        )

    turn = _lookup_turn(replace(memory, name=name))
    matches = repository.find_by_name_and_email(name, email)
    if not matches:
        if lookup.email_retry:
            result = enquiry.resume(
                replace(turn.memory, application_lookup=None, lookup_finished=True),
                lookup.enquiry,
                opening="",
            )
            return replace(
                result,
                reply=(
                    "I still couldn't find it, so I'll pass this to our team. "
                    f"A few quick questions so they can track it down. {result.reply}"
                ),
            )
        retry = replace(lookup, email=email, email_retry=True)
        return _lookup_turn(replace(turn.memory, application_lookup=retry)).answer(
            "application_lookup",
            LOOKUP_NOT_FOUND,
            {},
            tuple(
                Chip(label=option, say=option)
                for option in (TRY_ANOTHER_EMAIL, PASS_TO_TEAM)
            ),
        )
    if len(matches) == 1:
        return _finish_lookup(turn, matches[0])
    return _lookup_choices(turn, matches)


def _lookup_choices(turn: Turn, choices: tuple[Application, ...]) -> PolicyResult:
    lookup = turn.memory.application_lookup
    assert lookup is not None
    memory = replace(
        turn.memory, application_lookup=replace(lookup, email=None, choices=choices)
    )
    options = tuple(
        Chip(label=f"{number}. {app.service} ({app.ref})", say=f"Option {number}")
        for number, app in enumerate(choices, start=1)
    )
    return _lookup_turn(memory).answer(
        "application_lookup",
        "I found several applications. Which one did you mean?\n\n"
        + "\n".join(option.label for option in options),
        {},
        options,
    )


def _finish_lookup(turn: Turn, application: Application) -> PolicyResult:
    pending = turn.memory.pending
    memory = replace(
        turn.memory,
        name=application.name,
        ref=application.ref,
        pending=None,
        candidate_ref=None,
        no_reference=None,
        enquiry=None,
        application_lookup=None,
        misunderstood=0,
        nonsense_count=0,
    )
    turn = Turn(
        Understood(
            intent="details", label=INTENT_LABELS["details"], ref=application.ref
        ),
        memory,
    )
    intent = pending if pending in ("reschedule", "missing-documents") else "status"
    answer = _case_answer(turn, intent, application)
    return replace(
        answer,
        reply=f"I found your application. Your reference is **{application.ref}**. {answer.reply}",
    )


def _handle(
    message: str, turn: Turn, intent: str, application: Application | None
) -> PolicyResult:
    match intent:
        case "human" | "unsupported-language" | "urgent-travel" | "complaint":
            return _escalate(message, turn, intent, application)
        case "status" | "details" | "missing-documents" | "reschedule":
            if application is None:
                raise ValueError("Case response requires a verified application")
            return _case_answer(turn, intent, application)
        case "faq":
            return _faq(message, turn)
        case "closing":
            return turn.answer(
                "closing",
                templates.closing(turn.memory.name),
                {"prompt": "anything else"},
            )
        case "small-talk":
            rounds = turn.memory.small_talk + 1
            memory = replace(turn.memory, small_talk=rounds)
            return replace(turn, memory=memory).answer(
                "small_talk",
                conversation.small_talk_reply(
                    message, rounds, memory.pending is not None
                ),
                {"prompt": "how can I help"},
                templates.SAMPLE_CHIPS if rounds > 1 else (),
            )
        case "greeting":
            return turn.answer(
                "greeting",
                templates.greeting(),
                {"menu": templates.MENU, "prompt": templates.GREETING_QUESTION},
                templates.SAMPLE_CHIPS,
            )
        case "unknown":
            if edge_cases.handoff_due(turn.memory):
                return _escalate(message, turn, "not-understood", application)
            return edge_cases.retry_request(turn)
        case _:
            raise ValueError("Unsupported chat policy intent")


def _faq(message: str, turn: Turn) -> PolicyResult:
    match = match_faq(message)
    if match is None:
        return turn.answer(
            "faq_not_found",
            templates.faq(None),
            {"menu": templates.MENU},
            (templates.PERSON,),
        )
    entry = match.entry
    return turn.answer(
        "faq_answer",
        templates.faq(entry),
        {"faq_title": entry.title, "faq_answer": entry.answer},
        (templates.PERSON,),
    )


def _upload(application: Application | None) -> tuple[RequestUploadAction, ...]:
    if application and application.blocker:
        return (RequestUploadAction(ref=application.ref, document=application.blocker),)
    return ()


def _case_answer(turn: Turn, intent: str, application: Application) -> PolicyResult:
    facts = {"ref": application.ref}
    if intent == "reschedule":
        slots = tuple(s for s in FREE_SLOTS if s != application.appointment)
        if application.appointment:
            facts["appointment"] = application.appointment
        facts["available_slots"] = "\n".join(slots)
        return replace(turn, memory=replace(turn.memory, offered_slots=slots)).answer(
            "offer_slots",
            templates.offer_slots(turn.memory.name, application),
            facts,
            tuple(Chip(label=slot, say=slot) for slot in slots),
        )
    actions = _upload(application)
    if application.blocker:
        facts["blocker"] = application.blocker
    if intent == "missing-documents":
        facts["has_blocker"] = str(bool(application.blocker)).lower()
        return turn.answer(
            "missing_documents",
            templates.missing(application),
            facts,
            () if actions else (templates.STATUS,),
            actions,
        )
    facts.update(service=application.service, status=application.status)
    if application.appointment and not application.blocker:
        facts["appointment"] = application.appointment
    return turn.answer(
        "status_answer",
        templates.status(turn.memory.name, application),
        facts,
        (templates.TOO_LONG,) if actions else (templates.RESCHEDULE, templates.FEES),
        actions,
    )


# Anonymous urgent travel can upgrade an earlier lower-priority handoff.
def _escalate(
    message: str,
    turn: Turn,
    reason: EscalationReason,
    application: Application | None,
    contact: str | None = None,
    why: str | None = None,
) -> PolicyResult:
    existing = turn.memory.escalation
    is_anonymous_urgent = reason == "urgent-travel" and application is None
    if existing and (not is_anonymous_urgent or existing.priority == "High"):
        return turn.answer(
            "already_escalated",
            templates.already_escalated(existing),
            {
                "reason": existing.reason,
                "team": existing.team,
                "priority": existing.priority,
                "reply_within": reply_within(existing.priority),
            },
        )
    result = triage(reason, message, application)
    escalation = Escalation(reason, result.team, result.priority)
    facts = {
        "reason": reason,
        "team": result.team,
        "priority": result.priority,
        "reply_within": reply_within(result.priority),
    }
    if is_anonymous_urgent:
        facts["prompt"] = "full name"
    if application:
        facts.update(
            ref=application.ref, service=application.service, status=application.status
        )
        if application.blocker:
            facts["blocker"] = application.blocker
        if application.days_open is not None:
            facts["days_open"] = str(application.days_open)
    action = EscalateAction(
        reason=reason,
        category=result.category,
        priority=result.priority,
        team=result.team,
        rule=result.rule,
        why=why or result.why,
        next_action=result.next_action,
        contact_email=contact,
    )
    reply = (
        enquiry.opened(turn.memory.name, result, has_email=contact is not None)
        if reason == "case-lookup"
        else templates.escalation(reason, result, turn.memory.name, application)
    )
    says_how_to_contact = reason in CONTACT_LINE_REASONS and not is_anonymous_urgent
    if says_how_to_contact:
        # The contact line states the reply time; the AI must not say it a second time.
        del facts["reply_within"]
    email = application.email if application else None
    footer = (
        templates.contact_line(result.priority, email) if says_how_to_contact else ""
    )
    memory = replace(
        turn.memory,
        escalation=escalation,
        awaiting_contact_email=says_how_to_contact and email is None,
    )
    result = replace(turn, memory=memory).answer(
        "escalated",
        reply,
        facts,
        actions=(action, *_upload(application)),
    )
    return replace(result, footer=footer, acknowledgement_email=email or contact)
