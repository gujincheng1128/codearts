"""pool geo browsing/export + 500k-row import performance."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from proxy_pool_studio.anonymity import Anonymity
from proxy_pool_studio.pool import ProxyPool
from proxy_pool_studio.proxy import Proxy, ProxyType


def _seed(pool: ProxyPool) -> None:
    """Two countries, three levels, one unchecked import."""
    pool.import_text(
        "1.1.1.1:8000\n1.1.1.2:8000\n2.2.2.1:9000\n2.2.2.2:9000\n3.3.3.3:7000\n",
        ProxyType.HTTP,
        source="test",
    )
    verified = [
        Proxy(protocol=ProxyType.HTTP, host="1.1.1.1", port=8000,
              timeout=1.0, exit_ip=None, anonymity=Anonymity.ELITE),
        Proxy(protocol=ProxyType.HTTP, host="1.1.1.2", port=8000,
              timeout=2.0, exit_ip=None, anonymity=Anonymity.ANONYMOUS),
        Proxy(protocol=ProxyType.HTTP, host="2.2.2.1", port=9000,
              timeout=3.0, exit_ip=None, anonymity=Anonymity.TRANSPARENT),
        Proxy(protocol=ProxyType.HTTP, host="2.2.2.2", port=9000,
              timeout=4.0, exit_ip=None, anonymity=Anonymity.ELITE),
    ]
    # Direct SQL enrichment: the geo columns normally come from the checker.
    pool.upsert_checked(verified)
    pool.conn.execute(
        "UPDATE proxies SET country = ?, city = ? WHERE host LIKE '1.1.1.%'",
        ("United States", "Los Angeles"),
    )
    pool.conn.execute(
        "UPDATE proxies SET country = ?, city = ? WHERE host LIKE '2.2.2.%'",
        ("Japan", "Tokyo"),
    )
    pool.conn.commit()


def test_browse_filters_by_country(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    _seed(pool)
    try:
        rows = pool.browse(limit=100, country="Japan")
        assert {r["endpoint"] for r in rows} == {
            "http://2.2.2.1:9000", "http://2.2.2.2:9000"
        }
        assert all(r["anonymity"] in ("超级匿名", "透明") for r in rows)
        top = pool.counts_by_country()
        assert dict(top)["United States"] == 2
        assert dict(top)["Japan"] == 2
    finally:
        pool.close()


def test_browse_level_filter_chinese_labels(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    _seed(pool)
    try:
        rows = pool.browse(limit=100, anonymity=Anonymity.ELITE)
        assert {r["endpoint"] for r in rows} == {
            "http://1.1.1.1:8000", "http://2.2.2.2:9000"
        }
        assert all(r["anonymity"] == "超级匿名" for r in rows)
    finally:
        pool.close()


def test_export_working_by_country(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    _seed(pool)
    try:
        out = tmp_path / "jp.txt"
        count = pool.export_working(out, country="Japan")
        assert count == 2
        lines = out.read_text(encoding="utf-8").strip().splitlines()
        assert lines == ["http://2.2.2.1:9000", "http://2.2.2.2:9000"]

        out_json = tmp_path / "jp.json"
        count = pool.export_working(out_json, country="Japan", as_json=True)
        assert count == 2
        assert '"country": "Japan"' in out_json.read_text(encoding="utf-8")
    finally:
        pool.close()


def test_export_all_includes_unchecked(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    _seed(pool)
    try:
        out = tmp_path / "all.txt"
        count = pool.export_all(out)
        assert count == 5  # 4 verified + 1 unchecked (3.3.3.3:7000)
        text = out.read_text(encoding="utf-8")
        assert "http://3.3.3.3:7000" in text

        out_json = tmp_path / "all.json"
        assert pool.export_all(out_json, as_json=True) == 5
        assert '"verified": false' in out_json.read_text(encoding="utf-8")
    finally:
        pool.close()


def test_import_500k_performance(tmp_path: Path) -> None:
    """50 万行去重导入应在 30 秒内完成，且去重计数正确。"""
    import random

    random.seed(42)
    hosts = set()
    lines = []
    while len(lines) < 500_000:
        h = f"{random.randint(1, 223)}.{random.randint(0, 255)}." \
            f"{random.randint(0, 255)}.{random.randint(1, 254)}"
        p = random.choice([80, 3128, 8080, 1080, 8000])
        if (h, p) in hosts:
            continue  # deliberately insert ~5% duplicates below
        hosts.add((h, p))
        lines.append(f"{h}:{p}#http")
    # ~25k duplicated lines
    lines += random.sample(lines, 25_000)
    src = tmp_path / "big.txt"
    src.write_text("\n".join(lines), encoding="utf-8")

    pool = ProxyPool(tmp_path / "pool.db")
    try:
        start = time.perf_counter()
        inserted = pool.import_file(src, ProxyType.HTTP)
        elapsed = time.perf_counter() - start
        assert inserted == len(hosts)
        assert pool.counts()["total"] == len(hosts)
        assert elapsed < 30, f"50 万行导入耗时 {elapsed:.1f}s，超出 30s 预算"
        start = time.perf_counter()
        removed = pool.dedup()
        assert removed == 0  # import already deduplicated via UNIQUE key
        assert time.perf_counter() - start < 60
    finally:
        pool.close()
