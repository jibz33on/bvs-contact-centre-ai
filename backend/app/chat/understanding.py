"""Read intent, input details and signals using the browser bot's regex rules."""

import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from botocore.exceptions import ConnectTimeoutError, ReadTimeoutError

from app.chat.document_request import wants_to_send
from app.chat.edge_cases import EMAIL, NEW_ENQUIRY_LABEL, REF, is_new_enquiry
from app.knowledge.faq import match_faq
from app.observability.ai_metrics import ai_fallback

if TYPE_CHECKING:
    from app.chat.nova_understanding import NovaUnderstander
    from app.chat.session_store import ChatTurn

logger = logging.getLogger(__name__)

Intent = Literal[
    "greeting",
    "closing",
    "small-talk",
    "new-enquiry",
    "status",
    "missing-documents",
    "upload",
    "reschedule",
    "faq",
    "complaint",
    "human",
    "details",
    "unsupported-language",
    "unknown",
    "off-topic",
    "nonsense",
    "abusive",
]
INTENT_LABELS: dict[Intent, str] = {
    "greeting": "Greeting",
    "closing": "Thanks or goodbye",
    "small-talk": "Small talk",
    "new-enquiry": NEW_ENQUIRY_LABEL,
    "status": "Application status",
    "missing-documents": "Missing documents",
    "upload": "Sending a document",
    "reschedule": "Rescheduling",
    "faq": "General question",
    "complaint": "Complaint",
    "human": "Wants a person",
    "details": "Customer details",
    "unsupported-language": "Arabic (not supported yet)",
    "unknown": "Not understood",
    "off-topic": "Outside BVS services",
    "nonsense": "Not understood",
    "abusive": "No request identified",
}

EARLY_PATTERNS: tuple[tuple[Intent, re.Pattern[str]], ...] = (
    (
        "human",
        re.compile(r"\b(person|human|real agent|speak to|talk to|someone)\b", re.ASCII),
    ),
    (
        "complaint",
        re.compile(
            r"\b(late|delay(ed)?|unacceptable|angry|worst|complain(t)?|terrible|ridiculous|still not|too long|(?:taking|takes|took) (?:so|this) long|weeks)\b",
            re.ASCII,
        ),
    ),
    (
        "reschedule",
        re.compile(
            r"\b(reschedul\w*|appointment|another slot|move (?:my|it|the)|an earlier (?:slot|date|time|one)|change (the )?(date|time))\b",
            re.ASCII,
        ),
    ),
)
CASE_PATTERNS: tuple[tuple[Intent, re.Pattern[str]], ...] = (
    (
        "missing-documents",
        re.compile(
            r"\b(missing|which documents?|upload|what (else )?do you need)\b", re.ASCII
        ),
    ),
    (
        "status",
        re.compile(
            r"\b(status|where is|approved|ready|progress|any news|update on)\b",
            re.ASCII,
        ),
    ),
)
GREETING = re.compile(r"^(hi|hello|hey|good (morning|afternoon|evening))\b", re.ASCII)
# The whole message is only thanks and/or goodbye; "thanks, what about fees?" is not.
_CLOSING_WORD = (
    r"(?:ok(?:ay)?|great|perfect|cool|brilliant|awesome|lovely|thanks?(?: you)?"
    r"(?: (?:so|very) much| a lot| again)?|thx|ty|cheers|bye|goodbye|good bye|see you"
    r"|that'?s (?:all|it)|have a (?:good|nice|great) (?:day|one))"
)
CLOSING = re.compile(
    rf"^{_CLOSING_WORD}(?:[\s,.!]+{_CLOSING_WORD})*[\s,.!]*$", re.ASCII
)
CLOSING_REQUIRED = re.compile(r"thank|thx|\bty\b|cheers|bye|see you|have a", re.ASCII)
# "I'll get back to you when I have the new passport": a goodbye for now, not a request.
COMING_BACK = re.compile(
    r"\b(?:i'?ll|i will|i'?m going to|let me)\b"
    r"(?:(?!\b(?:can|could|should|do|does|how|what|why)\b)[^?])*?"
    r"(?:\bget back to you\b|\bcome back\b|\blater\b|\b(?:when|once) i (?:get|have)\b)",
    re.ASCII,
)
_SOON = (
    r"(today|tonight|tomorrow|this week|next week|"
    r"(mon|tues|wednes|thurs|fri|satur|sun)day|in (\d+|two|three|a few) days)"
)
# "Travel" alone is not urgent ("what do I need for a travel visa?"); travel with a
# date close by is ("I'm travelling next week", "next week I travel").
URGENT = re.compile(
    r"\b(fly|flight|tomorrow|urgent|asap|saturday|in (2|two) days)\b"
    rf"|\btravel\w*\b(\W+\w+){{0,4}}?\W+{_SOON}\b"
    rf"|\b{_SOON}(\W+\w+){{0,4}}?\W+travel\w*\b",
    re.ASCII,
)
FRUSTRATED = re.compile(r"unacceptable|angry|worst|terrible|ridiculous|still not|!")
ARABIC = re.compile(r"[\u0600-\u06ff]")
NAME = (
    re.compile(r"(?:my name is|i am|i'm|this is)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)+)"),
    re.compile(r"^([A-Z][a-z]+\s[A-Z][a-z]+)\s*[,.]"),
)
FAQ_PRIORITY_SCORE = 2
BASE_CONFIDENCE = 0.78
EVIDENCE_WEIGHT = 0.06
REF_WEIGHT = 0.03
MAX_CONFIDENCE = 0.97


