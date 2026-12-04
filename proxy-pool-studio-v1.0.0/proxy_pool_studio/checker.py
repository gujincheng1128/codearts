"""Concurrent proxy checking, ported from checker.rs.

Every proxy has to fetch check_url in full to survive, so ones that connect
and then stall get dropped. Checking is never retried.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from typing import Optional
from urllib.parse import urlsplit

from .config import Config
from .proxy import Proxy
from .utils import clock, grouped, pretty_error, plural

# Checking can take many minutes, and a log that says nothing for that long
# looks exactly like a hang.
PROGRESS_INTERVAL = 30.0  # seconds

logger = logging.getLogger(__name__)


def progress_line(checked: int, total: int, working: int, elapsed: float) -> str:
    line = (
        f"Checked {grouped(checked)} of {grouped(total)} "
        f"{plural(total, 'proxy', 'proxies')}, {grouped(working)} working"
    )
    if checked > 0:
        left = (total - checked) * int(elapsed) // checked
        line += f", about {clock(left)} left"
    return line


def resolve_check_url(config: Config) -> list:
    """IPv4 addresses of the check_url host.

    Only SOCKS4 uses these, as it cannot name a host, and it cannot carry
    IPv6 either. Every other protocol leaves resolving to the proxy.
    """
    url = config.checking.check_url
    if not url:
        return []
    parts = urlsplit(url)
    host = parts.hostname
    if not host:
        return []
    port = _url_port(url, parts)
    if port is None:
        return []
    try:
        infos = socket.getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_STREAM)
    except OSError:
        return []
    return [info[4] for info in infos]


def _url_port(url: str, parts) -> Optional[int]:
    try:
        if parts.port is not None:
            return parts.port
    except ValueError:
        return None
    return 443 if url.lower().startswith("https") else 80


class _Progress:
    def __init__(self) -> None:
        self.checked = 0
        self.working = 0


async def _worker(
    config: Config,
    queue: list,
    progress: _Progress,
    checked_proxies: list,
    check_url_addrs: list,
    cancel_event: asyncio.Event,
    state=None,
    real_ip=None,
) -> None:
    while queue and not cancel_event.is_set():
        proxy = queue.pop()
        try:
            await proxy.check(config, check_url_addrs, real_ip)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            progress.checked += 1
            if state is not None:
                state.proxy_checked(False)
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug("%s: %s", proxy.to_string(True), pretty_error(e))
            continue
        progress.checked += 1
        progress.working += 1
        if state is not None:
            state.proxy_checked(True)
        checked_proxies.append(proxy)


async def _report_progress(progress: _Progress, total: int, started: float) -> None:
    while True:
        await asyncio.sleep(PROGRESS_INTERVAL)
        logger.info(
            "%s",
            progress_line(progress.checked, total, progress.working, time.monotonic() - started),
        )


async def check_all(
    config: Config,
    proxies: list,
    cancel_event: asyncio.Event,
    state=None,
    real_ip=None,
) -> list:
    """Check every proxy concurrently and keep the working ones."""
    if config.checking.check_url is None:
        return proxies

    workers_count = min(config.checking.max_concurrent_checks, len(proxies))
    if workers_count == 0:
        return []

    # getaddrinfo blocks; keep it off the event loop.
    check_url_addrs = await asyncio.get_running_loop().run_in_executor(
        None, resolve_check_url, config
    )

    logger.info("Started checking %d %s", len(proxies), plural(len(proxies), "proxy", "proxies"))
    if state is not None:
        state.start_checking(len(proxies))

    progress = _Progress()
    checked_proxies: list = []
    queue = list(proxies)
    queue.reverse()  # pop() takes from the end, preserving the original order

    started = time.monotonic()
    reporter = asyncio.create_task(_report_progress(progress, len(proxies), started))
    try:
        await asyncio.gather(
            *(
                _worker(
                    config,
                    queue,
                    progress,
                    checked_proxies,
                    check_url_addrs,
                    cancel_event,
                    state,
                    real_ip,
                )
                for _ in range(workers_count)
            )
        )
    finally:
        # Reap the reporter so no cancelled task dangles when the loop stops.
        reporter.cancel()
        try:
            await reporter
        except asyncio.CancelledError:
            pass

    return checked_proxies
