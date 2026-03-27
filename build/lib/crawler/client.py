"""Async HTTP client wrapper around httpx."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import httpx
import structlog

log = structlog.get_logger()


@dataclass
class FetchResult:
    """Result of fetching a page's HTML."""

    url: str
    status_code: int
    html: str
    response_time_ms: float
    error: Optional[str] = None


@dataclass
class CheckResult:
    """Result of checking a URL's status."""

    url: str
    status_code: Optional[int]
    final_url: Optional[str]
    response_time_ms: Optional[float]
    error: Optional[str] = None


class HttpClient:
    """Async HTTP client with timeout, retry, and rate‑limit support."""

    def __init__(
        self,
        *,
        timeout: int = 30,
        follow_redirects: bool = True,
        user_agent: str = "JawaPosCrawler/1.0",
        max_retries: int = 1,
    ) -> None:
        self._timeout = timeout
        self._follow_redirects = follow_redirects
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "HttpClient":
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout),
            follow_redirects=self._follow_redirects,
            headers={"User-Agent": self._user_agent},
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
            ),
        )
        return self

    async def __aexit__(self, *exc) -> None:  # noqa: ANN002
        if self._client:
            await self._client.aclose()

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("HttpClient not initialised. Use `async with`.")
        return self._client

    async def fetch_page(self, url: str) -> FetchResult:
        """Fetch a page and return its HTML content."""
        for attempt in range(1, self._max_retries + 2):
            try:
                start = time.monotonic()
                resp = await self.client.get(url)
                elapsed = (time.monotonic() - start) * 1000

                return FetchResult(
                    url=url,
                    status_code=resp.status_code,
                    html=resp.text,
                    response_time_ms=round(elapsed, 2),
                )
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                if attempt > self._max_retries:
                    return FetchResult(
                        url=url,
                        status_code=0,
                        html="",
                        response_time_ms=0,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                log.warning(
                    "fetch_retry",
                    url=url,
                    attempt=attempt,
                    error=str(exc),
                )
            except Exception as exc:
                return FetchResult(
                    url=url,
                    status_code=0,
                    html="",
                    response_time_ms=0,
                    error=f"{type(exc).__name__}: {exc}",
                )
        # Should not reach here, but just in case
        return FetchResult(url=url, status_code=0, html="", response_time_ms=0, error="Unknown error")

    async def check_url(self, url: str) -> CheckResult:
        """Send a HEAD request to check URL status, falling back to GET."""
        for attempt in range(1, self._max_retries + 2):
            try:
                start = time.monotonic()
                resp = await self.client.head(url)
                elapsed = (time.monotonic() - start) * 1000

                # Some servers reject HEAD — retry with GET
                if resp.status_code == 405:
                    start = time.monotonic()
                    resp = await self.client.get(url)
                    elapsed = (time.monotonic() - start) * 1000

                return CheckResult(
                    url=url,
                    status_code=resp.status_code,
                    final_url=str(resp.url) if str(resp.url) != url else None,
                    response_time_ms=round(elapsed, 2),
                )
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                if attempt > self._max_retries:
                    return CheckResult(
                        url=url,
                        status_code=None,
                        final_url=None,
                        response_time_ms=None,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                log.warning(
                    "check_retry",
                    url=url,
                    attempt=attempt,
                    error=str(exc),
                )
            except Exception as exc:
                return CheckResult(
                    url=url,
                    status_code=None,
                    final_url=None,
                    response_time_ms=None,
                    error=f"{type(exc).__name__}: {exc}",
                )
        return CheckResult(url=url, status_code=None, final_url=None, response_time_ms=None, error="Unknown error")
