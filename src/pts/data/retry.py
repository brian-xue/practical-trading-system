"""Retry helper.

Adapted from the legacy system (brian-xue/personal-trading-system@a5dea84,
app/providers/retry.py): same back-off schedule and Retry-After handling, generalised
so it also covers plain ``requests`` HTTP errors used by the free-data loaders.
"""

from __future__ import annotations

import time
from collections.abc import Callable

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _status_of(exc: Exception) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
    return status if isinstance(status, int) else None


def _is_network_error(exc: Exception) -> bool:
    try:
        from requests.exceptions import ConnectionError as RConnErr
        from requests.exceptions import Timeout
    except ImportError:  # pragma: no cover
        return False
    return isinstance(exc, (RConnErr, Timeout))


def call_with_retry[T](operation: Callable[[], T], sleep: Callable[[float], None] = time.sleep) -> T:
    delays = (0.5, 1.0, 2.0)
    for attempt in range(4):
        try:
            return operation()
        except Exception as exc:
            retryable = _status_of(exc) in RETRYABLE_STATUS_CODES or _is_network_error(exc)
            if not retryable or attempt == 3:
                raise
            delay = delays[attempt]
            response = getattr(exc, "response", None)
            headers = getattr(response, "headers", None) or {}
            retry_after = headers.get("Retry-After") if hasattr(headers, "get") else None
            if retry_after:
                try:
                    delay = min(float(retry_after), 30.0)
                except ValueError:
                    pass
            sleep(delay)
    raise AssertionError("retry loop exhausted")
