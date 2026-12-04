"""Approved calm prompts; deterministic variety without a model wording call."""

from dataclasses import replace
from hashlib import sha256
from types import MappingProxyType

from app.chat.policy_result import PolicyResult

VARIANTS = MappingProxyType(
    {
        "greeting": (
            "Hello{name}! I'm here to help with applications, appointments and BVS services. How can I help you today?",
            "Hi{name}! I can help with your application, an appointment or a question about BVS. How can I help you today?",
            "Hello{name}! Let's see how I can help with your application or BVS questions. How can I help you today?",
        ),
        "ask_for_name": (
            "Happy to help with that. Could I have your full name, please?",
            "I'll look into that for you. What's your full name, please?",
            "Let's take a look. Could you share your full name, please?",
        ),
        "ask_for_reference": (
            "Thanks{name}. And what's your application reference? It starts with BVS, followed by five numbers.",
            "Thanks{name}. Could you share your application reference? That's BVS followed by five numbers.",
            "Got it{name}. What's your application reference, please? It'll start with BVS, followed by five numbers.",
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
    if key == "ask_for_name" and result.understood.intent == "unknown":
        key = "retry_name"
    variants = VARIANTS.get(key)
    if variants is None:
        return None
    index = (
        int.from_bytes(sha256(session_id.encode()).digest()[:4], "big") + turn_count
    ) % len(variants)
    first = result.memory.name.split()[0].title() if result.memory.name else ""
    text = variants[index].format(name=f", {first}" if first else "")
    return replace(
        result,
        reply=text,
        reply_source="template",
        reply_fallback=False,
        reply_model=None,
        reply_latency_ms=0,
    )
