"""TOML config loading and validation, ported from raw_config.rs + config.rs."""

from __future__ import annotations

import logging
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - Python 3.8 (Win7 build)
    import tomli as tomllib

from .proxy import ALL_PROXY_TYPES, ProxyType
from .utils import is_container

CONFIG_ENV = "PROXY_SCRAPER_CHECKER_CONFIG"

# Written out when a run starts with no config.toml anywhere, so the EXE
# works in a fresh folder and the user has something to edit.
DEFAULT_CONFIG_TOML = """\
debug = false

[output]
path = "./out"
sort_by_speed = true

[output.txt]
enabled = true

[output.json]
enabled = true
include_asn = true
include_geolocation = true

[checking]
check_url = "https://ipv4.icanhazip.com"
max_concurrent_checks = 512
timeout = 10.0
connect_timeout = 5.0
user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"
anonymity = true
anonymity_check_url = ""

[pool]
enabled = true
path = "proxy_pool.db"

[scraping]
max_proxies_per_source = 100000
timeout = 10.0
connect_timeout = 5.0
proxy = ""
user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"

[scraping.http]
enabled = true
urls = []

[scraping.socks4]
enabled = true
urls = []

[scraping.socks5]
enabled = true
urls = []
"""


class ConfigError(Exception):
    pass


@dataclass
class BasicAuth:
    username: str
    password: Optional[str] = None


@dataclass
class Source:
    url: str
    basic_auth: Optional[BasicAuth] = None
    headers: Optional[dict] = None


def _parse_source(raw: Any) -> Source:
    """A source is a bare URL string, or a table with url/basic_auth/headers."""
    if isinstance(raw, str):
        return Source(url=raw)
    if isinstance(raw, dict):
        allowed = {"url", "basic_auth", "headers"}
        unknown = set(raw) - allowed
        if unknown:
            raise ConfigError(f"unknown source option(s): {', '.join(sorted(unknown))}")
        if "url" not in raw:
            raise ConfigError("a source table needs a 'url'")
        basic_auth = None
        if "basic_auth" in raw:
            ba = raw["basic_auth"]
            if not isinstance(ba, dict):
                raise ConfigError("basic_auth must be a table")
            unknown = set(ba) - {"username", "password"}
            if unknown:
                raise ConfigError(f"unknown basic_auth option(s): {', '.join(sorted(unknown))}")
            if "username" not in ba:
                raise ConfigError("basic_auth needs a 'username'")
            basic_auth = BasicAuth(
                username=str(ba["username"]),
                password=str(ba["password"]) if ba.get("password") is not None else None,
            )
        headers = None
        if "headers" in raw:
            if not isinstance(raw["headers"], dict):
                raise ConfigError("headers must be a table")
            headers = {str(k): str(v) for k, v in raw["headers"].items()}
        return Source(url=str(raw["url"]), basic_auth=basic_auth, headers=headers)
    raise ConfigError(f"invalid source: {raw!r}")


def _validate_timeout(value: Any, name: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{name}: value must be positive")
    return float(value)


def _validate_url(value: Any, name: str, allowed_schemes: tuple) -> Optional[str]:
    s = str(value).strip()
    if not s:
        return None
    try:
        parts = urlsplit(s)
    except ValueError:
        parts = None
    if parts is None or parts.scheme.lower() not in allowed_schemes or not parts.hostname:
        joined = ", ".join(allowed_schemes)
        raise ConfigError(
            f"{name}: '{s}' is not a valid url with one of these schemes: {joined}"
        )
    return s


def _validate_int(value: Any, name: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} must be a non-negative integer, got {value!r}")
    if value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}")
    return value


# Left for what isn't a check: the event loop, the terminal, DNS, the output.
RESERVED_FILE_DESCRIPTORS = 16


def _get_max_concurrent_checks(requested: int) -> int:
    """Cut the requested concurrency to what the OS has file descriptors for."""
    if requested < 1:
        raise ConfigError("checking.max_concurrent_checks must be at least 1")
    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if hard == resource.RLIM_INFINITY:
            return requested
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
        except (OSError, ValueError):
            pass
        limit = max(1, int(hard) - RESERVED_FILE_DESCRIPTORS)
        if requested > limit:
            logging.getLogger(__name__).warning(
                "max_concurrent_checks config value is too high for your OS. "
                "It will be ignored and %d will be used.",
                limit,
            )
            return limit
        return requested
    except (ImportError, OSError, ValueError):
        # Windows has no portable file-descriptor limit to apply.
        return requested


@dataclass
class ScrapingConfig:
    max_proxies_per_source: int
    timeout: float
    connect_timeout: float
    proxy: Optional[str]
    user_agent: str
    sources: dict
    enabled_protocols: set


@dataclass
class CheckingConfig:
    check_url: Optional[str]
    max_concurrent_checks: int
    timeout: float
    connect_timeout: float
    user_agent: str
    anonymity: bool = True
    anonymity_check_url: Optional[str] = None


