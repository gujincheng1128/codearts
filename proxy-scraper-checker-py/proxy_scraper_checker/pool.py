"""SQLite-backed proxy pool.

The pool keeps every proxy ever seen, unchecked imports included, and
remembers the anonymity level, response time, exit IP and geolocation of
the ones that were verified. SQLite with batched executemany handles
imports of 400k+ rows in seconds; a UNIQUE key deduplicates everything.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path
from typing import Iterable, Iterator, Optional

from .anonymity import Anonymity
from .proxy import Proxy, ProxyAuth, ProxyType

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS proxies (
    protocol   TEXT NOT NULL,
    host       TEXT NOT NULL,
    port       INTEGER NOT NULL,
    username   TEXT,
    password   TEXT,
    anonymity  TEXT,
    timeout    REAL,
    exit_ip    TEXT,
    country    TEXT,
    city       TEXT,
    asn        INTEGER,
    last_checked REAL,
    source     TEXT,
    PRIMARY KEY (protocol, host, port)
)
"""
CREATE_INDEX = "CREATE INDEX IF NOT EXISTS idx_proxies_anonymity ON proxies (anonymity)"

BATCH_SIZE = 20000


def _row(proxy: Proxy, source: Optional[str] = None, geo=None, asn=None) -> tuple:
    country = city = None
    asn_num = None
    if geo is not None:
        country = _en_name((geo.get("country") or {}).get("names"))
        city = _en_name((geo.get("city") or {}).get("names"))
    if asn is not None:
        asn_num = asn.get("autonomous_system_number")
    return (
        proxy.protocol.lowercase,
        proxy.host,
        proxy.port,
        proxy.auth.username if proxy.auth else None,
        proxy.auth.password if proxy.auth else None,
        proxy.anonymity.value if proxy.anonymity else None,
        proxy.timeout,
        str(proxy.exit_ip) if proxy.exit_ip else None,
        country,
        city,
        asn_num,
        time.time() if proxy.timeout is not None else None,
        source,
    )


def _en_name(names) -> Optional[str]:
    if isinstance(names, dict):
        return names.get("en")
    return None


