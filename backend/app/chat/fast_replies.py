"""Approved calm prompts; deterministic variety without a model wording call."""

from dataclasses import replace
from hashlib import sha256
from types import MappingProxyType

from app.chat.policy_result import PolicyResult
from app.chat.third_party import speaker_first_name

VARIANTS = MappingProxyType(
    {
        "greeting": (
            "Hello{name}! I'm here to help with applications, appointments and BVS services. How can I help you today?",
            "Hi{name}! I can help with your application, an appointment or a question about BVS. How can I help you today?",
            "Hello{name}! Let's see how I can help with your application or BVS questions. How can I help you today?",
        ),
        "ask_for_name": (
            "Sure, I can check that for you. Could you share your full name and your application reference? It's in your confirmation email and starts with BVS. If you don't have it handy, that's fine too.",
            "Happy to look into that. Could I have your full name and application reference? You'll find the reference in your confirmation email, starting with BVS. No worries if you don't have it to hand.",
            "Of course, let's take a look. What's your full name and application reference? The reference is in your confirmation email and starts with BVS. If you can't find it, that's fine too.",
        ),
        "ask_for_name_only": (
            "Happy to help with that. Could I have your full name, please?",
            "I'll look into that for you. What's your full name, please?",
            "Let's take a look. Could you share your full name, please?",
        ),
        "ask_for_reference": (
            "Thanks{name}. And your application reference? It's in your confirmation email and starts with BVS. If you don't have it, no problem, just say so.",
            "Thanks{name}. Could you share your application reference? You'll find it in your confirmation email, starting with BVS. If you don't have it, that's fine too.",
            "Got it{name}. What's your application reference, please? It's in your confirmation email and starts with BVS. No worries if you can't find it.",
        ),
        "closing": (
            "You're welcome{name}! If there's anything else, just ask.",
            "Happy to help{name}. Take care, and come back any time.",
            "Any time{name}! I'm here if you need anything else.",
        ),
        "retry_name": (
            "I'll need your full name to look this up. Could you send your first and last name, please?",
            "Let's try that again. What's your full name, including your first and last name?",
            "I'm here to help. Could you share your full name, including your first and last name?",
        ),
    }
)


def fast_reply(
    result: PolicyResult, session_id: str, turn_count: int
) -> PolicyResult | None:
    if (
        result.understood.urgent
        or result.understood.frustrated
        or result.understood.intent == "complaint"
        or result.memory.pending in ("complaint", "urgent-travel")
    ):
        return None
    key = result.outcome
    if key == "come_back_later":
        # Exact wording: it names the document still to come, which Nova could drop.
        return replace(
            result,
            reply_source="template",
            reply_fallback=False,
            reply_model=None,
            reply_latency_ms=0,
        )
    if key == "ask_for_name" and result.memory.pending == "upload":
        # Its own wording says why the details are needed: to attach the document.
        return replace(
            result,
            reply_source="template",
            reply_fallback=False,
            reply_model=None,
            reply_latency_ms=0,
        )
    if key == "ask_for_name" and result.understood.intent == "unknown":
        key = "retry_name"
    elif key == "ask_for_name" and result.memory.candidate_ref:
        key = "ask_for_name_only"  # the reference is already in hand
    variants = VARIANTS.get(key)
    if variants is None:
        return None
    index = (
        int.from_bytes(sha256(session_id.encode()).digest()[:4], "big") + turn_count
    ) % len(variants)
    first = speaker_first_name(result.memory) or ""
    text = variants[index].format(name=f", {first}" if first else "")
    return replace(
        result,
        reply=text,
        reply_source="template",
        reply_fallback=False,
        reply_model=None,
        reply_latency_ms=0,
    )
