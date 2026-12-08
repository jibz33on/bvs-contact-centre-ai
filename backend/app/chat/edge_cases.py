"""BVS chat edge cases.

| Case | Example | What the bot does | Test |
| --- | --- | --- | --- |
| No reference | I don't have my reference | Ask easy questions and an email, then open a Front desk enquiry; case details stay locked (enquiry.py) | test_the_live_transcript_now_reaches_an_enquiry_without_a_dead_end |
| First name only | Aisha | Ask for a full name again (identity.py) | test_first_name_only_reasks_for_full_name |
| Wrong name or unknown reference | Omar with Aisha's reference, or BVS-99999 | Give both the same reply and offer an enquiry (identity.py) | test_unknown_reference_and_mismatch_get_the_same_reply |
| Reference typo | BVS-1023 | Explain the format kindly and keep the name (even in the same message) and pending request | test_a_name_beside_a_mistyped_reference_is_kept |
| Bare number | 10234 after the reference prompt | Read it as BVS-10234 (identity.py) | test_a_bare_five_digit_reference_counts_once_a_reference_is_expected |
| Nonsense | asdf | Give an example, then starter chips, then close politely after 3 in a row; never a ticket | test_repeated_nonsense_never_escalates_and_closes_politely |
| Unclear real words | I have no clue what you mean | Three easier tries (menu, examples, topics to tap), then a Low Front desk ticket | test_three_unclear_messages_get_three_easier_tries_before_a_person |
| Insult alone | You are a fucking idiot! | Set a boundary without creating a ticket | test_a_pure_insult_gets_a_boundary_but_an_angry_complaint_is_handled |
| Angry complaint | Fuck, my visa is late! | Apply the usual verified-case triage (triage.py) | test_a_pure_insult_gets_a_boundary_but_an_angry_complaint_is_handled |
| Arabic | أريد أن أعرف حالة طلبي | Hand off to an Arabic-speaking agent (understanding.py, triage.py) | test_arabic_is_handed_to_an_arabic_speaking_agent |
| Lowercase names | aisha  khan | Match despite case or spacing (identity.py) | test_lowercase_full_name_is_accepted |
| Name next to reference | rahul menon, BVS-10198. can I reschedule? | Check the pair even when a request is attached (identity.py) | test_name_beside_reference_in_a_longer_message_verifies |
| Official name | bvs10234 aisha  khan | Show the verified record name in the case strip (identity.py) | test_verified_case_strip_uses_the_official_name |
| New enquiry | How do I get my degree attested? | Give any matching FAQ answer and offer the Front desk | test_new_enquiry_offers_a_front_desk_handoff_without_identity |
| Accept new enquiry handoff | Talk to a person | Route a Medium New enquiry to the Front desk (triage.py) | test_accepting_new_enquiry_creates_a_front_desk_handoff |
| Decline new enquiry handoff | No | Invite further questions without creating a ticket | test_declining_new_enquiry_creates_no_ticket |
| Small talk | I am going good | Chat back warmly, keep any pending request, steer after one round (conversation.py) | test_small_talk_gets_a_warm_reply_that_leaves_the_door_open |
| Ambiguous request | I need help with my visa | Ask one question with option chips (conversation.py) | test_an_ambiguous_visa_request_gets_one_question_with_options |
| Changing a booked slot | Actually, Thursday instead | Confirm once with Yes/No before moving it (slots.py) | test_changing_a_booked_slot_asks_once_then_moves_it |
| Off-topic | Tell me a joke | Redirect to BVS services with starter chips and no ticket | test_off_topic_replies_show_starter_chips_without_escalating |
| Sensitive numbers | Passport number plus status request | Redact before interpretation/history; prepend the warning to the normal reply, or warn only for number-only input (service.py) | test_sensitive_numbers_are_redacted_before_history_and_understanding |
| Urgent travel without a name | I fly on Saturday, any news on BVS-10311? | Hand off at High priority without case details (policy.py, triage.py) | test_reference_only_urgent_travel_escalates_without_case_details |
| Changed identity | My name is Omar Haddad after verifying Rahul's case | Clear verification and old slot offers (identity.py) | test_identity_change_invalidates_old_pair_and_slots |
| Idle session | Return after the session expires | Start a clean chat (session_store.py) | test_new_and_expired_sessions_have_no_previous_customer_identity |
| Repeated handoff | Talk to a person again after accepting | Keep the existing handoff and emit no duplicate ticket action (policy.py) | test_accepting_new_enquiry_creates_a_front_desk_handoff |
| Rate limit | Too many posts within a minute | Return 429 and Retry-After (rate_limit.py, routes/chat.py) | test_too_many_messages_get_429_with_retry_after |
| Nova unavailable | Timeout or invalid model output | Rules take over without losing the chat (understanding.py) | test_nova_unavailable_chat_still_answers (test_chat_nova.py) |
| Nova reply changes a fact | Wrong status, dropped reference or blocker, invented number, prompt leak, timeout | Send the template draft instead (nova_reply.py, reply_check.py) | test_a_reply_that_changes_the_facts_falls_back_to_the_template (test_chat_reply.py) |

Known limitations (demo)
------------------------
- Name spelling variants require the spelling on the record.
- The bot cannot verify authorization to act on someone else's behalf.
- Sessions reset after 30 minutes idle with the default settings.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import TYPE_CHECKING, Literal

from app.chat import templates
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import EscalationReason, Understood
from app.chat.session_store import SessionMemory
from app.knowledge.faq import match_faq

if TYPE_CHECKING:
    from app.chat.understanding import Understanding

HANDOFF_ACCEPTANCES = frozenset(
    {"yes", "yes please", "ok", "okay", "sure", "yeah", "yep", "go ahead"}
)
NEW_ENQUIRY_ACCEPTANCES = HANDOFF_ACCEPTANCES | {
    "talk to a person",
    "i want to talk to a person",
}
HANDOFF_DECLINES = frozenset({"no", "no thanks", "not now", "later"})
# Three tries to understand, each easier than the last; the fourth miss goes to a person.
MISSES_BEFORE_HANDOFF = 4
# Nonsense never becomes a ticket; after this many in a row the chat closes politely.
NONSENSE_BEFORE_CLOSING = 3
NEW_ENQUIRY_LABEL = "New enquiry"
NEW_ENQUIRY = re.compile(
    r"\b(?:new application|(?:apply for|start)\s+(?:(?:a|an|my|new)\s+){0,2}"
    r"(?:(?:work|visit|residence)\s+)?(?:visa|application)"
    r"|get\s+(?:(?:my|a|the)\s+)?degree\s+attested)\b",
    re.IGNORECASE,
)
# A first-time visitor asking how this works is a new customer: explain, then offer help.
HOW_IT_WORKS = re.compile(
    r"\bhow (?:does|do) (?:this|it|you) work\b|\b(?:i'?m|i am) new to (?:this|bvs)\b"
    r"|\bgetting started\b",
    re.IGNORECASE,
)
OFF_TOPIC = re.compile(
    r"\b(?:weather|tell me a joke|football score|sports scores?)\b", re.IGNORECASE
)
REF = re.compile(r"(?a:\bBVS)[-\s]?([0-9]{5})(?a:\b)", re.IGNORECASE)
REFERENCE_ATTEMPT = re.compile(
    r"\bBVS(?:[-_ \t]*[0-9][A-Z0-9_]*|-[A-Z0-9_]*)", re.IGNORECASE
)
SHORT_REFERENCE_ATTEMPT = (
    r"\bBVS(?:[-_ \t]*[0-9][A-Z0-9_]{0,6}|-[A-Z0-9_]{1,7})\b(?![ \t-]+\d)"
)
SENSITIVE_NUMBER = re.compile(
    rf"(?P<reference>{REF.pattern}|{SHORT_REFERENCE_ATTEMPT})"
    r"|(?P<email>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
    r"|\d(?:[ \t-]*\d){12,}"
    r"|\d{8,}"
    # An ID-like word, but never part of an email, even a mistyped one ("name1234@+x@y").
    r"|(?a:(?<![@+])\b(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*[0-9])(?=[A-Z0-9-]{8})"
    r"[A-Z0-9]+(?:-[A-Z0-9]+)*\b(?![@+]))",
    re.IGNORECASE,
)
REDACTED = "[removed]"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

InputIssue = Literal["nonsense", "abuse"]
WORD = re.compile(r"[^\W\d_]+")
VOWELS = frozenset("aeiouy")
KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
MIN_KEYBOARD_RUN = 4
# fmt: off
ABUSE_WORDS = frozenset({
    "asshole", "bastard", "bitch", "dumb", "damn", "fuck", "fucked", "fucker",
    "fucking", "idiot", "moron", "shit", "stupid", "suck", "useless",
})
REQUEST_WORDS = frozenset({
    "application", "appointment", "complain", "complaint", "delay", "delayed",
    "late", "payment", "reference", "refund", "status", "unacceptable", "visa", "weeks",
})
# fmt: on
REQUEST_INTENTS = ("reschedule", "missing-documents", "upload", "status", "faq")
HUMAN_REQUEST = re.compile(
    r"\b(?:(?:speak|talk) (?:to|with)|connect me|transfer me|real agent"
    r"|(?:want|need|get) (?:a |an |the )?(?:person|human|someone|agent))\b",
    re.IGNORECASE,
)


def interpret_reply(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
) -> PolicyResult | tuple[Understanding, SessionMemory, EscalationReason | None]:
    if memory.new_enquiry_offered:
        memory = replace(
            memory, new_enquiry_offered=False, misunderstood=0, nonsense_count=0
        )
        answer = short_reply(message, understanding)
        if answer in HANDOFF_DECLINES:
            return _new_enquiry_declined(memory)
        if answer in NEW_ENQUIRY_ACCEPTANCES or (
            understanding.source == "nova" and understanding.intent == "human"
        ):
            return replace(understanding, intent="new-enquiry"), memory, "new-enquiry"
    if understanding.intent == "new-enquiry":
        return _offer_new_enquiry(message, memory)
    if _is_off_topic(message, understanding):
        return _off_topic_reply(memory)
    issue = classify_input(message, understanding)
    if issue is not None:
        return _input_issue_reply(issue, memory)
    return understanding, memory, None


def track_misses(
    memory: SessionMemory,
    understanding: Understanding,
    has_new_details: bool,
) -> SessionMemory:
    is_miss = understanding.intent == "unknown" and not has_new_details
    return replace(
        memory,
        misunderstood=memory.misunderstood + 1 if is_miss else 0,
        # An unclear message does not wipe the nonsense count; only real progress does.
        nonsense_count=memory.nonsense_count if is_miss else 0,
        # Small talk steers to help after one round, counted only while it continues.
        small_talk=memory.small_talk if understanding.intent == "small-talk" else 0,
    )


def handoff_due(memory: SessionMemory) -> bool:
    return memory.misunderstood >= MISSES_BEFORE_HANDOFF


def should_retry_name(turn: Turn) -> bool:
    return (
        turn.understood.intent == "unknown"
        and turn.memory.name is None
        and not handoff_due(turn.memory)
    )


def retry_name(turn: Turn) -> PolicyResult:
    return turn.answer(
        "ask_for_name",
        templates.RETRY_NAME,
        {"prompt": "full name"},
        (templates.AISHA,),
    )


def retry_request(turn: Turn) -> PolicyResult:
    """Each miss gets an easier way to explain: menu, then examples, then topics to tap."""
    misses = turn.memory.misunderstood
    if misses >= MISSES_BEFORE_HANDOFF - 1:
        return turn.answer(
            "not_understood",
            templates.NOT_UNDERSTOOD_OPTIONS,
            {"reason": "pick-a-topic"},
            templates.TOPIC_CHIPS,
        )
    if misses == MISSES_BEFORE_HANDOFF - 2:
        return turn.answer(
            "not_understood",
            templates.NOT_UNDERSTOOD_REPHRASE,
            {"reason": "rephrase"},
            (templates.STATUS, templates.RESCHEDULE, templates.PERSON),
        )
    return turn.answer(
        "not_understood",
        templates.not_understood(),
        {"menu": templates.MENU},
        (templates.STATUS, templates.RESCHEDULE, templates.PERSON),
    )


def short_reply(message: str, understanding: Understanding) -> str:
    if understanding.source == "nova":
        return understanding.answer or ""
    return " ".join(message.lower().replace(",", " ").strip().rstrip(".!?").split())


def _input_issue_reply(issue: InputIssue, memory: SessionMemory) -> PolicyResult:
    # Noise and standalone insults do not advance the unclear-request handoff,
    # and noise does not reset it either (the AI may label gibberish either way).
    if issue == "abuse":
        turn = Turn(
            Understood(intent="unknown", label="No request identified"),
            replace(memory, misunderstood=0, nonsense_count=0),
        )
        return turn.answer(
            "abuse_boundary", templates.ABUSE_BOUNDARY, {"prompt": "respectful request"}
        )

    count = memory.nonsense_count + 1
    turn = Turn(
        Understood(intent="unknown", label="Not understood"),
        replace(memory, nonsense_count=count),
    )
    if count >= NONSENSE_BEFORE_CLOSING:
        return turn.answer("nonsense", templates.CHAT_CLOSED, {"reason": "chat-closed"})
    if count > 1:
        return turn.answer(
            "nonsense",
            templates.NONSENSE_FALLBACK,
            {"prompt": "customer request"},
            templates.SAMPLE_CHIPS,
        )
    if memory.pending is not None and memory.name is None:
        return turn.answer(
            "nonsense", templates.NONSENSE_NAME_RETRY, {"prompt": "full name"}
        )
    return turn.answer(
        "nonsense", templates.NONSENSE_REQUEST_RETRY, {"prompt": "customer request"}
    )


def is_new_enquiry(message: str) -> bool:
    return REF.search(message) is None and bool(
        NEW_ENQUIRY.search(message) or HOW_IT_WORKS.search(message)
    )


def redact_sensitive_numbers(message: str) -> str:
    """Keep references while masking numbers before any understanding or history write."""
    return SENSITIVE_NUMBER.sub(
        lambda match: match[0] if match["reference"] or match["email"] else REDACTED,
        message,
    )


def sensitive_number_reply(
    memory: SessionMemory, normal: PolicyResult | None = None
) -> PolicyResult:
    if normal is not None:
        return replace(
            normal, reply=f"{templates.SENSITIVE_NUMBER_WARNING}\n\n{normal.reply}"
        )
    turn = Turn(
        Understood(intent="sensitive-number", label="Sensitive number removed"),
        replace(
            memory,
            new_enquiry_offered=False,
            misunderstood=0,
            nonsense_count=0,
        ),
    )
    return turn.answer(
        "sensitive_number",
        templates.SENSITIVE_NUMBER_WARNING,
        {"prompt": "share no card or ID numbers"},
    )


def has_malformed_reference(message: str) -> bool:
    return any(
        REF.fullmatch(match[0]) is None for match in REFERENCE_ATTEMPT.finditer(message)
    )


def malformed_reference_reply(message: str, memory: SessionMemory) -> PolicyResult:
    # Invalid input must not carry verification or slot offers from the old reference.
    turn = Turn(
        Understood(intent="malformed-reference", label="Check the reference format"),
        replace(
            memory,
            ref=None,
            candidate_ref=None,
            offered_slots=(),
            misunderstood=0,
            nonsense_count=0,
            new_enquiry_offered=False,
        ),
    )
    attempt = REFERENCE_ATTEMPT.search(message)
    digits = sum(c.isdigit() for c in attempt[0]) if attempt else 0
    return turn.answer(
        "malformed_reference",
        templates.malformed_reference(memory.name, digits),
        {"reference_format": "BVS-12345"},
    )


def _offer_new_enquiry(message: str, memory: SessionMemory) -> PolicyResult:
    turn = Turn(
        Understood(intent="new-enquiry", label=NEW_ENQUIRY_LABEL),
        replace(memory, new_enquiry_offered=True, misunderstood=0, nonsense_count=0),
    )
    faq = match_faq(message)
    facts = {"team": "Front desk"}
    reply = templates.NEW_ENQUIRY_OFFER
    if HOW_IT_WORKS.search(message):
        reply = f"{templates.HOW_IT_WORKS}\n\n{reply}"
        return turn.answer("new_enquiry_explained", reply, facts, (templates.PERSON,))
    if faq:
        facts.update(faq_title=faq.entry.title, faq_answer=faq.entry.answer)
        reply = f"{templates.faq(faq.entry)}\n\n{reply}"
    return turn.answer("new_enquiry", reply, facts, (templates.PERSON,))


def _new_enquiry_declined(memory: SessionMemory) -> PolicyResult:
    turn = Turn(
        Understood(intent="handoff-declined", label="Declined staff handoff"), memory
    )
    return turn.answer(
        "new_enquiry_declined",
        templates.NEW_ENQUIRY_DECLINED,
        {"prompt": "other questions"},
    )


def _is_off_topic(message: str, understanding: Understanding) -> bool:
    if understanding.source == "nova":
        return understanding.intent == "off-topic"
    return (
        understanding.ref is None
        and understanding.intent != "unsupported-language"
        and not REQUEST_WORDS.intersection(WORD.findall(message.casefold()))
        and bool(OFF_TOPIC.search(message))
    )


def _off_topic_reply(memory: SessionMemory) -> PolicyResult:
    turn = Turn(
        Understood(intent="off-topic", label="Outside BVS services"),
        replace(memory, misunderstood=0, nonsense_count=0),
    )
    return turn.answer(
        "off_topic",
        templates.OFF_TOPIC,
        {"menu": templates.MENU},
        templates.SAMPLE_CHIPS,
    )


def _looks_like_word(word: str) -> bool:
    if len(word) > 1 and len(set(word)) == 1:
        return False
    # The English vowel heuristic cannot judge other scripts or accented names.
    if not word.isascii():
        return True
    if not VOWELS.intersection(word):
        return False
    return len(word) < MIN_KEYBOARD_RUN or not any(
        word in row or word in row[::-1] for row in KEYBOARD_ROWS
    )


def has_wordlike_token(words: Iterable[str]) -> bool:
    return any(_looks_like_word(word.casefold()) for word in words)


def classify_input(message: str, understanding: Understanding) -> InputIssue | None:
    if understanding.source == "nova":
        labels: dict[str, InputIssue] = {"nonsense": "nonsense", "abusive": "abuse"}
        return labels.get(understanding.intent)
    if understanding.ref or understanding.intent == "unsupported-language":
        return None
    words = frozenset(WORD.findall(message.casefold()))
    if not has_wordlike_token(words):
        return "nonsense"
    if not ABUSE_WORDS.intersection(words):
        return None
    if (
        understanding.intent in REQUEST_INTENTS
        or REQUEST_WORDS.intersection(words)
        or HUMAN_REQUEST.search(message)
    ):
        return None
    return "abuse"