class ProxyPool:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        # A busy timeout keeps GUI workers and a running pipeline from
        # failing each other with "database is locked".
        self.conn = sqlite3.connect(
            str(self.path), timeout=30.0, check_same_thread=False
        )
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute(_SCHEMA)
        self.conn.execute(CREATE_INDEX)
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------ upsert

    def upsert_checked(self, proxies: Iterable[Proxy], geo_db=None, asn_db=None) -> int:
        """Insert or refresh verified proxies, with geolocation enrichment."""
        rows = []
        for proxy in proxies:
            geo = asn = None
            if proxy.exit_ip is not None:
                if geo_db is not None:
                    geo = _lookup(geo_db, str(proxy.exit_ip))
                if asn_db is not None:
                    asn = _lookup(asn_db, str(proxy.exit_ip))
            rows.append(_row(proxy, geo=geo, asn=asn))
        return self._executemany(
            "INSERT OR REPLACE INTO proxies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )

    def import_text(
        self,
        text: str,
        default_protocol: ProxyType = ProxyType.HTTP,
        source: Optional[str] = None,
        progress=None,
    ) -> int:
        """Bulk-import proxies from any text: deduped, unchecked, fast.

        A scheme in a line overrides the default protocol. Lines that carry
        no proxy pattern are ignored. Returns the number of rows inserted.
        """
        from .parsers import proxy_matches

        rows: list = []
        inserted = 0

        def flush() -> None:
            nonlocal inserted
            if not rows:
                return
            inserted += self._executemany(
                "INSERT OR IGNORE INTO proxies (protocol, host, port, username, password,"
                " source) VALUES (?,?,?,?,?,?)",
                rows,
            )
            if progress is not None:
                progress(inserted)
            rows.clear()

        for m in proxy_matches(text):
            try:
                protocol = ProxyType.parse(m.protocol) if m.protocol else default_protocol
                port = int(m.port)
            except (ValueError, TypeError):
                continue
            rows.append((protocol.lowercase, m.host, port, m.username, m.password, source))
            if len(rows) >= BATCH_SIZE:
                flush()
        flush()
        return inserted

    def import_file(
        self,
        path: Path,
        default_protocol: ProxyType = ProxyType.HTTP,
        progress=None,
    ) -> int:
        """Stream a file in chunks so imports of any size stay bounded."""
        total = 0
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            carry = ""
            while True:
                chunk = f.read(4 * 1024 * 1024)
                if not chunk:
                    break
                # Keep the last partial line in the carry for the next chunk.
                carry += chunk
                cut = carry.rfind("\n")
                if cut == -1:
                    continue
                total += self.import_text(
                    carry[:cut], default_protocol, str(path), progress
                )
                carry = carry[cut + 1 :]
        if carry.strip():
            total += self.import_text(carry, default_protocol, str(path), progress)
        return total

    # ------------------------------------------------------------ queries

    def counts(self) -> dict:
        out = {"total": 0, "working": 0, Anonymity.ELITE: 0, Anonymity.ANONYMOUS: 0,
               Anonymity.TRANSPARENT: 0, "unchecked": 0}
        for protocol, anonymity, timeout, count in self.conn.execute(
            "SELECT protocol, anonymity, timeout, COUNT(*) FROM proxies GROUP BY protocol,"
            " anonymity, timeout IS NULL"
        ):
            out["total"] += count
            if timeout is None:
                out["unchecked"] += count
            else:
                out["working"] += count
                try:
                    key = Anonymity(anonymity) if anonymity else Anonymity.ELITE
                except ValueError:
                    key = Anonymity.ELITE
                out[key] += count
        return out

    def iter_working(
        self,
        anonymity: Optional[Anonymity] = None,
        protocol: Optional[ProxyType] = None,
    ) -> Iterator[Proxy]:
        """Yield verified proxies, fastest first, optionally by level."""
        query = "SELECT protocol, host, port, username, password, timeout, exit_ip, anonymity" \
                " FROM proxies WHERE timeout IS NOT NULL"
        params: list = []
        if anonymity is not None:
            query += " AND anonymity = ?"
            params.append(anonymity.value)
        if protocol is not None:
            query += " AND protocol = ?"
            params.append(protocol.lowercase)
        query += " ORDER BY timeout ASC"
        for row in self.conn.execute(query, params):
            yield _row_to_proxy(row)

    def export_working(
        self,
        path: Path,
        anonymity: Optional[Anonymity] = None,
        protocol: Optional[ProxyType] = None,
        as_json: bool = False,
    ) -> int:
        """Write the working proxies (optionally one level) to a file.

        .json gets every recorded field; anything else gets ready-to-paste
        `protocol://[user:pass@]host:port` lines, fastest first.
        """
        rows = list(self.iter_working(anonymity, protocol))
        if as_json:
            import json

            data = [
                {
                    "protocol": p.protocol.lowercase,
                    "username": p.auth.username if p.auth else None,
                    "password": p.auth.password if p.auth else None,
                    "host": p.host,
                    "port": p.port,
                    "timeout": round(p.timeout, 2) if p.timeout is not None else None,
                    "anonymity": p.anonymity.value if p.anonymity else None,
                }
                for p in rows
            ]
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                for p in rows:
                    f.write(p.to_string(True))
                    f.write("\n")
        return len(rows)

    def clear_unchecked(self) -> int:
        cur = self.conn.execute("DELETE FROM proxies WHERE timeout IS NULL")
        self.conn.commit()
        return cur.rowcount

    def unchecked_proxies(self, limit: Optional[int] = None) -> list:
        """Every imported-but-never-verified proxy, as Proxy objects."""
        query = (
            "SELECT protocol, host, port, username, password FROM proxies"
            " WHERE timeout IS NULL"
        )
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        proxies = []
        for protocol_s, host, port, username, password in self.conn.execute(query):
            auth = ProxyAuth(username=username, password=password) if username else None
            proxies.append(
                Proxy(protocol=ProxyType.parse(protocol_s), host=host, port=port, auth=auth)
            )
        return proxies

    def delete_proxies(self, proxies: Iterable[Proxy]) -> int:
        """Remove the given keys exactly (used for proxies that failed a check)."""
        rows = [(p.protocol.lowercase, p.host, p.port) for p in proxies]
        removed = 0
        for start in range(0, len(rows), BATCH_SIZE):
            batch = rows[start : start + BATCH_SIZE]
            cur = self.conn.executemany(
                "DELETE FROM proxies WHERE protocol = ? AND host = ? AND port = ?", batch
            )
            removed += cur.rowcount
        self.conn.commit()
        return removed

    def dedup(self, across_protocols: bool = True) -> int:
        """Remove duplicate entries, keeping the best record of each group.

        A group shares host and port (and protocol too when across_protocols
        is False). The best record is a verified one with the fastest
        response, falling back to the most recently touched row. Returns the
        number of rows removed.
        """
        order = "host, port" if across_protocols else "protocol, host, port"
        rows = list(
            self.conn.execute(
                f"SELECT rowid, {order}, timeout, last_checked FROM proxies"
                f" ORDER BY {order}"
            )
        )
        key_len = 2 if across_protocols else 3

        def rank(row: tuple):
            timeout, last_checked = row[-2], row[-1]
            verified = 0 if timeout is not None else 1
            speed = timeout if timeout is not None else float("inf")
            recency = -(last_checked or 0)
            return (verified, speed, recency)

        to_delete: list = []
        i = 0
        while i < len(rows):
            group_key = rows[i][1 : 1 + key_len]
            j = i
            best_row = rows[i]
            while j < len(rows) and rows[j][1 : 1 + key_len] == group_key:
                if rank(rows[j]) < rank(best_row):
                    best_row = rows[j]
                j += 1
            for k in range(i, j):
                if rows[k][0] != best_row[0]:
                    to_delete.append((rows[k][0],))
            i = j

        removed = 0
        for start in range(0, len(to_delete), BATCH_SIZE):
            batch = to_delete[start : start + BATCH_SIZE]
            cur = self.conn.executemany("DELETE FROM proxies WHERE rowid = ?", batch)
            removed += cur.rowcount
        self.conn.commit()
        return removed

    # ------------------------------------------------------------- internals

    def _executemany(self, sql: str, rows: list) -> int:
        if not rows:
            return 0
        cur = self.conn.executemany(sql, rows)
        self.conn.commit()
        return cur.rowcount


def _lookup(reader, addr):
    try:
        return reader.get(addr)
    except Exception:
        return None


def _row_to_proxy(row) -> Proxy:
    protocol_s, host, port, username, password, timeout, exit_ip_s, anonymity_s = row
    auth = ProxyAuth(username=username, password=password) if username else None
    anonymity = None
    if anonymity_s:
        try:
            anonymity = Anonymity(anonymity_s)
        except ValueError:
            anonymity = None
    from ipaddress import IPv4Address

    try:
        exit_ip = IPv4Address(exit_ip_s) if exit_ip_s else None
    except ValueError:
        exit_ip = None
    return Proxy(
        protocol=ProxyType.parse(protocol_s),
        host=host,
        port=port,
        auth=auth,
        timeout=timeout,
        exit_ip=exit_ip,
        anonymity=anonymity,
    )
