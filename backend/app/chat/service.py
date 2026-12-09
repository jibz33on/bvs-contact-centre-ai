"""Process one chat turn, preserving the session, retry response and bounded history."""

import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.cases.application import Application
from app.cases.applications import ApplicationRepository, InMemoryApplicationRepository
from app.chat import edge_cases, upload_turn
from app.chat.fast_replies import fast_reply
from app.chat.identity import forgive_reference
from app.chat.nova_reply import NovaResponder
from app.chat.nova_understanding import NovaUnderstander
from app.chat.policy import PolicyResult, continue_application_lookup, decide
from app.chat.schemas import (
    ChatRequest,
    ChatResponse,
    ContactEmailAction,
    EscalateAction,
    MemoryOut,
    ReplyMeta,
)
from app.chat.session_store import ChatSession, ChatTurn, SessionStore, UploadOffer
from app.chat.triage import REPLY_HOURS
from app.chat.understanding import understand, understand_with_rules
from app.documents.passport_check import PassportChecker
from app.documents.passport_rules import Verdict
from app.documents.service import DocumentIntake, Received, UploadOutcome
from app.documents.upload_gate import IncomingFile
from app.integrations.acknowledgement import Acknowledgement, AcknowledgementSender
from app.staff.requests import RequestLog, RequestRecord, topic_for
from app.tickets.repository import (
    InMemoryTicketRepository,
    Ticket,
    TicketDraft,
    TicketRepository,
    masked,
)

logger = logging.getLogger(__name__)

LOCK_STRIPES = 64
EMAIL_MARKER = "[email shared]"
CHECK_FAILED_NOTE = (
    "Automatic passport check failed — please check the passport by hand"
)


class StripedLocks:
    """A fixed pool of locks; a key always maps to the same one. Memory stays constant however
    many sessions there are, at the cost of two sessions occasionally sharing a lock."""

    def __init__(self, stripes: int = LOCK_STRIPES) -> None:
        self._locks = tuple(threading.Lock() for _ in range(stripes))

    def lock_for(self, key: str) -> threading.Lock:
        return self._locks[hash(key) % len(self._locks)]


