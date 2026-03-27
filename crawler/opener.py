"""Concurrent URL opener — reads URLs from a crawl report and hits them in parallel."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path

import httpx
import structlog

from .logging_setup import setup_logging

log = structlog.get_logger()

# Browser-like headers
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}


def _load_urls_from_csv(path: Path) -> list[str]:
    urls: list[str] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            url = row.get("url", "").strip()
            if url:
                urls.append(url)
    return urls


def _load_urls_from_json(path: Path) -> list[str]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    results = data.get("results", [])
    return [r["normalized_url"] for r in results if r.get("normalized_url")]


def load_urls(path: Path) -> list[str]:
    """Load URLs from a CSV or JSON report file."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _load_urls_from_csv(path)
    if suffix == ".json":
        return _load_urls_from_json(path)
    raise ValueError(f"Unsupported file format: {suffix}. Use .csv or .json")


async def _open_url(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    url: str,
    timeout: int,
) -> dict:
    """Fetch a single URL, respecting the semaphore for concurrency control."""
    async with semaphore:
        start = time.monotonic()
        try:
            resp = await client.get(url, timeout=httpx.Timeout(timeout))
            elapsed_ms = round((time.monotonic() - start) * 1000, 2)
            log.info(
                "opened",
                url=url,
                status=resp.status_code,
                time_ms=elapsed_ms,
            )
            return {
                "url": url,
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "error": None,
            }
        except Exception as exc:
            elapsed_ms = round((time.monotonic() - start) * 1000, 2)
            log.warning(
                "failed",
                url=url,
                error=str(exc),
                time_ms=elapsed_ms,
            )
            return {
                "url": url,
                "status_code": None,
                "response_time_ms": elapsed_ms,
                "error": f"{type(exc).__name__}: {exc}",
            }


async def open_all(
    urls: list[str],
    concurrency: int = 100,
    timeout: int = 30,
) -> list[dict]:
    """Open all URLs concurrently with the given concurrency limit."""
    semaphore = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(
        headers=_HEADERS,
        follow_redirects=True,
        limits=httpx.Limits(
            max_connections=concurrency,
            max_keepalive_connections=min(concurrency, 200),
        ),
    ) as client:
        tasks = [_open_url(client, semaphore, url, timeout) for url in urls]
        results = await asyncio.gather(*tasks)
    return list(results)


def _print_summary(results: list[dict], elapsed: float) -> None:
    total = len(results)
    success = sum(1 for r in results if r["status_code"] and 200 <= r["status_code"] < 400)
    client_err = sum(1 for r in results if r["status_code"] and 400 <= r["status_code"] < 500)
    server_err = sum(1 for r in results if r["status_code"] and r["status_code"] >= 500)
    failed = sum(1 for r in results if r["status_code"] is None)

    avg_time = 0.0
    timed = [r["response_time_ms"] for r in results if r["response_time_ms"]]
    if timed:
        avg_time = sum(timed) / len(timed)

    print("\n" + "=" * 60)
    print(f"  Total URLs opened : {total}")
    print(f"  Success (2xx/3xx) : {success}")
    print(f"  Client error (4xx): {client_err}")
    print(f"  Server error (5xx): {server_err}")
    print(f"  Connection failed : {failed}")
    print(f"  Avg response time : {avg_time:.0f} ms")
    print(f"  Wall time         : {elapsed:.2f} s")
    print("=" * 60)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="jawapos-open",
        description="Open URLs from a crawl report concurrently",
    )
    p.add_argument(
        "report",
        type=str,
        help="Path to a report file (.csv or .json)",
    )
    p.add_argument(
        "-c", "--concurrency",
        type=int,
        default=100,
        help="Number of concurrent requests (default: 100)",
    )
    p.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="HTTP timeout per request in seconds (default: 30)",
    )
    p.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable debug logging",
    )
    return p


def main() -> None:
    """CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args()

    setup_logging(debug=args.debug)

    report_path = Path(args.report)
    if not report_path.exists():
        print(f"Error: file not found: {report_path}", file=sys.stderr)
        sys.exit(1)

    urls = load_urls(report_path)
    if not urls:
        print("No URLs found in report.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(urls)} URLs from {report_path.name}")
    print(f"Concurrency: {args.concurrency} | Timeout: {args.timeout}s")
    print()

    wall_start = time.monotonic()
    results = asyncio.run(open_all(urls, concurrency=args.concurrency, timeout=args.timeout))
    wall_elapsed = time.monotonic() - wall_start

    _print_summary(results, wall_elapsed)


if __name__ == "__main__":
    main()
