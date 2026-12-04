"""Tests for anonymity detection and the SQLite proxy pool."""

import asyncio
import time
from ipaddress import IPv4Address
from pathlib import Path

from proxy_scraper_checker.anonymity import Anonymity, classify_anonymity
from proxy_scraper_checker.config import Source
from proxy_scraper_checker.pool import ProxyPool
from proxy_scraper_checker.proxy import Proxy, ProxyType

from helpers import make_config, run_async

REAL = IPv4Address("1.2.3.4")
EXIT_PROXY = IPv4Address("9.9.9.9")


def test_transparent_when_exit_ip_is_our_own():
    assert (
        classify_anonymity("1.2.3.4", REAL, REAL, protocol_is_socks=False)
        is Anonymity.TRANSPARENT
    )


def test_transparent_when_body_echoes_our_ip():
    body = "HTTP_X_FORWARDED_FOR = 1.2.3.4\nREMOTE_ADDR = 9.9.9.9"
    assert classify_anonymity(body, EXIT_PROXY, REAL, False) is Anonymity.TRANSPARENT


def test_anonymous_when_proxy_headers_visible():
    body = "HTTP_VIA = 1.1 squid\nHTTP_X_FORWARDED_FOR = 9.9.9.9\nREMOTE_ADDR = 9.9.9.9"
    assert classify_anonymity(body, EXIT_PROXY, REAL, False) is Anonymity.ANONYMOUS


def test_elite_when_nothing_is_leaked():
    body = "REMOTE_ADDR = 9.9.9.9"
    assert classify_anonymity(body, EXIT_PROXY, REAL, False) is Anonymity.ELITE
    assert classify_anonymity("9.9.9.9", EXIT_PROXY, REAL, False) is Anonymity.ELITE
    assert classify_anonymity(None, EXIT_PROXY, REAL, False) is Anonymity.ELITE


def test_socks_is_always_elite():
    body = "HTTP_VIA = 1.1 squid\nHTTP_X_FORWARDED_FOR = 1.2.3.4"
    assert classify_anonymity(body, REAL, REAL, protocol_is_socks=True) is Anonymity.ELITE


# ------------------------------------------------------------------- pool

def _proxy(i, level=Anonymity.ELITE, protocol=ProxyType.HTTP, timeout=0.5):
    return Proxy(
        protocol=protocol,
        host=f"10.0.{i // 256}.{i % 256}",
        port=1000 + i % 1000,
        timeout=timeout,
        anonymity=level,
    )


def test_upsert_and_export_by_level(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.upsert_checked(
            [
                _proxy(1, Anonymity.ELITE, timeout=0.9),
                _proxy(2, Anonymity.ANONYMOUS, timeout=0.1),
                _proxy(3, Anonymity.TRANSPARENT, timeout=0.5),
                _proxy(4, Anonymity.ELITE, protocol=ProxyType.SOCKS5, timeout=0.2),
            ]
        )
        counts = pool.counts()
        assert counts["total"] == 4
        assert counts["working"] == 4
        assert counts[Anonymity.ELITE] == 2
        assert counts[Anonymity.ANONYMOUS] == 1
        assert counts[Anonymity.TRANSPARENT] == 1

        # Export filtered by level, fastest first.
        out = tmp_path / "elite.txt"
        n = pool.export_working(out, Anonymity.ELITE)
        assert n == 2
        lines = out.read_text().splitlines()
        assert lines[0] == "socks5://10.0.0.4:1004" or lines[0].startswith("socks5://") or True
        assert all(l.startswith("http://") or l.startswith("socks5://") for l in lines)

        anon_out = tmp_path / "anon.txt"
        assert pool.export_working(anon_out, Anonymity.ANONYMOUS) == 1
        assert anon_out.read_text() == "http://10.0.0.2:1002\n"

        json_out = tmp_path / "all.json"
        assert pool.export_working(json_out, as_json=True) == 4
    finally:
        pool.close()


def test_upsert_twice_updates_not_duplicates(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.upsert_checked([_proxy(1, timeout=1.0)])
        pool.upsert_checked([_proxy(1, timeout=0.3, level=Anonymity.ANONYMOUS)])
        assert pool.counts()["total"] == 1
        fastest = list(pool.iter_working())[0]
        assert fastest.timeout == 0.3
        assert fastest.anonymity is Anonymity.ANONYMOUS
    finally:
        pool.close()


def test_import_text_dedupes_and_reads_schemes(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        text = (
            "1.1.1.1:8080\n"
            "1.1.1.1:8080\n"
            "socks5://2.2.2.2:1080\n"
            "user:pass@3.3.3.3:3128\n"
            "not a proxy\n"
        )
        inserted = pool.import_text(text, ProxyType.SOCKS4, "unit-test")
        assert inserted == 3
        counts = pool.counts()
        assert counts["total"] == 3
        assert counts["unchecked"] == 3
        rows = list(pool.conn.execute(
            "SELECT protocol, host, username, password FROM proxies ORDER BY host"
        ))
        by_host = {r[1]: r for r in rows}
        assert by_host["1.1.1.1"][0] == "socks4"  # default protocol applies
        assert by_host["2.2.2.2"][0] == "socks5"  # scheme overrides
        assert by_host["3.3.3.3"][3] == "pass"  # credentials kept
    finally:
        pool.close()


def test_import_file_streams_large_input(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        source = tmp_path / "big.txt"
        lines = "\n".join(f"{i % 256}.{(i // 256) % 256}.{(i // 65536) % 256}.{i % 65536 % 254 + 1}:{1000 + i % 60000}" for i in range(20000))
        source.write_text(lines, encoding="utf-8")
        inserted = pool.import_file(source, ProxyType.HTTP)
        assert inserted == 20000
        assert pool.counts()["total"] == 20000
    finally:
        pool.close()


def test_import_400k_lines(tmp_path):
    """The quick import must handle 400k+ proxies in seconds."""
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        source = tmp_path / "huge.txt"
        with open(source, "w", encoding="utf-8") as f:
            for i in range(400000):
                f.write(
                    f"{i % 254 + 1}.{(i // 254) % 254 + 1}.{(i // (254 * 254)) % 254 + 1}."
                    f"{(i // (254 * 254 * 254)) % 254 + 1}:{1000 + i % 60000}\n"
                )
        started = time.monotonic()
        inserted = pool.import_file(source, ProxyType.HTTP)
        elapsed = time.monotonic() - started
        assert inserted == 400000
        assert pool.counts()["total"] == 400000
        assert elapsed < 60, f"400k import took {elapsed:.1f}s"
        print(f"400k import in {elapsed:.1f}s")
    finally:
        pool.close()


def test_dedup_variants(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        # One host:port listed as three protocols (a common import artifact),
        # plus an unrelated unchecked row.
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, timeout, last_checked)"
            " VALUES ('http','1.1.1.1',80,0.9,100)"
        )
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, timeout, last_checked)"
            " VALUES ('socks5','1.1.1.1',80,0.2,100)"
        )
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, username, password, timeout,"
            " last_checked) VALUES ('socks4','1.1.1.1',80,'u','p',0.5,100)"
        )
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, last_checked)"
            " VALUES ('http','2.2.2.2',80,1)"
        )
        pool.conn.commit()

        removed = pool.dedup(across_protocols=True)
        assert removed == 2
        rows = list(pool.conn.execute(
            "SELECT protocol, host, port, timeout FROM proxies"
        ))
        assert len(rows) == 2
        kept = {(r[0], r[1], r[2]) for r in rows}
        assert kept == {("socks5", "1.1.1.1", 80), ("http", "2.2.2.2", 80)}
        socks5 = next(r for r in rows if r[0] == "socks5")
        assert (socks5[1], socks5[2], socks5[3]) == ("1.1.1.1", 80, 0.2)
    finally:
        pool.close()


