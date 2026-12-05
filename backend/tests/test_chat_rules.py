"""Verify the rules port against the browser intent, FAQ, and triage examples."""

import pytest

from app.cases.applications import InMemoryApplicationRepository
from app.chat.schemas import EscalationReason
from app.chat.triage import reply_within, triage
from app.chat.understanding import understand_with_rules
from app.knowledge.faq import match_faq

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("My visa is 2 weeks late, this is unacceptable!", "complaint"),
        ("I want to talk to a person", "human"),
        ("Can I reschedule my appointment?", "reschedule"),
        ("Which documents are missing from my file?", "missing-documents"),
        ("What is the status of my application?", "status"),
        ("How much does a visit visa cost?", "faq"),
        ("What documents do I need for degree attestation?", "faq"),
        ("Hello", "greeting"),
        ("Aisha Khan, BVS-10234", "details"),
        ("purple elephant", "unknown"),
        ("أريد أن أعرف حالة طلبي", "unsupported-language"),
        ("visa", "unknown"),
        ("tourist", "faq"),
    ],
)
def test_regex_intent_matches_the_browser_examples(message: str, intent: str) -> None:
    assert understand_with_rules(message).intent == intent


def test_rules_extract_details_and_signals_without_mistaking_anger_for_a_name() -> None:
    details = understand_with_rules(
        "Hi, my name is Aisha Khan and my reference is bvs 10234"
    )
    feelings = understand_with_rules(
        "I fly on Saturday and my visa is still not ready!"
    )

    assert (details.ref, details.name) == ("BVS-10234", "Aisha Khan")
    assert understand_with_rules("I am angry about this").name is None
    assert feelings.urgent and feelings.frustrated


def test_confidence_uses_evidence_reference_weight_and_cap() -> None:
    weak = understand_with_rules("my visa is late")
    strong = understand_with_rules(
        "my visa is late, unacceptable, I want to complain BVS-10234"
    )

    assert weak.confidence == pytest.approx(0.84)
    assert strong.confidence == pytest.approx(0.97)
    assert understand_with_rules("status BVS-10234").confidence == pytest.approx(0.87)
    assert understand_with_rules("purple elephant").confidence is None


@pytest.mark.parametrize(
    ("message", "entry"),
    [
        ("How do I renew my Emirates ID?", "emirates-id-renewal"),
        ("How much does a visit visa cost?", "fees"),
        ("What are your opening hours?", "opening-hours"),
        ("What documents do I need for degree attestation?", "degree-attestation"),
        ("How long does degree attestation take?", "degree-attestation"),
        ("Do I need a sponsor for a visit visa?", "visit-visa-documents"),
    ],
)
def test_faq_selects_the_highest_scoring_entry(message: str, entry: str) -> None:
    match = match_faq(message)

    assert match is not None and match.entry.id == entry


def test_faq_weights_phrases_and_keeps_first_entry_on_ties() -> None:
    assert match_faq("Can you recommend a restaurant?") is None
    loose = match_faq("attestation")
    close = match_faq("degree certificate attestation from my university")
    phrase = match_faq("opening hours")
    tie = match_faq("renew diploma")

    assert loose and close and close.score > loose.score
    assert phrase and phrase.score == 4
    assert tie and tie.entry.id == "emirates-id-renewal"


@pytest.mark.parametrize(
    ("reason", "text", "ref", "team", "priority", "next_step"),
    [
        ("complaint", "late", "BVS-10234", "Visa team", "High", "passport copy"),
        (
            "complaint",
            "my refund never arrived",
            "BVS-10031",
            "Finance",
            "High",
            "refund",
        ),
        ("complaint", "slow", "BVS-10198", "Front desk", "Medium", "Reply"),
        ("complaint", "late", "BVS-10090", "Front desk", "Medium", "Reply"),
        ("urgent-travel", "I fly Saturday", "BVS-10311", "Visa team", "High", "Call"),
        ("unsupported-language", "مرحبا", "", "Front desk", "Medium", "Arabic"),
        ("not-understood", "???", "", "Front desk", "Low", "Read the chat"),
    ],
)
def test_triage_matches_the_browser_rules(
    reason: EscalationReason,
    text: str,
    ref: str,
    team: str,
    priority: str,
    next_step: str,
) -> None:
    result = triage(reason, text, InMemoryApplicationRepository().find(ref))

    assert (result.team, result.priority) == (team, priority)
    assert next_step in result.next_action
    assert (
        reply_within(result.priority)
        == f"within { {'High': 2, 'Medium': 4, 'Low': 8}[priority] } hours"
    )
