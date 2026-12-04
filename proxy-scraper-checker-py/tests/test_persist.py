"""Tests for session persistence (persist.py)."""

import json

from proxy_scraper_checker import persist


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "state.json"
    data = {
        "version": 1,
        "config_path": r"F:\some\config.toml",
        "last_run": {"found": 100, "working": 7, "saved": 7},
        "log_tail": ["12:00:00 INFO line one", "12:00:01 INFO line two"],
    }
    persist.save_state(data, path)
    assert persist.load_state(path) == data


def test_state_file_is_json_on_disk(tmp_path):
    path = tmp_path / "state.json"
    persist.save_state({"k": "值"}, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"k": "值"}


def test_save_is_atomic_no_tmp_leftover(tmp_path):
    path = tmp_path / "state.json"
    persist.save_state({"k": 1}, path)
    leftovers = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []
    assert path.exists()


def test_load_missing_file_is_empty(tmp_path):
    assert persist.load_state(tmp_path / "nope.json") == {}


def test_load_corrupt_file_is_empty_not_crash(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{ not json !!!", encoding="utf-8")
    assert persist.load_state(path) == {}


def test_load_non_dict_is_empty(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert persist.load_state(path) == {}


def test_overwrite_replaces_previous_state(tmp_path):
    path = tmp_path / "state.json"
    persist.save_state({"run": 1}, path)
    persist.save_state({"run": 2}, path)
    assert persist.load_state(path) == {"run": 2}


def test_unicode_roundtrip(tmp_path):
    path = tmp_path / "state.json"
    data = {"message": "Saved 5 proxies to ./out (HTTP 4, SOCKS5 1)", "log_tail": ["中文日志"]}
    persist.save_state(data, path)
    assert persist.load_state(path) == data
