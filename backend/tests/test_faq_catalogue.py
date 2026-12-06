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
        ("What's the status of my application?", "status"),
        ("My visa is late", "complaint"),
        ("move my appointment", "reschedule"),
        ("talk to a person", "human"),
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
def test_catalogue_entries_are_bounded_unique_and_specific() -> None:
    ids = [entry.id for entry in FAQ]

    assert len(FAQ) >= 20
    assert len(ids) == len(set(ids))
    for entry in FAQ:
        assert len(entry.answer) <= MAX_ANSWER_CHARS, entry.id
        assert len(entry.keywords) >= MIN_KEYWORDS, entry.id
        assert not set(entry.keywords) & GENERIC_KEYWORDS, entry.id
        assert all(keyword == keyword.lower() for keyword in entry.keywords), entry.id


@pytest.mark.unit
@pytest.mark.parametrize(
    ("question", "entry_id"),
    [
        ("what services do you offer?", "services-overview"),
        ("what services u got", "services-overview"),
        ("what can you help with", "services-overview"),
        ("what do i need for a work visa?", "work-visa"),
        ("got a job, need a job visa", "work-visa"),
        ("what papers for new residence?", "new-residence-visa"),
        ("getting my first residence visa", "new-residence-visa"),
        ("need a student visa pls", "student-visa"),
        ("what papers for a study visa", "student-visa"),
        ("how do i get my first emirates id?", "new-emirates-id"),
        ("need a new eid", "new-emirates-id"),
        ("ive lost my emirates id", "replace-emirates-id"),
        ("can you replace a broken eid?", "replace-emirates-id"),
        ("can i send a scan?", "send-documents"),
        ("is a pdf from my phone ok?", "send-documents"),
        ("do i bring the original passport?", "originals-and-copies"),
        ("originals or copies for the visit?", "originals-and-copies"),
        ("can someone collect for me?", "authorised-representative"),
        ("can my brother apply on my behalf?", "authorised-representative"),
        ("can i bring my dad?", "appointment-companion"),
        ("can a family member with me enter?", "appointment-companion"),
        ("are you open saturday?", "weekend-holiday-hours"),
        ("what about public holiday hours?", "weekend-holiday-hours"),
        ("how will staff reply?", "staff-enquiry-follow-up"),
        ("can i add a receipt to my existing enquiry?", "staff-enquiry-follow-up"),
        ("the typing centre sent it for me", "typing-centre-reference"),
        ("where can i find my reference?", "typing-centre-reference"),
        ("do i owe anything?", "payment-summary"),
        ("is there anything left to pay?", "payment-summary"),
        ("what photo size do i need?", "photo-guidance"),
        ("is a selfie accepted?", "photo-guidance"),
        ("my certificate was issued abroad", "document-country-check"),
        ("does the country of issue matter?", "document-country-check"),
        ("i wanna come to dubai", "visit-visa-documents"),
        ("what do i need to visit dubai", "visit-visa-documents"),
        ("travel to the uae", "visit-visa-documents"),
        ("what documents do you need for travel visa ?", "travel-visas"),
        ("do you help with a visa for travel to europe?", "travel-visas"),
        ("what are your opening hours?", "opening-hours"),
        ("when do you close?", "opening-hours"),
    ],
)
def test_expanded_faq_matches_customer_language(question: str, entry_id: str) -> None:
    match = match_faq(question)
    assert match is not None
    assert match.entry.id == entry_id


@pytest.mark.unit
@pytest.mark.parametrize("entry", FAQ, ids=lambda entry: entry.id)
def test_faq_answers_keep_sample_wording(entry) -> None:
    assert entry.answer.startswith("Sample")


@pytest.mark.unit
@pytest.mark.parametrize(
    "message",
    [
        "What documents do you need for travel visa ?",
        "do you help with travel insurance",
        "my visa is needed for travel",
        "I like to travel",
    ],
)
def test_travel_without_a_date_is_not_urgent(message: str) -> None:
    assert understand_with_rules(message).urgent is False


@pytest.mark.unit
@pytest.mark.parametrize(
    "message",
    [
        "I fly tomorrow and my visa isn't here",
        "I travel next week and need my visa",
        "I am travelling on Monday, where is my visa?",
        "travelling in 3 days, is my visa ready?",
        "next week I travel to London",
        "I have a flight on Friday",
        "this is urgent",
    ],
)
def test_travel_soon_is_still_urgent(message: str) -> None:
    assert understand_with_rules(message).urgent is True
