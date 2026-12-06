"""An upload as a chat turn: remember the open offer, then answer what happened.

The bot's upload button is the only way in. When a reply offers one, the session keeps
a note (the receptionist rule); an upload without that note is refused before anything
is read. Piece 1 saves the files only, so a good upload is "received", never "checked".
"""

from dataclasses import replace

from app.cases.applications import Application
from app.chat import templates, third_party
from app.chat.document_request import DOCUMENT_LABELS
from app.chat.policy import escalate_upload_failure
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import RequestUploadAction, Understood
from app.chat.session_store import SessionMemory, UploadOffer
from app.chat.third_party import speaker_first_name
from app.chat.understanding import INTENT_LABELS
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
        if offer != memory.upload_offer:  # same offer: keep counting failed tries
            memory = replace(memory, upload_offer=offer, upload_failures=())
    elif memory.upload_offer and memory.upload_offer.ref != memory.ref:
        memory = replace(memory, upload_offer=None, upload_failures=())
    return result if memory is result.memory else replace(result, memory=memory)


def open_offer(memory: SessionMemory) -> UploadOffer | None:
    """The offer, only while it still belongs to the case this chat is verified for."""
    offer = memory.upload_offer
    return offer if offer and offer.ref == memory.ref else None


def customer_line(file_count: int) -> str:
    """What the upload looks like in the chat history (no file names, no contents)."""
    return f"[Uploaded {file_count} file{'s' if file_count != 1 else ''}]"


def after_upload(
    memory: SessionMemory,
    offer: UploadOffer,
    outcome: UploadOutcome,
    application: Application | None,
) -> PolicyResult:
    turn = Turn(UPLOADED, memory)
    button = (_button(offer),)
    facts = {"ref": offer.ref, "document": DOCUMENT_LABELS[offer.document]}
    match outcome:
        case Received():
            return _received(turn, offer, outcome, application, facts)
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


def _button(offer: UploadOffer) -> RequestUploadAction:
    page = "back" if offer.is_back_page else None
    return RequestUploadAction(ref=offer.ref, document=offer.document, page=page)


def _received(
    turn: Turn,
    offer: UploadOffer,
    outcome: Received,
    application: Application | None,
    facts: dict[str, str],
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
    back_offer = replace(offer, is_back_page=True) if wants_back else None
    done = replace(
        memory, upload_offer=back_offer, upload_failures=(), documents_received=received
    )
    first_name = speaker_first_name(done)
    whose = _whose(done, application)
    if offer.is_back_page:
        reply = templates.back_page_received(first_name, whose, outcome.document)
    else:
        reply = templates.upload_received(
            first_name, whose, outcome.document, outcome.file_count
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
    return replace(result, reply=f"{problem} {result.reply}")
