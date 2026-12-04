"""Deterministic tool outputs for running the Stage 2 edge scenarios in Nova mode.

These labels are a test oracle, not a model-accuracy measurement. The live test
measures model accuracy separately with labelled conversations.
"""

from typing import Any

from app.chat import edge_cases, service
from app.chat.nova_understanding import LATEST_MESSAGE_PREFIX, NovaUnderstander
from app.chat.session_store import ChatTurn
from app.chat.understanding import Understanding, understand
from app.integrations.bedrock import BedrockModels
from tests.test_nova_understanding import tool_response


class RuleLabelClient:
    def converse(self, **kwargs: Any) -> dict[str, Any]:
        latest = kwargs["messages"][-1]["content"][-1]["text"]
        latest = latest.removeprefix(LATEST_MESSAGE_PREFIX)
        reading = service.understand_with_rules(latest)
        intent = reading.intent
        issue = edge_cases.classify_input(latest, reading)
        if edge_cases._is_off_topic(latest, reading):
            intent = "off-topic"
        elif issue:
            intent = "abusive" if issue == "abuse" else "nonsense"
        short = edge_cases._short_reply(latest, reading)
        answer = (
            "yes"
            if short in edge_cases.HANDOFF_ACCEPTANCES
            else ("no" if short in edge_cases.HANDOFF_DECLINES else None)
        )
        return tool_response(
            intent=intent,
            ref=reading.ref,
            name=reading.name,
            urgent=reading.urgent,
            frustrated=reading.frustrated,
            answer=answer,
            language="ar" if intent == "unsupported-language" else "en",
        )


def fake_understander() -> NovaUnderstander:
    return NovaUnderstander(BedrockModels(RuleLabelClient(), "fake-lite", None))


def fake_understanding(message: str) -> Understanding:
    history: tuple[ChatTurn, ...] = ()
    return understand(message, history, fake_understander())