class ChatService:
    def __init__(
        self,
        store: SessionStore,
        history_turns: int,
        new_id: Callable[[], UUID] = uuid4,
        *,
        repository: ApplicationRepository | None = None,
        nova: NovaUnderstander | None = None,
        responder: NovaResponder | None = None,
        acknowledgement: AcknowledgementSender | None = None,
        tickets: TicketRepository | None = None,
        requests: RequestLog | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._requests = requests
        self._clock = clock
        self._tickets = tickets if tickets is not None else InMemoryTicketRepository()
        self._acknowledgement = acknowledgement
        self._store = store
        self._nova = nova
        self._responder = responder
        self._repository = (
            repository if repository is not None else InMemoryApplicationRepository()
        )
        # One turn = a customer message + the reply, so keep twice as many messages.
        self._max_messages = history_turns * 2
        self._new_id = new_id
        self._locks = StripedLocks()

    def handle(self, request: ChatRequest) -> ChatResponse:
        started_at = datetime.now(UTC)
        started = self._clock()  # before the lock: waiting is part of the reply time
        if request.session_id is None:
            return self._handle(request, started, started_at)
        # One message at a time per session, so a double-submit or two quick messages can't
        # lose or duplicate a turn. Other sessions are not blocked.
        with self._locks.lock_for(str(request.session_id)):
            return self._handle(request, started, started_at)

    def _handle(
        self, request: ChatRequest, started: float, started_at: datetime
    ) -> ChatResponse:
        message_id = str(request.client_message_id)
        existing = (
            self._store.get(str(request.session_id)) if request.session_id else None
        )
        if (
            existing
            and existing.last_message_id == message_id
            and existing.last_response
        ):
            return existing.last_response  # a retry: same reply, no new turn

        session = existing or ChatSession(id=str(self._new_id()))
        is_new = existing is None
        message = edge_cases.redact_sensitive_numbers(request.message)
        if message != request.message:
            result = self._redacted_reply(session, message)
        else:
            result = self._reply(session, message)
        result, ticket = self._persist_ticket(session, result, message)
        result = upload_turn.remember_offer(result)
        response = _response(session.id, result, is_new)
        session = self._log_request(session, result, ticket, started, started_at)
        self._save_turn(session, message, message_id, response, result, ticket)
        logger.info(
            "chat turn",
            extra={
                "fields": {
                    "intent": result.understood.intent,
                    "outcome": result.outcome,
                    "source": response.meta.source,
                    "reply_fallback": response.meta.fallback,
                    "new_session": is_new,
                    "message_chars": len(request.message),
                }
            },
        )
        return response

    @property
    def applications(self) -> ApplicationRepository:
        return self._repository

    def handle_upload(
        self,
        session_id: str,
        files: Sequence[IncomingFile],
        intake: DocumentIntake,
        checker: PassportChecker | None = None,
    ) -> ChatResponse | None:
        """A file sent from the chat's upload button. None when this chat has no open
        upload offer: like a receptionist, only an expected document is taken."""
        started_at = datetime.now(UTC)
        started = self._clock()
        with self._locks.lock_for(session_id):
            session = self._store.get(session_id)
            offer = upload_turn.open_offer(session.memory) if session else None
            if session is None or offer is None:
                return None
            if offer.walk_in_name:
                outcome = intake.receive(
                    None, offer.document, files, uploader_name=offer.walk_in_name
                )
                application = None
            else:
                outcome = intake.receive(offer.ref, offer.document, files)
                application = self._repository.find(offer.ref)
            verdict = _check_passport(checker, offer, outcome, application)
            result = upload_turn.after_upload(
                session.memory, offer, outcome, application, verdict
            )
            message = upload_turn.customer_line(len(files))
            result, ticket = self._persist_ticket(session, result, message)
            response = _response(session.id, result, is_new=False)
            if isinstance(outcome, Received):
                response = response.model_copy(
                    update={"document_id": outcome.upload_id}
                )
                self._link_upload(session, intake, offer, outcome, ticket, verdict)
            session = self._log_request(session, result, ticket, started, started_at)
            message_id = f"upload-{self._new_id()}"
            self._save_turn(session, message, message_id, response, result, ticket)
            logger.info(
                "chat upload turn",
                extra={"fields": {"outcome": result.outcome, "files": len(files)}},
            )
            return response

    def _link_upload(
        self,
        session: ChatSession,
        intake: DocumentIntake,
        offer: UploadOffer,
        outcome: Received,
        ticket: Ticket | None,
        verdict: Verdict | None,
    ) -> None:
        """Every upload in a chat with a ticket shows on that ticket. When our check
        failed and the ticket was already open, a note tells staff to check by hand."""
        linked = ticket
        if linked is None and session.ticket_number:
            linked = self._tickets.get(session.ticket_number)
        if linked is None:
            return
        intake.link_ticket(_upload_ids(offer, outcome), linked.id)
        if ticket is None and verdict is not None and verdict.outcome == "not_checked":
            self._tickets.add_event(linked.number, CHECK_FAILED_NOTE)

    def _log_request(
        self,
        session: ChatSession,
        result: PolicyResult,
        ticket: Ticket | None,
        started: float,
        started_at: datetime,
    ) -> ChatSession:
        """Save the chat for the dashboard the first time it asks for something real.
        Never breaks the reply: a failed save is logged and tried on the next turn."""
        if self._requests is None or session.request_logged:
            return session
        topic = topic_for(result, has_ticket=ticket is not None)
        if topic is None:
            return session
        elapsed_ms = max(0, round((self._clock() - started) * 1000))
        record = RequestRecord(session.id, topic, elapsed_ms, started_at)
        try:
            self._requests.record(record)
        except Exception:  # noqa: BLE001 - the dashboard never blocks a chat reply
            logger.warning("chat request not recorded reason=unavailable")
            return session
        return replace(session, request_logged=True)

    def _save_turn(
        self,
        session: ChatSession,
        message: str,
        message_id: str,
        response: ChatResponse,
        result: PolicyResult,
        ticket: Ticket | None,
    ) -> None:

        # An email reaches the enquiry action only; history (sent to Nova) keeps a marker.
        turns = (
            *session.turns,
            ChatTurn("customer", edge_cases.EMAIL.sub(EMAIL_MARKER, message)),
            ChatTurn("assistant", response.reply),
        )
        self._store.save(
            replace(
                session,
                turns=turns[-self._max_messages :],
                memory=result.memory,
                last_message_id=message_id,
                last_response=response,
                ticket_number=ticket.number if ticket else session.ticket_number,
                acknowledgement_submitted=session.acknowledgement_submitted
                or bool(ticket and ticket.ack_requested),
            )
        )

        if (
            ticket is not None
            and ticket.ack_requested
            and self._acknowledgement is not None
        ):
            name = (
                "there"
                if ticket.customer == "Website visitor"
                else ticket.customer or "there"
            )
            email = ticket.contact_email
            if email is None:
                return
            message = Acknowledgement(
                email=email,
                first_name=name.split()[0],
                topic=ticket.category,
                team=ticket.team,
                reply_time=f"{REPLY_HOURS[ticket.priority]} hours",
                ticket_number=ticket.number,
            )
            try:
                self._acknowledgement.submit(message)
            except Exception:  # noqa: BLE001 - delivery cannot break a committed reply
                logger.warning("acknowledgement delivery failed reason=sender")

    def _persist_ticket(
        self, session: ChatSession, result: PolicyResult, message: str
    ) -> tuple[PolicyResult, Ticket | None]:
        ticket = None
        actions = list(result.actions)
        try:
            for index, action in enumerate(actions):
                if isinstance(action, EscalateAction):
                    email = result.acknowledgement_email or action.contact_email
                    valid_email = bool(email and edge_cases.EMAIL.fullmatch(email))
                    conversation = [
                        {
                            "from": "customer" if turn.role == "customer" else "ai",
                            "text": masked(turn.text),
                        }
                        for turn in session.turns
                    ]
                    conversation.extend(
                        [
                            {"from": "customer", "text": masked(message)},
                            {"from": "ai", "text": masked(result.reply)},
                        ]
                    )
                    ticket = self._tickets.save(
                        TicketDraft(
                            session_id=session.id,
                            action=action,
                            customer=result.memory.name
                            or result.memory.introduced_as
                            or "Website visitor",
                            application_ref=result.memory.ref,
                            contact_email=email if valid_email else None,
                            conversation=conversation,
                            send_ack=self._acknowledgement is not None
                            and valid_email
                            and not session.acknowledgement_submitted,
                        )
                    )
                    # The saved ticket wins (e.g. an urgent ticket keeps its route).
                    actions[index] = action.model_copy(
                        update={
                            "reason": ticket.reason,
                            "category": ticket.category,
                            "priority": ticket.priority,
                            "team": ticket.team,
                            "rule": ticket.rule,
                            "why": ticket.why,
                            "next_action": ticket.next_action,
                            "ticket_number": ticket.number,
                            "created_at": ticket.created_at.isoformat(),
                            "due_at": ticket.due_at.isoformat()
                            if ticket.due_at
                            else None,
                        }
                    )
                elif isinstance(action, ContactEmailAction) and session.ticket_number:
                    ticket = self._tickets.set_contact(
                        session.ticket_number,
                        action.email,
                        send_ack=self._acknowledgement is not None
                        and not session.acknowledgement_submitted,
                    )
        except Exception:  # noqa: BLE001 - no names, addresses or query parameters in logs
            logger.warning("ticket persistence failed reason=unavailable")
            memory = replace(
                result.memory,
                escalation=session.memory.escalation,
                awaiting_contact_email=session.memory.awaiting_contact_email,
                enquiry=session.memory.enquiry,
                application_lookup=session.memory.application_lookup,
                no_reference=session.memory.no_reference,
            )
            return replace(
                result,
                memory=memory,
                actions=(),
                footer="",
                reply="I couldn't save your request just now. Please try again shortly. I can still help with general questions.",
            ), None
        return replace(result, actions=tuple(actions)), ticket

    def _redacted_reply(self, session: ChatSession, message: str) -> PolicyResult:
        # Keep the marker in history, but don't treat it as customer intent or a name.
        remaining = message.replace(edge_cases.REDACTED, " ")
        normal = (
            self._reply(session, remaining, model_message=message)
            if any(character.isalnum() for character in remaining)
            else None
        )
        return edge_cases.sensitive_number_reply(session.memory, normal)

    def _reply(
        self, session: ChatSession, message: str, *, model_message: str | None = None
    ) -> PolicyResult:
        memory = session.memory
        message = forgive_reference(message, memory)
        if memory.application_lookup:
            rules = understand_with_rules(message)
            lookup_reply = continue_application_lookup(
                message, rules, memory, self._repository
            )
            if lookup_reply is not None:
                return lookup_reply
            if rules.ref or edge_cases.has_malformed_reference(message):
                memory = replace(memory, application_lookup=None)
        model_message = (
            forgive_reference(model_message, session.memory) if model_message else None
        )
        # An answer to "what's your name and email?" never goes to Nova.
        intake = memory.person_intake
        is_contact_answer = intake is not None and intake.asking == "contact"
        reading = (
            understand(model_message or message, session.turns, self._nova)
            if self._nova is not None and not is_contact_answer
            else understand_with_rules(message)
        )
        result = replace(
            decide(message, reading, memory, self._repository),
            understood_by=reading.source,
        )
        if self._responder is None or result.outcome == "application_lookup":
            return result
        quick = fast_reply(result, session.id, len(session.turns) // 2)
        if quick is not None:
            return quick
        return self._responder.phrase(result, session.turns, model_message or message)


def _with_fixed_lines(result: PolicyResult) -> str:
    """The reply with its exact first and last sentences, which Nova never rewords."""
    reply = f"{result.header} {result.reply}" if result.header else result.reply
    return f"{reply}\n\n{result.footer}" if result.footer else reply


def _response(session_id: str, result: PolicyResult, is_new: bool) -> ChatResponse:
    memory = result.memory
    return ChatResponse(
        session_id=UUID(session_id),
        reply=_with_fixed_lines(result),
        understood=result.understood,
        memory=MemoryOut(
            name=memory.name,
            ref=memory.ref,
            pending=memory.pending,
            offered_slots=memory.offered_slots,
        ),
        chips=result.chips,
        actions=result.actions,
        meta=ReplyMeta(
            source=result.reply_source,
            understood_by=result.understood_by,
            model_id=result.reply_model,
            fallback=result.reply_fallback,
            latency_ms=result.reply_latency_ms,
            new_session=is_new,
        ),
    )


def _upload_ids(offer: UploadOffer, outcome: Received) -> tuple[UUID, ...]:
    """The rows of this upload: the new one, and the front page it completes."""
    front = UUID(offer.front.upload_id) if offer.front else None
    return tuple(i for i in (outcome.upload_id, front) if i is not None)


def _check_passport(
    checker: PassportChecker | None,
    offer: UploadOffer,
    outcome: UploadOutcome,
    application: Application | None,
) -> Verdict | None:
    """Read and decide a saved passport straight away; None when there's nothing to
    check (other documents, a failed upload, or checking switched off)."""
    if checker is None or offer.document != "passport":
        return None
    if not isinstance(outcome, Received):
        return None
    front = (offer.front.upload_id, offer.front.keys) if offer.front else None
    can_ask = outcome.is_single_image and not offer.is_back_page
    if offer.walk_in_name:
        return checker.check_walk_in(offer.walk_in_name, outcome, front, can_ask)
    if application is None:
        return None
    return checker.check(application, outcome, front, can_ask_back_page=can_ask)