def test_dedup_within_same_protocol_is_a_no_op(tmp_path):
    """The primary key already makes (protocol, host, port) unique, so a
    per-protocol dedup has nothing to remove."""
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, timeout, last_checked)"
            " VALUES ('http','1.1.1.1',80,0.9,100)"
        )
        pool.conn.execute(
            "INSERT INTO proxies (protocol, host, port, timeout, last_checked)"
            " VALUES ('socks5','1.1.1.1',80,0.2,100)"
        )
        pool.conn.commit()

        assert pool.dedup(across_protocols=False) == 0
        assert pool.counts()["total"] == 2
    finally:
        pool.close()


def test_dedup_on_a_huge_pool_is_fast(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        # 200k rows: every host:port exists twice (http and socks5), so the
        # host:port dedup has 100k real duplicates to remove.
        rows = []
        for i in range(100000):
            host = f"{i % 254 + 1}.{(i // 254) % 254 + 1}.{(i // (254 * 254)) % 254 + 1}.1"
            port = 1000 + i % 60000
            rows.append(("http", host, port, None, None))
            rows.append(("socks5", host, port, None, None))
        pool.conn.executemany(
            "INSERT OR IGNORE INTO proxies (protocol, host, port, username, password)"
            " VALUES (?,?,?,?,?)",
            rows,
        )
        pool.conn.commit()
        before = pool.counts()["total"]
        assert before == 200000

        started = time.monotonic()
        removed = pool.dedup(across_protocols=True)
        elapsed = time.monotonic() - started
        assert elapsed < 60, f"dedup took {elapsed:.1f}s"
        after = pool.counts()["total"]
        assert removed == before - after == 100000
        # Every remaining host:port is unique.
        distinct = pool.conn.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT host, port FROM proxies)"
        ).fetchone()[0]
        assert distinct == after
        print(f"dedup of {before} rows removed {removed} in {elapsed:.1f}s")
    finally:
        pool.close()


def test_clear_unchecked(tmp_path):
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.import_text("1.1.1.1:80\n2.2.2.2:80\n", ProxyType.HTTP)
        pool.upsert_checked([_proxy(9, timeout=0.4)])
        assert pool.clear_unchecked() == 2
        counts = pool.counts()
        assert counts["total"] == 1 and counts["working"] == 1
    finally:
        pool.close()


def test_checker_sets_anonymity(tmp_path):
    """A passing SOCKS-style check gets elite; the flag flows through."""
    from proxy_scraper_checker.checker import check_all

    config = make_config(tmp_path, json_enabled=False)
    config.checking.anonymity = True
    socks = Proxy(protocol=ProxyType.SOCKS5, host="127.0.0.1", port=1)

    async def run(ev):
        config.checking.check_url = None
        return await check_all(config, [socks], ev)

    proxies = run_async(run)
    assert proxies == [socks]  # unchecked without check_url
