"""An upload as a chat turn: remember the open offer, then answer what happened.

The bot's upload button is the only way in. When a reply offers one, the session keeps
a note (the receptionist rule); an upload without that note is refused before anything
is read. Piece 1 saves the files only, so a good upload is "received", never "checked".
"""

from dataclasses import replace

from app.cases.applications import Application
from app.chat import templates, third_party
from app.chat.document_request import DOCUMENT_LABELS
from app.chat.policy import escalate_upload_failure, flag_document
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import EscalateAction, RequestUploadAction, Understood
from app.chat.session_store import FrontPage, SessionMemory, UploadOffer
from app.chat.third_party import speaker_first_name
from app.chat.understanding import INTENT_LABELS
from app.documents.passport_rules import Verdict
from app.documents.service import NotSaved, Received, Rejected, UploadOutcome

MAX_FAILED_UPLOADS = 3
UPLOADED = Understood(intent="upload", label=INTENT_LABELS["upload"])


def remember_offer(result: PolicyResult) -> PolicyResult:
    """Open the receptionist's note when this reply shows an upload button, and tear it
    up when the chat moves to another case: a file must never land on the wrong one."""
    memory = result.memory
    offers = [a for a in result.actions if isinstance(a, RequestUploadAction)]
    if offers:
        last = offers[-1]
        offer = UploadOffer(last.ref, last.document, last.page == "back")
        previous = memory.upload_offer
        if previous is not None and previous.walk_in_name and not last.ref:
            # A check without an application: the button can't carry the name.
            offer = replace(previous, document=last.document)
        if offer != previous:
            # Failed tries count for one case and document, even across a reopened offer.
            is_new = previous is not None and (previous.ref, previous.document) != (
                offer.ref,
                offer.document,
            )
            failures = () if is_new else memory.upload_failures
            memory = replace(memory, upload_offer=offer, upload_failures=failures)
    elif memory.upload_offer and not _belongs(memory.upload_offer, memory):
        memory = replace(memory, upload_offer=None, upload_failures=())
    return result if memory is result.memory else replace(result, memory=memory)


def open_offer(memory: SessionMemory) -> UploadOffer | None:
    """The offer, only while it still belongs to the case this chat is verified for
    (or, for a check without an application, while the chat has no case)."""
    offer = memory.upload_offer
    return offer if offer and _belongs(offer, memory) else None


def _belongs(offer: UploadOffer, memory: SessionMemory) -> bool:
    if offer.walk_in_name:
        return memory.ref is None  # a verified case takes over
    return offer.ref == memory.ref


def customer_line(file_count: int) -> str:
    """What the upload looks like in the chat history (no file names, no contents)."""
    return f"[Uploaded {file_count} file{'s' if file_count != 1 else ''}]"


def after_upload(
    memory: SessionMemory,
    offer: UploadOffer,
    outcome: UploadOutcome,
    application: Application | None,
    verdict: Verdict | None = None,
) -> PolicyResult:
    turn = Turn(UPLOADED, memory)
    button = (_button(offer),)
    facts = {"ref": offer.ref, "document": DOCUMENT_LABELS[offer.document]}
    match outcome:
        case Received() if verdict is not None and verdict.outcome != "not_checked":
            return _checked(turn, offer, outcome, verdict, application, facts)
        case Received():
            # A verdict here means our check failed: received, but strikes stay.
            keeps_strikes = verdict is not None
            result = _received(turn, offer, outcome, application, facts, keeps_strikes)
            if keeps_strikes:
                return _flag_failed_check(result, offer, application)
            return result
        case NotSaved():
            return turn.answer(
                "upload_rejected", templates.UPLOAD_NOT_SAVED, facts, (), button
            )
        case Rejected(rejection=rejection):
            problem = templates.upload_rejected(rejection.reason, rejection.file_name)
            failures = (*memory.upload_failures, rejection.reason)
            if len(failures) >= MAX_FAILED_UPLOADS:
                return _hand_to_front_desk(turn, offer, failures, problem, application)
            tried = replace(turn, memory=replace(memory, upload_failures=failures))
            return tried.answer(
                "upload_rejected",
                f"{problem} {templates.UPLOAD_TRY_AGAIN}",
                facts,
                (),
                button,
            )


