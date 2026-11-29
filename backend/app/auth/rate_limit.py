"""In-memory limit on login attempts (spec 5.6).

State lives in this process: it is correct for the single instance the
application runs on, and it resets when the process restarts.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class LoginRateLimiter:
    """Allow at most `max_attempts` per key within a sliding window."""

    def __init__(
        self,
        max_attempts: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._clock = clock
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def attempt(self, key: str) -> int | None:
        """Count one attempt for `key`.

        Returns None when the attempt may go ahead. When the key is over the
        limit, returns the whole seconds to wait and does not count the attempt,
        so retrying while blocked does not extend the block.
        """
        with self._lock:
            now = self._clock()
            self._forget_expired(now)
            attempts = self._attempts.setdefault(key, deque())
            if len(attempts) >= self._max_attempts:
                return math.ceil(attempts[0] + self._window_seconds - now)
            attempts.append(now)
            return None

    def reset(self, key: str) -> None:
        """Forget the attempts for `key`, after a successful login."""
        with self._lock:
            self._attempts.pop(key, None)

    def __len__(self) -> int:
        """Number of keys currently tracked."""
        with self._lock:
            return len(self._attempts)

    def _forget_expired(self, now: float) -> None:
        cutoff = now - self._window_seconds
        for key in list(self._attempts):
            attempts = self._attempts[key]
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if not attempts:
                del self._attempts[key]
