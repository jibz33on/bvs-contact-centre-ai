"""Nova labels are untrusted input; these tests never call AWS."""

from itertools import pairwise
from typing import Any
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from app.chat.nova_understanding import NovaUnderstander, NovaUnderstanding
from app.chat.session_store import ChatTurn
from app.chat.understanding import understand, understand_with_rules
from app.integrations.bedrock import BedrockModels, BedrockUnavailableError

pytestmark = pytest.mark.unit


def tool_response(**changes: Any) -> dict[str, Any]:
    values = {
        "intent": "status",
        "name": None,
        "ref": None,
        "urgent": False,
        "frustrated": False,
        "language": "en",
        "answer": None,
    }
    values.update(changes)
    return {
        "stopReason": "tool_use",
        "output": {
            "message": {
                "content": [
                    {
                        "toolUse": {
                            "name": "record_understanding",
                            "toolUseId": "test",
                            "input": values,
                        }
                    }
                ]
            }
        },
    }


def fake_nova(response: dict[str, Any] | Exception) -> tuple[NovaUnderstander, Mock]:
    client = Mock()
    if isinstance(response, Exception):
        client.converse.side_effect = response
    else:
        client.converse.return_value = response
    return NovaUnderstander(BedrockModels(client, "nova-lite", None)), client


def test_valid_tool_output_and_forced_tool_schema() -> None:
    nova, client = fake_nova(tool_response())
    result = understand("I submitted my visa application last week", (), nova)
    assert result.intent == "status" and result.source == "nova"
    request = client.converse.call_args.kwargs
    assert request["modelId"] == "nova-lite"
    assert request["inferenceConfig"] == {"temperature": 0, "maxTokens": 300}
    assert request["toolConfig"]["toolChoice"] == {
        "tool": {"name": "record_understanding"}
    }
    schema = request["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"]
    assert schema == NovaUnderstanding.model_json_schema()


@pytest.mark.parametrize(
    "response",
    [
        tool_response(intent="book-without-checking"),
        tool_response(urgent="false"),
        tool_response(language="English"),
        tool_response(answer="perhaps"),
        tool_response(name=123),
        tool_response(extra_field="should be rejected"),
        {
            "stopReason": "end_turn",
            "output": {"message": {"content": [{"text": "status"}]}},
        },
        {"stopReason": "tool_use", "output": {"message": {"content": []}}},
        {},
    ],
)
def test_invalid_tool_output_uses_exact_rules_fallback(
    response: dict[str, Any],
) -> None:
    nova, _ = fake_nova(response)
    assert understand("Status BVS-10234", (), nova) == understand_with_rules(
        "Status BVS-10234"
    )


@pytest.mark.parametrize(
    "error,code",
    [
        (TimeoutError("private message"), "timeout"),
        (ReadTimeoutError(endpoint_url="private message"), "timeout"),
        (BedrockUnavailableError("private message"), "unavailable"),
        (
            ClientError(
                {
                    "Error": {
                        "Code": "AccessDeniedException",
                        "Message": "private message",
                    }
                },
                "Converse",
            ),
            "unavailable",
        ),
        (RuntimeError("private message"), "unavailable"),
    ],
)
def test_nova_unavailable_uses_rules_without_logging_content(
    error: Exception, code: str, caplog: pytest.LogCaptureFixture
) -> None:
    nova, client = fake_nova(error)
    result = understand("Status BVS-10234", (), nova)
    assert result == understand_with_rules("Status BVS-10234")
    assert code in caplog.text and "private message" not in caplog.text
    assert "BVS-10234" not in caplog.text and client.converse.call_count == 1


@pytest.mark.parametrize(
    "message,name,ref,expected_name,expected_ref",
    [
        ("Yes", "Aisha Khan", "BVS-10234", None, None),
        ("aisha  khan bvs10234", "Aisha Khan", "BVS-10234", "Aisha Khan", "BVS-10234"),
        ("notAisha Khanley BVS-10102", "Aisha Khan", "BVS-10234", None, "BVS-10102"),
        (
            "my name is Omar Haddad. Aisha Khan BVS-10234 BVS-10102",
            "Aisha Khan",
            "BVS-10102",
            "Omar Haddad",
            "BVS-10234",
        ),
    ],
)
def test_identity_guards_only_keep_latest_message_evidence(
    message: str,
    name: str,
    ref: str,
    expected_name: str | None,
    expected_ref: str | None,
) -> None:
    nova, _ = fake_nova(tool_response(name=name, ref=ref))
    history = (ChatTurn("customer", "Aisha Khan BVS-10234"),)
    result = understand(message, history, nova)
    assert (result.name, result.ref) == (expected_name, expected_ref)


def test_history_is_bounded_redacted_and_alternates() -> None:
    nova, client = fake_nova(tool_response())
    history = (
        ChatTurn("customer", "old excluded"),
        ChatTurn("assistant", "old reply"),
        ChatTurn("assistant", "orphan assistant"),
        ChatTurn("customer", "first"),
        ChatTurn("customer", "passport N12345678"),
        ChatTurn("assistant", "question one"),
        ChatTurn("assistant", "Would you like a person?"),
        ChatTurn("customer", "Yes"),
    )
    understand("status 4111 1111 1111 1111", history, nova)
    messages = client.converse.call_args.kwargs["messages"]
    roles = [message["role"] for message in messages]
    assert roles[0] == roles[-1] == "user"
    assert all(a != b for a, b in pairwise(roles))
    text = str(messages)
    assert "old excluded" not in text and "orphan assistant" not in text
    assert "Would you like a person?" in text and "[removed]" in text
    assert "N12345678" not in text and "4111" not in text


@pytest.mark.parametrize("language", ["ar", "fr"])
def test_non_english_label_becomes_unsupported_language(language: str) -> None:
    nova, _ = fake_nova(tool_response(language=language))
    assert understand("bonjour", (), nova).intent == "unsupported-language"


def test_disabled_nova_is_exactly_the_rules() -> None:
    assert understand("Hello", (), None) == understand_with_rules("Hello")


def test_missing_optional_identity_fields_are_valid() -> None:
    response = tool_response()
    values = response["output"]["message"]["content"][0]["toolUse"]["input"]
    del values["name"], values["ref"]
    nova, _ = fake_nova(response)
    result = understand("I submitted my application last week", (), nova)
    assert result.source == "nova" and result.name is result.ref is None


def test_a_different_tool_is_not_accepted() -> None:
    response = tool_response()
    response["output"]["message"]["content"][0]["toolUse"]["name"] = (
        "approve_application"
    )
    nova, _ = fake_nova(response)
    assert understand("Hello", (), nova) == understand_with_rules("Hello")
