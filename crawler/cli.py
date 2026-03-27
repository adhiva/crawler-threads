"""CLI entry point for the JawaPos crawler."""

from __future__ import annotations

import argparse
import asyncio
import sys

from .config import load_config
from .db import Database
from .engine import CrawlEngine
from .logging_setup import setup_logging
from .reporter import ReportGenerator


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="jawapos-crawl",
        description="JawaPos Internal Link Scraper & Link Status Reporter",
    )

    p.add_argument(
        "--config",
        type=str,
        default="config.yaml",
        help="Path to YAML config file (default: config.yaml)",
    )
    p.add_argument(
        "--seed",
        type=str,
        default=None,
        help="Seed URL to start crawling from",
    )
    p.add_argument(
        "--max-depth",
        type=int,
        default=None,
        help="Maximum crawl depth",
    )
    p.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Maximum number of pages to crawl per run",
    )
    p.add_argument(
        "--concurrency",
        type=int,
        default=None,
        help="Number of concurrent workers",
    )
    p.add_argument(
        "--max-links-per-page",
        type=int,
        default=None,
        help="Maximum number of links to follow from each page",
    )
    p.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="HTTP timeout in seconds",
    )
    p.add_argument(
        "--format",
        type=str,
        default=None,
        choices=["csv", "json", "both"],
        help="Report output format",
    )
    p.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory for report output",
    )
    p.add_argument(
        "--randomize",
        action="store_true",
        default=None,
        help="Randomize queue traversal order",
    )
    p.add_argument(
        "--no-randomize",
        action="store_true",
        default=None,
        help="Disable queue randomization",
    )
    p.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable debug logging",
    )

    return p


def main() -> None:
    """Main CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args()

    setup_logging(debug=args.debug)

    # Build CLI overrides dict
    overrides: dict = {}
    if args.seed is not None:
        overrides["seed_url"] = args.seed
    if args.max_depth is not None:
        overrides["max_depth"] = args.max_depth
    if args.max_pages is not None:
        overrides["max_pages"] = args.max_pages
    if args.concurrency is not None:
        overrides["concurrency"] = args.concurrency
    if args.max_links_per_page is not None:
        overrides["max_links_per_page"] = args.max_links_per_page
    if args.timeout is not None:
        overrides["timeout_seconds"] = args.timeout
    if args.format is not None:
        overrides["output_format"] = args.format
    if args.output_dir is not None:
        overrides["output_directory"] = args.output_dir
    if args.randomize:
        overrides["randomize_queue"] = True
    if args.no_randomize:
        overrides["randomize_queue"] = False

    config = load_config(config_path=args.config, overrides=overrides)

    # Initialise database
    db = Database(config.database_path)
    db.connect()

    try:
        # Run the crawler
        engine = CrawlEngine(config, db)
        run_id = asyncio.run(engine.run())

        # Generate reports (CSV is written live by the engine)
        reporter = ReportGenerator(db)

        if config.output_format in ("json", "both"):
            reporter.generate_json(run_id, config.output_directory)

        reporter.print_summary(run_id)

    except KeyboardInterrupt:
        print("\n⚠️  Crawl interrupted by user.")
        sys.exit(1)
    except Exception as exc:
        print(f"\n🔴 Crawl failed: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
