"""Source scraping, ported from scraper.rs.

Proxies are pattern-matched out of raw text, HTML or JSON, so sources need no
cleanup as long as host and port stay together. Sources run in parallel and
their survivors are deduplicated across all of them.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlsplit

import aiohttp

from .config import Config, Source
from .parsers import proxy_matches
from .proxy import Proxy, ProxyAuth, ProxyType, cidr_hosts
from .http_client import request_with_retries
from .utils import pretty_error

# Far more than a real list needs. It has to hold while reading: a compressed
# reply can unpack to more than fits in memory, long before anything can count
# its proxies.
MAX_BYTES_PER_PROXY = 1024

logger = logging.getLogger(__name__)


async def _read_source_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise RuntimeError(f"failed to read file to string: {path}") from e


def _file_path_from_url(source_url: str) -> str:
    """Turn a file:// URL (or any unknown scheme) into a filesystem path."""
    parts = urlsplit(source_url)
    if parts.scheme.lower() == "file":
        path = parts.path
        if parts.netloc and parts.netloc != "localhost":
            path = f"//{parts.netloc}{path}"
        return unquote(path)
    return source_url


async def fetch_source(
    session: Optional[aiohttp.ClientSession],
    source: Source,
    max_proxies: int,
    cancel_event: asyncio.Event,
) -> str:
    """Read one source: a URL over HTTP(S), or a local file otherwise."""
    parts = urlsplit(source.url)
    is_http = parts.scheme in ("http", "https") and bool(parts.hostname)

    if not is_http:
        return await _read_source_file(_file_path_from_url(source.url))

    assert session is not None
    kwargs: dict = {}
    if source.basic_auth is not None:
        kwargs["auth"] = aiohttp.BasicAuth(
            source.basic_auth.username, source.basic_auth.password or ""
        )
    if source.headers:
        kwargs["headers"] = {k: v for k, v in source.headers.items()}

    # A reply over 1 KiB per proxy allowed here is dropped while it downloads.
    max_bytes = max_proxies * MAX_BYTES_PER_PROXY if max_proxies else None

    response = await request_with_retries(session, "GET", source.url, **kwargs)
    try:
        chunks: list = []
        total = 0
        async for chunk, _end in response.content.iter_chunks():
            if cancel_event.is_set():
                raise asyncio.CancelledError()
            total += len(chunk)
            if max_bytes is not None and total > max_bytes:
                raise RuntimeError(f"response is over {max_bytes} bytes - skipped")
            chunks.append(chunk)
    finally:
        response.release()

    return b"".join(chunks).decode("utf-8", errors="replace")


class _ScrapedProxies:
    """The shared, deduplicated set every source feeds into."""

    def __init__(self) -> None:
        self.proxies: set = set()

    def merge(self, new_proxies: set) -> None:
        self.proxies.update(new_proxies)


def _expand_matches(
    text: str,
    default_proto: ProxyType,
    config: Config,
    source_url: str,
) -> set:
    """Turn the pattern matches of one source into proxies of its protocol
    group, honouring scheme overrides and CIDR expansion."""
    new_proxies: set = set()
    limit = config.scraping.max_proxies_per_source

    for m in proxy_matches(text):
        # The scheme in a source overrides its section.
        protocol = ProxyType.parse(m.protocol) if m.protocol is not None else default_proto

        if not config.protocol_is_enabled(protocol):
            continue

        port = int(m.port)
        auth = None
        if m.username is not None and m.password is not None:
            auth = ProxyAuth(username=m.username, password=m.password)

        hosts = cidr_hosts(m.host_cidr)
        if hosts is not None:
            for host in hosts:
                new_proxies.add(Proxy(protocol=protocol, host=host, port=port, auth=auth))
        else:
            new_proxies.add(Proxy(protocol=protocol, host=m.host, port=port, auth=auth))

        # Checked after inserting, so duplicates and CIDR ranges count as
        # the unique proxies they add.
        if limit != 0 and len(new_proxies) > limit:
            logger.warning("%s: too many proxies (> %d) - skipped", source_url, limit)
            return set()

    return new_proxies


async def scrape_one(
    config: Config,
    session: Optional[aiohttp.ClientSession],
    proto: ProxyType,
    scraped: _ScrapedProxies,
    source: Source,
    cancel_event: asyncio.Event,
    state=None,
) -> None:
    try:
        text = await fetch_source(
            session, source, config.scraping.max_proxies_per_source, cancel_event
        )
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning("%s: %s", source.url, pretty_error(e))
        if state is not None:
            state.source_done()
        return

    new_proxies = _expand_matches(text, proto, config, source.url)

    if not new_proxies:
        logger.warning("%s: no proxies found", source.url)
    else:
        scraped.merge(new_proxies)
        if state is not None:
            state.add_found(len(new_proxies))
    if state is not None:
        state.source_done()


async def scrape_all(
    config: Config,
    session: Optional[aiohttp.ClientSession],
    cancel_event: asyncio.Event,
    state=None,
) -> list:
    sources_count = sum(
        len(config.scraping.sources[proto]) for proto in config.scraping.enabled_protocols
    )
    logger.info("Scraping %d %s", sources_count, "source" if sources_count == 1 else "sources")
    if state is not None:
        state.set_stage(state.SCRAPING)
        state.set_sources(sources_count)

    scraped = _ScrapedProxies()
    tasks: list = []
    for proto in sorted(config.scraping.enabled_protocols, key=lambda p: p.value):
        for source in config.scraping.sources[proto]:
            tasks.append(
                asyncio.create_task(
                    scrape_one(config, session, proto, scraped, source, cancel_event, state)
                )
            )
    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, BaseException) and not isinstance(r, asyncio.CancelledError):
                raise r

    return list(scraped.proxies)
