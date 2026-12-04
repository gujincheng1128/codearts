"""Tests for the retry middleware in http_client.py."""

import asyncio

from proxy_scraper_checker.http_client import (
    backoff,
    calculate_retry_timeout,
    parse_retry_after,
    request_with_retries,
)

import aiohttp

from helpers import FakeServer, NOT_FOUND, OK, UNAVAILABLE


def test_retry_after_comes_in_three_forms():
    assert parse_retry_after({"retry-after-ms": "1500"}) == 1.5
    assert parse_retry_after({"retry-after": "3"}) == 3.0
    from email.utils import formatdate
    import time

    date = formatdate(time.time() + 60, usegmt=True)
    delay = parse_retry_after({"retry-after": date})
    assert delay is not None and delay > 50
    assert parse_retry_after({"retry-after": "?"}) is None
    assert parse_retry_after({}) is None


def test_a_server_asking_for_too_long_a_wait_is_not_waited_for():
    assert calculate_retry_timeout({"retry-after": "1"}, 0) == 1.0
    assert calculate_retry_timeout({"retry-after": "3600"}, 0) is None


def test_backoff_doubles_up_to_a_limit():
    assert backoff(0) == 0.5
    assert backoff(1) == 1.0
    assert backoff(10) == 8.0


def test_jitter_only_shortens_the_wait_slightly():
    for _ in range(100):
        delay = calculate_retry_timeout(None, 1)
        assert delay is not None
        assert delay <= 1.0
        assert delay >= 0.75


def test_a_temporary_failure_is_retried():
    async def run():
        async with FakeServer([UNAVAILABLE, OK]) as server:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=5)
            ) as session:
                response = await request_with_retries(session, "GET", f"http://{server.address}/")
                body = await response.text()
                return body, len(server.received)

    body, requests = asyncio.run(run())
    assert body == "ok"
    assert requests == 2


def test_retries_run_out():
    async def run():
        async with FakeServer([UNAVAILABLE, UNAVAILABLE, UNAVAILABLE, OK]) as server:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=5)
            ) as session:
                try:
                    await request_with_retries(session, "GET", f"http://{server.address}/")
                    return None, len(server.received)
                except aiohttp.ClientResponseError:
                    return "error", len(server.received)

    kind, requests = asyncio.run(run())
    assert kind == "error"
    assert requests == 3


def test_a_permanent_failure_is_not_retried():
    async def run():
        async with FakeServer([NOT_FOUND, OK]) as server:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=5)
            ) as session:
                try:
                    await request_with_retries(session, "GET", f"http://{server.address}/")
                    return None, len(server.received)
                except aiohttp.ClientResponseError:
                    return "error", len(server.received)

    kind, requests = asyncio.run(run())
    assert kind == "error"
    assert requests == 1
