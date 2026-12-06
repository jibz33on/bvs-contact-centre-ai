"""Approved warm prompts avoid wording calls only on calm turns."""

from dataclasses import replace
from uuid import UUID

import pytest

from app.cases.applications import InMemoryApplicationRepository
from app.chat.fast_replies import fast_reply
from app.chat.policy import decide
from app.chat.session_store import SessionMemory
from app.chat.understanding import understand_with_rules


@pytest.mark.parametrize(
    "message,memory",
    [
        ("Hello", SessionMemory()),
        ("status", SessionMemory()),
        ("Aisha Khan", SessionMemory(pending="status")),
        ("no idea", SessionMemory(pending="status")),
    ],
)
def test_three_stable_warm_variants(message: str, memory: SessionMemory) -> None:
    result = decide(
        message, understand_with_rules(message), memory, InMemoryApplicationRepository()
    )
    variants = [fast_reply(result, str(UUID(int=1)), n) for n in range(3)]
    assert all(v is not None for v in variants)
    assert len({v.reply for v in variants}) == 3
    assert all(v.reply_source == "template" for v in variants)
    assert variants[0] == fast_reply(result, str(UUID(int=1)), 0)
    if result.outcome == "ask_for_reference":
        assert all("Aisha" in v.reply and "BVS" in v.reply for v in variants)


@pytest.mark.parametrize("flag", ["urgent", "frustrated"])
def test_upset_prompts_keep_nova(flag: str) -> None:
    result = decide(
        "status",
        understand_with_rules("status"),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )
    result = replace(
        result, understood=result.understood.model_copy(update={flag: True})
    )
    assert fast_reply(result, str(UUID(int=1)), 0) is None


def test_case_answers_keep_nova() -> None:
    result = decide(
        "Aisha Khan BVS-10234 status",
        understand_with_rules("Aisha Khan BVS-10234 status"),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )
    assert fast_reply(result, str(UUID(int=1)), 0) is None


def test_complaint_name_prompt_is_never_fast_even_without_mood_flag() -> None:
    result = decide(
        "my visa is late",
        understand_with_rules("my visa is late"),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )
    assert fast_reply(result, str(UUID(int=1)), 0) is None


def test_service_fast_path_skips_wording_and_reports_template() -> None:
    from tests.test_chat_reply import FakeReplyClient, make_service, send

    client = FakeReplyClient("This must not be used")
    response = send(make_service(client), "Hello")
    assert client.calls == []
    assert response.meta.source == "template" and not response.meta.fallback
    assert "How can I help you today?" in response.reply


def test_service_upset_prompt_still_calls_nova() -> None:
    from tests.test_chat_reply import FakeReplyClient, make_service, send

    client = FakeReplyClient("I'm sorry about the delay. Could I have your full name?")
    response = send(make_service(client), "my visa is late")
    assert len(client.calls) == 1
    assert response.meta.source == "nova"


@pytest.mark.parametrize(
    "message", ["I want to upload my passport", "How do I upload documents?"]
)
def test_upload_name_prompt_keeps_its_own_reason(message: str) -> None:
    result = decide(
        message,
        understand_with_rules(message),
        SessionMemory(),
        InMemoryApplicationRepository(),
    )
    variants = [fast_reply(result, str(UUID(int=1)), n) for n in range(3)]

    assert all(v is not None and v.reply == result.reply for v in variants)
    assert all(v.reply_source == "template" for v in variants)
    assert result.reply.startswith("Sure. So I attach it to the right application,")
