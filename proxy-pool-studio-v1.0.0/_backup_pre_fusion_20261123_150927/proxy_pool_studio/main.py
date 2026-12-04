"""Main flow, ported from main.rs (run_without_tui).

Scrapes proxies from the configured sources, checks them concurrently and
saves the working ones.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from typing import Optional

import aiohttp

from .anonymity import fetch_real_ip
from .checker import check_all
from .config import Config, load_config
from .http_client import create_scraping_session
from .ipdb import DbType, db_path, download, open_reader
from .output import count_by_protocol, save_proxies, summary
from .pool import ProxyPool
from .scraper import scrape_all
from .utils import pretty_error

logger = logging.getLogger(__name__)


async def download_ipdb(
    config: Config, session: aiohttp.ClientSession, cancel_event: asyncio.Event
) -> None:
    """Download the enabled databases while scraping, not while checking, so
    the download does not compete with the checks for bandwidth and skew
    their timeouts."""
    databases = [
        (DbType.ASN, config.asn_enabled()),
        (DbType.GEO, config.geolocation_enabled()),
    ]
    tasks = []
    for db_type, enabled in databases:
        if not enabled:
            continue
        tasks.append(_download_one(db_type, session, cancel_event))
    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, BaseException) and not isinstance(r, asyncio.CancelledError):
                logger.error("IP database task failed: %s", pretty_error(r))


async def _download_one(db_type: DbType, session: aiohttp.ClientSession,
                        cancel_event: asyncio.Event) -> None:
    # A failed download doesn't stop the run: the copy from an earlier run is
    # used, and without one the field stays null in the output.
    try:
        await download(db_type, session)
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.warning("failed to download %s database: %s", db_type.value, pretty_error(e))


async def main_task(config: Config, cancel_event: asyncio.Event, state=None) -> str:
    session = create_scraping_session(config)

    # Our own public IP anchors the transparency test for anonymity levels.
    real_ip = None
    if config.checking.anonymity and config.checking.check_url:
        target = config.checking.anonymity_check_url or config.checking.check_url
        real_ip = await fetch_real_ip(session, target)

    try:
        _download, scraped = await asyncio.gather(
            download_ipdb(config, session, cancel_event),
            scrape_all(config, session, cancel_event, state),
        )
    finally:
        await session.close()

    found = count_by_protocol(scraped)

    proxies = await check_all(config, scraped, cancel_event, state, real_ip)

    if not proxies:
        text = "No proxies to save - previous results left untouched"
        logger.warning(text)
        if state is not None:
            state.finish(text, ok=True)
        return text

    # A stop during the save comes after everything was checked.
    stopped = cancel_event.is_set()
    saved = count_by_protocol(proxies)
    if state is not None:
        state.set_stage(state.SAVING)

    # The save is disk-heavy; keep it off the event loop.
    location = await asyncio.get_running_loop().run_in_executor(
        None, save_proxies, config, proxies
    )
    if config.pool.enabled:
        await asyncio.get_running_loop().run_in_executor(
            None, _save_to_pool, config, proxies
        )
    if state is not None:
        state.saved = len(proxies)

    text = summary(config, found, saved, location, stopped)
    logger.info(text)
    logger.info("Thank you for using proxy-pool-studio!")
    if state is not None:
        state.finish(text, ok=True)
    return text


def _save_to_pool(config: Config, proxies: list) -> None:
    """Feed the verified proxies (with geolocation) into the pool database."""
    pool = ProxyPool(config.pool.path)
    try:
        geo_db = asn_db = None
        if config.geolocation_enabled():
            try:
                geo_db = open_reader(db_path(DbType.GEO))
            except Exception as e:
                logger.warning("pool geolocation enrichment skipped: %s", e)
        if config.asn_enabled():
            try:
                asn_db = open_reader(db_path(DbType.ASN))
            except Exception as e:
                logger.warning("pool ASN enrichment skipped: %s", e)
        inserted = pool.upsert_checked(proxies, geo_db=geo_db, asn_db=asn_db)
        logger.info("Proxy pool at %s now holds %d verified entries",
                    config.pool.path, inserted)
    finally:
        pool.close()


def _update_pool_after_verification(
    config: Config, checked: list, failed: list, geo_db=None, asn_db=None
) -> None:
    """Verify results back into the pool; failed proxies are removed.

    Callers open the GeoLite/ASN readers once per run and pass them in -
    reopening maxminddb files for every chunk would waste file handles
    and parse time.
    """
    pool = ProxyPool(config.pool.path)
    try:
        pool.upsert_checked(checked, geo_db=geo_db, asn_db=asn_db)
        pool.delete_proxies(failed)
    finally:
        pool.close()


def _open_geo_dbs(config: Config) -> tuple:
    """Open the geolocation/ASN readers once per verification run."""
    geo_db = asn_db = None
    if config.geolocation_enabled():
        try:
            geo_db = open_reader(db_path(DbType.GEO))
        except Exception as e:
            logger.warning("pool geolocation enrichment skipped: %s", e)
    if config.asn_enabled():
        try:
            asn_db = open_reader(db_path(DbType.ASN))
        except Exception as e:
            logger.warning("pool ASN enrichment skipped: %s", e)
    return geo_db, asn_db


VERIFY_CHUNK_SIZE = 1000


async def verify_pool_task(config: Config, cancel_event: asyncio.Event, state=None) -> str:
    """Verify the unchecked proxies that were imported into the pool.

    Survivors get their anonymity level, response time and geolocation
    recorded; the failed ones are removed from the pool.

    Work runs in chunks of VERIFY_CHUNK_SIZE and each chunk is committed
    to the pool immediately, so an unexpected shutdown loses at most one
    chunk of progress instead of the whole run.
    """
    pool = ProxyPool(config.pool.path)
    try:
        unchecked = pool.unchecked_proxies()
    finally:
        pool.close()

    if not unchecked:
        text = "代理池中没有未验证的代理"
        logger.warning(text)
        if state is not None:
            state.finish(text, ok=True)
        return text

    logger.info("开始验证代理池中 %d 条未验证代理", len(unchecked))
    session = create_scraping_session(config)

    # Our own public IP anchors the transparency test, as in the main run.
    real_ip = None
    if config.checking.anonymity and config.checking.check_url:
        target = config.checking.anonymity_check_url or config.checking.check_url
        real_ip = await fetch_real_ip(session, target)

    if state is not None:
        state.start_checking(len(unchecked))

    total_checked = 0
    processed = 0
    stopped = False
    executor = asyncio.get_running_loop().run_in_executor
    # Open the GeoLite/ASN readers once for the whole run, reuse per chunk.
    geo_db, asn_db = await executor(None, _open_geo_dbs, config)
    try:
        for i in range(0, len(unchecked), VERIFY_CHUNK_SIZE):
            if cancel_event.is_set():
                stopped = True
                break
            chunk = unchecked[i : i + VERIFY_CHUNK_SIZE]
            checked = await check_all(config, chunk, cancel_event, None, real_ip)
            checked_keys = {(p.protocol, p.host, p.port) for p in checked}
            failed = [
                p for p in chunk if (p.protocol, p.host, p.port) not in checked_keys
            ]
            # Commit this chunk right away - crash safety.
            await executor(
                None, _update_pool_after_verification,
                config, checked, failed, geo_db, asn_db,
            )
            processed += len(chunk)
            total_checked += len(checked)
            if state is not None:
                state.set_check_progress(processed, total_checked)
    finally:
        await session.close()
        for reader in (geo_db, asn_db):
            if reader is not None:
                try:
                    reader.close()
                except Exception:
                    pass

    if state is not None:
        state.saved = total_checked

    if stopped:
        text = (
            f"验证已停止：本轮存活 {total_checked} 条已入池，"
            f"剩余未验证 {len(unchecked) - processed} 条保留在池中"
        )
    else:
        text = (
            f"代理验证完成：存活 {total_checked} / {len(unchecked)}，"
            f"失败 {len(unchecked) - total_checked} 条已从池中移除"
        )
    logger.info(text)
    if state is not None:
        state.finish(text, ok=True)
    return text


def setup_logging(debug: bool) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger("proxy_pool_studio").setLevel(logging.DEBUG if debug else logging.INFO)
    # Very chatty, and not ours.
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def _watch_signals(loop: asyncio.AbstractEventLoop, cancel_event: asyncio.Event) -> None:
    def stop(signum, frame) -> None:
        logger.info("Received %s signal, exiting...", signal.Signals(signum).name)
        loop.call_soon_threadsafe(cancel_event.set)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, stop)
        except (OSError, ValueError):
            logger.warning("Failed to listen for %s signal", sig)


async def _run(
    config: Config,
    state=None,
    cancel_event: Optional[asyncio.Event] = None,
    install_signals: bool = True,
) -> str:
    if cancel_event is None:
        cancel_event = asyncio.Event()
        if install_signals:
            _watch_signals(asyncio.get_running_loop(), cancel_event)
    try:
        return await main_task(config, cancel_event, state)
    except Exception as e:
        if state is not None:
            state.finish(str(e), ok=False)
        raise


def main(argv: Optional[list] = None) -> int:
    try:
        config = load_config()
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    setup_logging(config.debug)
    try:
        result = asyncio.run(_run(config))
        print(result)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        logger.error("%s", pretty_error(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
