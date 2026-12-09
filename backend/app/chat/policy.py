"""Decide what chat can answer or do from verified facts and session state."""

from dataclasses import replace
from typing import cast, get_args

from app.cases.applications import Application, ApplicationRepository
from app.chat import (
    conversation,
    document_request,
    edge_cases,
    enquiry,
    lookup,
    person_request,
    templates,
    third_party,
)
from app.chat.document_request import DOCUMENT_LABELS, DocumentKind
from app.chat.enquiry import OpenEnquiry
from app.chat.identity import (
    Identity,
    IdentityProblem,
    name_beside_bad_reference,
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
from app.chat.session_store import (
    ApplicationLookup,
    Escalation,
    SessionMemory,
    UploadOffer,
)
from app.chat.slots import earlier_slots, free_slots, handle_slot_reply
from app.chat.triage import (
    DOCUMENT_TRIAGE,
    URGENT_CASE_LOOKUP,
    TriageResult,
    reply_within,
    triage,
    triage_new_enquiry,
    triage_person_request,
)
from app.chat.understanding import (
    INTENT_LABELS,
    Understanding,
    is_coming_back_later,
)
from app.knowledge.faq import match_faqs

__all__ = ["PolicyResult", "decide", "free_slots"]
CASE_INTENTS = get_args(CaseIntent)
# How a bare document name ("My passport", "Emirates ID") can be labelled.
DOCUMENT_ANSWER_INTENTS = frozenset({"unknown", "details", "faq", "upload"})
# Ticket replies that end with how a person will contact the customer. The others already
# say it: an Arabic speaker continues this chat, an urgent caller without a name is asked
# for one, and an enquiry has just asked for an email.
CONTACT_LINE_REASONS = frozenset(
    {"complaint", "urgent-travel", "human", "new-enquiry", "not-understood"}
)


def decide(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult:
    understanding = _person_first(message, understanding, memory)
    if memory.person_intake is not None:
        step = person_request.continue_intake(message, understanding, memory)
        if isinstance(step, PolicyResult):
            return step
        if isinstance(step, person_request.Ready):
            return _person_ticket(step, repository)
        memory = step
    asking_for = third_party.note_asking_for(message, memory)
    is_new_third_party = asking_for.asking_for != memory.asking_for
    if (
        is_new_third_party
        and asking_for.ref is None
        and not edge_cases.REF.search(message)
    ):
        return _ask_for_other(understanding, asking_for)
    memory = asking_for
    contact = enquiry.answer_contact_question(message, understanding, memory)
    if isinstance(contact, PolicyResult):
        return contact
    memory = contact
    if edge_cases.has_malformed_reference(message):
        return _malformed_reference(message, understanding, memory, repository)
    booking = handle_slot_reply(message, understanding, memory, repository)
    if isinstance(booking, PolicyResult):
        return booking
    found = _email_finds_case(message, booking, repository)
    if found is not None:
        return _finish_lookup(lookup.lookup_turn(booking), found)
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
    if handoff_reason == "new-enquiry" and _asks_details_first(memory):
        # A new customer said yes to the Front desk: get who they are and what they
        # need first, so staff never open an empty ticket.
        return _start_new_enquiry(message, understanding, memory)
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


def _ask_for_other(understanding: Understanding, memory: SessionMemory) -> PolicyResult:
    pending = _case_intent(understanding.intent) or "status"
    memory = replace(memory, pending=pending, misunderstood=0)
    turn = Turn(Understood(intent="details", label="Asking for someone else"), memory)
    relation = memory.asking_for or "family member"
    return turn.answer(
        "ask_for_other",
        templates.ask_for_other(
            memory.speaker, relation, memory.candidate_ref is not None
        ),
        {"prompt": "full name"},
    )


def _note_other_person(result: PolicyResult, before: SessionMemory) -> PolicyResult:
    """Say so when verified details belong to someone other than who introduced
    themselves ("I am Aisha", then Omar's name and reference). People often ask for a
    family member, so the case is still shown; the chat just shows it noticed."""
    introduced = before.introduced_as
    application_name = result.memory.name
    if result.memory.asking_for:
        return result  # they already said who they're asking for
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
        message,
        turn,
        "case-lookup",
        None,
        contact=step.email,
        why=step.why,
        urgent=step.urgent,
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
    application = identity.application
    is_asked = turn.memory.pending == "upload"
    if (application or is_asked) and document_request.declines_upload(
        message, is_asked
    ):
        return _decline_upload(turn)
    if application and third_party.asks_to_upload(message):
        return _upload_reply(
            turn, application, document_request.document_named(message), message
        )
    if identity.problem:
        return _identity_error(turn, identity.problem, repository.email_lookup_enabled)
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
    intent = _active_intent(message, turn, identity.has_new_details)
    if intent == "upload":
        turn = _remember_document(message, turn)
    case_intent = _case_intent(intent)
    if case_intent and identity.application is None:
        return _request_identity(message, turn, case_intent, repository)
    if intent not in (
        "greeting",
        "closing",
        "small-talk",
    ) and not _is_verification_handoff(turn.memory, intent):
        upload_document = turn.memory.upload_document if intent == "upload" else None
        turn = replace(
            turn,
            memory=replace(turn.memory, pending=None, upload_document=upload_document),
        )
    return _handle(message, turn, intent, identity.application)


def _remember_document(message: str, turn: Turn) -> Turn:
    """Keep the document named in an upload request while the chat checks who it is."""
    named = document_request.document_named(message)
    if named is None:
        return turn
    return replace(turn, memory=replace(turn.memory, upload_document=named))


def _identity_error(
    turn: Turn, problem: IdentityProblem, can_use_email: bool
) -> PolicyResult:
    pending = turn.memory.pending or _case_intent(turn.understood.intent)
    name, ref = turn.memory.name, turn.memory.candidate_ref
    # The same words for an unknown reference and a name that doesn't match it.
    if can_use_email and name and ref:
        reply = templates.reference_not_found(name, ref)
        chips = (templates.NO_REFERENCE_CHIP, templates.PERSON)
    else:
        reply, chips = templates.INVALID_DETAILS, (templates.ENQUIRY, templates.PERSON)
    return replace(turn, memory=replace(turn.memory, pending=pending)).answer(
        "ref_not_found" if problem == "not-found" else "name_mismatch",
        reply,
        {"verification": "failed"},
        chips,
    )


def _is_anonymous_urgent_request(turn: Turn) -> bool:
    return (
        turn.understood.urgent
        and turn.understood.intent in ("status", "details")
        and turn.memory.name is None
        and turn.memory.candidate_ref is not None
    )


def _active_intent(message: str, turn: Turn, has_new_details: bool) -> str:
    intent, pending = turn.understood.intent, turn.memory.pending
    # "My passport" answers "Which document would you like to upload?". A clear other
    # request ("what's the status of my passport?") still wins.
    if (
        pending == "upload"
        and intent in DOCUMENT_ANSWER_INTENTS
        and (
            document_request.document_named(message)
            or document_request.other_document_named(message)
        )
    ):
        return "upload"
    if pending and (
        intent == "details"
        or (intent == "greeting" and has_new_details)
        or edge_cases.should_retry_name(turn)
    ):
        intent = pending
    # "I fly Tuesday and my appointment is after that" is urgent travel too.
    if turn.understood.urgent and intent in ("status", "details", "reschedule"):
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
    if pending == "upload" and has_name and _can_check_without_case(turn.memory):
        return _walk_in_offer(turn)
    if turn.memory.no_reference:
        if turn.memory.escalation is not None:
            return _escalate("", turn, "case-lookup", None)  # already with the team
        if repository.email_lookup_enabled and not turn.memory.lookup_finished:
            started = ApplicationLookup(enquiry.draft(turn.memory, message))
            return lookup.lookup_turn(
                replace(turn.memory, application_lookup=started)
            ).answer("application_lookup", lookup.lookup_opening(turn.memory.name), {})
        if turn.memory.lookup_finished and turn.memory.enquiry is not None:
            return enquiry.resume(turn.memory, turn.memory.enquiry, opening="")
        return enquiry.start(turn, message)
    if has_name and turn.memory.asking_for and turn.memory.name:
        return turn.answer(
            "ask_for_other",
            templates.ask_for_other_reference(turn.memory.speaker, turn.memory.name),
            {"prompt": "application reference"},
        )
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
            pending == "upload",
        ),
        {"prompt": "application reference" if has_name else "full name"},
        (templates.AISHA,),
    )


