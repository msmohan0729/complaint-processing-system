"""LLM client construction and a logged retry policy for transient failures."""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from langchain_core.runnables import Runnable, RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from tenacity import (
    RetryCallState,
    Retrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)
from tenacity.wait import wait_base

from .config import Settings

logger = logging.getLogger(__name__)

# Errors that will never succeed on retry (bad key, unknown model, etc.).
# "not_found" / "no longer available" were added after gemini-2.5-flash started
# returning 404 for new keys and the run spent a minute retrying it for nothing.
_NON_RETRYABLE_MARKERS = (
    "api key not valid",
    "api_key_invalid",
    "permission_denied",
    "not found for api version",
    "is not found",
    "not_found",
    "no longer available",
    "invalid argument",
)


_RETRY_DELAY_PATTERNS = (
    # Gemini JSON payload: "retryDelay": "42s" or 'retryDelay': '42.5s'
    re.compile(r"retryDelay[\"']?\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)s", re.IGNORECASE),
    # Human-readable message: "Please retry in 38.2s."
    re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE),
)


class EmptyLLMResponseError(RuntimeError):
    """The model returned no parsable structured output."""


def _parse_retry_delay(exc: BaseException) -> Optional[float]:
    """Extract Gemini's server-suggested retryDelay (in seconds) from a 429 error, if present."""
    message = str(exc)
    for pattern in _RETRY_DELAY_PATTERNS:
        match = pattern.search(message)
        if match:
            try:
                delay = float(match.group(1))
                if delay > 0:
                    return delay
            except ValueError:
                continue
    return None


class _WaitGeminiRetryDelay(wait_base):
    """Honor Gemini's retryDelay when present (plus a small buffer); otherwise fall back to jittered backoff."""

    def __init__(self, fallback: wait_base, buffer_seconds: float = 1.0, max_wait: float = 90.0):
        self.fallback = fallback
        self.buffer_seconds = buffer_seconds
        self.max_wait = max_wait

    def __call__(self, retry_state: RetryCallState) -> float:
        outcome = retry_state.outcome
        if outcome and outcome.failed:
            exc = outcome.exception()
            if exc is not None:
                server_delay = _parse_retry_delay(exc)
                if server_delay is not None:
                    return min(server_delay + self.buffer_seconds, self.max_wait)
        return self.fallback(retry_state)


def build_llm(settings: Settings) -> ChatGoogleGenerativeAI:
    """Create the Gemini chat model from the settings (model name, API key, temperature)."""
    return ChatGoogleGenerativeAI(
        model=settings.model_name,
        google_api_key=settings.google_api_key,
        temperature=settings.temperature,
        max_retries=1,  # our own logged retry policy below handles the rest
        timeout=120,
    )


def _is_retryable(exc: BaseException) -> bool:
    """Return False for errors that will fail again however often we retry (bad key, unknown model)."""
    message = str(exc).lower()
    return not any(marker in message for marker in _NON_RETRYABLE_MARKERS)


def with_logged_retry(runnable: Runnable, task_name: str, settings: Settings) -> Runnable:
    """Wrap a runnable so transient errors (rate limits, timeouts, malformed output)
    are retried with exponential backoff, and every retry is logged."""
    task_logger = logging.getLogger(f"{__name__}.{task_name}")

    def _invoke(inputs: dict[str, Any]) -> Any:
        wait_policy = _WaitGeminiRetryDelay(fallback=wait_exponential_jitter(initial=4, max=60))
        for attempt in Retrying(
            stop=stop_after_attempt(settings.max_retries),
            wait=wait_policy,
            retry=retry_if_exception(_is_retryable),
            before_sleep=before_sleep_log(task_logger, logging.WARNING),
            reraise=True,
        ):
            with attempt:
                result = runnable.invoke(inputs)
                if result is None:
                    raise EmptyLLMResponseError(f"{task_name}: model returned no structured output")
                return result
        return None  # unreachable; satisfies type checkers

    return RunnableLambda(_invoke, name=task_name)
