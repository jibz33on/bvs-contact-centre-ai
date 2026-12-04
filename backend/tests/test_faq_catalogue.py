"""The sample FAQ answers common BVS questions without stealing case messages."""

import pytest

from app.chat.understanding import understand_with_rules
from app.knowledge.faq import FAQ, match_faq

MAX_ANSWER_CHARS = 300
MIN_KEYWORDS = 4
# Alone, these would pull status checks and complaints into the FAQ.
GENERIC_KEYWORDS = frozenset(
    {
        "visa",
        "application",
        "status",
        "document",
        "documents",
        "passport",
        "appointment",
        "help",
        "time",
        "late",
        "delay",
        "ref",
    }
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("question", "entry_id"),
    [
        ("What's the usual processing time?", "processing-times"),
        ("Can you get my certificate apostilled for Spain?", "apostille-legalisation"),
        ("Do you do MOFA attestation?", "mofa-attestation"),
        ("I need my marriage certificate attested", "personal-document-attestation"),
        ("Can you attest a power of attorney?", "commercial-document-attestation"),
        ("Can you translate my degree into Arabic?", "legal-translation"),
        ("Can you help me get a Schengen visa?", "travel-visas"),
        ("My UK visa was refused, what can I do?", "visa-refusal"),
        ("Am I eligible for the golden visa?", "golden-visa"),
        ("What do I need to get a family visa for my wife?", "family-visa"),
        ("How do I renew my visa before it expires?", "visa-renewal"),
        ("I want to set up a company in a free zone", "company-formation"),
        ("Do you offer PRO services for my staff?", "pro-services"),
        ("Do you do background checks on new hires?", "background-verification"),
        ("What is your refund policy?", "refund-policy"),
        ("How can I pay?", "payment-methods"),
        ("Where are you located?", "offices"),
        ("How do I get in touch with you?", "contact-us"),
        ("Which countries do you cover?", "countries-covered"),
    ],
)
def test_each_new_topic_is_found_by_a_natural_question(
    question: str, entry_id: str
) -> None:
    match = match_faq(question)

    assert match is not None
    assert match.entry.id == entry_id
    assert understand_with_rules(question).intent == "faq"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Where is my visa?", "status"),
        ("What's the status of BVS-10234?", "status"),
        ("Is my visa ready yet?", "status"),
        ("My visa is 2 weeks late, this is unacceptable!", "complaint"),
        ("I want to move my appointment", "reschedule"),
        ("What documents are missing on my application?", "missing-documents"),
        ("Can I talk to a person?", "human"),
    ],
)
def test_case_messages_still_route_to_their_case_intent(
    message: str, intent: str
) -> None:
    assert understand_with_rules(message).intent == intent


@pytest.mark.unit
def test_urgent_travel_is_never_answered_from_the_faq() -> None:
    assert (
        understand_with_rules("I fly tomorrow and my visa isn't here").intent != "faq"
    )


@pytest.mark.unit
def test_catalogue_entries_are_short_unique_and_specific() -> None:
    ids = [entry.id for entry in FAQ]

    assert len(FAQ) >= 20
    assert len(ids) == len(set(ids))
    for entry in FAQ:
        assert len(entry.answer) <= MAX_ANSWER_CHARS, entry.id
        assert len(entry.keywords) >= MIN_KEYWORDS, entry.id
        assert not set(entry.keywords) & GENERIC_KEYWORDS, entry.id
        assert all(keyword == keyword.lower() for keyword in entry.keywords), entry.id
