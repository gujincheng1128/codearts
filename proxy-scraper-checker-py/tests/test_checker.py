"""Tests for checker.py, ported from the Rust tests in checker.rs/proxy.rs."""

import asyncio
import tempfile
from ipaddress import IPv4Address
from pathlib import Path

import pytest

from proxy_scraper_checker.checker import check_all, progress_line, resolve_check_url
from proxy_scraper_checker.proxy import Proxy, ProxyAuth, ProxyType

from helpers import FakeServer, StallServer, make_config, run_async

EXIT_IP_REPLY = b"HTTP/1.1 200 OK\r\nContent-Length: 8\r\nConnection: close\r\n\r\n5.6.7.8\n"
FAILED_REPLY = b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
STALLED_REPLY = b"HTTP/1.1 200 OK\r\nContent-Length: 8\r\n\r\n5.6"


def http_proxy(address: str) -> Proxy:
    host, port = address.rsplit(":", 1)
    return Proxy(protocol=ProxyType.HTTP, host=host, port=int(port))


def test_a_working_proxy_gets_its_time_and_exit_ip(tmp_path):
    async def run():
        async with FakeServer([EXIT_IP_REPLY]) as server:
            config = make_config(tmp_path)
            proxy = http_proxy(server.address)
            await proxy.check(config, [])
            return proxy

    proxy = asyncio.run(run())
    assert proxy.timeout is not None
    assert proxy.exit_ip == IPv4Address("5.6.7.8")


def test_without_json_output_the_body_is_only_read_through(tmp_path):
    async def run():
        async with FakeServer([EXIT_IP_REPLY]) as server:
            config = make_config(tmp_path, json_enabled=False)
            config.checking.anonymity = False
            proxy = http_proxy(server.address)
            await proxy.check(config, [])
            return proxy

    proxy = asyncio.run(run())
    assert proxy.timeout is not None
    assert proxy.exit_ip is None


def test_an_error_status_fails_the_check(tmp_path):
    async def run():
        async with FakeServer([FAILED_REPLY]) as server:
            config = make_config(tmp_path)
            proxy = http_proxy(server.address)
            await proxy.check(config, [])

    with pytest.raises(Exception):
        asyncio.run(run())


def test_a_proxy_that_stalls_after_connecting_fails_the_check(tmp_path):
    async def run():
        async with StallServer(STALLED_REPLY) as server:
            config = make_config(tmp_path, timeout=0.3, connect_timeout=0.3)
            proxy = http_proxy(server.address)
            await proxy.check(config, [])

    with pytest.raises(Exception):
        asyncio.run(run())


def test_without_a_check_url_there_is_nothing_to_measure(tmp_path):
    config = make_config(tmp_path, check_url=None)
    proxy = Proxy(protocol=ProxyType.SOCKS5, host="1.2.3.4", port=1080)
    asyncio.run(proxy.check(config, []))
    assert proxy.timeout is None
    assert proxy.exit_ip is None


def test_credentials_are_sent_as_proxy_authorization(tmp_path):
    async def run():
        async with FakeServer([EXIT_IP_REPLY]) as server:
            config = make_config(tmp_path)
            proxy = http_proxy(server.address)
            proxy.auth = ProxyAuth(username="user", password="pass")
            await proxy.check(config, [])
            return server.received

    received = asyncio.run(run())
    request = received[0].lower()
    assert "proxy-authorization: basic dxnlcjpwyxnz" in request


def test_without_a_check_url_every_proxy_is_kept_unchecked(tmp_path):
    config = make_config(tmp_path, check_url=None)
    proxy = Proxy(protocol=ProxyType.HTTP, host="127.0.0.1", port=1)
    proxies = run_async(lambda ev: check_all(config, [proxy], ev))
    assert [p.to_string(False) for p in proxies] == ["127.0.0.1:1"]
    assert proxies[0].timeout is None


def test_no_proxies_leave_nothing_to_check(tmp_path):
    config = make_config(tmp_path)
    proxies = run_async(lambda ev: check_all(config, [], ev))
    assert proxies == []


def test_only_the_working_proxies_are_kept(tmp_path):
    async def run():
        async with FakeServer([EXIT_IP_REPLY]) as server:
            config = make_config(tmp_path)
            working = http_proxy(server.address)
            refusing = Proxy(protocol=ProxyType.HTTP, host="127.0.0.1", port=1)
            return await check_all(config, [working, refusing], asyncio.Event())

    proxies = asyncio.run(run())
    assert len(proxies) == 1
    assert proxies[0].timeout is not None
    assert proxies[0].exit_ip == IPv4Address("5.6.7.8")


def test_progress_says_how_far_along_and_how_long_is_left():
    assert (
        progress_line(25_000, 100_000, 312, 60.0)
        == "Checked 25,000 of 100,000 proxies, 312 working, about 3:00 left"
    )


def test_progress_makes_no_guess_before_anything_is_checked():
    assert progress_line(0, 100, 0, 30.0) == "Checked 0 of 100 proxies, 0 working"


def test_the_check_url_resolves_to_ipv4_only(tmp_path):
    addrs = resolve_check_url(make_config(tmp_path, check_url="http://localhost/"))
    assert len(addrs) != 0
    assert all(IPv4Address(a[0]).version == 4 for a in addrs)


def test_without_a_check_url_there_is_nothing_to_resolve(tmp_path):
    assert resolve_check_url(make_config(tmp_path, check_url=None)) == []
