"""
utils/retry.py (v6.2) — per-node retry policy with backoff + metrics.

Wrap a graph node so transient failures (LLM hiccups, network) are retried,
and the retry count is recorded to observability. Configurable via env:
  NODE_MAX_RETRIES (default 2), NODE_RETRY_BACKOFF (default 1.5s base).
"""
from __future__ import annotations
import os
import time
import functools
from typing import Callable

from app.utils.logger import log_warning
from app.utils.metrics import record


def with_retry(name: str = "", max_retries: int | None = None,
               backoff: float | None = None) -> Callable:
    mr = int(os.getenv("NODE_MAX_RETRIES", str(max_retries if max_retries is not None else 2)))
    bo = float(os.getenv("NODE_RETRY_BACKOFF", str(backoff if backoff is not None else 1.5)))

    def deco(fn: Callable) -> Callable:
        node_name = name or getattr(fn, "__name__", "node")

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            attempt = 0
            last_exc = None
            while attempt <= mr:
                try:
                    result = fn(*args, **kwargs)
                    if attempt:
                        record("node_retry", node=node_name, retry_count=attempt, outcome="recovered")
                    return result
                except Exception as e:  # noqa: BLE001
                    last_exc = e
                    attempt += 1
                    if attempt > mr:
                        break
                    log_warning(f"{node_name} failed (attempt {attempt}/{mr}) — retrying: {e}")
                    time.sleep(bo * attempt)
            record("node_retry", node=node_name, retry_count=mr, outcome="failed")
            raise last_exc  # type: ignore[misc]

        return wrapper
    return deco
