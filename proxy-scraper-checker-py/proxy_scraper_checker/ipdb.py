"""MaxMind database download and cache, ported from ipdb.rs.

The databases are GeoLite Data created by MaxMind, available from
https://www.maxmind.com, under https://www.maxmind.com/en/geolite2/eula.
"""

from __future__ import annotations

import asyncio
import enum
import logging
import os
from pathlib import Path
from typing import Optional

import aiohttp
import maxminddb

from .utils import pretty_error

CACHE_DIRECTORY_NAME = "proxy_scraper_checker"
# A database download has no total time limit, however slow the connection,
# and the checks wait for it. Only a connection that delivers nothing at all
# for this long is given up on, so a stall cannot hang the run.
STALL_TIMEOUT = 60.0  # seconds
CHUNK_SIZE = 64 * 1024

logger = logging.getLogger(__name__)


class DbType(enum.Enum):
    ASN = "ASN"
    GEO = "geolocation"

    @property
    def url(self) -> str:
        if self is DbType.ASN:
            return (
                "https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/refs/heads/"
                "download/GeoLite2-ASN.mmdb"
            )
        return (
            "https://raw.githubusercontent.com/P3TERX/GeoLite.mmdb/refs/heads/"
            "download/GeoLite2-City.mmdb"
        )

    @property
    def db_filename(self) -> str:
        if self is DbType.ASN:
            return "asn_database.mmdb"
        return "geolocation_database.mmdb"


def get_cache_path() -> Path:
    """The user's cache directory + proxy_scraper_checker.

    Like dirs::cache_dir: %LocalAppData% on Windows, XDG_CACHE_HOME or
    ~/.cache elsewhere.
    """
    if os.name == "nt":
        parent = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        parent = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    path = parent / CACHE_DIRECTORY_NAME
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise RuntimeError(f"failed to create directory: {path}") from e
    return path


def db_path(db_type: DbType) -> Path:
    return get_cache_path() / db_type.db_filename


def tmp_path(db_type: DbType) -> Path:
    return db_path(db_type).with_suffix(".mmdb.tmp")


def etag_path(db_type: DbType) -> Path:
    return db_path(db_type).with_suffix(".mmdb.etag")


def open_reader(path: Path) -> maxminddb.Reader:
    try:
        return maxminddb.open_database(str(path), maxminddb.MODE_MMAP)
    except Exception as e:
        raise RuntimeError(f"failed to open IP database: {path}") from e


def save_etag(db_type: DbType, etag: str) -> None:
    try:
        etag_path(db_type).write_text(etag, encoding="utf-8")
    except OSError as e:
        raise RuntimeError(f"failed to write to file: {etag_path(db_type)}") from e


def read_etag(db_type: DbType) -> Optional[str]:
    path = etag_path(db_type)
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise RuntimeError(f"failed to read file: {path}") from e
    # Unreadable contents only mean downloading the database again.
    etag = content.decode("utf-8", errors="replace").strip()
    return etag if etag and "\n" not in etag and "\r" not in etag else None


def remove_etag(db_type: DbType) -> None:
    try:
        etag_path(db_type).unlink()
    except FileNotFoundError:
        pass
    except OSError as e:
        raise RuntimeError(f"failed to remove file: {etag_path(db_type)}") from e


async def _read_body_with_stall_guard(response: aiohttp.ClientResponse) -> list:
    """Read the body chunk by chunk, giving up when nothing arrives for
    STALL_TIMEOUT seconds - so a download that stops midway is given up on."""
    chunks: list = []
    loop = asyncio.get_running_loop()
    while True:
        try:
            chunk = await asyncio.wait_for(
                response.content.read(CHUNK_SIZE), timeout=STALL_TIMEOUT
            )
        except asyncio.TimeoutError as e:
            raise RuntimeError(f"received no data for {int(STALL_TIMEOUT)} seconds") from e
        if not chunk:
            return chunks
        chunks.append(chunk)
        await asyncio.sleep(0)  # yield to the loop so cancellation is seen


async def _save_db(db_type: DbType, response: aiohttp.ClientResponse) -> None:
    chunks = await _read_body_with_stall_guard(response)
    tmp = tmp_path(db_type)
    body = b"".join(chunks)
    loop = asyncio.get_running_loop()
    # Write off the event loop: a 50 MB database would block it.
    await loop.run_in_executor(None, _write_file, tmp, body)

    # A body that is not a database must not replace one that works.
    open_reader(tmp)

    target = db_path(db_type)
    try:
        os.replace(tmp, target)
    except OSError as e:
        raise RuntimeError(f"failed to rename {tmp} to {target}") from e


def _write_file(path: Path, body: bytes) -> None:
    with open(path, "wb") as f:
        f.write(body)


async def download(db_type: DbType, session: aiohttp.ClientSession) -> None:
    # Left by a download that was cut short.
    try:
        tmp_path(db_type).unlink()
    except OSError:
        pass

    headers = {}
    # The ETag only vouches for a file that still opens; otherwise a damaged
    # database would be reported as up to date forever.
    try:
        open_reader(db_path(db_type))
        etag = read_etag(db_type)
        if etag:
            headers["If-None-Match"] = etag
    except (RuntimeError, OSError):
        pass

    request = session.get(db_type.url, headers=headers, timeout=aiohttp.ClientTimeout(total=None))
    try:
        response = await asyncio.wait_for(request, timeout=STALL_TIMEOUT)
    except asyncio.TimeoutError as e:
        raise RuntimeError(f"received no data for {int(STALL_TIMEOUT)} seconds") from e

    try:
        if response.status == 304:
            logger.info(
                "Latest %s database is already cached at %s", db_type.value, db_path(db_type)
            )
            return

        response.raise_for_status()
        etag = response.headers.get("ETag")

        await _save_db(db_type, response)
    finally:
        response.release()

    logger.info("Downloaded %s database to %s", db_type.value, db_path(db_type))

    try:
        if etag:
            save_etag(db_type, etag)
        else:
            remove_etag(db_type)
    except OSError as e:
        # The database itself is in place; this only costs a repeat download.
        logger.warning(
            "%s database will be downloaded again next run: %s", db_type.value, pretty_error(e)
        )


def lookup_record(reader: Optional[maxminddb.Reader], addr) -> Optional[dict]:
    """A bad record costs one proxy its ASN or geolocation, not the whole save."""
    if reader is None:
        return None
    try:
        return reader.get(str(addr))
    except Exception as e:
        logger.warning("failed to look up %s in IP database: %s", addr, e)
        return None
