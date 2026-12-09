"""Immutable turn and result types shared by the chat decision modules."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from app.chat.schemas import ChatAction, Chip, Understood
from app.chat.session_store import SessionMemory

Outcome = Literal[
    "greeting",
    "closing",
    "come_back_later",
    "ask_for_name",
    "ask_for_surname",
    "ask_for_other",
    "ask_for_reference",
    "application_lookup",
    "small_talk",
    "introduction",
    "clarify",
    "enquiry_questions",
    "enquiry_email",
    "confirm_slot_change",
    "slot_change_declined",
    "status_answer",
    "missing_documents",
    "upload_offer",
    "upload_declined",
    "upload_received",
    "passport_good",
    "passport_review",
    "passport_expiring",
    "passport_retry",
    "passport_back_page",
    "upload_rejected",
    "ask_document",
    "offer_slots",
    "slot_booked",
    "faq_answer",
    "faq_not_found",
    "escalated",
    "already_escalated",
    "ref_not_found",
    "name_mismatch",
    "not_understood",
    "nonsense",
    "abuse_boundary",
    "off_topic",
    "malformed_reference",
    "sensitive_number",
    "new_enquiry",
    "new_enquiry_explained",
    "walk_in_upload_offer",
    "new_enquiry_declined",
    "contact_email",
    "person_details",
]


@dataclass(frozen=True)
class PolicyResult:
    reply: str
    understood: Understood
    memory: SessionMemory
    chips: tuple[Chip, ...]
    actions: tuple[ChatAction, ...]
    outcome: Outcome
    facts: Mapping[str, str]
    # A last sentence sent exactly as written, after any AI wording (e.g. how a person
    # will contact the customer about their ticket).
    footer: str = ""
    # A first sentence sent exactly as written, before any AI wording (e.g. noting the
    # details belong to someone other than the person who introduced themselves).
    header: str = ""
    understood_by: Literal["nova", "rules"] = "rules"
    # How the wording was produced (Stage 4). The decision and facts never change.
    reply_source: Literal["nova", "template"] = "template"
    reply_model: str | None = None
    reply_latency_ms: int = 0
    reply_fallback: bool = False
    # Internal delivery destination, never included in model facts or API responses.
    acknowledgement_email: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Turn:
    understood: Understood
    memory: SessionMemory

    def answer(
        self,
        outcome: Outcome,
        reply: str,
        facts: Mapping[str, str],
        chips: tuple[Chip, ...] = (),
        actions: tuple[ChatAction, ...] = (),
    ) -> PolicyResult:
        return PolicyResult(
            reply,
            self.understood,
            self.memory,
            chips,
            actions,
            outcome,
            MappingProxyType(dict(facts)),
        )
