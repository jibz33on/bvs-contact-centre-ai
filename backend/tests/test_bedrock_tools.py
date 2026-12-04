"""Tool calls are additive; understanding never fails over to Pro."""

from unittest.mock import Mock

import pytest
from botocore.exceptions import ReadTimeoutError

from app.integrations.bedrock import BedrockModels, user_text
from tests.test_nova_understanding import tool_response

pytestmark = pytest.mark.unit


def test_converse_passes_tool_config_and_reads_tool_input() -> None:
    client = Mock()
    client.converse.return_value = tool_response()
    models = BedrockModels(client, "lite", None)
    config = {"tools": []}
    reply = models.converse([user_text("status")], tool_config=config)
    assert client.converse.call_args.kwargs["toolConfig"] == config
    assert reply.stop_reason == "tool_use"
    assert reply.tool_input["intent"] == "status" and reply.text == ""


def test_no_fallback_model_means_only_one_call() -> None:
    client = Mock()
    client.converse.side_effect = ReadTimeoutError(endpoint_url="test")
    with pytest.raises(ReadTimeoutError):
        BedrockModels(client, "lite", None).converse([user_text("status")])
    assert client.converse.call_count == 1
