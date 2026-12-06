"""Shared isolated chat API fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.cases.applications import InMemoryApplicationRepository
from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.config import get_settings
from app.main import app
from app.routes import chat
from app.routes import documents as documents_route

RATE_LIMIT = 3


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if metafunc.module.__name__.endswith("test_chat_edge_cases"):
        metafunc.parametrize("edge_mode", ["rules", "nova"], indirect=True)


@pytest.fixture(autouse=True)
def no_real_nova(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Unit tests never reach Bedrock, even through the real chat dependencies."""
    monkeypatch.setenv("CHAT_NOVA_ENABLED", "false")
    monkeypatch.setenv("CHAT_REPLY_ENABLED", "false")
    monkeypatch.setenv("DOCUMENT_CHECK_ENABLED", "false")
    caches = (
        get_settings,
        chat.get_chat_nova,
        chat.get_chat_responder,
        chat.get_chat_service,
        documents_route._checker,
    )
    for cached in caches:
        cached.cache_clear()
    yield
    for cached in caches:
        cached.cache_clear()


@pytest.fixture(autouse=True)
def edge_mode(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    mode = getattr(request, "param", "rules")
    if mode == "nova":
        from tests import test_chat_policy
        from tests.nova_fake import fake_understanding

        monkeypatch.setattr(
            test_chat_policy, "understand_with_rules", fake_understanding
        )
    return mode


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store(clock: FakeClock) -> InMemorySessionStore:
    return InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=clock)


@pytest.fixture
def client(store: InMemorySessionStore, edge_mode: str) -> Iterator[TestClient]:
    from tests.nova_fake import fake_understander

    service = ChatService(
        store,
        history_turns=10,
        repository=InMemoryApplicationRepository(),
        nova=fake_understander() if edge_mode == "nova" else None,
    )
    limiter = SlidingWindowRateLimiter(
        limit=RATE_LIMIT, window_seconds=60, clock=FakeClock()
    )
    app.dependency_overrides[chat.get_chat_service] = lambda: service
    app.dependency_overrides[chat.get_rate_limiter] = lambda: limiter
    yield TestClient(app)
    app.dependency_overrides.clear()
