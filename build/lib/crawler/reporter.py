"""Report generation — CSV, JSON, and CLI summary."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

import structlog

from .db import Database

log = structlog.get_logger()

_REPORT_COLUMNS = [
    "run_id",
    "source_page_url",
    "raw_href",
    "normalized_url",
    "status_code",
    "final_url",
    "response_time_ms",
    "depth",
    "checked_at",
    "error_message",
]


class ReportGenerator:
    """Generate CSV, JSON, and summary reports for a crawl run."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def generate_csv(self, run_id: str, output_dir: str) -> Path:
        """Write a detailed CSV report."""
        rows = self.db.get_report_rows(run_id)
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filepath = out / f"report_{run_id}_{ts}.csv"

        with open(filepath, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=_REPORT_COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

        log.info("csv_report_generated", path=str(filepath), rows=len(rows))
        return filepath

    def generate_json(self, run_id: str, output_dir: str) -> Path:
        """Write a detailed JSON report."""
        rows = self.db.get_report_rows(run_id)
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filepath = out / f"report_{run_id}_{ts}.json"

        with open(filepath, "w") as f:
            json.dump(
                {"run_id": run_id, "generated_at": ts, "results": rows},
                f,
                indent=2,
                default=str,
            )

        log.info("json_report_generated", path=str(filepath), rows=len(rows))
        return filepath

    def print_summary(self, run_id: str) -> dict:
        """Print a human-readable summary and return the dict."""
        summary = self.db.get_summary(run_id)

        border = "═" * 60
        print(f"\n{border}")
        print(f"  CRAWL SUMMARY — Run {summary['run_id']}")
        print(border)
        print(f"  Pages crawled       : {summary['total_pages_crawled']}")
        print(f"  Links discovered    : {summary['total_links_found']}")
        print(f"  Links checked       : {summary['total_checked']}")
        print(f"  ✅  2xx (success)    : {summary['2xx']}")
        print(f"  ↪️  3xx (redirect)   : {summary['3xx']}")
        print(f"  ⚠️  4xx (client err) : {summary['4xx']}")
        print(f"  🔴 5xx (server err) : {summary['5xx']}")
        print(f"  ❌ Timeout/errors   : {summary['errors']}")

        if summary["top_broken_sources"]:
            print(f"\n  Top sources with broken links:")
            for entry in summary["top_broken_sources"][:5]:
                print(f"    • {entry['source']}  ({entry['broken_count']} broken)")

        print(f"{border}\n")

        return summary