# --- Small talk: "I am going good" answers how they are; it is not a request. ---
SMALL_TALK_WORD = re.compile(r"[a-z']+")
# fmt: off
SMALL_TALK_VOCABULARY = frozenset({
    "hi", "hello", "hey", "i", "i'm", "im", "am", "all", "doing", "going", "feeling",
    "pretty", "very", "really", "so", "quite", "just", "also", "too", "good", "great",
    "fine", "well", "ok", "okay", "alright", "not", "bad", "thanks", "thank", "you",
    "and", "how", "are", "about", "yourself", "u", "it's", "its", "is", "it", "nice",
    "to", "meet", "wonderful", "fantastic", "amazing", "excellent", "awesome", "lovely",
    "kind", "helpful", "the", "day", "today", "been", "what's", "whats", "up", "hows",
    "how's", "things", "your", "you're", "youre", "much", "tired", "stressed", "meh",
    "a", "bit", "thx", "cheers", "with", "me",
})
POSITIVE = frozenset({
    "good", "great", "fine", "well", "alright", "wonderful", "fantastic", "amazing",
    "excellent", "awesome", "lovely",
})
# fmt: on
COMPLIMENT_WORDS = frozenset({"helpful", "kind", "lovely", "amazing", "awesome"})
LOW_WORDS = frozenset({"tired", "stressed", "meh"})
ASKS_HOW = re.compile(
    r"how (?:are|r) (?:you|u)|how'?s it going|how are things|how about you|and you"
    r"|what'?s up|how'?s your day|how is your day|you\?$"
)
NICE_TO_MEET = re.compile(r"nice to meet")


def small_talk_words(text: str) -> list[str]:
    return SMALL_TALK_WORD.findall(text.lower().replace("’", "'"))


def is_low_mood(words: list[str]) -> bool:
    if LOW_WORDS.intersection(words):
        return True
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else ""
        if word == "not" and following in POSITIVE:
            return True
        if word == "bad" and (index == 0 or words[index - 1] != "not"):
            return True
    return False


def is_small_talk(text: str) -> bool:
    words = small_talk_words(text)
    if not words or not set(words) <= SMALL_TALK_VOCABULARY:
        return False
    lowered = " ".join(words)
    return bool(
        ASKS_HOW.search(text.lower().strip())
        or NICE_TO_MEET.search(lowered)
        or POSITIVE.intersection(words)
        or COMPLIMENT_WORDS.intersection(words)
        or "not bad" in lowered
        or is_low_mood(words)
    )


