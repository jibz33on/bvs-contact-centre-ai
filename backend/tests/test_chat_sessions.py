"""Chat session store, history trimming and rate limiter. No AWS calls."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.schemas import ChatRequest
from app.chat.service import ChatService
from app.chat.session_store import ChatSession, ChatTurn, InMemorySessionStore


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def request(
    message: str, session_id: str | None = None, message_id: str = ""
) -> ChatRequest:
    return ChatRequest.model_validate(
        {
            "sessionId": session_id,
            "message": message,
            "clientMessageId": message_id or "00000000-0000-4000-8000-000000000001",
        }
    )


@pytest.mark.unit
def test_store_returns_a_saved_session() -> None:
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=FakeClock())
    session = ChatSession(id="a", turns=(ChatTurn("customer", "Hi"),))

    store.save(session)

    assert store.get("a") == session


@pytest.mark.unit
def test_store_forgets_sessions_idle_longer_than_the_ttl() -> None:
    clock = FakeClock()
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=clock)
    store.save(ChatSession(id="a"))

    clock.now += 61

    assert store.get("a") is None


@pytest.mark.unit
def test_store_keeps_active_sessions_alive() -> None:
    clock = FakeClock()
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=clock)
    store.save(ChatSession(id="a"))

    clock.now += 50
    assert store.get("a") is not None
    clock.now += 50

    assert store.get("a") is not None


@pytest.mark.unit
def test_store_drops_the_least_recently_used_session_when_full() -> None:
    clock = FakeClock()
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=2, clock=clock)
    store.save(ChatSession(id="a"))
    clock.now += 1
    store.save(ChatSession(id="b"))
    clock.now += 1
    store.get("a")  # "a" is now more recent than "b"
    clock.now += 1

    store.save(ChatSession(id="c"))

    assert store.get("b") is None
    assert store.get("a") is not None
    assert store.get("c") is not None


@pytest.mark.unit
def test_service_keeps_only_the_most_recent_turns() -> None:
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=FakeClock())
    service = ChatService(store, history_turns=2)
    session_id = str(service.handle(request("one")).session_id)

    for i, text in enumerate(["two", "three"], start=2):
        service.handle(
            request(text, session_id, f"00000000-0000-4000-8000-00000000000{i}")
        )

    session = store.get(session_id)
    assert session is not None
    assert [t.text for t in session.turns if t.role == "customer"] == ["two", "three"]
    assert len(session.turns) == 4


@pytest.mark.unit
def test_service_does_not_change_a_session_object_it_already_saved() -> None:
    store = InMemorySessionStore(ttl_seconds=60, max_sessions=10, clock=FakeClock())
    service = ChatService(store, history_turns=10)
    session_id = str(service.handle(request("one")).session_id)
    before = store.get(session_id)
    assert before is not None

    service.handle(request("two", session_id, "00000000-0000-4000-8000-000000000002"))

    assert len(before.turns) == 2


@pytest.mark.unit
def test_rate_limiter_allows_up_to_the_limit_then_blocks() -> None:
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, clock=FakeClock())

    assert limiter.check("ip") is None
    assert limiter.check("ip") is None
    retry_after = limiter.check("ip")

    assert retry_after is not None
    assert 0 < retry_after <= 60


@pytest.mark.unit
def test_rate_limiter_counts_each_client_separately() -> None:
    limiter = SlidingWindowRateLimiter(limit=1, window_seconds=60, clock=FakeClock())

    assert limiter.check("ip-1") is None
    assert limiter.check("ip-2") is None


@pytest.mark.unit
def test_rate_limiter_allows_again_once_the_window_has_passed() -> None:
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.check("ip")

    clock.now += 61

    assert limiter.check("ip") is None


class SlowStore(InMemorySessionStore):
    """Widens the gap between reading and saving a session, so a race would show up."""

    def get(self, session_id: str) -> ChatSession | None:
        session = super().get(session_id)
        time.sleep(0.05)
        return session


@pytest.mark.unit
def test_concurrent_retries_of_one_message_add_a_single_turn() -> None:
    store = SlowStore(ttl_seconds=60, max_sessions=10)
    service = ChatService(store, history_turns=10)
    session_id = str(service.handle(request("one")).session_id)
    retry = request("two", session_id, "00000000-0000-4000-8000-000000000002")

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(service.handle, [retry, retry]))

    assert replies[0] == replies[1]
    session = store.get(session_id)
    assert session is not None
    assert [t.text for t in session.turns if t.role == "customer"] == ["one", "two"]


@pytest.mark.unit
def test_concurrent_messages_in_one_session_are_all_kept() -> None:
    store = SlowStore(ttl_seconds=60, max_sessions=10)
    service = ChatService(store, history_turns=10)
    session_id = str(service.handle(request("one")).session_id)
    messages = [
        request(text, session_id, f"00000000-0000-4000-8000-00000000001{i}")
        for i, text in enumerate(["two", "three"])
    ]

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(service.handle, messages))

    session = store.get(session_id)
    assert session is not None
    customer = [t.text for t in session.turns if t.role == "customer"]
    assert sorted(customer) == ["one", "three", "two"]
