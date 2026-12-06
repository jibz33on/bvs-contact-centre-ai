"""Check that Nova's reworded reply still says exactly what the verified draft says.

Nova may change the wording, never the facts. A reply passes only if it:
- keeps every reference, status, service, missing document, team and number in the draft;
- adds no reference, number, weekday or month that isn't in the draft or verified facts;
- doesn't negate a fact ("not in review", "no longer needed");
- doesn't make a new claim the draft doesn't make ("approved", "received", "refund").
Anything else falls back to the template draft. A false fallback is safe; a wrong fact isn't.
"""

import re
from collections.abc import Mapping

from app.chat.edge_cases import REDACTED

MIN_MAX_CHARS = 800
REF_PATTERN = re.compile(r"\bBVS-\d+\b", re.IGNORECASE)
# The format example in "It looks like BVS-12345." is not a fact Nova must repeat.
EXAMPLE_REF = "BVS-12345"
NUMBER_PATTERN = re.compile(r"\d[\d,.:]*\d|\d")
WORD_PATTERN = re.compile(r"[a-z']+")
NUMBER_WORDS = frozenset(
    [
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "fifteen",
        "twenty",
        "thirty",
        "forty",
        "fifty",
        "hundred",
        "thousand",
    ]
)
# Weekdays and months, compared by their first three letters ("Thursday" = "thu").
CALENDAR_WORDS = frozenset(
    [
        "mon",
        "tue",
        "wed",
        "thu",
        "fri",
        "sat",
        "sun",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "oct",
        "nov",
        "dec",
    ]
)
NEGATORS = frozenset({"not", "no", "never", "longer", "cannot", "without"})
NEGATION_WINDOW = 4
# Claims only Python may make: a reply may use these only if the draft does.
CLAIM_STEMS = (
    "approv",
    "received",
    "guarant",
    "promis",
    "refund",
    "cancel",
    "reject",
    "confirm",
    "completed",
    "deliver",
    "email",
    "sent",
    "ready",
    "payment",
    "paid",
    "owe",
    # Status words: "we're reviewing it" about an approved visa is a wrong status.
    "review",
    "embassy",
    "biometric",
)
# "I've got your passport", "thanks for sending your passport": a document arrived.
RECEIPT_CLAIM = re.compile(
    r"\b(?:got|have|received|recieved)\s+(?:your|the|her|his|their)\s+(?:\w+\s+)?"
    r"(?:passport|visa|emirates|id|document|copy|scan|file)"
    r"|\bthanks?(?:\s+you)?\s+for\s+(?:sending|uploading|sharing|attaching)\b",
    re.IGNORECASE,
)
# A link or web address. The chat's upload button is the only place to send files.
LINK = re.compile(
    r"\]\(|https?://|\bwww\.|\b[\w-]+\.(?:com|ae|net|org|io|co)\b",
    re.IGNORECASE,
)
LEAK_MARKERS = ("draft reply", "decision:", "customer first name", REDACTED.lower())
# A reply must still ask for the thing the decision asks for.
REQUIRED_WORDS = {
    "ask_for_name": "name",
    "ask_for_reference": "reference",
    "enquiry_questions": "service",
    "enquiry_email": "email",
}
# General answers may answer just the part asked (free zone, not mainland), so they may
# leave numbers out. They still may never add one. Case answers must keep every number.
PARTIAL_ANSWER_OUTCOMES = frozenset({"faq_answer", "new_enquiry"})
MIN_KEYWORD_CHARS = 4
# General answers must stay inside the FAQ text: each sentence Nova writes needs most of
# its content words in the draft. Stops "Yes, you can send a scan from your phone".
SOURCED_OUTCOMES = frozenset({"faq_answer", "faq_not_found", "new_enquiry"})
STEM_CHARS = 5
MIN_SUPPORTED_SHARE = 0.5
SENTENCE = re.compile(r"[^.!?\n]+")
# fmt: off
COMMON_WORDS = frozenset({
    "about", "after", "also", "always", "before", "certainly", "could", "course",
    "from", "glad", "good", "great", "happy", "have", "help", "here", "hope", "just",
    "know", "like", "morning", "afternoon", "evening", "need", "once", "question",
    "really", "sure", "thanks", "thank", "that", "their", "there", "these", "they",
    "this", "those", "usually", "very", "what", "when", "where", "which", "will",
    "with", "would", "your", "you'll", "you're", "you've", "it's", "that's", "there's",
    "we'll", "we're", "don't", "can't", "absolutely", "anything", "else", "today",
})
# fmt: on
FACT_KEYS = ("status", "blocker", "team", "service")


def _words(text: str) -> list[str]:
    return WORD_PATTERN.findall(text.lower())


