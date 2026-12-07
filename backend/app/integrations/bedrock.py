"""Amazon Bedrock (Nova) model calls through the Converse API.

The only place the app talks to Bedrock. Calls go to the primary model and switch to the
fallback when the primary is throttled or temporarily unavailable. Only model IDs, token
counts and latency are logged, never prompt or response content.
"""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import get_settings
from app.observability.ai_metrics import AiFeature, ai_failure, observe_ai_call
from app.observability.metrics import emit_safely

logger = logging.getLogger(__name__)

DEFAULT_MAX_TOKENS = 1024
DEFAULT_TEMPERATURE = 0.2
# Errors worth retrying on the fallback model. Anything else (bad request, access denied)
# is a bug or misconfiguration and would fail on the fallback too.
FALLBACK_ERROR_CODES = frozenset(
    {
        "ThrottlingException",
        "ServiceUnavailableException",
        "ModelNotReadyException",
        "ModelTimeoutException",
        "InternalServerException",
    }
)
CLIENT_CONFIG = Config(
    connect_timeout=5,
    read_timeout=60,
    retries={"max_attempts": 2, "mode": "standard"},
)

ImageFormat = Literal["png", "jpeg", "gif", "webp"]
Message = dict[str, Any]


class BedrockUnavailableError(RuntimeError):
    """Neither the primary nor the fallback model could answer."""


class BedrockRuntimeClient(Protocol):
    def converse(self, **kwargs: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ModelReply:
    text: str
    model_id: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    stop_reason: str | None = None
    tool_input: dict[str, Any] | None = None
    tool_name: str | None = None


def user_text(text: str) -> Message:
    return {"role": "user", "content": [{"text": text}]}


def assistant_text(text: str) -> Message:
    return {"role": "assistant", "content": [{"text": text}]}


def user_image(image: bytes, image_format: ImageFormat, prompt: str) -> Message:
    return {
        "role": "user",
        "content": [
            {"image": {"format": image_format, "source": {"bytes": image}}},
            {"text": prompt},
        ],
    }


def _should_fall_back(exc: Exception) -> bool:
    if isinstance(exc, ClientError):
        return exc.response.get("Error", {}).get("Code") in FALLBACK_ERROR_CODES
    return isinstance(exc, BotoCoreError)  # timeouts and connection errors


def _to_reply(response: dict[str, Any], model_id: str, latency_ms: int) -> ModelReply:
    content = response["output"]["message"]["content"]
    text = "".join(block.get("text", "") for block in content)
    usage = response.get("usage", {})
    tool = next((block["toolUse"] for block in content if "toolUse" in block), {})
    return ModelReply(
        text=text,
        model_id=model_id,
        input_tokens=usage.get("inputTokens", 0),
        output_tokens=usage.get("outputTokens", 0),
        latency_ms=latency_ms,
        stop_reason=response.get("stopReason"),
        tool_input=tool.get("input"),
        tool_name=tool.get("name"),
    )


class BedrockModels:
    def __init__(
        self,
        client: BedrockRuntimeClient,
        primary_model: str,
        fallback_model: str | None,
    ) -> None:
        self._client = client
        self._model_ids = (primary_model, fallback_model)

    def converse(
        self,
        messages: Sequence[Message],
        system: str | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
        tool_config: dict[str, Any] | None = None,
        *,
        feature: AiFeature | None = None,
    ) -> ModelReply:
        request: dict[str, Any] = {
            "messages": list(messages),
            "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
        }
        if system:
            request["system"] = [{"text": system}]
        if tool_config is not None:
            request["toolConfig"] = tool_config

        primary, fallback = self._model_ids
        try:
            return self._call(primary, request, feature)
        except (ClientError, BotoCoreError) as exc:
            if fallback is None or not _should_fall_back(exc):
                raise
            logger.warning(
                "Bedrock %s failed (%s); using fallback %s",
                primary,
                type(exc).__name__,
                fallback,
            )
            emit_safely({"ModelFallbacks": (1, "Count")})
        try:
            return self._call(fallback, request, feature)
        except (ClientError, BotoCoreError) as exc:
            raise BedrockUnavailableError(
                "Both Bedrock models are unavailable"
            ) from exc

    def _call(
        self, model_id: str, request: dict[str, Any], feature: AiFeature | None
    ) -> ModelReply:
        started = time.perf_counter()
        with observe_ai_call(feature):
            response = self._client.converse(modelId=model_id, **request)
            latency_ms = round((time.perf_counter() - started) * 1000)
        try:
            reply = _to_reply(response, model_id, latency_ms)
        except (KeyError, TypeError, AttributeError, ValueError):
            if feature is not None:
                ai_failure(feature, "bad_answer")
            raise
        logger.info(
            "Bedrock call model=%s input_tokens=%d output_tokens=%d latency_ms=%d",
            model_id,
            reply.input_tokens,
            reply.output_tokens,
            latency_ms,
        )
        emit_safely(
            {"ModelLatency": (latency_ms, "Milliseconds")},
            dimensions={"ModelId": model_id},
        )
        return reply


@lru_cache
def get_bedrock_models() -> BedrockModels:
    """The app-wide Bedrock client, created on first use so startup never depends on AWS."""
    settings = get_settings()
    client = boto3.client(
        "bedrock-runtime", region_name=settings.aws_region, config=CLIENT_CONFIG
    )
    return BedrockModels(
        client, settings.bedrock_model_primary, settings.bedrock_model_fallback
    )


def chat_bedrock_models(
    region: str, model: str, timeout_seconds: int, fallback_model: str | None = None
) -> BedrockModels:
    """One attempt per model, so a slow chat reply falls back to the template quickly."""
    config = Config(
        connect_timeout=3,
        read_timeout=timeout_seconds,
        retries={"total_max_attempts": 1, "mode": "standard"},
    )
    client = boto3.client("bedrock-runtime", region_name=region, config=config)
    return BedrockModels(client, model, fallback_model)
