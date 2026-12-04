"""Proxy model and availability check, ported from proxy.rs."""

from __future__ import annotations

import base64
import binascii
import time
from dataclasses import dataclass
from enum import IntEnum
from ipaddress import IPv4Address, IPv4Network
from typing import TYPE_CHECKING, Optional

import aiohttp
from aiohttp_socks import ProxyConnector, ProxyType as SocksProxyType

from .parsers import parse_exit_ip

if TYPE_CHECKING:
    from .anonymity import Anonymity
    from .config import Config

# An exit IP is a few bytes, and with an http:// check_url the proxy itself
# writes this body, as long as it likes.
MAX_EXIT_IP_BODY = 64 * 1024


def basic_auth_header(username: str, password: str) -> str:
    """A Basic authorization header value, independent of aiohttp version."""
    raw = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return f"Basic {raw}"


class ProxyType(IntEnum):
    HTTP = 1 << 0
    SOCKS4 = 1 << 1
    SOCKS5 = 1 << 2

    @property
    def lowercase(self) -> str:
        if self is ProxyType.HTTP:
            return "http"
        if self is ProxyType.SOCKS4:
            return "socks4"
        return "socks5"

    @property
    def uppercase(self) -> str:
        return self.lowercase.upper()

    @classmethod
    def parse(cls, s: str) -> "ProxyType":
        t = s.strip().lower()
        if t in ("http", "https"):
            return cls.HTTP
        if t in ("socks4", "socks4a"):
            return cls.SOCKS4
        if t in ("socks5", "socks5h"):
            return cls.SOCKS5
        raise ValueError(f"failed to convert {s} to ProxyType")


ALL_PROXY_TYPES: tuple[ProxyType, ...] = (ProxyType.HTTP, ProxyType.SOCKS4, ProxyType.SOCKS5)


@dataclass(frozen=True)
class ProxyAuth:
    username: str
    password: str


@dataclass(eq=False)
class Proxy:
    protocol: ProxyType
    host: str
    port: int
    auth: Optional[ProxyAuth] = None
    timeout: Optional[float] = None
    exit_ip: Optional[IPv4Address] = None
    anonymity: Optional["Anonymity"] = None

    def __post_init__(self) -> None:
        if not isinstance(self.port, int) or isinstance(self.port, bool):
            raise TypeError(f"port must be an int, got {self.port!r}")
        if not (0 <= self.port <= 65535):
            raise ValueError(f"port out of range: {self.port}")
        if not self.host:
            raise ValueError("host must not be empty")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Proxy):
            return NotImplemented
        return (
            self.protocol == other.protocol
            and self.host == other.host
            and self.port == other.port
            and self.auth == other.auth
        )

    def __hash__(self) -> int:
        return hash((self.protocol, self.host, self.port, self.auth))

    def to_string(self, include_protocol: bool = False) -> str:
        buf = []
        if include_protocol:
            buf.append(self.protocol.lowercase)
            buf.append("://")
        if self.auth is not None:
            buf.append(f"{self.auth.username}:{self.auth.password}@")
        buf.append(f"{self.host}:{self.port}")
        return "".join(buf)

    # ------------------------------------------------------------------ check

    def _socks_connector(self, rdns: bool) -> ProxyConnector:
        socks_type = (
            SocksProxyType.SOCKS4 if self.protocol is ProxyType.SOCKS4 else SocksProxyType.SOCKS5
        )
        return ProxyConnector(
            proxy_type=socks_type,
            host=self.host,
            port=self.port,
            username=self.auth.username if self.auth else None,
            password=self.auth.password if self.auth else None,
            rdns=rdns,
        )

    async def check(
        self, config: "Config", check_url_addrs: list, real_ip: Optional[IPv4Address] = None
    ) -> None:
        """Fetch check_url through this proxy in full, or raise.

        On success records the time the whole request took, the exit IP when
        the JSON output wants it, and the anonymity level when enabled.
        """
        check_url = config.checking.check_url
        if check_url is None:
            return

        # Only SOCKS4 needs a locally resolved address, as it cannot carry a
        # hostname; every other protocol leaves resolving to the proxy.
        force_remote_dns = len(check_url_addrs) == 0

        timeout = aiohttp.ClientTimeout(
            total=config.checking.timeout, connect=config.checking.connect_timeout
        )
        headers = {"User-Agent": config.checking.user_agent}

        t0 = time.perf_counter()
        if self.protocol is ProxyType.HTTP:
            async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                kwargs: dict = {"proxy": f"http://{self.host}:{self.port}"}
                if self.auth is not None:
                    authorization = basic_auth_header(self.auth.username, self.auth.password)
                    # The CONNECT of an https check_url carries it in the tunnel;
                    # a plain http check_url needs it as a regular header.
                    kwargs["proxy_headers"] = {"Proxy-Authorization": authorization}
                    if not check_url.lower().startswith("https://"):
                        kwargs["headers"] = {"Proxy-Authorization": authorization}
                async with session.get(check_url, **kwargs) as response:
                    body = await self._read_exit_ip(response, config)
        else:
            connector = self._socks_connector(rdns=force_remote_dns)
            async with aiohttp.ClientSession(
                timeout=timeout, headers=headers, connector=connector
            ) as session:
                async with session.get(check_url) as response:
                    body = await self._read_exit_ip(response, config)

        self.timeout = time.perf_counter() - t0
        self.exit_ip = parse_exit_ip(body) if body is not None else None

        if config.checking.anonymity:
            from .anonymity import classify_anonymity

            self.anonymity = classify_anonymity(
                body,
                self.exit_ip,
                real_ip,
                protocol_is_socks=self.protocol is not ProxyType.HTTP,
            )

    @staticmethod
    async def _read_exit_ip(response: aiohttp.ClientResponse, config: "Config") -> Optional[str]:
        """raise_for_status, then read the body in full.

        The body is only kept for exit-IP parsing when the JSON output wants
        it, and even then only up to MAX_EXIT_IP_BODY: a huge reply passes
        the check without being kept.
        """
        response.raise_for_status()
        # The body is kept for exit-IP parsing and anonymity detection, up
        # to MAX_EXIT_IP_BODY: a huge reply passes the check without being
        # kept in full.
        keep = config.exit_ip_enabled() or config.checking.anonymity
        buf: Optional[bytearray] = bytearray() if keep else None
        async for chunk in response.content.iter_chunked(64 * 1024):
            if buf is not None:
                if len(chunk) > MAX_EXIT_IP_BODY - len(buf):
                    buf = None
                else:
                    buf.extend(chunk)
        if buf is None:
            return None
        return buf.decode("utf-8", errors="replace")


def cidr_hosts(host_cidr: str) -> Optional[list[str]]:
    """Expand `1.2.3.0/24` to every usable host; None when not a CIDR range.

    Mirrors scraper.rs: a '/' in the host part is tried as an IPv4 network,
    which expands to every host in the range (network and broadcast
    excluded, like ipnet's hosts()). A strict-parse failure falls back to
    the bare host.
    """
    if "/" not in host_cidr:
        return None
    try:
        network = IPv4Network(host_cidr, strict=True)
    except (ValueError, binascii.Error):
        return None
    return [str(ip) for ip in network.hosts()]