@dataclass
class PoolConfig:
    enabled: bool = True
    path: Path = Path("proxy_pool.db")


@dataclass
class TxtOutputConfig:
    enabled: bool


@dataclass
class JsonOutputConfig:
    enabled: bool
    include_asn: bool
    include_geolocation: bool


@dataclass
class OutputConfig:
    path: Path
    sort_by_speed: bool
    txt: TxtOutputConfig
    json: JsonOutputConfig


@dataclass
class Config:
    debug: bool
    scraping: ScrapingConfig
    checking: CheckingConfig
    output: OutputConfig
    pool: PoolConfig = field(default_factory=PoolConfig)

    def exit_ip_enabled(self) -> bool:
        return self.output.json.enabled and self.checking.check_url is not None

    def asn_enabled(self) -> bool:
        return self.exit_ip_enabled() and self.output.json.include_asn

    def geolocation_enabled(self) -> bool:
        return self.exit_ip_enabled() and self.output.json.include_geolocation

    def protocol_is_enabled(self, protocol: ProxyType) -> bool:
        return protocol in self.scraping.enabled_protocols


def get_config_path() -> Path:
    env = os.environ.get(CONFIG_ENV)
    return Path(env) if env else Path("config.toml")


def read_config(path: Path) -> dict:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except OSError as e:
        raise ConfigError(f"无法读取配置文件 {path}（不存在或无权限）") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"配置文件 {path} 不是有效的 TOML：{e}") from e


def _get_output_path(configured: Path) -> Path:
    output_path = Path("./out") if is_container() else configured
    try:
        output_path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ConfigError(f"failed to create directory: {output_path}") from e
    return output_path


def _parse_protocol_section(raw: Any, name: str) -> tuple:
    if not isinstance(raw, dict):
        raise ConfigError(f"scraping.{name} must be a table")
    unknown = set(raw) - {"enabled", "urls"}
    if unknown:
        raise ConfigError(f"unknown scraping.{name} option(s): {', '.join(sorted(unknown))}")
    if "enabled" not in raw or "urls" not in raw:
        raise ConfigError(f"scraping.{name} needs 'enabled' and 'urls'")
    if not isinstance(raw["urls"], list):
        raise ConfigError(f"scraping.{name}.urls must be an array")
    return bool(raw["enabled"]), [_parse_source(u) for u in raw["urls"]]


