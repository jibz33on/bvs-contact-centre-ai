"""Decide what chat can answer or do from verified facts and session state."""

from dataclasses import replace
from typing import cast, get_args

from app.cases.applications import Application, ApplicationRepository
from app.chat import edge_cases, templates
from app.chat.identity import (
    Identity,
    IdentityProblem,
    resolve_identity,
    verified_application,
)
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import (
    AppointmentBookedAction,
    CaseIntent,
    Chip,
    EscalateAction,
    EscalationReason,
    RequestUploadAction,
    Understood,
)
from app.chat.session_store import Escalation, SessionMemory
from app.chat.triage import reply_within, triage
from app.chat.understanding import INTENT_LABELS, Understanding
from app.knowledge.faq import match_faq

FREE_SLOTS = ("Thu 10 Dec, 11:30", "Fri 11 Dec, 09:00")
CASE_INTENTS = get_args(CaseIntent)


def decide(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult:
    booking = _book_offered_slot(message, memory, repository)
    if booking is not None:
        return booking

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
    return _route(message, turn, identity)


def _verify_edge_details(
    message: str,
    understanding: Understanding,
    reply: PolicyResult,
    repository: ApplicationRepository,
) -> PolicyResult:
    if understanding.source != "nova" or reply.outcome == "malformed_reference":
        return reply
    # A model edge label must not preserve a previous customer's verification.
    identity = resolve_identity(message, reply.memory, understanding, repository)
    return replace(reply, memory=identity.memory)


def _book_offered_slot(
    message: str, memory: SessionMemory, repository: ApplicationRepository
) -> PolicyResult | None:
    slot = next(
        (s for s in memory.offered_slots if s.lower() == message.strip().lower()), None
    )
    application = verified_application(memory, repository) if slot else None
    if not slot or application is None:
        return None
    updated = repository.update_appointment(application.ref, slot)
    turn = Turn(
        Understood(intent="slot-picked", label=f"Picked a slot · {slot}"),
        replace(
            memory,
            misunderstood=0,
            offered_slots=(),
            pending=None,
            was_nonsense=False,
            new_enquiry_offered=False,
        ),
    )
    return turn.answer(
        "slot_booked",
        templates.booked(updated.ref, slot),
        {"ref": updated.ref, "appointment": slot},
        (templates.FEES,),
        (AppointmentBookedAction(ref=updated.ref, slot=slot),),
    )


def _route(message: str, turn: Turn, identity: Identity) -> PolicyResult:
    if identity.problem:
        return _identity_error(turn, identity.problem)
    if _is_anonymous_urgent_request(turn):
        urgent = replace(turn, memory=replace(turn.memory, pending="status"))
        return _escalate(message, urgent, "urgent-travel", None)

    intent = _active_intent(turn, identity.has_new_details)
    case_intent = _case_intent(intent)
    if case_intent and identity.application is None:
        return _request_identity(turn, case_intent)
    if intent not in ("greeting", "closing") and not _is_verification_handoff(
        turn.memory, intent
    ):
        turn = replace(turn, memory=replace(turn.memory, pending=None))
    return _handle(message, turn, intent, identity.application)


def _identity_error(turn: Turn, problem: IdentityProblem) -> PolicyResult:
    pending = turn.memory.pending or _case_intent(turn.understood.intent)
    return replace(turn, memory=replace(turn.memory, pending=pending)).answer(
        "ref_not_found" if problem == "not-found" else "name_mismatch",
        templates.INVALID_DETAILS,
        {"verification": "failed"},
        (templates.PERSON,),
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


def _request_identity(turn: Turn, pending: CaseIntent) -> PolicyResult:
    turn = replace(turn, memory=replace(turn.memory, pending=pending))
    has_name = turn.memory.name is not None
    if has_name and turn.memory.no_reference:
        return edge_cases.offer_verification_handoff(turn)
    if not has_name and turn.understood.intent == "unknown":
        return edge_cases.retry_name(turn)
    return turn.answer(
        "ask_for_reference" if has_name else "ask_for_name",
        templates.ask_for_details(has_name, pending == "complaint"),
        {"prompt": "application reference" if has_name else "full name"},
        (templates.AISHA,),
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
    message: str, turn: Turn, reason: EscalationReason, application: Application | None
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
        why=result.why,
        next_action=result.next_action,
    )
    return replace(turn, memory=replace(turn.memory, escalation=escalation)).answer(
        "escalated",
        templates.escalation(reason, result, turn.memory.name, application),
        facts,
        actions=(action, *_upload(application)),
    )
