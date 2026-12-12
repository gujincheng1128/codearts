"""Robustness / boundary tests for v1.1.0 hardening."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from proxy_pool_studio import persist
from proxy_pool_studio.pool import ProxyPool
from proxy_pool_studio.proxy import ProxyType
from proxy_pool_studio.state import RunState


def test_import_rejects_bad_ports_and_hosts(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        text = (
            "1.2.3.4:80\n"          # valid
            "1.2.3.5:0\n"           # port 0 -> rejected
            "1.2.3.6:70000\n"       # port > 65535 -> rejected
            "1.2.3.7:-5\n"          # negative -> rejected (regex may not match)
            + "x" * 300 + ":80\n"   # oversized host -> rejected
            "1.2.3.8:3128\n"        # valid
        )
        inserted = pool.import_text(text, ProxyType.HTTP)
        assert inserted == 2
        hosts = {row[1] for row in pool.conn.execute("SELECT protocol, host FROM proxies")}
        assert hosts == {"1.2.3.4", "1.2.3.8"}
    finally:
        pool.close()


def test_browse_limit_is_clamped(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.import_text("1.1.1.1:80\n2.2.2.2:80\n", ProxyType.HTTP)
        # Wild limits must not crash or return the whole pool unbounded.
        assert len(pool.browse(limit=0, verified_only=False)) <= 1
        assert len(pool.browse(limit=-5, verified_only=False)) <= 1
        assert len(pool.browse(limit=10**9, verified_only=False)) == 2
    finally:
        pool.close()


def test_browse_and_export_on_empty_pool(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        assert pool.browse() == []
        assert pool.counts_by_country() == []
        out = tmp_path / "all.txt"
        assert pool.export_all(out) == 0
        assert out.read_text(encoding="utf-8") == ""
        assert pool.dedup() == 0
        assert pool.clear_unchecked() == 0
        assert pool.counts()["total"] == 0
    finally:
        pool.close()


def test_unchecked_proxies_limit_is_clamped(tmp_path: Path) -> None:
    """A negative limit must not pull the whole table (SQLite treats
    LIMIT -1 as unlimited); zero/negative yields nothing."""
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        pool.import_text("1.1.1.1:80\n2.2.2.2:80\n3.3.3.3:80\n", ProxyType.HTTP)
        assert len(pool.unchecked_proxies()) == 3
        assert len(pool.unchecked_proxies(limit=None)) == 3
        assert len(pool.unchecked_proxies(limit=2)) == 2
        assert pool.unchecked_proxies(limit=0) == []
        assert pool.unchecked_proxies(limit=-1) == []
    finally:
        pool.close()


def test_state_progress_overwrite() -> None:
    state = RunState()
    state.start_checking(100)
    state.set_check_progress(42, 7)
    snap = state.snapshot()
    assert snap["checked"] == 42
    assert snap["working"] == 7
    assert snap["check_total"] == 100


def test_persist_survives_corrupt_state_file(tmp_path: Path) -> None:
    bad = tmp_path / persist.STATE_FILENAME
    bad.write_text("{ this is not json", encoding="utf-8")
    assert persist.load_state(bad) == {}
    persist.save_state({"version": 2, "config_path": "x"}, bad)
    assert persist.load_state(bad).get("config_path") == "x"


def test_import_unicode_and_junk_lines(tmp_path: Path) -> None:
    pool = ProxyPool(tmp_path / "pool.db")
    try:
        text = (
            "代理列表开始\n"
            "9.9.9.9:9999\n"
            "乱码行 ñ á 汉字\n"
            "not a proxy at all\n"
            "10.0.0.1:8080\n"
        )
        inserted = pool.import_text(text, ProxyType.HTTP)
        assert inserted == 2
    finally:
        pool.close()
