"""Proxy pattern matching and exit-IP parsing, ported from parsers.rs.

Proxies are pattern-matched out of raw text, HTML or JSON, so sources need no
cleanup as long as host and port stay together.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from ipaddress import IPv4Address
from typing import Iterator, Optional

# The same pattern as parsers.rs: an optional scheme, optional credentials,
# a hostname, an IPv4, or a bare name, an optional /16-/32 CIDR prefix, a
# 0-65535 port, with one separator consumed on each side.
_PROXY_PATTERN = re.compile(
    r"(?:^|[^0-9A-Za-z])"
    r"(?:(?i:https?|socks4a?|socks5h?)://)?"
    r"(?:[0-9A-Za-z]{1,64}:[0-9A-Za-z]{1,64}@)?"
    r"(?:"
    r"(?:[0-9A-Za-z](?:[\-0-9A-Za-z]{0,61}[0-9A-Za-z])?\.){1,15}"
    r"[A-Za-z](?:[\-0-9A-Za-z]{0,61}[0-9A-Za-z])?"
    r"|[A-Za-z](?:[\-A-Za-z]{0,61}[A-Za-z])?"
    r"|(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])"
    r"(?:\.(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])){3}"
    r")"
    r"(?:/(?:1[6-9]|2[0-9]|3[0-2]))?"
    r":(?:[0-9]|[1-9][0-9]{1,3}|[1-5][0-9]{4}|6[0-4][0-9]{3}|65[0-4][0-9]{2}|655[0-2][0-9]|6553[0-5])"
    r"(?:[^0-9A-Za-z]|$)"
)


@dataclass
class ProxyMatch:
    protocol: Optional[str]
    username: Optional[str]
    password: Optional[str]
    host_cidr: str
    host: str
    port: str


def _is_alnum(c: str) -> bool:
    return c.isascii() and c.isalnum()


def _rstrip_non_alnum_len(s: str) -> tuple[str, int]:
    """Return (core, trailing_len) the way trim_end_matches does."""
    end = len(s)
    while end > 0 and not _is_alnum(s[end - 1]):
        end -= 1
    return s[:end], len(s) - end


def _split(span: str) -> Optional[tuple[ProxyMatch, int]]:
    after_leading = span
    start = 0
    while start < len(after_leading) and not _is_alnum(after_leading[start]):
        start += 1
    after_leading = after_leading[start:]
    core, trailing_len = _rstrip_non_alnum_len(after_leading)

    scheme_end = core.find("://")
    if scheme_end != -1:
        protocol: Optional[str] = core[:scheme_end]
        rest = core[scheme_end + 3 :]
    else:
        protocol = None
        rest = core

    at = rest.find("@")
    if at != -1:
        userinfo = rest[:at]
        colon = userinfo.find(":")
        if colon == -1:
            return None
        username: Optional[str] = userinfo[:colon]
        password: Optional[str] = userinfo[colon + 1 :]
        rest = rest[at + 1 :]
    else:
        username = None
        password = None

    colon = rest.rfind(":")
    if colon == -1:
        return None
    host_cidr = rest[:colon]
    port = rest[colon + 1 :]
    slash = host_cidr.find("/")
    host = host_cidr[:slash] if slash != -1 else host_cidr

    return ProxyMatch(protocol, username, password, host_cidr, host, port), trailing_len


def proxy_matches(text: str) -> Iterator[ProxyMatch]:
    """Yield every proxy-looking host:port in the text, without overlaps.

    The search resumes at the trailing separator, so proxies sharing one
    separator ("1.2.3.4:8080 5.6.7.8:1080") are both found.
    """
    pos = 0
    while True:
        m = _PROXY_PATTERN.search(text, pos)
        if m is None:
            return
        whole = m.group(0)
        parsed = _split(whole)
        if parsed is not None:
            proxy_match, trailing_len = parsed
            pos = m.end() - trailing_len
            if pos <= m.start():
                pos = m.end()
            yield proxy_match
        else:
            pos = m.end()


def parse_ipv4(s: str) -> Optional[IPv4Address]:
    """Parse an IPv4 out of a string that may carry a trailing :port."""
    s = s.strip()
    host = s
    host_part, sep, port_part = s.rpartition(":")
    if sep:
        try:
            port = int(port_part)
        except ValueError:
            port = None
        if port is not None and 0 <= port <= 65535:
            host = host_part
    try:
        return IPv4Address(host)
    except ValueError:
        return None


class _HttpbinResponse:
    __slots__ = ("origin",)


def parse_exit_ip(body: str) -> Optional[IPv4Address]:
    """Read the exit IP from a check_url response body.

    Two shapes are understood: the whole body is the address
    ("1.2.3.4"), or it is an httpbin-style JSON object
    ({"origin": "9.9.9.9, 1.2.3.4"} - a proxy that reveals its client turns
    this into "client, exit", so the last address wins).
    """
    if body.startswith("\ufeff"):
        body = body[1:]
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        data = None
    if isinstance(data, dict):
        origin = data.get("origin")
        if isinstance(origin, str):
            last = origin.rsplit(",", 1)[-1] if "," in origin else origin
            return parse_ipv4(last)
    return parse_ipv4(body)