def _can_check_without_case(memory: SessionMemory) -> bool:
    """Anyone may have a passport checked: their own name, no reference typed."""
    return (
        memory.asking_for is None
        and memory.candidate_ref is None
        and memory.upload_document in (None, "passport")
    )


def _walk_in_offer(turn: Turn) -> PolicyResult:
    """A passport check without an application, against the name they gave. A
    reference typed next still moves the upload onto their case (pending stays)."""
    offer = UploadOffer("", "passport", walk_in_name=turn.memory.name)
    memory = replace(turn.memory, upload_offer=offer, upload_failures=())
    return replace(turn, memory=memory).answer(
        "walk_in_upload_offer",
        templates.walk_in_upload_offer(turn.memory.name),
        {"document": "passport", "prompt": "application reference"},
        (),
        (RequestUploadAction(ref="", document="passport"),),
    )


def continue_application_lookup(
    message: str,
    reading: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult | None:
    """Complete email verification without passing contact details to Nova."""
    return lookup.continue_application_lookup(
        message, reading, memory, repository, _finish_lookup
    )


def _email_finds_case(
    message: str, memory: SessionMemory, repository: ApplicationRepository
) -> Application | None:
    """During the team's questions, an email that matches the customer's name still
    finds their application: no need to wait for staff."""
    email = edge_cases.EMAIL.search(message)
    if memory.enquiry is None or memory.name is None or email is None:
        return None
    matches = repository.find_by_name_and_email(memory.name, email[0])
    return matches[0] if len(matches) == 1 else None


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
    intent = (
        pending
        if pending in ("reschedule", "missing-documents", "upload")
        else "status"
    )
    answer = _case_answer(turn, intent, application)
    first = application.name.split()[0].title()
    rest = answer.reply.removeprefix(f"Thanks, {first}. ").replace(
        f"application **{application.ref}** is", "application is", 1
    )
    return replace(
        answer,
        reply=f"Found it, {first}. Your reference is **{application.ref}**. {rest}",
    )


def _handle(
    message: str, turn: Turn, intent: str, application: Application | None
) -> PolicyResult:
    match intent:
        case "complaint" if _is_approved(application):
            assert application is not None
            return _delay_on_approved(turn, application)
        case "human" if _asks_details_first(turn.memory):
            return _start_person_request(message, turn, application)
        case "human" | "unsupported-language" | "urgent-travel" | "complaint":
            return _escalate(message, turn, intent, application)
        case "upload":
            if application is None:
                raise ValueError("Case response requires a verified application")
            return _upload_reply(turn, application, None, message)
        case "status" | "details" | "missing-documents" | "reschedule":
            if application is None:
                raise ValueError("Case response requires a verified application")
            return _case_answer(turn, intent, application)
        case "faq":
            return _faq(message, turn, application)
        case "closing" if is_coming_back_later(message):
            offer = turn.memory.upload_offer
            waiting = offer.document if offer and offer.ref == turn.memory.ref else None
            return turn.answer(
                "come_back_later",
                templates.coming_back_later(
                    third_party.speaker_first_name(turn.memory),
                    DOCUMENT_LABELS[waiting] if waiting else None,
                ),
                {"prompt": "goodbye for now"},
            )
        case "closing":
            return turn.answer(
                "closing",
                templates.closing(third_party.speaker_first_name(turn.memory)),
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


def _is_approved(application: Application | None) -> bool:
    return bool(
        application and application.status == "Approved" and not application.blocker
    )


def _faq(message: str, turn: Turn, application: Application | None) -> PolicyResult:
    matches = match_faqs(message)
    if not matches:
        return turn.answer(
            "faq_not_found",
            templates.faq(None),
            {"menu": templates.MENU},
            (templates.PERSON,),
        )
    entries = tuple(match.entry for match in matches)
    if entries[0].id == "faster-processing" and _is_approved(application):
        assert application is not None
        voice = third_party.voice(turn.memory, application)
        return turn.answer(
            "status_answer",
            templates.no_need_to_speed_up(voice),
            {"ref": application.ref, "status": _status_fact(application.status)},
            (templates.FEES,),
        )
    return turn.answer(
        "faq_answer",
        templates.faqs(entries),
        {
            "faq_title": " · ".join(entry.title for entry in entries),
            "faq_answer": " ".join(entry.answer for entry in entries),
        },
        (templates.PERSON,),
    )


def _upload(application: Application | None) -> tuple[RequestUploadAction, ...]:
    """The upload for the document the application is waiting for, if it is one we take."""
    document = document_request.blocker_document(
        application.blocker if application else None
    )
    if application and document:
        return (RequestUploadAction(ref=application.ref, document=document),)
    return ()


def _case_answer(turn: Turn, intent: str, application: Application) -> PolicyResult:
    if intent == "upload":
        return _upload_reply(turn, application, None)
    facts = {"ref": application.ref}
    voice = third_party.voice(turn.memory, application)
    if intent == "reschedule":
        slots = tuple(s for s in free_slots() if s != application.appointment)
        if application.appointment:
            facts["appointment"] = application.appointment
        facts["available_slots"] = "\n".join(slots)
        return replace(turn, memory=replace(turn.memory, offered_slots=slots)).answer(
            "offer_slots",
            templates.offer_slots(voice.thanks_name, application),
            facts,
            tuple(Chip(label=slot, say=slot) for slot in slots),
        )
    is_received = _is_received(turn, application)
    actions = () if is_received else _upload(application)
    if application.blocker:
        facts["blocker"] = application.blocker
    if voice.behalf:
        facts["asking_for"] = (
            f"{voice.owner[:-2]} (the customer's {turn.memory.asking_for})"
        )
    if intent == "missing-documents":
        facts["has_blocker"] = str(bool(application.blocker)).lower()
        return turn.answer(
            "missing_documents",
            templates.missing(voice, application, is_received),
            facts,
            () if actions else (templates.STATUS,),
            actions,
        )
    facts.update(service=application.service, status=_status_fact(application.status))
    if application.appointment and not application.blocker:
        facts["appointment"] = application.appointment
    return turn.answer(
        "status_answer",
        templates.status(voice, application, is_received),
        facts,
        (templates.TOO_LONG,) if actions else (templates.RESCHEDULE, templates.FEES),
        actions,
    )


def _is_received(turn: Turn, application: Application) -> bool:
    """The missing document has arrived (saved, not yet checked), in this chat or an
    earlier one."""
    document = document_request.blocker_document(application.blocker)
    if document is None:
        return False
    return (
        UploadOffer(application.ref, document) in turn.memory.documents_received
        or document in application.documents_received
    )


def flag_document(
    turn: Turn, application: Application | None, check: str
) -> tuple[EscalateAction, SessionMemory]:
    """A passport a person must look at: a ticket for the right team, without changing
    what the customer is told (the reply comes from the upload turn)."""
    result = DOCUMENT_TRIAGE[check]
    action = EscalateAction(
        reason="document-check",
        category=result.category,
        priority=result.priority,
        team=result.team,
        rule=result.rule,
        why=result.why,
        next_action=result.next_action,
    )
    escalation = Escalation("document-check", result.team, result.priority)
    return action, replace(turn.memory, escalation=escalation)


def escalate_upload_failure(
    turn: Turn, application: Application | None, why: str
) -> PolicyResult:
    """3 rejected uploads in a row: a person at the Front desk helps the customer."""
    return _escalate("", turn, "upload-failed", application, why=why)


def _status_fact(status: str) -> str:
    """The status as the reply says it, so the wording check looks for the same words."""
    phrase = templates.status_phrase(status)
    return status if phrase == status.lower() else phrase


def _decline_upload(turn: Turn) -> PolicyResult:
    """ "I don't want to upload it": fine, no upload button, nothing left pending."""
    memory = replace(turn.memory, pending=None, upload_document=None, upload_offer=None)
    first = third_party.speaker_first_name(memory)
    return replace(turn, memory=memory).answer(
        "upload_declined",
        templates.upload_declined(first),
        {"prompt": "anything else"},
    )


def _upload_reply(
    turn: Turn, application: Application, named: DocumentKind | None, message: str = ""
) -> PolicyResult:
    """Offer the upload for the document the customer named, said earlier, or the one
    the application is waiting for. With none of those, ask which document it is."""
    voice = third_party.voice(turn.memory, application)
    if named is None and document_request.other_document_named(message):
        asking = replace(turn.memory, pending="upload", upload_document=None)
        return replace(turn, memory=asking).answer(
            "ask_document",
            templates.UNSUPPORTED_DOCUMENT,
            {"ref": application.ref, "prompt": "which document"},
            (*templates.DOCUMENT_CHIPS, templates.PERSON),
        )
    document = (
        named
        or turn.memory.upload_document
        or document_request.blocker_document(application.blocker)
    )
    if document is None:
        asking = replace(turn.memory, pending="upload", upload_document=None)
        return replace(turn, memory=asking).answer(
            "ask_document",
            templates.ask_document(voice),
            {"ref": application.ref, "prompt": "which document"},
            templates.DOCUMENT_CHIPS,
        )
    facts = {"ref": application.ref, "document": DOCUMENT_LABELS[document]}
    if application.blocker:
        facts["blocker"] = application.blocker
    done = replace(turn.memory, pending=None, upload_document=None)
    return replace(turn, memory=done).answer(
        "upload_offer",
        templates.upload_offer(voice, application, document),
        facts,
        (),
        (RequestUploadAction(ref=application.ref, document=document),),
    )


def _delay_on_approved(turn: Turn, application: Application) -> PolicyResult:
    voice = third_party.voice(turn.memory, application)
    return turn.answer(
        "status_answer",
        templates.delay_on_approved(voice, application),
        {
            "ref": application.ref,
            "service": application.service,
            "status": _status_fact(application.status),
        },
        (templates.FEES,),
    )


def _asks_details_first(memory: SessionMemory) -> bool:
    """Only a fresh person request: an open ticket answers "already with the team",
    and the no-reference enquiry has already collected what it's about."""
    return (
        memory.escalation is None
        and memory.no_reference is None
        and memory.enquiry is None
    )


def _start_person_request(
    message: str, turn: Turn, application: Application | None
) -> PolicyResult:
    understanding = Understanding(
        "human", None, None, None, turn.understood.urgent, turn.understood.frustrated
    )
    step = person_request.start(message, understanding, turn.memory, application)
    if isinstance(step, PolicyResult):
        return step
    return _open_person_ticket(step, application)


def _start_new_enquiry(
    message: str, understanding: Understanding, memory: SessionMemory
) -> PolicyResult:
    understanding = Understanding(
        "human", None, None, None, understanding.urgent, understanding.frustrated
    )
    step = person_request.start(message, understanding, memory, None, new_enquiry=True)
    if isinstance(step, PolicyResult):
        return step
    return _open_person_ticket(step, None)


def _person_ticket(
    ready: person_request.Ready, repository: ApplicationRepository
) -> PolicyResult:
    ref = ready.memory.ref
    return _open_person_ticket(ready, repository.find(ref) if ref else None)


def _open_person_ticket(
    ready: person_request.Ready, application: Application | None
) -> PolicyResult:
    """One ticket with what the customer told us; the reason picks team and priority."""
    intake = ready.intake
    memory = replace(ready.memory, person_intake=None)
    has_contact = intake.email is not None
    if intake.new_enquiry and not (intake.urgent or intake.complaint):
        reason: EscalationReason = "new-enquiry"
        label = edge_cases.NEW_ENQUIRY_LABEL
        result = triage_new_enquiry(intake.reason, has_contact=has_contact)
    else:
        reason, label = "human", person_request.LABEL
        result = triage_person_request(
            intake.reason,
            urgent=intake.urgent,
            complaint=intake.complaint,
            has_contact=has_contact,
            application=application,
        )
    turn = Turn(Understood(intent=reason, label=label), memory)
    opened = _escalate(
        intake.reason or "",
        turn,
        reason,
        application,
        contact=intake.email,
        triaged=result,
    )
    if intake.email is not None:
        return opened
    return replace(
        opened,
        reply=templates.person_no_contact(result.team, result.priority),
        footer="",
        memory=replace(opened.memory, awaiting_contact_email=False),
    )


# Anonymous urgent travel can upgrade an earlier lower-priority handoff.
def _escalate(
    message: str,
    turn: Turn,
    reason: EscalationReason,
    application: Application | None,
    contact: str | None = None,
    why: str | None = None,
    urgent: bool = False,
    triaged: TriageResult | None = None,
) -> PolicyResult:
    existing = turn.memory.escalation
    is_anonymous_urgent = reason == "urgent-travel" and application is None
    if existing and (not is_anonymous_urgent or existing.priority == "High"):
        return turn.answer(
            "already_escalated",
            templates.already_escalated(
                existing,
                # Staff are still looking for the case: the customer can skip the wait.
                no_case_yet=existing.reason == "case-lookup"
                and turn.memory.ref is None,
            ),
            {
                "reason": existing.reason,
                "team": existing.team,
                "priority": existing.priority,
                "reply_within": reply_within(existing.priority),
            },
        )
    result = triaged or triage(reason, message, application)
    if reason == "case-lookup" and urgent:
        result = URGENT_CASE_LOOKUP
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
        else templates.escalation(
            reason, result, third_party.speaker_first_name(turn.memory), application
        )
    )
    says_how_to_contact = reason in CONTACT_LINE_REASONS and not is_anonymous_urgent
    if says_how_to_contact:
        # The contact line states the reply time; the AI must not say it a second time.
        del facts["reply_within"]
    email = (application.email if application else None) or contact
    footer = (
        templates.contact_line(result.priority, email) if says_how_to_contact else ""
    )
    memory = replace(
        turn.memory,
        escalation=escalation,
        awaiting_contact_email=says_how_to_contact and email is None,
    )
    chips: tuple[Chip, ...] = ()
    if reason == "urgent-travel" and application and application.appointment:
        sooner = earlier_slots(application.appointment)
        if sooner:
            reply = f"{reply} If an earlier slot works, you can move it now:"
            chips = tuple(Chip(label=slot, say=slot) for slot in sooner)
            memory = replace(memory, offered_slots=sooner)
            facts["available_slots"] = "\n".join(sooner)
            facts["appointment"] = application.appointment
    result = replace(turn, memory=memory).answer(
        "escalated",
        reply,
        facts,
        chips,
        actions=(action, *_upload(application)),
    )
    return replace(result, footer=footer, acknowledgement_email=email or contact)
