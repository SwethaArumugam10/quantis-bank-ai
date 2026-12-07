import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)
T = TypeVar("T")


def backoff_delay(
    attempt: int,
    base: float = 1.0,
    cap: float = 30.0,
    rng: Callable[[], float] | None = None,
) -> float:
    """Return a full-jitter delay capped at an exponential backoff ceiling."""
    return (rng or random.random)() * min(cap, base * 2 ** (attempt - 1))


def retry_call(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 10.0,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    sleep: Callable[[float], None] | None = None,
    rng: Callable[[], float] | None = None,
) -> T:
    attempts = max(1, attempts)
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except retry_on as exc:
            if attempt == attempts:
                raise
            delay = backoff_delay(attempt, base_delay, max_delay, rng)
            logger.warning(
                "retry attempt=%d/%d in %.2fs error_type=%s",
                attempt,
                attempts,
                delay,
                type(exc).__name__,
            )
            (sleep or time.sleep)(delay)
    raise AssertionError("unreachable")
