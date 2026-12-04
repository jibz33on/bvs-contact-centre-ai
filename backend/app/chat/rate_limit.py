"""A small per-client rate limit for the chat, so one visitor cannot use up the Bedrock quota.

In memory, which is right for one server process. Behind a load balancer with several
processes, this would move to Redis or the load balancer itself.
"""

import threading
import time
from collections.abc import Callable


class SlidingWindowRateLimiter:
    """Allows `limit` requests per client in any `window_seconds` period."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        # Private, lock-guarded table, updated in place: copying it on every request would make
        # each check cost O(clients) while holding the lock.
        self._hits: dict[str, tuple[float, ...]] = {}
        self._last_prune = clock()
        self._lock = threading.Lock()

    def check(self, key: str) -> float | None:
        """Record a request. Returns None if allowed, else the seconds until the client may retry."""
        with self._lock:
            now = self._clock()
            self._prune_if_due(now)
            recent = tuple(t for t in self._hits.get(key, ()) if now - t < self._window)
            if len(recent) >= self._limit:
                self._hits[key] = recent
                return self._window - (now - recent[0])
            self._hits[key] = (*recent, now)
            return None

    def _prune_if_due(self, now: float) -> None:
        """Once per window, forget clients with no recent requests, so the table can't grow forever."""
        if now - self._last_prune < self._window:
            return
        idle = [
            key for key, hits in self._hits.items() if now - hits[-1] >= self._window
        ]
        for key in idle:
            del self._hits[key]
        self._last_prune = now
