# JawaPos Crawler — How To

## Quick Start

```bash
# 1. Go to the project folder
cd /Users/adhiva/Project/jawapos-crawler

# 2. Activate the virtual environment
source .venv/bin/activate

# 3. Run with defaults (from config.yaml: 500 pages, depth 3)
python -m crawler.cli
```

## Usage

```
python -m crawler.cli [OPTIONS]
```

## CLI Parameters

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--seed` | URL | `https://www.jawapos.com` | Starting URL to begin crawling from |
| `--max-pages` | int | `500` | Maximum total number of pages to crawl per run |
| `--max-depth` | int | `3` | Maximum crawl depth (how many hops from the seed URL). Use higher values (3-5) for deep recursive crawling |
| `--max-links-per-page` | int | `50` | Maximum number of links to follow from each page. Increase for broader coverage on link-heavy pages |
| `--concurrency` | int | `10` | Number of parallel workers fetching pages simultaneously (max: 20) |
| `--timeout` | int | `15` | HTTP request timeout in seconds |
| `--format` | choice | `both` | Report output format. Options: `csv`, `json`, `both` |
| `--output-dir` | path | `./reports` | Directory for report output files |
| `--randomize` | flag | on | Randomize queue traversal order (picks random links from each page) |
| `--no-randomize` | flag | off | Disable queue randomization (follow links in DOM order) |
| `--config` | path | `config.yaml` | Path to YAML config file |
| `--debug` | flag | off | Enable verbose/debug logging |

## Config File Parameters

All CLI parameters can also be set in `config.yaml`. CLI flags override config file values.

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `seed_url` | string | `https://www.jawapos.com` | Starting URL |
| `max_depth` | int | `3` | Maximum crawl depth |
| `max_pages` | int | `500` | Maximum pages to crawl |
| `max_links_per_page` | int | `50` | Links to follow per page |
| `concurrency` | int | `10` | Parallel workers |
| `timeout_seconds` | int | `15` | HTTP timeout |
| `follow_redirects` | bool | `true` | Follow HTTP redirects |
| `respect_robots_txt` | bool | `false` | Respect robots.txt rules |
| `randomize_queue` | bool | `true` | Randomize link traversal |
| `rate_limit_delay` | float | `0.2` | Delay between requests per worker (seconds) |
| `output_format` | string | `both` | Report format: `csv`, `json`, `both` |
| `output_directory` | string | `./reports` | Output directory |
| `database_path` | string | `./crawl_data.db` | SQLite database path |
| `user_agent` | string | Chrome UA | Browser user-agent string |

## Examples

```bash
# Basic crawl with defaults (500 pages, depth 3)
python -m crawler.cli

# Quick test crawl (100 pages, depth 3)
python -m crawler.cli --max-pages 100 --max-depth 3 --concurrency 10

# Deep recursive crawl with broad coverage
python -m crawler.cli --max-pages 500 --max-depth 5 --concurrency 10 --max-links-per-page 100

# Shallow crawl (homepage + direct links only)
python -m crawler.cli --max-pages 50 --max-depth 1

# Full site crawl with JSON output only
python -m crawler.cli --max-pages 1000 --max-depth 5 --format json

# Debug mode for troubleshooting
python -m crawler.cli --max-pages 10 --debug

# Use a custom config file
python -m crawler.cli --config my_config.yaml

# Crawl in DOM order (no randomization)
python -m crawler.cli --no-randomize --max-pages 200
```

## How Depth Works

The `--max-depth` parameter controls how many hops the crawler takes from the seed URL:

```
Depth 0: https://www.jawapos.com (seed page)
  |
Depth 1: Links found on the homepage (articles, categories, tags)
  |
Depth 2: Links found inside those depth-1 pages (related articles, etc.)
  |
Depth 3: Links found inside depth-2 pages (and so on...)
```

**Important:** With `--max-depth 1`, only the seed page and its direct links are crawled. Links found inside those pages are NOT followed. Use `--max-depth 3` or higher for recursive crawling.

## Output

- **Live CSV** written to `reports/crawl_<run_id>_<timestamp>.csv` — you can `tail -f` it while the crawl runs
- **JSON report** in `reports/report_<run_id>_<timestamp>.json`
- **Summary** printed to terminal when done

### CSV Columns

| Column | Description |
|--------|-------------|
| `url` | The page that was requested |
| `status_code` | HTTP response code (200, 404, 500, etc.) |
| `source_url` | The page where this link was discovered |
| `response_time_ms` | How long the request took (milliseconds) |
| `depth` | How many hops from the seed URL |
| `crawled_at` | Timestamp of when the page was crawled |
| `error` | Error message if the request failed |

---

## URL Opener (Concurrent)

A separate tool to open all URLs from a crawl report concurrently. Useful for warming caches, load testing, or verifying that pages are still alive.

### Usage

```
jawapos-open <report_file> [OPTIONS]
```

Or:

```
python -m crawler.opener <report_file> [OPTIONS]
```

### Parameters

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `report` | path | *(required)* | Path to a report file (`.csv` or `.json`) |
| `-c`, `--concurrency` | int | `100` | Number of concurrent requests |
| `--timeout` | int | `30` | HTTP timeout per request in seconds |
| `--debug` | flag | off | Enable verbose/debug logging |

### Examples

```bash
# Open all URLs from a CSV report with 100 concurrent requests (default)
jawapos-open reports/crawl_42b31d17f768_20260308_171950.csv

# Use 50 concurrent requests
jawapos-open reports/crawl_42b31d17f768_20260308_171950.csv -c 50

# Open from a JSON report with 200 concurrent requests and 15s timeout
jawapos-open reports/report_42b31d17f768_20260308_172054.json -c 200 --timeout 15

# Debug mode
jawapos-open reports/crawl_42b31d17f768_20260308_171950.csv --debug
```

### Output

Prints a summary when done:

```
  Total URLs opened : 350
  Success (2xx/3xx) : 340
  Client error (4xx): 5
  Server error (5xx): 2
  Connection failed : 3
  Avg response time : 245 ms
  Wall time         : 4.32 s
```
