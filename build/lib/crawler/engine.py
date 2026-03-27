"""Core crawl engine — async orchestrator with queue, dedup, and workers."""

from __future__ import annotations

import asyncio
import random
import uuid
from collections import deque
from datetime import datetime
from typing import NamedTuple

import structlog

from .client import HttpClient
from .config import CrawlConfig
from .db import Database
from .extractor import extract_links
from .models import CrawlRun, DiscoveredLink, LinkCheck

log = structlog.get_logger()


class _QueueItem(NamedTuple):
    url: str
    depth: int


class CrawlEngine:
    """Async crawl engine that discovers and checks internal links."""

    def __init__(self, config: CrawlConfig, db: Database) -> None:
        self.config = config
        self.db = db
        self.run_id: str = ""
        self._visited: set[str] = set()
        self._queue: deque[_QueueItem] = deque()
        self._pages_processed: int = 0
        self._semaphore: asyncio.Semaphore | None = None

    async def run(self) -> str:
        """Execute a full crawl run.  Returns the run_id."""
        self.run_id = uuid.uuid4().hex[:12]
        self._visited.clear()
        self._queue.clear()
        self._pages_processed = 0
        self._semaphore = asyncio.Semaphore(self.config.concurrency)

        # Create the run record
        crawl_run = CrawlRun(
            id=self.run_id,
            started_at=datetime.utcnow(),
            seed_url=self.config.seed_url,
            max_depth=self.config.max_depth,
            max_pages=self.config.max_pages,
        )
        self.db.insert_run(crawl_run)

        log.info(
            "crawl_started",
            run_id=self.run_id,
            seed=self.config.seed_url,
            max_depth=self.config.max_depth,
            max_pages=self.config.max_pages,
        )

        # Seed the queue
        self._enqueue(self.config.seed_url, depth=0)

        async with HttpClient(
            timeout=self.config.timeout_seconds,
            follow_redirects=self.config.follow_redirects,
            user_agent=self.config.user_agent,
        ) as client:
            await self._process_queue(client)

        # Finalise run
        status = "completed"
        self.db.finish_run(
            self.run_id,
            total_pages=self._pages_processed,
            status=status,
        )

        log.info(
            "crawl_finished",
            run_id=self.run_id,
            pages_processed=self._pages_processed,
            unique_urls=len(self._visited),
        )

        return self.run_id

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _enqueue(self, url: str, depth: int) -> None:
        if url not in self._visited and depth <= self.config.max_depth:
            self._queue.append(_QueueItem(url, depth))

    async def _process_queue(self, client: HttpClient) -> None:
        """Drain the queue, processing pages concurrently."""
        while self._queue and self._pages_processed < self.config.max_pages:
            # Gather a batch of tasks up to concurrency
            batch: list[_QueueItem] = []
            while self._queue and len(batch) < self.config.concurrency:
                item = self._queue.popleft()
                if item.url in self._visited:
                    continue
                batch.append(item)

            if not batch:
                break

            tasks = [self._process_page(client, item) for item in batch]
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _process_page(
        self, client: HttpClient, item: _QueueItem
    ) -> None:
        """Fetch a page, extract links, check and enqueue them."""
        assert self._semaphore is not None
        async with self._semaphore:
            if (
                item.url in self._visited
                or self._pages_processed >= self.config.max_pages
            ):
                return

            self._visited.add(item.url)
            self._pages_processed += 1

            log.info(
                "processing_page",
                url=item.url,
                depth=item.depth,
                page_num=self._pages_processed,
            )

            # Fetch the page
            result = await client.fetch_page(item.url)

            if result.error:
                log.warning(
                    "page_fetch_failed",
                    url=item.url,
                    error=result.error,
                )
                return

            if not result.html:
                log.warning(
                    "page_empty_response",
                    url=item.url,
                    status=result.status_code,
                )
                return

            # Rate-limit delay
            if self.config.rate_limit_delay > 0:
                await asyncio.sleep(self.config.rate_limit_delay)

            # Extract links
            links = extract_links(result.html, item.url)

            # Random sampling if configured
            if (
                self.config.randomize_queue
                and len(links) > self.config.max_links_per_page
            ):
                links = random.sample(links, self.config.max_links_per_page)
            elif len(links) > self.config.max_links_per_page:
                links = links[: self.config.max_links_per_page]

            # Process each discovered link
            for raw_href, normalized_url in links:
                link_id = uuid.uuid4().hex[:12]
                discovered = DiscoveredLink(
                    id=link_id,
                    run_id=self.run_id,
                    source_page_url=item.url,
                    raw_href=raw_href,
                    normalized_url=normalized_url,
                    depth=item.depth + 1,
                )
                self.db.insert_link(discovered)

                # Check the URL status
                check_result = await client.check_url(normalized_url)
                check = LinkCheck(
                    id=uuid.uuid4().hex[:12],
                    run_id=self.run_id,
                    discovered_link_id=link_id,
                    status_code=check_result.status_code,
                    response_time_ms=check_result.response_time_ms,
                    final_url=check_result.final_url,
                    error_message=check_result.error,
                )
                self.db.insert_check(check)
                self.db.mark_visited(link_id)

                log.debug(
                    "link_checked",
                    href=raw_href,
                    status=check_result.status_code,
                    response_ms=check_result.response_time_ms,
                )

                # Enqueue for further crawling if within depth
                if (
                    normalized_url not in self._visited
                    and item.depth + 1 <= self.config.max_depth
                ):
                    self._enqueue(normalized_url, item.depth + 1)
