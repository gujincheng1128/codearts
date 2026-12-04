"""Tests for config.py and scraper.py."""

import asyncio

import pytest

from proxy_scraper_checker.config import ConfigError, load_config
from proxy_scraper_checker.proxy import Proxy, ProxyType
from proxy_scraper_checker.scraper import scrape_all

from helpers import make_config, run_async, shipped_raw_config


# ------------------------------------------------------------------- config

def test_shipped_config_parses():
    raw = shipped_raw_config()
    assert raw["scraping"]["timeout"] == 10.0
    assert raw["checking"]["check_url"]
    assert raw["scraping"]["http"]["enabled"] is True


def test_load_shipped_config(tmp_path):
    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    from proxy_scraper_checker.config import from_raw_config

    config = from_raw_config(raw)
    assert config.scraping.timeout == 10.0
    assert config.checking.check_url is not None
    assert ProxyType.HTTP in config.scraping.enabled_protocols
    assert ProxyType.SOCKS5 in config.scraping.enabled_protocols


def test_timeouts_must_be_positive(tmp_path):
    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    raw["scraping"]["timeout"] = 0.0
    from proxy_scraper_checker.config import from_raw_config

    with pytest.raises(ConfigError):
        from_raw_config(raw)


def test_at_least_one_output_is_required(tmp_path):
    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    raw["output"]["txt"]["enabled"] = False
    raw["output"]["json"]["enabled"] = False
    from proxy_scraper_checker.config import from_raw_config

    with pytest.raises(ConfigError):
        from_raw_config(raw)


def test_a_check_url_needs_an_http_scheme_and_a_host(tmp_path):
    from proxy_scraper_checker.config import from_raw_config

    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    raw["checking"]["check_url"] = "socks5://1.2.3.4:1080"
    with pytest.raises(ConfigError):
        from_raw_config(raw)


def test_empty_check_url_disables_checking(tmp_path):
    from proxy_scraper_checker.config import from_raw_config

    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    raw["checking"]["check_url"] = ""
    config = from_raw_config(raw)
    assert config.checking.check_url is None
    assert config.exit_ip_enabled() is False


def test_a_mistyped_source_option_is_an_error(tmp_path):
    from proxy_scraper_checker.config import _parse_source

    with pytest.raises(ConfigError):
        _parse_source({"url": "a", "header": {"Authorization": "b"}})
    with pytest.raises(ConfigError):
        _parse_source({"url": "a", "basic_auth": {"user": "b"}})


def test_disabled_protocols_get_no_sources(tmp_path):
    from proxy_scraper_checker.config import from_raw_config

    raw = shipped_raw_config()
    raw["output"]["path"] = str(tmp_path)
    raw["scraping"]["socks4"]["enabled"] = False
    config = from_raw_config(raw)
    assert config.scraping.sources[ProxyType.SOCKS4] == []
    assert config.scraping.sources[ProxyType.HTTP]


# ------------------------------------------------------------------ scraper

def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_sources_that_share_nothing_add_up_without_duplicates(tmp_path):
    config = make_config(
        tmp_path, protocols={ProxyType.HTTP, ProxyType.SOCKS5}
    )
    first = _write(tmp_path, "first.txt", "1.1.1.1:80 socks5://2.2.2.2:80")
    second = _write(tmp_path, "second.txt", "1.1.1.1:80 3.3.3.3:80 socks5://2.2.2.2:80")
    third = _write(tmp_path, "third.txt", "socks5://4.4.4.4:80")
    from proxy_scraper_checker.config import Source

    config.scraping.sources[ProxyType.HTTP] = [
        Source(url=first),
        Source(url=second),
        Source(url=third),
    ]

    proxies = run_async(lambda ev: scrape_all(config, None, ev))
    got = sorted(p.to_string(True) for p in proxies)
    assert got == [
        "http://1.1.1.1:80",
        "http://3.3.3.3:80",
        "socks5://2.2.2.2:80",
        "socks5://4.4.4.4:80",
    ]


def test_the_scheme_in_a_source_overrides_its_section(tmp_path):
    config = make_config(tmp_path, protocols={ProxyType.HTTP, ProxyType.SOCKS5})
    source = _write(tmp_path, "scheme.txt", "1.1.1.1:80 socks5://2.2.2.2:80 socks4://3.3.3.3:80")
    from proxy_scraper_checker.config import Source

    config.scraping.sources[ProxyType.HTTP] = [Source(url=source)]

    proxies = run_async(lambda ev: scrape_all(config, None, ev))
    got = sorted(p.to_string(True) for p in proxies)
    assert got == ["http://1.1.1.1:80", "socks5://2.2.2.2:80"]


def test_cidr_expands_to_hosts_and_keeps_credentials(tmp_path):
    config = make_config(tmp_path)
    source = _write(tmp_path, "cidr.txt", "user:pass@1.1.1.0/30:80")
    from proxy_scraper_checker.config import Source

    config.scraping.sources[ProxyType.HTTP] = [Source(url=source)]

    proxies = run_async(lambda ev: scrape_all(config, None, ev))
    got = sorted(p.to_string(True) for p in proxies)
    assert got == ["http://user:pass@1.1.1.1:80", "http://user:pass@1.1.1.2:80"]


def test_limit_counts_unique_proxies_and_cidr_hosts(tmp_path):
    from proxy_scraper_checker.config import Source

    text = "1.1.1.1:80 1.1.1.1:80 2.2.2.2:80"

    async def run(limit, source):
        config = make_config(tmp_path)
        config.scraping.max_proxies_per_source = limit
        config.scraping.sources[ProxyType.HTTP] = [Source(url=source)]
        return await scrape_all(config, None, asyncio.Event())

    source = _write(tmp_path, "limit.txt", text)
    assert len(asyncio.run(run(2, source))) == 2
    assert len(asyncio.run(run(1, source))) == 0

    cidr = _write(tmp_path, "limit-cidr.txt", "1.1.1.0/30:80")
    assert len(asyncio.run(run(1, cidr))) == 0
    assert len(asyncio.run(run(2, cidr))) == 2


def test_a_failing_source_only_gets_a_warning(tmp_path, caplog):
    from proxy_scraper_checker.config import Source

    config = make_config(tmp_path)
    missing = str(tmp_path / "missing.txt")
    config.scraping.sources[ProxyType.HTTP] = [Source(url=missing)]

    proxies = run_async(lambda ev: scrape_all(config, None, ev))
    assert proxies == []
    assert any("failed to read file to string" in r.message for r in caplog.records)
