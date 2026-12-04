"""Saving results, ported from output.rs.

Output is JSON with metadata, plus ready-to-paste plain text lists. Files are
staged next to their final names and renamed into place, so a save that
fails halfway leaves the previous results untouched.
"""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
import time
from ipaddress import IPv4Address
from pathlib import Path
from typing import Optional

import maxminddb

from .config import Config
from .ipdb import DbType, db_path, lookup_record, open_reader
from .proxy import ALL_PROXY_TYPES, Proxy, ProxyAuth, ProxyType
from .utils import grouped, plural

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------- ordering

def _auth_key(auth: Optional[ProxyAuth]) -> tuple:
    # None sorts before Some, mirroring Rust's Option ordering.
    if auth is None:
        return (0,)
    return (1, auth.username, auth.password)


def compare_timeout(proxy: Proxy) -> tuple:
    """Fastest first; unchecked proxies last; ties broken by identity."""
    return (
        proxy.timeout if proxy.timeout is not None else float("inf"),
        proxy.protocol,
        proxy.host,
        proxy.port,
        _auth_key(proxy.auth),
    )


def natural_sort_key(proxy: Proxy) -> tuple:
    """By protocol, IP (numerically, not lexicographically), port, credentials.

    Hostnames sort after addresses.
    """
    try:
        octets = IPv4Address(proxy.host).packed
        host_key: tuple = (0, octets)
    except ValueError:
        host_key = (1, proxy.host)
    return (proxy.protocol, host_key, proxy.port, _auth_key(proxy.auth))


def round_seconds(timeout: float) -> float:
    """Two decimals, half away from zero like Rust's f64::round."""
    return math.floor(timeout * 100 + 0.5) / 100


# --------------------------------------------------------------------- JSON

def _english_names(names) -> Optional[dict]:
    if not isinstance(names, dict):
        return None
    en = names.get("en")
    return {"en": en} if en is not None else {}


_NAME_FIELDS = (
    "city",
    "continent",
    "country",
    "registered_country",
    "represented_country",
)


def strip_non_english_names(geolocation: dict) -> dict:
    """Keep the structure, but leave every names map with its English entry."""
    out = dict(geolocation)
    for field in _NAME_FIELDS:
        value = out.get(field)
        if isinstance(value, dict):
            value = dict(value)
            value["names"] = _english_names(value.get("names"))
            out[field] = value
    subdivisions = out.get("subdivisions")
    if isinstance(subdivisions, list):
        fixed = []
        for sub in subdivisions:
            if isinstance(sub, dict):
                sub = dict(sub)
                sub["names"] = _english_names(sub.get("names"))
            fixed.append(sub)
        out["subdivisions"] = fixed
    return out


def proxy_json(proxy: Proxy, asn_db, geo_db) -> dict:
    record = {
        "protocol": proxy.protocol.lowercase,
        "username": proxy.auth.username if proxy.auth else None,
        "password": proxy.auth.password if proxy.auth else None,
        "host": proxy.host,
        "port": proxy.port,
        "timeout": round_seconds(proxy.timeout) if proxy.timeout is not None else None,
        "exit_ip": str(proxy.exit_ip) if proxy.exit_ip else None,
        "anonymity": proxy.anonymity.value if proxy.anonymity else None,
        "asn": None,
        "geolocation": None,
    }
    addr = proxy.exit_ip
    if addr is not None:
        record["asn"] = lookup_record(asn_db, addr)
        geo = lookup_record(geo_db, addr)
        if geo is not None:
            record["geolocation"] = strip_non_english_names(geo)
    return record


# -------------------------------------------------------------- file helpers

def commit_file(staged: Path, target: Path) -> None:
    try:
        os.replace(staged, target)
    except PermissionError:
        # Windows refuses to replace a file that a reader holds open, though
        # it usually allows overwriting it. Unlike a rename, that is not
        # atomic, so it is only the fallback.
        try:
            shutil.copyfile(staged, target)
            staged.unlink()
        except OSError as e:
            raise RuntimeError(f"failed to write {target}") from e


def _remove_dir(path: Path) -> None:
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        raise RuntimeError(f"failed to remove directory: {path}") from e


def clear_previous(previous: Path) -> None:
    """Whatever something still holds stays for a later save to clear."""
    if not previous.is_dir():
        return
    for entry in previous.iterdir():
        try:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        except OSError as e:
            logger.warning("failed to remove file: %s (%s)", entry, e)
    try:
        previous.rmdir()
    except OSError:
        pass  # stays only if something in it did, which was just reported


def commit_directory(staged: Path, target: Path) -> None:
    """Swap a staged directory in, keeping the previous one until it lands."""
    previous = target.with_name(target.name + ".old")
    nothing_there = not target.exists()
    aside: Optional[Path] = None
    if not nothing_there:
        clear_previous(previous)
        try:
            previous.mkdir(parents=True, exist_ok=True)
            aside = previous / str(time.time_ns())
            os.rename(target, aside)
        except OSError as e:
            clear_previous(previous)
            raise RuntimeError(f"failed to rename {target}") from e

    try:
        os.rename(staged, target)
    except OSError as e:
        failed = f"failed to rename {staged} to {target}"
        if aside is not None:
            try:
                os.rename(aside, target)
                clear_previous(previous)
            except OSError as restore_error:
                failed += f"; the previous output is in {aside}: {restore_error}"
        raise RuntimeError(failed) from e

    clear_previous(previous)


