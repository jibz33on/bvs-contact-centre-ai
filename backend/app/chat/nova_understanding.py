"""Validate Nova's labels and ground identity fields in the latest customer text."""

import re
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.chat.edge_cases import REF, redact_sensitive_numbers
from app.chat.prompts import UNDERSTANDING_PROMPT
from app.chat.session_store import ChatTurn
from app.chat.understanding import Intent, Understanding, understand_with_rules
from app.integrations.bedrock import BedrockModels, Message
from app.observability.ai_metrics import ai_failure

TOOL_NAME = "record_understanding"
LATEST_MESSAGE_PREFIX = "Latest customer message to label:\n"


class NovaUnderstanding(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    intent: Intent
    name: str | None = None
    ref: str | None = None
    urgent: bool
    frustrated: bool
    language: str = Field(pattern=r"^[a-z]{2}$")
    answer: Literal["yes", "no"] | None


def tool_config() -> dict[str, Any]:
    return {
        "tools": [
            {
                "toolSpec": {
                    "name": TOOL_NAME,
                    "description": "Label only the latest customer message.",
                    "inputSchema": {"json": NovaUnderstanding.model_json_schema()},
                }
            }
        ],
        "toolChoice": {"tool": {"name": TOOL_NAME}},
    }


def conversation_messages(
    message: str,
    history: tuple[ChatTurn, ...],
    limit: int,
    prefix: str = LATEST_MESSAGE_PREFIX,
) -> tuple[Message, ...]:
    recent = history[-limit:] if limit > 0 else ()
    messages: list[Message] = []
    latest = ChatTurn("customer", prefix + message)
    for turn in (*recent, latest):
        role = "user" if turn.role == "customer" else "assistant"
        text = redact_sensitive_numbers(turn.text)
        if not text.strip() or (not messages and role != "user"):
            continue
        # A truncated history can begin with an answer or have adjacent equal roles.
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"].append({"text": text})
        else:
            messages.append({"role": role, "content": [{"text": text}]})
    return tuple(messages)


def _grounded_name(name: str | None, message: str) -> str | None:
    if not name or not name.strip():
        return None
    candidate = " ".join(name.casefold().split())
    latest = " ".join(message.casefold().split())
    return (
        name
        if re.search(r"(?<!\w)" + re.escape(candidate) + r"(?!\w)", latest)
        else None
    )


def _grounded_ref(ref: str | None, message: str) -> str | None:
    candidate = REF.fullmatch(ref) if ref else None
    if candidate and any(match[1] == candidate[1] for match in REF.finditer(message)):
        return f"BVS-{candidate[1]}"
    return None


def _merge_labels(value: NovaUnderstanding, message: str) -> Understanding:
    rules = understand_with_rules(message)
    intent = "unsupported-language" if value.language != "en" else value.intent
    return Understanding(
        intent=intent,
        name=rules.name or _grounded_name(value.name, message),
        ref=rules.ref or _grounded_ref(value.ref, message),
        urgent=rules.urgent or value.urgent,
        frustrated=rules.frustrated or value.frustrated,
        source="nova",
        answer=value.answer,
    )


@dataclass(frozen=True)
class NovaUnderstander:
    models: BedrockModels
    history_messages: int = 6

    def classify(self, message: str, history: tuple[ChatTurn, ...]) -> Understanding:
        message = redact_sensitive_numbers(message)
        reply = self.models.converse(
            conversation_messages(message, history, self.history_messages),
            system=UNDERSTANDING_PROMPT,
            max_tokens=300,
            temperature=0,
            tool_config=tool_config(),
            feature="chat-understanding",
        )
        try:
            if reply.stop_reason != "tool_use" or reply.tool_name != TOOL_NAME:
                raise ValueError("Expected understanding tool output")
            value = NovaUnderstanding.model_validate(reply.tool_input)
        except ValueError:
            ai_failure("chat-understanding", "bad_answer")
            raise
        return _merge_labels(value, message)
