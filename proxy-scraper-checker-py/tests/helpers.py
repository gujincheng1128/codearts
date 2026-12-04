"""Shared test helpers: building configs and fake HTTP servers."""

import asyncio
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

from proxy_scraper_checker.config import (
    CheckingConfig,
    Config,
    JsonOutputConfig,
    OutputConfig,
    ScrapingConfig,
    TxtOutputConfig,
)
from proxy_scraper_checker.proxy import ProxyType

REPO_ROOT = Path(__file__).resolve().parents[1]

OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
UNAVAILABLE = (
    b"HTTP/1.1 503 Service Unavailable\r\nRetry-After-Ms: 1\r\n"
    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
)
NOT_FOUND = b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


def shipped_raw_config():
    with open(REPO_ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


def run_async(factory):
    """Run a coroutine factory whose event is created inside the loop.

    Python 3.8 binds asyncio primitives to their thread's loop at creation,
    so asyncio.Event() must not run before asyncio.run().
    """
    async def runner():
        return await factory(asyncio.Event())

    return asyncio.run(runner())


def make_config(
    tmp_path: Path,
    check_url="http://check.test/",
    timeout=0.3,
    connect_timeout=0.3,
    json_enabled=True,
    txt_enabled=True,
    sort_by_speed=True,
    max_concurrent_checks=8,
    protocols=None,
) -> Config:
    scraping = ScrapingConfig(
        max_proxies_per_source=0,
        timeout=5.0,
        connect_timeout=5.0,
        proxy=None,
        user_agent="ua",
        sources={t: [] for t in (ProxyType.HTTP, ProxyType.SOCKS4, ProxyType.SOCKS5)},
        enabled_protocols=protocols if protocols is not None else {ProxyType.HTTP},
    )
    checking = CheckingConfig(
        check_url=check_url,
        max_concurrent_checks=max_concurrent_checks,
        timeout=timeout,
        connect_timeout=connect_timeout,
        user_agent="ua",
    )
    output = OutputConfig(
        path=tmp_path,
        sort_by_speed=sort_by_speed,
        txt=TxtOutputConfig(enabled=txt_enabled),
        json=JsonOutputConfig(
            enabled=json_enabled, include_asn=False, include_geolocation=False
        ),
    )
    return Config(debug=False, scraping=scraping, checking=checking, output=output)


class FakeServer:
    """A raw asyncio server that answers one reply per connection, in order,
    and records the head of every request it received."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.received: list[str] = []
        self.server: asyncio.AbstractServer | None = None

    async def __aenter__(self):
        async def handle(reader, writer):
            data = await reader.read(65536)
            self.received.append(data.decode("utf-8", errors="replace"))
            if self.replies:
                writer.write(self.replies.pop(0))
                await writer.drain()
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass

        self.server = await asyncio.start_server(handle, "127.0.0.1", 0)
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()
        return False

    @property
    def port(self) -> int:
        return self.server.sockets[0].getsockname()[1]

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"


class StallServer:
    """Sends `reply`, then holds the connection open and silent."""

    def __init__(self, reply):
        self.reply = reply
        self.server = None

    async def __aenter__(self):
        async def handle(reader, writer):
            await reader.read(65536)
            writer.write(self.reply)
            await writer.drain()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                pass

        self.server = await asyncio.start_server(handle, "127.0.0.1", 0)
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()
        return False

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
