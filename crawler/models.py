"""Data models for crawl results."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CrawlRun(BaseModel):
    """Represents a single crawl execution."""

    id: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    seed_url: str
    max_depth: int
    max_pages: int
    total_pages_processed: int = 0
    status: str = "running"  # running | completed | failed
    notes: Optional[str] = None


class DiscoveredLink(BaseModel):
    """A link discovered on a crawled page."""

    id: str
    run_id: str
    source_page_url: str
    raw_href: str
    normalized_url: str
    depth: int
    discovered_at: datetime = Field(default_factory=datetime.utcnow)
    visited: bool = False


class LinkCheck(BaseModel):
    """Result of checking a discovered link's HTTP status."""

    id: str
    run_id: str
    discovered_link_id: str
    request_method: str = "GET"
    status_code: Optional[int] = None
    response_time_ms: Optional[float] = None
    final_url: Optional[str] = None
    error_message: Optional[str] = None
    checked_at: datetime = Field(default_factory=datetime.utcnow)