@dataclass(frozen=True)
class Understanding:
    intent: Intent
    confidence: float | None = None
    ref: str | None = None
    name: str | None = None
    urgent: bool = False
    frustrated: bool = False
    source: Literal["nova", "rules"] = "rules"
    answer: Literal["yes", "no"] | None = None


def _pattern_intent(
    text: str, patterns: tuple[tuple[Intent, re.Pattern[str]], ...]
) -> tuple[Intent, int] | None:
    for intent, pattern in patterns:
        count = len(pattern.findall(text))
        if count:
            return intent, count
    return None


def _pick_intent(text: str, has_ref: bool) -> tuple[Intent, int]:
    early = _pattern_intent(text, EARLY_PATTERNS)
    if early:
        return early
    if wants_to_send(text):
        return "upload", 2
    faq = match_faq(text)
    # A strong general FAQ match beats a generic case question without a reference.
    if faq and faq.score >= FAQ_PRIORITY_SCORE and not has_ref:
        return "faq", faq.score
    case = _pattern_intent(text, CASE_PATTERNS)
    if case:
        return case
    if faq:
        return "faq", faq.score
    if has_ref:
        return "details", 1
    if GREETING.search(text):
        return "greeting", 2
    return "unknown", 0


def is_closing(text: str) -> bool:
    """Only thanks and/or goodbye, with nothing else asked ("ok" alone isn't closing)."""
    text = text.strip().lower()
    return bool(CLOSING.fullmatch(text) and CLOSING_REQUIRED.search(text))


def is_coming_back_later(text: str) -> bool:
    """The customer will return later; nothing is asked now (no question mark)."""
    text = text.strip().lower()
    return "?" not in text and bool(COMING_BACK.search(text))


def understand_with_rules(message: str) -> Understanding:
    text = message.lower()
    ref_match = REF.search(message)
    ref = f"BVS-{ref_match[1]}" if ref_match else None
    name = next(
        (match[1] for pattern in NAME if (match := pattern.search(message))), None
    )
    if is_closing(text) or is_coming_back_later(text):
        return Understanding("closing", MAX_CONFIDENCE, ref, name)
    if is_small_talk(text):
        return Understanding("small-talk", MAX_CONFIDENCE)
    is_urgent = bool(URGENT.search(text))
    is_frustrated = bool(FRUSTRATED.search(text))
    if ARABIC.search(message):
        return Understanding(
            "unsupported-language", None, ref, name, is_urgent, is_frustrated
        )
    if is_new_enquiry(message):
        return Understanding("new-enquiry", None, ref, name, is_urgent, is_frustrated)
    intent, evidence = _pick_intent(text, ref is not None)
    confidence = None
    if intent != "unknown":
        confidence = min(
            MAX_CONFIDENCE,
            BASE_CONFIDENCE + EVIDENCE_WEIGHT * evidence + (REF_WEIGHT if ref else 0),
        )
    return Understanding(intent, confidence, ref, name, is_urgent, is_frustrated)


def understand(
    message: str, history: tuple["ChatTurn", ...], nova: "NovaUnderstander | None"
) -> Understanding:
    """A model outage or invalid label must never prevent a chat reply."""
    if (
        is_closing(message)
        or is_coming_back_later(message)
        or is_small_talk(message)
        or EMAIL.search(message)
    ):
        # Nothing for a model to add, and an email address stays out of the model call.
        return understand_with_rules(message)
    if nova is not None:
        try:
            return nova.classify(message, history)
        except Exception as exc:  # noqa: BLE001 - every model failure must use rules
            if isinstance(exc, (TimeoutError, ReadTimeoutError, ConnectTimeoutError)):
                reason = "timeout"
            elif isinstance(exc, (ValueError, KeyError, TypeError)):
                reason = "invalid_output"
            else:
                reason = "unavailable"
            # Exception messages can contain prompts or model output. Log only the code.
            logger.warning("chat understanding fallback reason=%s", reason)
            ai_fallback("chat-understanding")
    return understand_with_rules(message)
