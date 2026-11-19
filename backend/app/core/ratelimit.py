"""In-memory sliding-window rate limiter.

Honest limits: state is per process, so it protects a single instance (our free-tier topology).
With several instances use a shared store (Redis) or an edge limiter (docs/security.md).
"""

import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    MAX_KEYS = 10_000  # bounds memory against attackers rotating keys

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float) -> float | None:
        """Record a hit. Return None if allowed, else seconds until the next request is allowed."""
        now = self._clock()
        with self._lock:
            if len(self._hits) >= self.MAX_KEYS and key not in self._hits:
                self._evict(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - window_s:
                hits.popleft()
            if len(hits) >= limit:
                return max(hits[0] + window_s - now, 0.001)
            hits.append(now)
            return None

    def _evict(self, now: float) -> None:
        for k in [k for k, h in self._hits.items() if not h or h[-1] <= now - 3600]:
            del self._hits[k]
        if len(self._hits) >= self.MAX_KEYS:  # still full: drop the oldest half
            for k in list(self._hits)[: self.MAX_KEYS // 2]:
                del self._hits[k]
