"""Tests for parsers.py, ported from the Rust tests in parsers.rs."""

import pytest

from proxy_scraper_checker.parsers import parse_exit_ip, parse_ipv4, proxy_matches
from ipaddress import IPv4Address


def endpoints(text):
    return [f"{m.host_cidr}:{m.port}" for m in proxy_matches(text)]


def matches_nothing(text):
    return next(proxy_matches(text), None) is None


def test_plain_host_port():
    assert endpoints("1.2.3.4:8080") == ["1.2.3.4:8080"]


def test_surrounding_text_is_ignored():
    assert endpoints("proxy = 1.2.3.4:8080 (elite)") == ["1.2.3.4:8080"]


def test_every_proxy_on_a_line_is_found():
    assert endpoints("1.2.3.4:8080,5.6.7.8:1080,9.10.11.12:3128") == [
        "1.2.3.4:8080",
        "5.6.7.8:1080",
        "9.10.11.12:3128",
    ]


def test_adjacent_proxies_share_one_separator():
    assert endpoints("1.2.3.4:8080 5.6.7.8:1080") == ["1.2.3.4:8080", "5.6.7.8:1080"]


def test_html_and_json_need_no_cleanup():
    assert endpoints("<td>1.2.3.4</td><td>8080</td><td>1.2.3.4:8080</td>") == ["1.2.3.4:8080"]
    assert endpoints('{"proxy": "socks5://1.2.3.4:1080"}') == ["1.2.3.4:1080"]


def test_scheme_is_extracted():
    protocols = [
        m.protocol
        for m in proxy_matches(
            "http://1.1.1.1:80 socks4a://2.2.2.2:80 SOCKS5H://3.3.3.3:80 4.4.4.4:80"
        )
    ]
    assert protocols == ["http", "socks4a", "SOCKS5H", None]


def test_credentials_are_extracted():
    matches = list(proxy_matches("socks5://user:pass@1.2.3.4:1080"))
    assert len(matches) == 1
    m = matches[0]
    assert m.protocol == "socks5"
    assert m.username == "user"
    assert m.password == "pass"
    assert m.host == "1.2.3.4"
    assert m.port == "1080"


def test_cidr_keeps_prefix_in_host_cidr_only():
    m = next(proxy_matches("1.2.3.0/24:8080"))
    assert m.host_cidr == "1.2.3.0/24"
    assert m.host == "1.2.3.0"
    assert m.port == "8080"


def test_hostnames_are_matched():
    assert endpoints("proxy.example.com:3128") == ["proxy.example.com:3128"]
    assert endpoints("eu1.proxy.example.com:3128") == ["eu1.proxy.example.com:3128"]
    assert endpoints("my-proxy.example.com:80 1proxy.example.com:80") == [
        "my-proxy.example.com:80",
        "1proxy.example.com:80",
    ]
    assert endpoints("localhost:8080") == ["localhost:8080"]


def test_digits_in_a_bare_word_do_not_make_it_a_host():
    assert matches_nothing("sha256:1234")
    assert matches_nothing("user1:12345")
    assert matches_nothing("2024-01-15T12:34:56Z")


def test_out_of_range_values_are_rejected():
    assert matches_nothing("1.2.3.256:8080")
    assert matches_nothing("1.2.3.4:65536")
    assert matches_nothing("1.2.3.4")
    assert matches_nothing("1.2.3.0/8:8080")


def test_timestamps_and_versions_are_not_proxies():
    assert matches_nothing("updated 2024-01-15 12:30")
    assert matches_nothing("bumped to 2.5.0:8080")


def test_parse_ipv4_accepts_plain_and_padded_addresses():
    assert parse_ipv4("1.2.3.4") == IPv4Address("1.2.3.4")
    assert parse_ipv4("  1.2.3.4\n") == IPv4Address("1.2.3.4")
    assert parse_ipv4("1.2.3.4:8080") == IPv4Address("1.2.3.4")


def test_parse_ipv4_rejects_non_addresses():
    assert parse_ipv4("<html>not an ip</html>") is None
    assert parse_ipv4("") is None
    assert parse_ipv4("2001:db8::1") is None
    assert parse_ipv4("1.2.3.4:notaport") is None


def test_exit_ip_comes_from_either_body_shape():
    expected = IPv4Address("1.2.3.4")
    assert parse_exit_ip("1.2.3.4\n") == expected
    assert parse_exit_ip("\ufeff1.2.3.4\n") == expected
    assert parse_exit_ip('{"origin": "1.2.3.4"}') == expected
    assert parse_exit_ip('{"origin": "9.9.9.9, 1.2.3.4"}') == expected
    assert parse_exit_ip('{"ip": "1.2.3.4"}') is None
    assert parse_exit_ip("<html>hello</html>") is None
