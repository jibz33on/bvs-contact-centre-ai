"""Exercise feature metrics through the real chat and document entry points."""

from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from app.chat.nova_understanding import NovaUnderstander
from app.chat.understanding import understand
from app.documents import passport_check
from app.documents.passport_reader import ReadFailed
from app.documents.passport_rules import Verdict
from app.documents.repository import InMemoryDocumentRepository
from app.integrations.bedrock import BedrockModels, user_text
from app.observability import metrics
from tests.nova_fake import RuleLabelClient
from tests.passport_samples import page
from tests.test_chat_passport_check import asked_maria
from tests.test_chat_reply import (
    AISHA,
    GOOD_AISHA_REPLY,
    FakeReplyClient,
    make_service,
    send,
)
from tests.test_chat_upload_turn import PHOTOS
from tests.test_document_intake import FakeStorage, FlakyRepository, intake, two_photos
from tests.test_passport_reader import SCAN, FakeNova, read

pytestmark = pytest.mark.unit


@pytest.fixture
def events(monkeypatch):
    calls = []
    monkeypatch.setattr(
        metrics,
        "emit_metrics",
        lambda values, dimensions=None: calls.append((values, dimensions or {})),
    )
    return calls


@pytest.mark.parametrize(
    "feature", ["chat-understanding", "chat-reply", "passport-reading"]
)
@pytest.mark.parametrize(
    "reason", [None, "timeout", "throttled", "bad_answer", "error"]
)
def test_nova_feature_metrics(events, feature, reason):
    error = {
        "timeout": ReadTimeoutError(endpoint_url="private test detail"),
        "throttled": ClientError(
            {"Error": {"Code": "ThrottlingException"}}, "Converse"
        ),
        "error": ClientError({"Error": {"Code": "AccessDeniedException"}}, "Converse"),
    }.get(reason)
    if feature == "chat-understanding":
        client = (
            Mock(converse=Mock(side_effect=error))
            if error
            else FakeNova("unusable")
            if reason == "bad_answer"
            else RuleLabelClient()
        )
        result = understand(
            AISHA, (), NovaUnderstander(BedrockModels(client, "test", None))
        )
        assert (result.source == "nova") == (reason is None)
    elif feature == "chat-reply":
        client = (
            Mock(converse=Mock(side_effect=error))
            if error
            else FakeReplyClient(
                "unusable" if reason == "bad_answer" else GOOD_AISHA_REPLY
            )
        )
        result = send(make_service(client), AISHA)
        assert result.meta.fallback == (reason is not None)
    else:
        client = FakeNova(
            "unusable" if reason == "bad_answer" else {"files": []}, error
        )
        if reason:
            with pytest.raises(ReadFailed):
                read(client, SCAN)
        else:
            read(client, SCAN)

    calls = [
        (values, dims) for values, dims in events if dims.get("Feature") == feature
    ]
    counts = [(values, dims) for values, dims in calls if "AiCalls" in values]
    [(values, dims)] = counts
    assert dims == {"Feature": feature}
    assert values["AiCalls"] == (1, "Count")
    latency, unit = values["AiLatency"]
    assert latency >= 0 and unit == "Milliseconds"
    assert [event for event in calls if "AiFailures" in event[0]] == (
        [({"AiFailures": (1, "Count")}, {"Feature": feature, "Reason": reason})]
        if reason
        else []
    )
    assert [event for event in calls if "AiFallbacks" in event[0]] == (
        [({"AiFallbacks": (1, "Count")}, {"Feature": feature})]
        if reason and feature.startswith("chat-")
        else []
    )


def test_primary_failure_counts_even_when_the_fallback_model_answers(events):
    client = Mock(
        converse=Mock(
            side_effect=[
                ClientError({"Error": {"Code": "ModelTimeoutException"}}, "Converse"),
                FakeReplyClient(GOOD_AISHA_REPLY).converse(),
            ]
        )
    )
    reply = BedrockModels(client, "primary", "secondary").converse(
        [user_text("test")], feature="chat-reply"
    )

    assert reply.model_id == "secondary"
    assert sum("AiCalls" in values for values, _ in events) == 2
    assert [dims for values, dims in events if "AiFailures" in values] == [
        {"Feature": "chat-reply", "Reason": "timeout"}
    ]
    assert not any("AiFallbacks" in values for values, _ in events)


@pytest.mark.parametrize(
    "outcome",
    [
        "good",
        "problem",
        "expiring",
        "needs_back_page",
        "unreadable",
        "wrong_document",
        "not_checked",
    ],
)
def test_passport_check_outcome(events, monkeypatch, outcome):
    chat = asked_maria(
        ReadFailed("private test detail") if outcome == "not_checked" else (page(),)
    )
    if outcome != "not_checked":
        monkeypatch.setattr(
            passport_check,
            "decide",
            lambda *_: Verdict(
                outcome, "name_mismatch" if outcome == "problem" else None
            ),
        )

    chat.upload(PHOTOS)

    assert [
        (values, dims) for values, dims in events if "PassportChecks" in values
    ] == [({"PassportChecks": (1, "Count")}, {"Outcome": outcome})]


def test_passport_save_failure_counts_only_not_checked(events, monkeypatch):
    chat = asked_maria((page(),))
    monkeypatch.setattr(
        chat.documents, "record_check", Mock(side_effect=RuntimeError("private"))
    )

    chat.upload(PHOTOS)

    assert [
        (values, dims) for values, dims in events if "PassportChecks" in values
    ] == [({"PassportChecks": (1, "Count")}, {"Outcome": "not_checked"})]


@pytest.mark.parametrize(
    ("outcome", "failure"),
    [
        ("received", None),
        ("rejected", None),
        ("not_saved", "storage"),
        ("not_saved", "database"),
    ],
)
def test_document_upload_outcome(events, outcome, failure):
    storage = FakeStorage(fail_on=2 if failure == "storage" else None)
    repository = (
        FlakyRepository(2) if failure == "database" else InMemoryDocumentRepository()
    )

    intake(storage, repository).receive(
        "BVS-10102", "passport", [] if outcome == "rejected" else two_photos()
    )

    assert events == [({"DocumentUploads": (1, "Count")}, {"Outcome": outcome})]


def test_broken_emitter_does_not_change_reply_or_log_exception_details(
    monkeypatch, caplog
):
    monkeypatch.setattr(
        metrics, "emit_metrics", Mock(side_effect=RuntimeError("private test detail"))
    )

    result = send(make_service(FakeReplyClient(GOOD_AISHA_REPLY)), AISHA)

    assert result.meta.source == "nova"
    assert "private test detail" not in caplog.text
    assert "metric emission failed" in caplog.text
