"""Scraping HTTP client with retry middleware, ported from http.rs."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from email.utils import parsedate_to_datetime
from typing import Optional

import aiohttp

logger = logging.getLogger(__name__)

DEFAULT_MAX_RETRIES = 2
INITIAL_RETRY_DELAY = 0.5  # seconds
MAX_RETRY_DELAY = 8.0  # seconds

# The statuses that usually clear up on their own.
RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


def parse_retry_after(headers) -> Optional[float]:
    """Seconds to wait, from retry-after-ms, Retry-After or an HTTP date."""
    try:
        ms = headers.get("retry-after-ms")
        if ms is not None:
            ms = int(ms)
            return ms / 1000.0 if ms > 0 else None
    except (ValueError, TypeError):
        pass

    val = headers.get("Retry-After") or headers.get("retry-after")
    if val is not None:
        try:
            seconds = int(val)
            return float(seconds) if seconds > 0 else None
        except (ValueError, TypeError):
            try:
                parsed = parsedate_to_datetime(val)
                if parsed.tzinfo is None:
                    import datetime

                    parsed = parsed.replace(tzinfo=datetime.timezone.utc)
                delay = parsed.timestamp() - time.time()
                return delay if delay > 0 else None
            except (ValueError, TypeError):
                pass
    return None


def backoff(attempt: int) -> float:
    """Doubles with every attempt, up to a limit."""
    return min(INITIAL_RETRY_DELAY * (2**attempt), MAX_RETRY_DELAY)


def total_backoff() -> float:
    return sum(backoff(a) for a in range(DEFAULT_MAX_RETRIES))


def calculate_retry_timeout(headers, attempt: int) -> Optional[float]:
    if headers is not None:
        after = parse_retry_after(headers)
        if after is not None:
            # A server asking for too long a wait is not waited for.
            if after > total_backoff():
                return None
            return after
    # Jitter only shortens the wait slightly.
    jitter = 1.0 - 0.25 * random.random()
    return backoff(attempt) * jitter


def _is_connect_error(e: BaseException) -> bool:
    return isinstance(e, (aiohttp.ClientConnectorError, asyncio.TimeoutError))


async def request_with_retries(
    session: aiohttp.ClientSession,
    method: str,
    url: str,
    **kwargs,
) -> aiohttp.ClientResponse:
    """A request that is retried on temporary failures the way RetryMiddleware does.

    Retried: connect errors, and the 408/429/5xx statuses that usually clear
    up, at most DEFAULT_MAX_RETRIES times. Permanent failures and non-
    retryable statuses raise at once.
    """
    attempt = 0
    while True:
        try:
            response = await session.request(method, url, **kwargs)
        except Exception as e:
            if attempt < DEFAULT_MAX_RETRIES and _is_connect_error(e):
                delay = calculate_retry_timeout(None, attempt)
                if delay is not None:
                    logger.debug("retrying %s after connect error: %s", url, e)
                    await asyncio.sleep(delay)
                    attempt += 1
                    continue
            raise

        if response.status >= 400:
            retryable = (
                attempt < DEFAULT_MAX_RETRIES
                and response.status in RETRY_STATUSES
                and (delay := calculate_retry_timeout(response.headers, attempt)) is not None
            )
            if retryable:
                response.release()
                await asyncio.sleep(delay)
                attempt += 1
                continue
            response.raise_for_status()

        return response


def create_scraping_session(config) -> aiohttp.ClientSession:
    """The client that fetches sources and IP databases.

    No explicit proxy: connects directly, or through the system's proxy
    settings (HTTPS_PROXY and friends) when there are any.
    """
    timeout = aiohttp.ClientTimeout(
        total=config.scraping.timeout, connect=config.scraping.connect_timeout
    )
    headers = {"User-Agent": config.scraping.user_agent}
    connector = aiohttp.TCPConnector(limit=0)
    return aiohttp.ClientSession(
        timeout=timeout, headers=headers, connector=connector, trust_env=True
    )
