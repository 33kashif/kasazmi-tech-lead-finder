"""Thread-safe outbound rate limiter protecting free community APIs (e.g., Overpass)."""

from __future__ import annotations

from datetime import datetime, timezone
import threading
import time


class RateLimitExceededError(Exception):
    """Raised when the configured daily soft cap or cooldown limit is exceeded."""


class OutboundRateLimiter:
    """Enforces a minimum interval between requests and a daily soft cap per provider."""

    def __init__(
        self,
        *,
        min_interval_seconds: float = 5.0,
        daily_max_requests: int = 60,
    ) -> None:
        self._min_interval = max(0.0, float(min_interval_seconds))
        self._daily_max = max(1, int(daily_max_requests))
        self._lock = threading.Lock()
        self._last_request_monotonic: float | None = None
        self._window_day: str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self._requests_today: int = 0

    def _roll_day_if_needed(self) -> None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self._window_day:
            self._window_day = today
            self._requests_today = 0

    def acquire(self, *, block: bool = False) -> None:
        """Check rate limit before an outbound API call; raises if throttled and not blocking."""
        with self._lock:
            self._roll_day_if_needed()
            if self._requests_today >= self._daily_max:
                raise RateLimitExceededError(
                    f"Daily Overpass request cap ({self._daily_max}) reached to respect public server policies. Try again tomorrow or use cached results."
                )

            now = time.monotonic()
            if self._last_request_monotonic is not None and self._min_interval > 0:
                elapsed = now - self._last_request_monotonic
                wait_seconds = self._min_interval - elapsed
                if wait_seconds > 0:
                    if not block:
                        raise RateLimitExceededError(
                            f"Please wait {wait_seconds:.1f}s before sending another Overpass query."
                        )
                    time.sleep(wait_seconds)
                    now = time.monotonic()

            self._last_request_monotonic = now
            self._requests_today += 1

    def stats(self) -> dict[str, int | float | str]:
        with self._lock:
            self._roll_day_if_needed()
            return {
                "day_utc": self._window_day,
                "requests_today": self._requests_today,
                "daily_max_requests": self._daily_max,
                "min_interval_seconds": self._min_interval,
            }

    def reset(self) -> None:
        """Reset limiter counters (used by automated tests)."""
        with self._lock:
            self._last_request_monotonic = None
            self._requests_today = 0
            self._window_day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