def _flag_failed_check(
    result: PolicyResult, offer: UploadOffer, application: Application | None
) -> PolicyResult:
    """Our check failed, so a person must look. A chat that already has a ticket gets a
    note on it instead (added by the service), so its route is never changed."""
    if result.memory.escalation is not None:
        return result
    turn = Turn(result.understood, result.memory)
    actions, flagged = _flag(turn, application, "check_failed")
    result = replace(result, memory=flagged, actions=(*actions, *result.actions))
    return _ask_for_walk_in_contact(result, offer)


def _button(offer: UploadOffer) -> RequestUploadAction:
    page = "back" if offer.is_back_page else None
    return RequestUploadAction(ref=offer.ref, document=offer.document, page=page)


def _received(
    turn: Turn,
    offer: UploadOffer,
    outcome: Received,
    application: Application | None,
    facts: dict[str, str],
    keeps_strikes: bool = False,
) -> PolicyResult:
    """Say it arrived. One passport photo may be just the front, so the offer stays
    open once more for the back page; everything else closes it."""
    memory = turn.memory
    arrived = UploadOffer(offer.ref, outcome.document)
    received = memory.documents_received
    if arrived not in received:
        received = (*received, arrived)
    wants_back = (
        outcome.document == "passport"
        and outcome.is_single_image
        and not offer.is_back_page
    )
    back_offer = (
        replace(offer, is_back_page=True, front=_front_page(outcome))
        if wants_back
        else None
    )
    done = replace(
        memory,
        upload_offer=back_offer,
        upload_failures=memory.upload_failures if keeps_strikes else (),
        documents_received=received,
    )
    first_name = speaker_first_name(done)
    whose = _whose(done, application)
    has_follow_up = (
        not offer.walk_in_name or keeps_strikes or memory.escalation is not None
    )
    if offer.is_back_page:
        reply = templates.back_page_received(
            first_name,
            whose,
            outcome.document,
            has_follow_up=has_follow_up,
        )
    else:
        reply = templates.upload_received(
            first_name,
            whose,
            outcome.document,
            outcome.file_count,
            has_follow_up=has_follow_up,
        )
    if back_offer is None:
        return replace(turn, memory=done).answer("upload_received", reply, facts)
    return replace(turn, memory=done).answer(
        "upload_received",
        f"{reply} {templates.ADD_BACK_PAGE}",
        facts,
        (),
        (_button(back_offer),),
    )


def _checked(
    turn: Turn,
    offer: UploadOffer,
    received: Received,
    verdict: Verdict,
    application: Application | None,
    facts: dict[str, str],
) -> PolicyResult:
    """The passport was read and decided: one reply, the right next step."""
    memory = turn.memory
    first = speaker_first_name(memory)
    whose = _whose(memory, application)
    kept = _with_received(memory, offer)
    match verdict.outcome:
        case "good":
            done = replace(kept, upload_offer=None, upload_failures=())
            good = templates.passport_good(
                first, whose, has_application=not offer.walk_in_name
            )
            return replace(turn, memory=done).answer("passport_good", good, facts)
        case "problem":
            actions, flagged = _flag(
                replace(turn, memory=kept), application, verdict.problem or ""
            )
            review_actions = actions
            retry = None
            reply = templates.passport_under_review(first, whose)
            if verdict.unreadable_fields:
                retry = replace(offer, is_back_page=False, front=None)
                review_actions = (*actions, _button(retry))
                reply += " " + templates.passport_unreadable(
                    None, verdict.unreadable_fields
                )
            done = replace(flagged, upload_offer=retry, upload_failures=())
            result = replace(turn, memory=done).answer(
                "passport_review", reply, facts, (), review_actions
            )
            return _ask_for_walk_in_contact(result, offer)
        case "expiring":
            actions, flagged = _flag(turn, application, "expiring")
            renewed = replace(offer, is_back_page=False, front=None)
            done = replace(flagged, upload_offer=renewed, upload_failures=())
            result = replace(turn, memory=done).answer(
                "passport_expiring",
                templates.passport_expiring(first),
                facts,
                (),
                (*actions, _button(renewed)),
            )
            return _ask_for_walk_in_contact(result, offer)
        case "needs_back_page":
            back = replace(offer, is_back_page=True, front=_front_page(received))
            # Not "received" yet: until the back page arrives the passport is missing.
            waiting = replace(memory, upload_offer=back)
            return replace(turn, memory=waiting).answer(
                "passport_back_page",
                templates.passport_needs_back_page(first),
                facts,
                (),
                (_button(back),),
            )
    return _retry(turn, offer, verdict, application, facts)


