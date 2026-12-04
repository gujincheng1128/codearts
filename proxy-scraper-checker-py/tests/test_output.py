"""Tests for output.py, ported from the Rust tests in output.rs."""

import asyncio
import json
from pathlib import Path

from proxy_scraper_checker.checker import check_all
from proxy_scraper_checker.output import (
    compare_timeout,
    count_by_protocol,
    natural_sort_key,
    save_proxies,
    summary,
)
from proxy_scraper_checker.proxy import Proxy, ProxyAuth, ProxyType

from helpers import make_config, run_async


def proxy(host, port, timeout=None, protocol=ProxyType.HTTP, auth=None):
    return Proxy(protocol=protocol, host=host, port=port, timeout=timeout, auth=auth)


# ------------------------------------------------------------------ sorting

def test_addresses_sort_numerically_not_lexicographically():
    proxies = [
        proxy("1.2.3.10", 80),
        proxy("1.2.3.9", 8080),
        proxy("1.2.3.9", 80),
    ]
    proxies.sort(key=natural_sort_key)
    assert [p.to_string(False) for p in proxies] == [
        "1.2.3.9:80",
        "1.2.3.9:8080",
        "1.2.3.10:80",
    ]


def test_hostnames_sort_after_addresses():
    proxies = [
        proxy("1proxy.example.com", 80),
        proxy("255.255.255.255", 80),
    ]
    proxies.sort(key=natural_sort_key)
    assert [p.to_string(False) for p in proxies] == [
        "255.255.255.255:80",
        "1proxy.example.com:80",
    ]


def test_speed_order_puts_unchecked_proxies_last():
    proxies = [
        proxy("1.1.1.1", 80, None),
        proxy("2.2.2.2", 80, 0.9),
        proxy("3.3.3.3", 80, 0.1),
    ]
    proxies.sort(key=compare_timeout)
    assert [p.host for p in proxies] == ["3.3.3.3", "2.2.2.2", "1.1.1.1"]


def test_speed_ties_are_broken_by_identity():
    timeout = 1.0
    proxies = [
        proxy("2.2.2.2", 80, timeout),
        proxy("1.1.1.1", 8080, timeout),
        proxy("1.1.1.1", 80, timeout),
    ]
    proxies.sort(key=compare_timeout)
    assert [p.to_string(False) for p in proxies] == ["1.1.1.1:80", "1.1.1.1:8080", "2.2.2.2:80"]


def test_natural_order_breaks_ties_on_credentials():
    with_auth = proxy("1.1.1.1", 80, auth=ProxyAuth("user", "pass"))
    proxies = [with_auth, proxy("1.1.1.1", 80)]
    proxies.sort(key=natural_sort_key)
    assert [p.to_string(False) for p in proxies] == ["1.1.1.1:80", "user:pass@1.1.1.1:80"]


# ----------------------------------------------------------------- saving

def test_saving_replaces_the_previous_output(tmp_path):
    (tmp_path / "proxies").mkdir()
    (tmp_path / "proxies" / "socks4.txt").write_text("stale")
    (tmp_path / "proxies.json").write_text("stale")

    config = make_config(
        tmp_path,
        check_url=None,
        sort_by_speed=False,
        json_enabled=True,
        txt_enabled=True,
    )
    location = save_proxies(config, [proxy("1.1.1.1", 80)])

    assert not (tmp_path / "proxies" / "socks4.txt").exists() or (
        tmp_path / "proxies" / "socks4.txt"
    ).read_text() == ""
    assert (tmp_path / "proxies" / "all.txt").read_text() == "http://1.1.1.1:80"
    assert (tmp_path / "proxies" / "http.txt").read_text() == "1.1.1.1:80"
    for name in ("proxies.json", "proxies_pretty.json"):
        data = json.loads((tmp_path / name).read_text())
        assert data[0]["host"] == "1.1.1.1"
    leftovers = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_json_names_the_credentials_apart(tmp_path):
    config = make_config(tmp_path, check_url=None, sort_by_speed=False,
                         json_enabled=True, txt_enabled=False)
    p = proxy("1.1.1.1", 80, 1.234, auth=ProxyAuth("user", "pass"))
    save_proxies(config, [p])
    data = json.loads((tmp_path / "proxies.json").read_text())
    assert data[0]["username"] == "user"
    assert data[0]["password"] == "pass"
    assert data[0]["timeout"] == 1.23
    assert data[0]["exit_ip"] is None
    assert data[0]["asn"] is None


def test_without_json_output_only_the_lists_are_saved(tmp_path):
    config = make_config(tmp_path, check_url=None, sort_by_speed=False,
                         json_enabled=False, txt_enabled=True)
    save_proxies(config, [proxy("1.1.1.1", 80)])
    assert (tmp_path / "proxies" / "all.txt").read_text() == "http://1.1.1.1:80"
    assert (tmp_path / "proxies" / "http.txt").read_text() == "1.1.1.1:80"
    assert (tmp_path / "proxies" / "socks4.txt").read_text() == ""
    assert (tmp_path / "proxies" / "socks5.txt").read_text() == ""
    assert not (tmp_path / "proxies.json").exists()


# ----------------------------------------------------------------- summary

def test_the_summary_counts_what_was_saved_out_of_what_was_found(tmp_path):
    config = make_config(
        tmp_path,
        check_url="http://check.test/",
        protocols={ProxyType.HTTP, ProxyType.SOCKS4, ProxyType.SOCKS5},
    )
    found = count_by_protocol(
        [
            proxy("1.1.1.1", 80),
            proxy("1.1.1.1", 81),
            proxy("1.1.1.1", 82, protocol=ProxyType.SOCKS5),
        ]
    )
    saved = count_by_protocol([proxy("1.1.1.1", 80)])

    assert (
        summary(config, found, saved, "./out", False)
        == "Saved 1 of 3 proxies to ./out (HTTP 1, SOCKS4 0, SOCKS5 0)"
    )
    assert (
        summary(config, found, saved, "./out", True)
        == "Saved 1 proxy found before the stop to ./out (HTTP 1, SOCKS4 0, SOCKS5 0)"
    )


def test_the_summary_drops_what_means_nothing_in_this_run(tmp_path):
    config = make_config(tmp_path, check_url=None)
    config.scraping.enabled_protocols = {ProxyType.HTTP}
    saved = count_by_protocol([proxy("1.1.1.1", 80)])
    assert summary(config, saved, saved, "./out", False) == "Saved 1 proxy to ./out"


# ------------------------------------------------------------------- flow

def test_a_run_that_finds_nothing_leaves_the_previous_results(tmp_path):
    config = make_config(tmp_path, check_url=None, json_enabled=False, txt_enabled=True)
    (tmp_path / "proxies").mkdir()
    (tmp_path / "proxies" / "all.txt").write_text("old")
    proxies = run_async(lambda ev: check_all(config, [], ev))
    assert proxies == []
    assert (tmp_path / "proxies" / "all.txt").read_text() == "old"