# --------------------------------------------------------------------- save

def _write_proxy_list(path: Path, proxies, include_protocol: bool) -> None:
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            first = True
            for proxy in proxies:
                if not first:
                    f.write("\n")
                f.write(proxy.to_string(include_protocol))
                first = False
    except OSError as e:
        raise RuntimeError(f"failed to write to file: {path}") from e


def _stage_json(path: Path, pretty: bool, proxies, asn_db, geo_db) -> None:
    records = [proxy_json(p, asn_db, geo_db) for p in proxies]
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            if pretty:
                json.dump(records, f, indent=2, ensure_ascii=False)
            else:
                json.dump(records, f, separators=(",", ":"), ensure_ascii=False)
    except OSError as e:
        raise RuntimeError(f"failed to write to file: {path}") from e


def _stage_txt(staging_path: Path, proxies, enabled_protocols) -> None:
    _remove_dir(staging_path)
    try:
        staging_path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise RuntimeError(f"failed to create directory: {staging_path}") from e

    _write_proxy_list(staging_path / "all.txt", proxies, True)
    for proto in ALL_PROXY_TYPES:
        if proto in enabled_protocols:
            _write_proxy_list(
                staging_path / f"{proto.lowercase}.txt",
                (p for p in proxies if p.protocol == proto),
                False,
            )
        else:
            # A protocol that is off still gets an empty file of its own.
            try:
                (staging_path / f"{proto.lowercase}.txt").touch()
            except OSError as e:
                raise RuntimeError(f"failed to write to file: {staging_path}") from e


def save_proxies(config: Config, proxies: list) -> str:
    """Write the survivors out, and return where they went.

    A file held open somewhere must not cost the formats that can be saved,
    so every commit failure is kept and reported together.
    """
    if config.output.sort_by_speed:
        proxies.sort(key=compare_timeout)
    else:
        proxies.sort(key=natural_sort_key)

    output_dir = config.output.path
    json_enabled = config.output.json.enabled
    txt_enabled = config.output.txt.enabled

    json_paths = (
        [(output_dir / "proxies.json", False), (output_dir / "proxies_pretty.json", True)]
        if json_enabled
        else []
    )
    directory_path = output_dir / "proxies" if txt_enabled else None
    staging_path = directory_path.with_name(directory_path.name + ".tmp") if txt_enabled else None

    asn_db = None
    geo_db = None
    if json_enabled:
        # A missing or damaged database only leaves its field null.
        if config.asn_enabled():
            try:
                asn_db = open_reader(db_path(DbType.ASN))
            except Exception as e:
                logger.warning("ASN data will be missing from the output: %s", e)
        if config.geolocation_enabled():
            try:
                geo_db = open_reader(db_path(DbType.GEO))
            except Exception as e:
                logger.warning("geolocation data will be missing from the output: %s", e)

    first_error: Optional[Exception] = None

    for path, pretty in json_paths:
        tmp = path.with_name(path.name + ".tmp")
        try:
            _stage_json(tmp, pretty, proxies, asn_db, geo_db)
        except Exception as e:
            first_error = first_error or e

    if txt_enabled:
        try:
            _stage_txt(staging_path, proxies, config.scraping.enabled_protocols)
        except Exception as e:
            first_error = first_error or e

    if first_error is not None:
        raise first_error

    commit_errors = []
    for path, _pretty in json_paths:
        tmp = path.with_name(path.name + ".tmp")
        try:
            commit_file(tmp, path)
        except Exception as e:
            commit_errors.append(e)

    if txt_enabled:
        try:
            commit_directory(staging_path, directory_path)
        except Exception as e:
            commit_errors.append(e)

    if commit_errors:
        raise RuntimeError("; ".join(str(e) for e in commit_errors))

    return str(output_dir.resolve())


def count_by_protocol(proxies) -> dict:
    counts = {t: 0 for t in ALL_PROXY_TYPES}
    for proxy in proxies:
        counts[proxy.protocol] += 1
    return counts


def summary(
    config: Config,
    found: dict,
    saved: dict,
    location: str,
    stopped: bool,
) -> str:
    protocols = sorted(config.scraping.enabled_protocols, key=lambda p: p.value)

    def total(counts: dict) -> int:
        return sum(counts[p] for p in protocols)

    saved_total = total(saved)
    if stopped:
        # Out of everything found, the rest would read as having failed.
        text = (
            f"Saved {grouped(saved_total)} {plural(saved_total, 'proxy', 'proxies')} "
            f"found before the stop to {location}"
        )
    elif config.checking.check_url is not None:
        found_total = total(found)
        text = (
            f"Saved {grouped(saved_total)} of {grouped(found_total)} "
            f"{plural(found_total, 'proxy', 'proxies')} to {location}"
        )
    else:
        text = (
            f"Saved {grouped(saved_total)} {plural(saved_total, 'proxy', 'proxies')} "
            f"to {location}"
        )

    if len(protocols) > 1:
        breakdown = ", ".join(f"{proto.uppercase} {grouped(saved[proto])}" for proto in protocols)
        text += f" ({breakdown})"
    return text
