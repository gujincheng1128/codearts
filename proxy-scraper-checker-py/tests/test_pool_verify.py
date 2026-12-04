"""End-to-end test: verifying the pool's unchecked proxies (verify_pool_task)."""

import asyncio
from ipaddress import IPv4Address

from proxy_scraper_checker.main import verify_pool_task
from proxy_scraper_checker.pool import ProxyPool
from proxy_scraper_checker.proxy import ProxyType

from helpers import FakeServer, make_config, run_async

EXIT_IP_REPLY = b"HTTP/1.1 200 OK\r\nContent-Length: 8\r\nConnection: close\r\n\r\n5.6.7.8\n"


def test_verify_pool_task_verifies_and_prunes(tmp_path):
    async def run(ev):
        async with FakeServer([EXIT_IP_REPLY]) as server:
            config = make_config(tmp_path)
            config.pool.path = tmp_path / "pool.db"
            pool = ProxyPool(config.pool.path)
            try:
                pool.import_text(f"{server.address}\n127.0.0.1:1\n", ProxyType.HTTP)
            finally:
                pool.close()

            text = await verify_pool_task(config, ev)
            return text

    text = run_async(run)
    assert "存活 1 / 2" in text
    assert "失败 1 条已从池中移除" in text

    pool = ProxyPool(tmp_path / "pool.db")
    try:
        counts = pool.counts()
        assert counts["working"] == 1
        assert counts["unchecked"] == 0
        working = list(pool.iter_working())
        assert len(working) == 1
        p = working[0]
        assert p.timeout is not None
        assert p.exit_ip == IPv4Address("5.6.7.8")
        assert p.anonymity is not None
        # The dead proxy (port 1) is gone; the survivor remains.
        ports = [r[0] for r in pool.conn.execute("SELECT port FROM proxies")]
        assert ports == [working[0].port] if ports else False
        assert 1 not in ports
    finally:
        pool.close()


def test_verify_pool_task_with_nothing_to_do(tmp_path):
    config = make_config(tmp_path)
    config.pool.path = tmp_path / "empty.db"

    async def run(ev):
        return await verify_pool_task(config, ev)

    text = run_async(run)
    assert "没有未验证的代理" in text
