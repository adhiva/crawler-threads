"""Configuration management for the crawler."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class CrawlConfig(BaseModel):
    """Crawler configuration with sensible defaults."""

    seed_url: str = Field(default="https://www.jawapos.com")
    max_depth: int = Field(default=3, ge=1)
    max_pages: int = Field(default=500, ge=1)
    max_links_per_page: int = Field(default=10, ge=1)
    concurrency: int = Field(default=5, ge=1, le=20)
    timeout_seconds: int = Field(default=30, ge=5)
    follow_redirects: bool = Field(default=True)
    respect_robots_txt: bool = Field(default=False)
    randomize_queue: bool = Field(default=True)
    rate_limit_delay: float = Field(default=0.5, ge=0.0)
    output_format: Literal["csv", "json", "both"] = Field(default="both")
    output_directory: str = Field(default="./reports")
    database_path: str = Field(default="./crawl_data.db")
    user_agent: str = Field(
        default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )


def load_config(
    config_path: str | Path | None = None,
    overrides: dict | None = None,
) -> CrawlConfig:
    """Load config from YAML file, then apply CLI overrides.

    Args:
        config_path: Path to a YAML config file. If None, uses defaults.
        overrides: Dict of CLI overrides (keys matching CrawlConfig fields).

    Returns:
        A validated CrawlConfig instance.
    """
    data: dict = {}

    if config_path is not None:
        path = Path(config_path)
        if path.exists():
            with open(path) as f:
                data = yaml.safe_load(f) or {}

    if overrides:
        # Only apply non‑None overrides so defaults are preserved
        data.update({k: v for k, v in overrides.items() if v is not None})

    return CrawlConfig.model_validate(data)
