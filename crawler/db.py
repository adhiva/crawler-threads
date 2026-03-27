"""SQLite database layer for crawl persistence."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import CrawlRun, DiscoveredLink, LinkCheck

_SCHEMA = """
CREATE TABLE IF NOT EXISTS crawl_runs (
    id              TEXT PRIMARY KEY,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    seed_url        TEXT NOT NULL,
    max_depth       INTEGER NOT NULL,
    max_pages       INTEGER NOT NULL,
    total_pages_processed INTEGER DEFAULT 0,
    status          TEXT DEFAULT 'running',
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS discovered_links (
    id              TEXT PRIMARY KEY,
    run_id          TEXT NOT NULL,
    source_page_url TEXT NOT NULL,
    raw_href        TEXT NOT NULL,
    normalized_url  TEXT NOT NULL,
    depth           INTEGER NOT NULL,
    discovered_at   TEXT NOT NULL,
    visited         INTEGER DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES crawl_runs(id)
);

CREATE TABLE IF NOT EXISTS link_checks (
    id                  TEXT PRIMARY KEY,
    run_id              TEXT NOT NULL,
    discovered_link_id  TEXT NOT NULL,
    request_method      TEXT DEFAULT 'GET',
    status_code         INTEGER,
    response_time_ms    REAL,
    final_url           TEXT,
    error_message       TEXT,
    checked_at          TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES crawl_runs(id),
    FOREIGN KEY (discovered_link_id) REFERENCES discovered_links(id)
);
"""


_BUFFER_SIZE = 50  # flush every N records


class Database:
    """SQLite wrapper with buffered batch writes for crawl data."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self._link_buffer: list[DiscoveredLink] = []
        self._check_buffer: list[LinkCheck] = []

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    def connect(self) -> None:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self.flush()
        if self._conn:
            self._conn.close()
            self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._conn

    # ------------------------------------------------------------------
    # Buffered writes — batch insert + single commit
    # ------------------------------------------------------------------

    def buffer_link(self, link: DiscoveredLink) -> None:
        self._link_buffer.append(link)
        if len(self._link_buffer) >= _BUFFER_SIZE:
            self._flush_links()

    def buffer_check(self, check: LinkCheck) -> None:
        self._check_buffer.append(check)
        if len(self._check_buffer) >= _BUFFER_SIZE:
            self._flush_checks()

    def flush(self) -> None:
        """Flush all buffered records to the database."""
        self._flush_links()
        self._flush_checks()

    def _flush_links(self) -> None:
        if not self._link_buffer:
            return
        self.conn.executemany(
            """INSERT INTO discovered_links
               (id, run_id, source_page_url, raw_href, normalized_url,
                depth, discovered_at, visited)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    lnk.id, lnk.run_id, lnk.source_page_url, lnk.raw_href,
                    lnk.normalized_url, lnk.depth,
                    lnk.discovered_at.isoformat(), int(lnk.visited),
                )
                for lnk in self._link_buffer
            ],
        )
        self.conn.commit()
        self._link_buffer.clear()

    def _flush_checks(self) -> None:
        if not self._check_buffer:
            return
        self.conn.executemany(
            """INSERT INTO link_checks
               (id, run_id, discovered_link_id, request_method,
                status_code, response_time_ms, final_url,
                error_message, checked_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    chk.id, chk.run_id, chk.discovered_link_id,
                    chk.request_method, chk.status_code,
                    chk.response_time_ms, chk.final_url,
                    chk.error_message, chk.checked_at.isoformat(),
                )
                for chk in self._check_buffer
            ],
        )
        self.conn.commit()
        self._check_buffer.clear()

    # ------------------------------------------------------------------
    # Crawl runs (not buffered — only 1-2 writes per run)
    # ------------------------------------------------------------------

    def insert_run(self, run: CrawlRun) -> None:
        self.conn.execute(
            """INSERT INTO crawl_runs
               (id, started_at, finished_at, seed_url, max_depth, max_pages,
                total_pages_processed, status, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run.id,
                run.started_at.isoformat(),
                run.finished_at.isoformat() if run.finished_at else None,
                run.seed_url,
                run.max_depth,
                run.max_pages,
                run.total_pages_processed,
                run.status,
                run.notes,
            ),
        )
        self.conn.commit()

    def finish_run(
        self,
        run_id: str,
        *,
        total_pages: int,
        status: str = "completed",
        notes: str | None = None,
    ) -> None:
        self.conn.execute(
            """UPDATE crawl_runs
               SET finished_at = ?, total_pages_processed = ?,
                   status = ?, notes = ?
               WHERE id = ?""",
            (datetime.utcnow().isoformat(), total_pages, status, notes, run_id),
        )
        self.conn.commit()

    # ------------------------------------------------------------------
    # Queries for reporting
    # ------------------------------------------------------------------

    def get_report_rows(self, run_id: str) -> list[dict]:
        """Return detailed report rows joining all three tables."""
        cur = self.conn.execute(
            """SELECT
                   cr.id           AS run_id,
                   dl.source_page_url,
                   dl.raw_href,
                   dl.normalized_url,
                   lc.status_code,
                   lc.final_url,
                   lc.response_time_ms,
                   dl.depth,
                   lc.checked_at,
                   lc.error_message
               FROM link_checks lc
               JOIN discovered_links dl ON dl.id = lc.discovered_link_id
               JOIN crawl_runs cr       ON cr.id = lc.run_id
               WHERE lc.run_id = ?
               ORDER BY lc.checked_at""",
            (run_id,),
        )
        cols = [desc[0] for desc in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_summary(self, run_id: str) -> dict:
        """Return summary counters for a run."""
        row = self.conn.execute(
            "SELECT total_pages_processed FROM crawl_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        pages = row[0] if row else 0

        total_links = self.conn.execute(
            "SELECT COUNT(*) FROM discovered_links WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]

        total_checked = self.conn.execute(
            "SELECT COUNT(*) FROM link_checks WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]

        def _count_range(lo: int, hi: int) -> int:
            return self.conn.execute(
                """SELECT COUNT(*) FROM link_checks
                   WHERE run_id = ? AND status_code >= ? AND status_code < ?""",
                (run_id, lo, hi),
            ).fetchone()[0]

        errors = self.conn.execute(
            """SELECT COUNT(*) FROM link_checks
               WHERE run_id = ? AND status_code IS NULL""",
            (run_id,),
        ).fetchone()[0]

        # Top source pages with most broken links (4xx + 5xx)
        broken_sources = self.conn.execute(
            """SELECT dl.source_page_url, COUNT(*) AS cnt
               FROM link_checks lc
               JOIN discovered_links dl ON dl.id = lc.discovered_link_id
               WHERE lc.run_id = ?
                 AND (lc.status_code >= 400 OR lc.status_code IS NULL)
               GROUP BY dl.source_page_url
               ORDER BY cnt DESC
               LIMIT 10""",
            (run_id,),
        ).fetchall()

        return {
            "run_id": run_id,
            "total_pages_crawled": pages,
            "total_links_found": total_links,
            "total_checked": total_checked,
            "2xx": _count_range(200, 300),
            "3xx": _count_range(300, 400),
            "4xx": _count_range(400, 500),
            "5xx": _count_range(500, 600),
            "errors": errors,
            "top_broken_sources": [
                {"source": s, "broken_count": c} for s, c in broken_sources
            ],
        }
