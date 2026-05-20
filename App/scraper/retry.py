"""Exponential backoff retry decorator."""

from __future__ import annotations

import asyncio
import functools
import logging
from typing import Callable

logger = logging.getLogger(__name__)


def async_retry(max_retries: int = 3, base_delay: float = 1.0,
                backoff_factor: float = 2.0):
    """Decorator: retry async function with exponential backoff."""

    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    if attempt < max_retries:
                        delay = base_delay * (backoff_factor ** attempt)
                        logger.warning(
                            "%s attempt %d/%d failed: %s. Retrying in %.1fs...",
                            func.__name__, attempt + 1, max_retries, e, delay,
                        )
                        await asyncio.sleep(delay)
            raise last_error  # type: ignore[misc]

        return wrapper

    return decorator