def from_raw_config(raw: dict) -> Config:
    allowed = {"debug", "scraping", "checking", "output", "pool"}
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f"unknown config option(s): {', '.join(sorted(unknown))}")

    debug = bool(raw.get("debug", False))

    # ------------------------------------------------------------- scraping
    sc = raw.get("scraping")
    if not isinstance(sc, dict):
        raise ConfigError("the [scraping] table is required")
    allowed = {
        "max_proxies_per_source",
        "timeout",
        "connect_timeout",
        "proxy",
        "user_agent",
        "http",
        "socks4",
        "socks5",
    }
    unknown = set(sc) - allowed
    if unknown:
        raise ConfigError(f"unknown scraping option(s): {', '.join(sorted(unknown))}")

    max_proxies = _validate_int(sc.get("max_proxies_per_source", 0),
                                "scraping.max_proxies_per_source")
    scraping_timeout = _validate_timeout(sc.get("timeout"), "scraping.timeout")
    scraping_connect = _validate_timeout(sc.get("connect_timeout"), "scraping.connect_timeout")
    proxy = _validate_url(
        sc.get("proxy", ""), "scraping.proxy", ("http", "https", "socks4", "socks5")
    )
    user_agent = str(sc.get("user_agent", ""))

    sources = {t: [] for t in ALL_PROXY_TYPES}
    enabled_protocols = set()
    for proxy_type, name in (
        (ProxyType.HTTP, "http"),
        (ProxyType.SOCKS4, "socks4"),
        (ProxyType.SOCKS5, "socks5"),
    ):
        if name in sc:
            section_enabled, urls = _parse_protocol_section(sc[name], name)
            if section_enabled:
                enabled_protocols.add(proxy_type)
                sources[proxy_type] = urls

    scraping = ScrapingConfig(
        max_proxies_per_source=max_proxies,
        timeout=scraping_timeout,
        connect_timeout=scraping_connect,
        proxy=proxy,
        user_agent=user_agent,
        sources=sources,
        enabled_protocols=enabled_protocols,
    )

    # ------------------------------------------------------------- checking
    cc = raw.get("checking")
    if not isinstance(cc, dict):
        raise ConfigError("the [checking] table is required")
    allowed = {
        "check_url",
        "max_concurrent_checks",
        "timeout",
        "connect_timeout",
        "user_agent",
        "anonymity",
        "anonymity_check_url",
    }
    unknown = set(cc) - allowed
    if unknown:
        raise ConfigError(f"unknown checking option(s): {', '.join(sorted(unknown))}")

    check_url = _validate_url(cc.get("check_url", ""), "checking.check_url", ("http", "https"))
    anonymity_check_url = _validate_url(
        cc.get("anonymity_check_url", ""), "checking.anonymity_check_url", ("http", "https")
    )
    user_agent_check = str(cc.get("user_agent", ""))
    # A user_agent that cannot be sent would fail every check.
    if "\n" in user_agent_check or "\r" in user_agent_check:
        raise ConfigError("invalid 'checking.user_agent' in config")

    checking = CheckingConfig(
        check_url=check_url,
        max_concurrent_checks=_get_max_concurrent_checks(
            _validate_int(cc.get("max_concurrent_checks", 1),
                          "checking.max_concurrent_checks", minimum=1)
        ),
        timeout=_validate_timeout(cc.get("timeout"), "checking.timeout"),
        connect_timeout=_validate_timeout(cc.get("connect_timeout"), "checking.connect_timeout"),
        user_agent=user_agent_check,
        anonymity=bool(cc.get("anonymity", True)),
        anonymity_check_url=anonymity_check_url,
    )

    # ------------------------------------------------------------ pool
    pool_raw = raw.get("pool", {})
    if not isinstance(pool_raw, dict):
        raise ConfigError("the [pool] table must be a table")
    unknown = set(pool_raw) - {"enabled", "path"}
    if unknown:
        raise ConfigError(f"unknown pool option(s): {', '.join(sorted(unknown))}")
    pool = PoolConfig(
        enabled=bool(pool_raw.get("enabled", True)),
        path=Path(str(pool_raw.get("path", "proxy_pool.db"))),
    )

    # --------------------------------------------------------------- output
    oc = raw.get("output")
    if not isinstance(oc, dict):
        raise ConfigError("the [output] table is required")
    allowed = {"path", "sort_by_speed", "txt", "json"}
    unknown = set(oc) - allowed
    if unknown:
        raise ConfigError(f"unknown output option(s): {', '.join(sorted(unknown))}")

    txt_raw = oc.get("txt", {})
    if not isinstance(txt_raw, dict) or set(txt_raw) - {"enabled"}:
        raise ConfigError("output.txt accepts only 'enabled'")
    json_raw = oc.get("json", {})
    if not isinstance(json_raw, dict) or set(json_raw) - {
        "enabled", "include_asn", "include_geolocation"
    }:
        raise ConfigError("output.json accepts 'enabled', 'include_asn', 'include_geolocation'")

    txt = TxtOutputConfig(enabled=bool(txt_raw.get("enabled", False)))
    json_cfg = JsonOutputConfig(
        enabled=bool(json_raw.get("enabled", False)),
        include_asn=bool(json_raw.get("include_asn", False)),
        include_geolocation=bool(json_raw.get("include_geolocation", False)),
    )
    if not txt.enabled and not json_cfg.enabled:
        raise ConfigError(
            "at least one of 'output.json' or 'output.txt' must be enabled in config"
        )

    output = OutputConfig(
        path=_get_output_path(Path(str(oc.get("path", "./out")))),
        sort_by_speed=bool(oc.get("sort_by_speed", True)),
        txt=txt,
        json=json_cfg,
    )

    return Config(debug=debug, scraping=scraping, checking=checking, output=output, pool=pool)


def fallback_config_path() -> Optional[Path]:
    """A config.toml outside the working directory, when there is one.

    Frozen EXEs look next to the executable and inside the bundle (where
    --add-data put the shipped config.toml); dev runs have none.
    """
    if not getattr(sys, "frozen", False):
        return None
    exe_dir = Path(sys.executable).parent / "config.toml"
    if exe_dir.exists():
        return exe_dir
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "config.toml"
        if bundled.exists():
            return bundled
    return None


def load_config(path: Optional[Path] = None) -> Config:
    """Load the config, falling back to the bundled default.

    When a config.toml (the default name, wherever it was asked for) is
    missing — e.g. an EXE in a fresh folder — the shipped copy is extracted
    next to the executable so the user can edit it. A missing file with any
    other name is an error.
    """
    if path is None:
        path = get_config_path()
    path = Path(path)
    explicit = path.name != "config.toml"
    if not path.exists() and not explicit:
        fallback = fallback_config_path()
        if fallback is not None:
            target = Path(sys.executable).parent / "config.toml"
            try:
                shutil.copyfile(fallback, target)
                path = target
            except OSError:
                path = fallback
        else:
            # No bundled copy available in a fresh folder: write one out.
            target = Path("config.toml")
            try:
                target.write_text(DEFAULT_CONFIG_TOML, encoding="utf-8")
                path = target
            except OSError as e:
                raise ConfigError(f"无法生成默认配置文件 {target}：{e}") from e
    if not path.exists():
        raise ConfigError(f"配置文件不存在：{path.resolve()}")
    return from_raw_config(read_config(path))
