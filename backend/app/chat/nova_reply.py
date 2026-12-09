"""Ask Nova Pro to word the decided reply warmly, keeping only replies that keep the facts.

Python has already decided what happens and written a template draft. Nova only rewords
that draft. If Nova fails, is slow, or changes a fact, the customer gets the draft.
"""

import logging
from dataclasses import dataclass, replace

from app.chat.nova_understanding import conversation_messages
from app.chat.policy_result import PolicyResult
from app.chat.prompts import REPLY_PROMPT
from app.chat.reply_check import is_grounded
from app.chat.reply_style import tidy_style
from app.chat.session_store import ChatTurn
from app.chat.third_party import speaker_first_name
from app.integrations.bedrock import BedrockModels
from app.observability.ai_metrics import ai_failure, ai_fallback

logger = logging.getLogger(__name__)

REPLY_MAX_TOKENS = 300
REPLY_TEMPERATURE = 0.5
# Footers that must reach the customer word for word (FAQ source line).
FIXED_FOOTER = "\n\nSource: "
# Replies Nova must never reword: the bilingual language handoff stays exact.
# The last tries to understand and the polite goodbye are sent as written: the topic
# buttons must match the question, and live Nova turned the goodbye into another question.
FIXED_REASONS = frozenset(
    {"unsupported-language", "rephrase", "pick-a-topic", "chat-closed"}
)
# When Nova had to add its own claims, the FAQ probably doesn't answer the question.
NOT_SURE = (
    "If that doesn't quite answer your question, our team can help with the rest."
)
# Small talk and option questions are already warm, and their chips must match the text.
# Enquiry questions stay exact: live Nova turned "what's your email?" into a claim that
# the enquiry was already open.
FIXED_OUTCOMES = frozenset(
    {
        "sensitive_number",
        "contact_email",
        "small_talk",
        "introduction",
        "clarify",
        "confirm_slot_change",
        "enquiry_questions",
        "enquiry_email",
        "person_details",
        # "How does this work?": the explanation must reach the customer as written.
        "new_enquiry_explained",
        "walk_in_upload_offer",
        "ask_for_surname",
        "ask_for_other",
        # Document replies sit beside upload buttons and must be exact: live Nova
        # invented a missing passport, a received passport and upload links.
        "missing_documents",
        "upload_offer",
        "ask_document",
        "upload_declined",
    }
)


def _first_name(name: str | None) -> str | None:
    parts = name.split(maxsplit=1) if name else ()
    return parts[0].title() if parts else None


def _mood(result: PolicyResult) -> str:
    moods = [
        mood
        for mood, flag in (
            ("frustrated", result.understood.frustrated),
            ("urgent", result.understood.urgent),
        )
        if flag
    ]
    return ", ".join(moods) or "calm"


def _brief(result: PolicyResult, draft: str) -> str:
    lines = [f"Decision: {result.outcome}"]
    first = speaker_first_name(result.memory)
    lines.append(f"Customer first name: {first or 'unknown'}")
    lines.append(f"Customer mood: {_mood(result)}")
    lines.extend(f"Fact {key}: {value}" for key, value in result.facts.items())
    lines.append(f"DRAFT REPLY:\n{draft}")
    return "\n".join(lines)


def _split_footer(reply: str) -> tuple[str, str]:
    """Separate the FAQ source line, which stays word for word, from the text Nova words.

    Anything after the source line (such as a Front desk offer) is reworded with the
    answer, so the source line ends the reply and nothing is asked twice."""
    body, separator, rest = reply.partition(FIXED_FOOTER)
    if not separator:
        return reply, ""
    source, _, after = rest.partition("\n\n")
    draft = f"{body}\n\n{after}" if after else body
    return draft, f"{FIXED_FOOTER}{source}"


def _last_reply(history: tuple[ChatTurn, ...]) -> str:
    return next((t.text for t in reversed(history) if t.role == "assistant"), "")


def _rejection(
    stop_reason: str | None,
    text: str,
    footer: str,
    result: PolicyResult,
    already_said: str,
) -> str | None:
    """Why Nova's wording can't be used, or None when it can."""
    if stop_reason != "end_turn":
        return "cut_off"  # e.g. max_tokens: a half sentence must not reach the customer
    # Check what the customer will see: Nova's words plus the fixed footer.
    if not is_grounded(
        text + footer, result.reply, result.facts, result.outcome, already_said
    ):
        return "fact_check"
    return None


def is_fixed(result: PolicyResult) -> bool:
    return (
        result.outcome in FIXED_OUTCOMES or result.facts.get("reason") in FIXED_REASONS
    )


@dataclass(frozen=True)
class NovaResponder:
    models: BedrockModels
    history_messages: int = 6

    def phrase(
        self, result: PolicyResult, history: tuple[ChatTurn, ...], message: str
    ) -> PolicyResult:
        """Return the result with Nova's wording, or the draft marked as a fallback."""
        if is_fixed(result):
            return result
        draft, footer = _split_footer(result.reply)
        try:
            reply = self.models.converse(
                conversation_messages(
                    message, history, self.history_messages, prefix=""
                ),
                system=f"{REPLY_PROMPT}\n\n{_brief(result, draft)}",
                max_tokens=REPLY_MAX_TOKENS,
                temperature=REPLY_TEMPERATURE,
                feature="chat-reply",
            )
            text = tidy_style(reply.text.strip(), result.facts)
            reason = _rejection(
                reply.stop_reason, text, footer, result, _last_reply(history)
            )
            if reason is not None:
                ai_failure("chat-reply", "bad_answer")
        except Exception as exc:  # noqa: BLE001 - any Nova failure falls back to the draft
            reason = type(exc).__name__
        if reason is not None:
            ai_fallback("chat-reply")
            logger.warning(
                "chat reply fallback reason=%s outcome=%s", reason, result.outcome
            )
            if reason == "fact_check" and result.outcome == "faq_answer":
                return replace(
                    result,
                    reply=f"{draft}\n\n{NOT_SURE}{footer}",
                    reply_fallback=True,
                )
            return replace(result, reply_fallback=True)
        return replace(
            result,
            reply=text + footer,
            reply_source="nova",
            reply_model=reply.model_id,
            reply_latency_ms=reply.latency_ms,
        )