def _refs(text: str) -> set[str]:
    return {ref.upper() for ref in REF_PATTERN.findall(text)} - {EXAMPLE_REF}


def _numbers(text: str) -> set[str]:
    without_refs = REF_PATTERN.sub(" ", text)
    return {
        token.replace(",", "").rstrip(".:")
        for token in NUMBER_PATTERN.findall(without_refs)
    }


def _calendar(text: str) -> set[str]:
    return {word[:3] for word in _words(text) if word[:3] in CALENDAR_WORDS}


def _keywords(phrase: str) -> set[str]:
    return {word for word in _words(phrase) if len(word) >= MIN_KEYWORD_CHARS}


def _keeps_refs(
    reply: str, draft: str, facts: Mapping[str, str], already_said: str
) -> bool:
    used, in_draft = _refs(reply), _refs(draft)
    required = in_draft - _refs(already_said)
    return required <= used <= in_draft | _refs(" ".join(facts.values()))


def _keeps_numbers(
    reply: str, draft: str, facts: Mapping[str, str], outcome: str | None
) -> bool:
    known = f"{draft} {' '.join(facts.values())}"
    used = _numbers(reply)
    required = set() if outcome in PARTIAL_ANSWER_OUTCOMES else _numbers(draft)
    if not required <= used <= _numbers(draft) | _numbers(known):
        return False
    allowed_words = set(_words(draft)) | ({"five"} if EXAMPLE_REF in draft else set())
    if (set(_words(reply)) & NUMBER_WORDS) - allowed_words:
        return False
    return _calendar(reply) <= _calendar(known)


def _negates_a_fact(reply: str, facts: Mapping[str, str]) -> bool:
    fact_words = set().union(*(_keywords(facts.get(key, "")) for key in FACT_KEYS))
    words = _words(reply)
    for index, word in enumerate(words):
        if word not in fact_words:
            continue
        nearby = words[max(0, index - NEGATION_WINDOW) : index + NEGATION_WINDOW + 1]
        if any(w in NEGATORS or w.endswith("n't") for w in nearby):
            return True
    return False


def _claims(text: str) -> set[str]:
    claims = {stem for stem in CLAIM_STEMS if re.search(rf"\b{stem}", text.lower())}
    if RECEIPT_CLAIM.search(text):
        claims.add("document arrived")
    if LINK.search(text):
        claims.add("link")
    return claims


def _keeps_facts(
    reply: str, facts: Mapping[str, str], outcome: str | None, already_said: str
) -> bool:
    text, said = reply.lower(), already_said.lower()
    for key in ("status", "service", "team"):
        value = facts.get(key, "").lower()
        # A follow-up needn't repeat a status or service the last reply just gave.
        is_just_said = key != "team" and value in said
        if value and value not in text and not is_just_said:
            return False
    for key in ("blocker", "document"):
        if not _keywords(facts.get(key, "")) <= set(_words(reply)):
            return False
    required = REQUIRED_WORDS.get(outcome or "")
    if facts.get("prompt") == "full name":
        required = "name"
    return required is None or required in text


def _stems(text: str) -> list[str]:
    return [
        word[:STEM_CHARS]
        for word in _words(text)
        if len(word) >= MIN_KEYWORD_CHARS and word not in COMMON_WORDS
    ]


def _adds_claims(reply: str, draft: str) -> bool:
    """True when a sentence is mostly words the FAQ answer never used."""
    known = set(_stems(draft))
    for sentence in SENTENCE.findall(reply):
        stems = _stems(sentence)
        if len(stems) < 2:
            continue
        supported = sum(stem in known for stem in stems)
        if supported / len(stems) < MIN_SUPPORTED_SHARE:
            return True
    return False


def is_grounded(
    reply: str,
    draft: str,
    facts: Mapping[str, str],
    outcome: str | None = None,
    already_said: str = "",
) -> bool:
    """True when the reply can safely replace the draft.

    already_said is the assistant's previous reply: a reference, status or service it
    stated may be left out of a follow-up, but nothing may be contradicted or added."""
    if not reply.strip() or len(reply) > max(MIN_MAX_CHARS, 2 * len(draft)):
        return False
    if any(marker in reply.lower() for marker in LEAK_MARKERS):
        return False
    if outcome in SOURCED_OUTCOMES and _adds_claims(reply, draft):
        return False
    return (
        _keeps_refs(reply, draft, facts, already_said)
        and _keeps_numbers(reply, draft, facts, outcome)
        and _keeps_facts(reply, facts, outcome, already_said)
        and not _negates_a_fact(reply, facts)
        and not _claims(reply) - _claims(draft)
    )
