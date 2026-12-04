"""BVS chat edge cases.

| Case | Example | What the bot does | Test |
| --- | --- | --- | --- |
| No reference | I don't have my reference | Offer verification by staff without case access (identity.py) | test_no_reference_handoff_leaves_case_access_blocked |
| First name only | Aisha | Ask for a full name again (identity.py) | test_first_name_only_reasks_for_full_name |
| Wrong name or unknown reference | Omar with Aisha's reference, or BVS-99999 | Give both the same verification reply (identity.py) | test_unknown_reference_and_mismatch_get_the_same_reply |
| Reference typo | BVS-1023 | Show the expected format and keep the name and pending request | test_malformed_reference_prompts_again_without_losing_name_or_pending |
| Nonsense | asdf | Give an example once, then show starter chips without escalating | test_four_nonsense_replies_never_escalate_or_loop_on_the_name_prompt |
| Unclear real words | I have no clue what you mean | Hand off after two consecutive misses | test_two_unclear_real_sentences_trigger_a_handoff_when_waiting_for_a_name |
| Insult alone | You are a fucking idiot! | Set a boundary without creating a ticket | test_a_pure_insult_gets_a_boundary_but_an_angry_complaint_is_handled |
| Angry complaint | Fuck, my visa is late! | Apply the usual verified-case triage (triage.py) | test_a_pure_insult_gets_a_boundary_but_an_angry_complaint_is_handled |
| Arabic | أريد أن أعرف حالة طلبي | Hand off to an Arabic-speaking agent (understanding.py, triage.py) | test_arabic_is_handed_to_an_arabic_speaking_agent |
| Accept verification handoff | Yes please | Hand off to staff and keep the case locked | test_affirmative_accepts_the_no_reference_handoff |
| Decline verification handoff | No thanks | Explain how to resume and count no miss | test_declining_the_verification_handoff_does_not_escalate_or_count_as_a_miss |
| Lowercase names | aisha  khan | Match despite case or spacing (identity.py) | test_lowercase_full_name_is_accepted |
| Name next to reference | rahul menon, BVS-10198. can I reschedule? | Check the pair even when a request is attached (identity.py) | test_name_beside_reference_in_a_longer_message_verifies |
| Official name | bvs10234 aisha  khan | Show the verified record name in the case strip (identity.py) | test_verified_case_strip_uses_the_official_name |
| New enquiry | How do I get my degree attested? | Give any matching FAQ answer and offer the Front desk | test_new_enquiry_offers_a_front_desk_handoff_without_identity |
| Accept new enquiry handoff | Talk to a person | Route a Medium New enquiry to the Front desk (triage.py) | test_accepting_new_enquiry_creates_a_front_desk_handoff |
| Decline new enquiry handoff | No | Invite further questions without creating a ticket | test_declining_new_enquiry_creates_no_ticket |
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
from app.chat.session_store import NoReferenceState, SessionMemory
from app.knowledge.faq import match_faq

if TYPE_CHECKING:
    from app.chat.understanding import Understanding

HANDOFF_ACCEPTANCES = frozenset({"yes", "yes please", "ok", "okay", "sure"})
NEW_ENQUIRY_ACCEPTANCES = HANDOFF_ACCEPTANCES | {
    "talk to a person",
    "i want to talk to a person",
}
HANDOFF_DECLINES = frozenset({"no", "no thanks", "not now", "later"})
MISSES_BEFORE_HANDOFF = 2
NEW_ENQUIRY_LABEL = "New enquiry"
NEW_ENQUIRY = re.compile(
    r"\b(?:new application|(?:apply for|start)\s+(?:(?:a|an|my|new)\s+){0,2}"
    r"(?:(?:work|visit|residence)\s+)?(?:visa|application)"
    r"|get\s+(?:(?:my|a|the)\s+)?degree\s+attested)\b",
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
    r"|\d(?:[ \t-]*\d){12,}"
    r"|\d{8,}"
    r"|(?a:\b(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*[0-9])(?=[A-Z0-9-]{8})[A-Z0-9]+(?:-[A-Z0-9]+)*\b)",
    re.IGNORECASE,
)
REDACTED = "[removed]"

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
REQUEST_INTENTS = ("reschedule", "missing-documents", "status", "faq")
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
    if _has_malformed_reference(message):
        return _malformed_reference_reply(memory)
    if memory.new_enquiry_offered:
        memory = replace(
            memory, new_enquiry_offered=False, misunderstood=0, was_nonsense=False
        )
        answer = _short_reply(message, understanding)
        if answer in HANDOFF_DECLINES:
            return _new_enquiry_declined(memory)
        if answer in NEW_ENQUIRY_ACCEPTANCES or (
            understanding.source == "nova" and understanding.intent == "human"
        ):
            return replace(understanding, intent="new-enquiry"), memory, "new-enquiry"
    if memory.no_reference == "handoff_offered":
        answer = _short_reply(message, understanding)
        memory = replace(memory, no_reference="reported")
        if answer in HANDOFF_DECLINES:
            return _decline_handoff(memory)
        if answer in HANDOFF_ACCEPTANCES:
            understanding = replace(understanding, intent="human")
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
        was_nonsense=False,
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
    return turn.answer(
        "not_understood",
        templates.not_understood(),
        {"menu": templates.MENU},
        (templates.STATUS, templates.RESCHEDULE, templates.PERSON),
    )


def offer_verification_handoff(turn: Turn) -> PolicyResult:
    return replace(
        turn, memory=replace(turn.memory, no_reference="handoff_offered")
    ).answer(
        "offer_verification_handoff",
        templates.NO_REFERENCE_HANDOFF,
        {"prompt": "offer staff identity verification"},
        (templates.PERSON,),
    )


def _short_reply(message: str, understanding: Understanding) -> str:
    if understanding.source == "nova":
        return understanding.answer or ""
    return " ".join(message.lower().replace(",", " ").strip().rstrip(".!?").split())


def _input_issue_reply(issue: InputIssue, memory: SessionMemory) -> PolicyResult:
    # Noise and standalone insults do not advance the unclear-request handoff.
    if issue == "abuse":
        turn = Turn(
            Understood(intent="unknown", label="No request identified"),
            replace(memory, misunderstood=0, was_nonsense=False),
        )
        return turn.answer(
            "abuse_boundary", templates.ABUSE_BOUNDARY, {"prompt": "respectful request"}
        )

    turn = Turn(
        Understood(intent="unknown", label="Not understood"),
        replace(memory, misunderstood=0, was_nonsense=True),
    )
    if memory.was_nonsense:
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


def _decline_handoff(memory: SessionMemory) -> PolicyResult:
    turn = Turn(
        Understood(intent="handoff-declined", label="Declined staff handoff"),
        replace(memory, misunderstood=0, was_nonsense=False),
    )
    return turn.answer(
        "verification_handoff_declined",
        templates.HANDOFF_DECLINED,
        {"prompt": "full name and application reference"},
    )


def is_new_enquiry(message: str) -> bool:
    return REF.search(message) is None and bool(NEW_ENQUIRY.search(message))


def redact_sensitive_numbers(message: str) -> str:
    """Keep references while masking numbers before any understanding or history write."""
    return SENSITIVE_NUMBER.sub(
        lambda match: match[0] if match["reference"] else REDACTED, message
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
            no_reference=_consume_verification_offer(memory),
            misunderstood=0,
            was_nonsense=False,
        ),
    )
    return turn.answer(
        "sensitive_number",
        templates.SENSITIVE_NUMBER_WARNING,
        {"prompt": "share no card or ID numbers"},
    )


def _consume_verification_offer(memory: SessionMemory) -> NoReferenceState | None:
    state = memory.no_reference
    return "reported" if state == "handoff_offered" else state


def _has_malformed_reference(message: str) -> bool:
    return any(
        REF.fullmatch(match[0]) is None for match in REFERENCE_ATTEMPT.finditer(message)
    )


def _malformed_reference_reply(memory: SessionMemory) -> PolicyResult:
    # Invalid input must not carry verification or slot offers from the old reference.
    turn = Turn(
        Understood(intent="malformed-reference", label="Check the reference format"),
        replace(
            memory,
            ref=None,
            candidate_ref=None,
            offered_slots=(),
            misunderstood=0,
            was_nonsense=False,
            new_enquiry_offered=False,
            no_reference=_consume_verification_offer(memory),
        ),
    )
    return turn.answer(
        "malformed_reference",
        templates.MALFORMED_REFERENCE,
        {"reference_format": "BVS-12345"},
    )


def _offer_new_enquiry(message: str, memory: SessionMemory) -> PolicyResult:
    turn = Turn(
        Understood(intent="new-enquiry", label=NEW_ENQUIRY_LABEL),
        replace(memory, new_enquiry_offered=True, misunderstood=0, was_nonsense=False),
    )
    faq = match_faq(message)
    facts = {"team": "Front desk"}
    reply = templates.NEW_ENQUIRY_OFFER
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
        replace(memory, misunderstood=0, was_nonsense=False),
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
