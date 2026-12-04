"""Config resolution fallback tests: the EXE works in a fresh folder."""

import sys

import pytest

from proxy_scraper_checker import config as config_mod
from proxy_scraper_checker.config import ConfigError, load_config


def test_missing_default_config_is_generated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    loaded = load_config("config.toml")

    assert (tmp_path / "config.toml").exists()
    assert loaded.checking.check_url is not None
    assert loaded.pool.enabled is True
    # The generated file parses on the next load too.
    assert load_config("config.toml").checking.check_url == loaded.checking.check_url


def test_explicit_missing_path_is_a_chinese_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path / "nope.toml")
    assert "配置文件不存在" in str(exc.value)
    assert "nope.toml" in str(exc.value)


def test_frozen_exe_falls_back_to_its_own_folder(tmp_path, monkeypatch):
    exe_dir = tmp_path / "app"
    exe_dir.mkdir()
    (exe_dir / "config.toml").write_text(
        'debug = false\n[output]\npath = "out"\nsort_by_speed = false\n'
        "[output.txt]\nenabled = true\n[output.json]\nenabled = true\n"
        "[checking]\ncheck_url = 'http://check.test/'\n"
        "max_concurrent_checks = 8\ntimeout = 5.0\nconnect_timeout = 3.0\n"
        "[scraping]\ntimeout = 10.0\nconnect_timeout = 5.0\n"
        "[scraping.http]\nenabled = true\nurls = []\n"
        "[scraping.socks4]\nenabled = true\nurls = []\n"
        "[scraping.socks5]\nenabled = true\nurls = []\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "app.exe"))
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    monkeypatch.chdir(fresh)  # cwd has no config.toml; the exe folder does

    loaded = load_config("config.toml")

    assert loaded.checking.check_url == "http://check.test/"
    assert loaded.output.sort_by_speed is False


def test_read_error_messages_are_chinese(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path / "missing.toml")
    assert "无法读取配置文件" in str(exc.value) or "配置文件不存在" in str(exc.value)

    bad = tmp_path / "bad.toml"
    bad.write_text("debug = ", encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(bad)
    assert "不是有效的 TOML" in str(exc.value)
