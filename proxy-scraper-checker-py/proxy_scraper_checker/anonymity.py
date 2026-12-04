"""Proxy anonymity detection: elite / anonymous / transparent.

Classification rules (applied to an HTTP proxy that passed the check):

- 透明 (transparent): the site saw our real client IP - either the exit IP
  equals it, or the response body echoes it (e.g. an X-Forwarded-For
  header the proxy added).
- 匿名 (anonymous): the proxy announces itself (Via / X-Forwarded-For /
  Proxy-Connection / ... headers are visible in a header-echoing body),
  but our real IP is hidden.
- 超级匿名 (elite): no hint of proxying at all. SOCKS proxies never
  modify HTTP headers, so a passing SOCKS proxy is always elite.

Accuracy for the anonymous/elite split depends on a body that echoes
headers; set `checking.anonymity_check_url` to such a URL (e.g. an azenv
mirror) when the plain check_url only returns the IP.
"""

from __future__ import annotations

import enum
import logging
import re
from ipaddress import IPv4Address
from typing import Optional

from .http_client import request_with_retries

logger = logging.getLogger(__name__)


class Anonymity(enum.Enum):
    ELITE = "elite"
    ANONYMOUS = "anonymous"
    TRANSPARENT = "transparent"

    @property
    def label(self) -> str:
        if self is Anonymity.ELITE:
            return "超级匿名"
        if self is Anonymity.ANONYMOUS:
            return "匿名"
        return "透明"


# Headers a proxy typically injects, visible only in a header-echoing body.
_PROXY_MARKER_RE = re.compile(
    r"(?i)(?:x[-_]?forwarded[-_]?for|forwarded(?:[-_]for)?|proxy[-_]connection"
    r"|x[-_]real[-_]ip|via\s*[:=])"
)


def classify_anonymity(
    body: Optional[str],
    exit_ip: Optional[IPv4Address],
    real_ip: Optional[IPv4Address],
    protocol_is_socks: bool,
) -> Optional[Anonymity]:
    """Judge one checked proxy from its response body and exit IP."""
    if protocol_is_socks:
        # SOCKS tunnels are built below HTTP: no headers are ever added.
        return Anonymity.ELITE
    if real_ip is not None:
        if exit_ip is not None and exit_ip == real_ip:
            return Anonymity.TRANSPARENT
        if body is not None and str(real_ip) in body:
            return Anonymity.TRANSPARENT
    if body is not None and _PROXY_MARKER_RE.search(body):
        return Anonymity.ANONYMOUS
    return Anonymity.ELITE


async def fetch_real_ip(session, check_url: str) -> Optional[IPv4Address]:
    """Our own public IP, fetched directly (no proxy) once per run.

    It is what a transparent proxy would reveal, so it anchors the
    transparency test. A failure only costs the transparent/anonymous
    distinction; the run continues.
    """
    from .parsers import parse_exit_ip

    try:
        response = await request_with_retries(session, "GET", check_url)
        async with response:
            body = await response.read()
        return parse_exit_ip(body.decode("utf-8", errors="replace"))
    except Exception as e:
        logger.warning("failed to fetch our real IP from %s: %s", check_url, e)
        return None
