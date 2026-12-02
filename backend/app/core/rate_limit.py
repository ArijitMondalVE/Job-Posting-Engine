import time
from collections import defaultdict, deque


class LoginRateLimiter:
    """Simple sliding-window rate limiter for login attempts."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> None:
        cutoff = now - self.window_seconds
        bucket = self._attempts[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    def is_limited(self, key: str) -> bool:
        """Return True if the key has exceeded the allowed login attempts."""
        now = time.monotonic()
        self._prune(key, now)
        return len(self._attempts[key]) >= self.max_attempts

    def record_failure(self, key: str) -> None:
        """Record a failed login attempt for the key."""
        now = time.monotonic()
        self._prune(key, now)
        self._attempts[key].append(now)

    def reset(self, key: str | None = None) -> None:
        """Clear recorded attempts for a key or all keys."""
        if key is None:
            self._attempts.clear()
        else:
            self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()