def _retry(
    turn: Turn,
    offer: UploadOffer,
    verdict: Verdict,
    application: Application | None,
    facts: dict[str, str],
) -> PolicyResult:
    """Offer a retry and route failed uploads to the Front desk."""
    first = speaker_first_name(turn.memory)
    if offer.walk_in_name and verdict.outcome == "unreadable":
        retry = replace(offer, is_back_page=False, front=None)
        reviewed = turn.memory.escalation is not None
        actions, memory = (
            ((), turn.memory) if reviewed else _flag(turn, application, "unreadable")
        )
        waiting = replace(turn, memory=replace(memory, upload_offer=retry))
        result = waiting.answer(
            "passport_retry",
            templates.passport_unreadable(first, verdict.unreadable_fields),
            facts,
            (),
            (*actions, _button(retry)),
        )
        return result if reviewed else _ask_for_walk_in_contact(result, offer)
    failures = (*turn.memory.upload_failures, verdict.outcome)
    if len(failures) >= MAX_FAILED_UPLOADS:
        still = f"{_sorry(first)} I still couldn't read a passport page there."
        return _hand_to_front_desk(turn, offer, failures, still, application)
    ask = (
        templates.passport_wrong_document(first, offer.is_back_page)
        if verdict.outcome == "wrong_document"
        else templates.passport_unreadable(first, verdict.unreadable_fields)
    )
    tried = replace(turn, memory=replace(turn.memory, upload_failures=failures))
    return tried.answer("passport_retry", ask, facts, (), (_button(offer),))


def _flag(
    turn: Turn, application: Application | None, check: str
) -> tuple[tuple[EscalateAction, ...], SessionMemory]:
    """A ticket for the team that can review the passport."""
    action, flagged = flag_document(turn, application, check)
    return (action,), flagged


def _front_page(received: Received) -> FrontPage | None:
    if received.upload_id is None:
        return None
    return FrontPage(received.upload_id.hex, received.keys)


def _sorry(first: str | None) -> str:
    return f"Sorry, {first}," if first else "Sorry,"


def _with_received(memory: SessionMemory, offer: UploadOffer) -> SessionMemory:
    """Remember the passport arrived for this case (in this chat)."""
    arrived = UploadOffer(offer.ref, offer.document)
    if arrived in memory.documents_received:
        return memory
    return replace(memory, documents_received=(*memory.documents_received, arrived))


def _whose(memory: SessionMemory, application: Application | None) -> str:
    """ "your", or "Aisha's" when someone sends it on her behalf."""
    if application is None or memory.asking_for is None:
        return "your"
    return third_party.voice(memory, application).owner


def _hand_to_front_desk(
    turn: Turn,
    offer: UploadOffer,
    failures: tuple[str, ...],
    problem: str,
    application: Application | None,
) -> PolicyResult:
    reasons = ", ".join(reason.replace("_", " ") for reason in failures)
    why = (
        f"Customer couldn't upload their {DOCUMENT_LABELS[offer.document]} after "
        f"{len(failures)} tries ({reasons})."
    )
    reset = replace(turn, memory=replace(turn.memory, upload_failures=()))
    result = escalate_upload_failure(reset, application, why)
    result = replace(result, reply=f"{problem} {result.reply}")
    return _ask_for_walk_in_contact(result, offer) if result.actions else result


def _ask_for_walk_in_contact(result: PolicyResult, offer: UploadOffer) -> PolicyResult:
    if not offer.walk_in_name:
        return result
    return replace(
        result,
        memory=replace(
            result.memory, name=offer.walk_in_name, awaiting_contact_email=True
        ),
        footer=templates.ASK_CONTACT_EMAIL,
    )
