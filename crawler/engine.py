"""Core crawl engine — async orchestrator with persistent workers."""

from __future__ import annotations

import asyncio
import csv
import random
import uuid
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import structlog

from .client import HttpClient
from .config import CrawlConfig
from .db import Database
from .extractor import extract_links
from .models import CrawlRun, DiscoveredLink, LinkCheck

log = structlog.get_logger()

_CSV_COLUMNS = ["url", "status_code", "source_url", "response_time_ms", "depth", "crawled_at", "error"]


class _QueueItem(NamedTuple):
    url: str
    depth: int
    source_url: str  # page that discovered this URL


class CrawlEngine:
    """Async crawl engine with persistent workers and batched DB writes."""

    def __init__(self, config: CrawlConfig, db: Database) -> None:
        self.config = config
        self.db = db
        self.run_id: str = ""
        self._visited: set[str] = set()
        self._pages_processed: int = 0
        self._queue: asyncio.Queue[_QueueItem] = asyncio.Queue()
        self._active_workers: int = 0
        self._csv_path: Path | None = None
        self._csv_file = None
        self._csv_writer = None

    # ------------------------------------------------------------------
    # Live CSV writer
    # ------------------------------------------------------------------

    def _open_csv(self) -> None:
        out = Path(self.config.output_directory)
        out.mkdir(parents=True, exist_ok=True)
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        self._csv_path = out / f"crawl_{self.run_id}_{ts}.csv"
        self._csv_file = open(self._csv_path, "w", newline="")
        self._csv_writer = csv.writer(self._csv_file)
        self._csv_writer.writerow(_CSV_COLUMNS)

    def _write_csv_row(
        self,
        url: str,
        status_code: int | None,
        source_url: str,
        response_time_ms: float,
        depth: int,
        error: str | None,
    ) -> None:
        if self._csv_writer is None:
            return
        self._csv_writer.writerow([
            url,
            status_code if status_code else "",
            source_url,
            f"{response_time_ms:.0f}",
            depth,
            datetime.utcnow().isoformat(),
            error or "",
        ])
        self._csv_file.flush()

    def _close_csv(self) -> None:
        if self._csv_file:
            self._csv_file.close()
            self._csv_file = None
            self._csv_writer = None

    # ------------------------------------------------------------------
    # Main run
    # ------------------------------------------------------------------

    async def run(self) -> str:
        """Execute a full crawl run.  Returns the run_id."""
        self.run_id = uuid.uuid4().hex[:12]
        self._visited.clear()
        self._pages_processed = 0
        self._queue = asyncio.Queue()
        self._active_workers = 0

        crawl_run = CrawlRun(
            id=self.run_id,
            started_at=datetime.utcnow(),
            seed_url=self.config.seed_url,
            max_depth=self.config.max_depth,
            max_pages=self.config.max_pages,
        )
        self.db.insert_run(crawl_run)
        self._open_csv()

        log.info(
            "crawl_started",
            run_id=self.run_id,
            seed=self.config.seed_url,
            max_depth=self.config.max_depth,
            max_pages=self.config.max_pages,
        )

        # Seed the queue
        self._enqueue(self.config.seed_url, depth=0, source_url="")

        async with HttpClient(
            timeout=self.config.timeout_seconds,
            follow_redirects=self.config.follow_redirects,
            user_agent=self.config.user_agent,
        ) as client:
            workers = [
                asyncio.create_task(self._worker(client, i))
                for i in range(self.config.concurrency)
            ]
            await self._wait_until_done()
            for w in workers:
                w.cancel()

        self.db.flush()
        self._close_csv()

        self.db.finish_run(
            self.run_id,
            total_pages=self._pages_processed,
            status="completed",
        )

        log.info(
            "crawl_finished",
            run_id=self.run_id,
            pages_processed=self._pages_processed,
            unique_urls=len(self._visited),
            csv=str(self._csv_path),
        )

        return self.run_id

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _enqueue(self, url: str, depth: int, source_url: str) -> None:
        if url not in self._visited and depth <= self.config.max_depth:
            self._visited.add(url)
            self._queue.put_nowait(_QueueItem(url, depth, source_url))

    async def _wait_until_done(self) -> None:
        idle_checks = 0
        while True:
            await asyncio.sleep(0.3)
            if self._pages_processed >= self.config.max_pages:
                while not self._queue.empty():
                    try:
                        self._queue.get_nowait()
                        self._queue.task_done()
                    except asyncio.QueueEmpty:
                        break
                while self._active_workers > 0:
                    await asyncio.sleep(0.1)
                break
            if self._queue.empty() and self._active_workers == 0:
                # Double-check: wait a bit and verify it's still idle
                # to avoid race between enqueue and worker pickup
                idle_checks += 1
                if idle_checks >= 3:
                    break
            else:
                idle_checks = 0

    async def _worker(self, client: HttpClient, worker_id: int) -> None:
        while True:
            try:
                item = await asyncio.wait_for(self._queue.get(), timeout=3.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                return

            if self._pages_processed >= self.config.max_pages:
                self._queue.task_done()
                return

            self._active_workers += 1
            try:
                await self._process_page(client, item)
            except Exception as exc:
                log.error("worker_error", worker=worker_id, url=item.url, error=str(exc))
            finally:
                self._active_workers -= 1
                self._queue.task_done()

    async def _process_page(self, client: HttpClient, item: _QueueItem) -> None:
        if self._pages_processed >= self.config.max_pages:
            return

        self._pages_processed += 1

        log.info(
            "processing_page",
            url=item.url,
            depth=item.depth,
            page_num=self._pages_processed,
        )

        # Fetch the page — this IS the status check
        result = await client.fetch_page(item.url)

        # Write to live CSV immediately
        self._write_csv_row(
            url=item.url,
            status_code=result.status_code if not result.error else None,
            source_url=item.source_url,
            response_time_ms=result.response_time_ms,
            depth=item.depth,
            error=result.error,
        )

        # Record to DB
        link_id = uuid.uuid4().hex[:12]
        discovered = DiscoveredLink(
            id=link_id,
            run_id=self.run_id,
            source_page_url=item.source_url or "(seed)",
            raw_href=item.url,
            normalized_url=item.url,
            depth=item.depth,
            visited=True,
        )
        check = LinkCheck(
            id=uuid.uuid4().hex[:12],
            run_id=self.run_id,
            discovered_link_id=link_id,
            status_code=result.status_code if not result.error else None,
            response_time_ms=result.response_time_ms,
            final_url=result.final_url,
            error_message=result.error,
        )
        self.db.buffer_link(discovered)
        self.db.buffer_check(check)

        if result.error or not result.html:
            if result.error:
                log.warning("page_fetch_failed", url=item.url, error=result.error)
            return

        # Rate-limit delay
        if self.config.rate_limit_delay > 0:
            await asyncio.sleep(self.config.rate_limit_delay)

        # Extract links
        links = extract_links(result.html, item.url)

        if self.config.randomize_queue and len(links) > self.config.max_links_per_page:
            links = random.sample(links, self.config.max_links_per_page)
        elif len(links) > self.config.max_links_per_page:
            links = links[: self.config.max_links_per_page]

        for raw_href, normalized_url in links:
            self._enqueue(normalized_url, item.depth + 1, source_url=item.url)
