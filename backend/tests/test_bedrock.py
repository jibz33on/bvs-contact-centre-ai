"""Unit tests for the Bedrock integration. No AWS calls."""

from typing import Any
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from app.integrations.bedrock import (
    BedrockModels,
    BedrockUnavailableError,
    assistant_text,
    user_image,
    user_text,
)

PRIMARY = "primary-model"
FALLBACK = "fallback-model"


def converse_response(
    text: str, input_tokens: int = 7, output_tokens: int = 3
) -> dict[str, Any]:
    return {
        "output": {"message": {"role": "assistant", "content": [{"text": text}]}},
        "usage": {"inputTokens": input_tokens, "outputTokens": output_tokens},
    }


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "test"}}, "Converse")


@pytest.fixture
def client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def models(client: MagicMock) -> BedrockModels:
    return BedrockModels(client, PRIMARY, FALLBACK)


@pytest.mark.unit
def test_converse_uses_primary_model_and_returns_reply(
    client: MagicMock, models: BedrockModels
) -> None:
    client.converse.return_value = converse_response("Hello", 12, 4)

    reply = models.converse([user_text("Hi")], system="Be brief.", max_tokens=50)

    assert reply.text == "Hello"
    assert reply.model_id == PRIMARY
    assert (reply.input_tokens, reply.output_tokens) == (12, 4)
    assert reply.latency_ms >= 0
    client.converse.assert_called_once_with(
        modelId=PRIMARY,
        messages=[user_text("Hi")],
        inferenceConfig={"maxTokens": 50, "temperature": 0.2},
        system=[{"text": "Be brief."}],
    )


@pytest.mark.unit
def test_converse_omits_system_prompt_when_not_given(
    client: MagicMock, models: BedrockModels
) -> None:
    client.converse.return_value = converse_response("ok")

    models.converse([user_text("Hi")])

    assert "system" not in client.converse.call_args.kwargs


@pytest.mark.unit
@pytest.mark.parametrize(
    "error",
    [
        client_error("ThrottlingException"),
        client_error("ServiceUnavailableException"),
        client_error("ModelTimeoutException"),
        ReadTimeoutError(endpoint_url="https://bedrock.test"),
    ],
)
def test_converse_falls_back_when_primary_is_throttled_or_unavailable(
    client: MagicMock, models: BedrockModels, error: Exception
) -> None:
    client.converse.side_effect = [error, converse_response("from fallback")]

    reply = models.converse([user_text("Hi")])

    assert reply.text == "from fallback"
    assert reply.model_id == FALLBACK
    assert [c.kwargs["modelId"] for c in client.converse.call_args_list] == [
        PRIMARY,
        FALLBACK,
    ]


@pytest.mark.unit
@pytest.mark.parametrize("code", ["ValidationException", "AccessDeniedException"])
def test_converse_does_not_fall_back_on_request_or_permission_errors(
    client: MagicMock, models: BedrockModels, code: str
) -> None:
    client.converse.side_effect = client_error(code)

    with pytest.raises(ClientError):
        models.converse([user_text("Hi")])

    client.converse.assert_called_once()


@pytest.mark.unit
def test_converse_raises_unavailable_when_both_models_fail(
    client: MagicMock, models: BedrockModels
) -> None:
    client.converse.side_effect = [
        client_error("ThrottlingException"),
        client_error("ThrottlingException"),
    ]

    with pytest.raises(BedrockUnavailableError):
        models.converse([user_text("Hi")])


@pytest.mark.unit
def test_converse_joins_multiple_text_blocks(
    client: MagicMock, models: BedrockModels
) -> None:
    client.converse.return_value = {
        "output": {"message": {"content": [{"text": "Hello "}, {"text": "there"}]}},
        "usage": {},
    }

    reply = models.converse([user_text("Hi")])

    assert reply.text == "Hello there"
    assert (reply.input_tokens, reply.output_tokens) == (0, 0)


@pytest.mark.unit
def test_message_builders_use_converse_format() -> None:
    assert assistant_text("ok") == {"role": "assistant", "content": [{"text": "ok"}]}
    assert user_image(b"png-bytes", "png", "Read this") == {
        "role": "user",
        "content": [
            {"image": {"format": "png", "source": {"bytes": b"png-bytes"}}},
            {"text": "Read this"},
        ],
    }


@pytest.mark.unit
def test_converse_emits_latency_per_model_and_fallback_metrics(
    client: MagicMock, models: BedrockModels, caplog: pytest.LogCaptureFixture
) -> None:
    client.converse.side_effect = [
        client_error("ThrottlingException"),
        converse_response("from fallback"),
    ]

    with caplog.at_level("INFO", logger="bvs.metrics"):
        models.converse([user_text("Hi")])

    emf = [r.emf for r in caplog.records if hasattr(r, "emf")]
    assert {"ModelFallbacks": 1} == {
        k: v for k, v in emf[0].items() if k == "ModelFallbacks"
    }
    assert emf[1]["ModelId"] == FALLBACK
    assert emf[1]["ModelLatency"] >= 0
