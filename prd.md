PRD — JawaPos Internal Link Scraper & Link Status Reporter

Document Owner: Adhitya Giva Muhammad
Prepared By: ChatGPT
Last Updated: 2026-03-08
Status: Draft v1

⸻

1. Overview

1.1 Background

The application will run in the background and automatically crawl pages under https://www.jawapos.com. Its primary purpose is to discover and evaluate internal links found on pages, especially links that begin with / rather than absolute URLs such as https://....

The application should collect discovered links, check their HTTP response status, and produce a report showing which URL was found, from which page it was discovered, and what status code was returned.

1.2 Problem Statement

Manual checking of internal links on a media site is inefficient and error-prone. A background process is needed to:
	•	Explore internal pages continuously or on a schedule
	•	Capture relative links found on each page
	•	Convert them into absolute URLs
	•	Validate whether the links return healthy responses
	•	Produce a report for monitoring broken, redirected, or problematic links

1.3 Goal

Build a background crawler/reporting application that:
	•	Starts from one or more seed URLs on jawapos.com
	•	Parses HTML pages
	•	Randomly visits internal links with href starting with /
	•	Ignores external links and most absolute https:// links unless they still belong to the same crawl rules
	•	Records the result of each visited/discovered link
	•	Generates machine-readable and human-readable reports

1.4 Success Criteria

The product is considered successful if it can:
	•	Crawl internal pages in the background without manual intervention
	•	Extract links with href beginning with /
	•	Normalize relative URLs into absolute URLs under https://www.jawapos.com
	•	Record HTTP status code for each checked URL
	•	Produce a report containing at minimum:
	•	source page URL
	•	discovered href value
	•	normalized absolute URL
	•	HTTP status code
	•	crawl timestamp
	•	Run on a schedule and avoid crashing on invalid or missing links

⸻

2. Product Scope

2.1 In Scope
	•	Background worker/service execution
	•	Crawl from a configurable seed URL
	•	Parse HTML content
	•	Extract anchor tags (<a>) and href
	•	Filter only links that start with /
	•	Random selection of internal links from each page
	•	HTTP status validation for normalized URLs
	•	Logging of crawl results
	•	Report export in CSV / JSON
	•	Basic summary metrics dashboard or CLI summary
	•	Retry and timeout handling
	•	Deduplication of visited URLs

2.2 Out of Scope
	•	Full browser automation for JavaScript-heavy rendering unless later required
	•	Scraping article content/body text for editorial use
	•	Authentication / logged-in crawling
	•	External domain crawling
	•	AI-based categorization of links
	•	Real-time user-facing dashboard for first MVP

⸻

3. User Stories

3.1 Primary User

As an engineering or QA user, I want the application to crawl internal pages and report link health, so that I can detect broken or problematic links faster.

3.2 User Stories
	1.	As an operator, I want to configure one or more starting URLs so that the crawler knows where to begin.
	2.	As an operator, I want the crawler to only follow relative internal links starting with / so that the crawl stays focused.
	3.	As an operator, I want the crawler to randomly select links from a page so that crawl paths vary across runs.
	4.	As an operator, I want to see which page contained a link so I can trace broken references.
	5.	As an operator, I want each checked URL to have a recorded status code so I can identify 200, 301, 404, 500, and timeout cases.
	6.	As an operator, I want the crawler to skip duplicate URLs already visited in the same run so that the process is efficient.
	7.	As an operator, I want exported reports so I can review them manually or send them to another system.

⸻

4. Functional Requirements

4.1 Crawl Initialization
	•	The system must accept one or more seed URLs.
	•	Default seed URL may be https://www.jawapos.com.
	•	The system must support configurable crawl depth.
	•	The system must support configurable maximum pages per run.

4.2 Link Extraction
	•	The system must fetch HTML for each crawled page.
	•	The system must parse all anchor tags with href attributes.
	•	The system must only keep links where href starts with /.
	•	The system should ignore anchors such as:
	•	#fragment
	•	javascript:
	•	mailto:
	•	tel:
	•	empty hrefs

4.3 URL Normalization
	•	The system must convert /some/path into https://www.jawapos.com/some/path.
	•	The system should normalize trailing slashes consistently.
	•	The system should strip tracking parameters if configured.

4.4 Crawl Strategy
	•	The system should support random traversal of discovered eligible links.
	•	The system should maintain a queue of discovered URLs.
	•	The system must deduplicate URLs already visited in a run.
	•	The system should support optional revisit policy for future runs.

4.5 Status Checking
	•	The system must send an HTTP request to the normalized URL.
	•	The system must record:
	•	final status code
	•	redirect target if any
	•	response time
	•	error message when request fails
	•	The system should support timeout configuration.

4.6 Reporting
	•	The system must generate a report containing:
	•	run ID
	•	source page URL
	•	raw href
	•	normalized URL
	•	HTTP method used
	•	status code
	•	response time in ms
	•	crawl timestamp
	•	crawl depth
	•	error detail if failed
	•	The system should generate:
	•	CSV export
	•	JSON export
	•	summary counters by status code group

4.7 Scheduling
	•	The system should support running:
	•	manually via CLI
	•	on schedule via cron / scheduler
	•	continuously as a background worker

4.8 Logging & Monitoring
	•	The system must log crawl start/end events.
	•	The system must log per-page processing results.
	•	The system should record unexpected exceptions.

⸻

5. Non-Functional Requirements

5.1 Performance
	•	The crawler should support concurrent requests with a configurable worker count.
	•	The crawler should respect rate limiting to reduce risk of overwhelming the target site.

5.2 Reliability
	•	Failures on one URL must not stop the whole run.
	•	The worker must recover gracefully from timeouts and parsing errors.

5.3 Maintainability
	•	The codebase should separate:
	•	crawler engine
	•	parser/extractor
	•	HTTP client
	•	storage/reporting layer
	•	scheduler/runner

5.4 Observability
	•	Logs should be structured.
	•	Reports should be reproducible by run ID.

5.5 Security & Compliance
	•	The crawler should respect robots.txt if required by policy.
	•	The crawler should use a clear User-Agent string.
	•	The crawler should avoid abusive crawl frequency.

⸻

6. Recommended Tech Stack

6.1 Recommendation

Recommended choice: Python for MVP.

Why Python is the best fit
	•	Mature crawling ecosystem
	•	Easy HTML parsing
	•	Fast development for background jobs
	•	Strong CSV/JSON reporting support
	•	Easier scheduling and scripting for operations teams

Suggested Python Stack
	•	Language: Python 3.12+
	•	HTTP Client: httpx
	•	HTML Parser: BeautifulSoup4 or lxml
	•	Crawler Framework: lightweight custom crawler or Scrapy
	•	Data Validation: pydantic
	•	Storage: SQLite for MVP, PostgreSQL for production
	•	Scheduling: cron, APScheduler, or systemd timer
	•	Reporting: built-in CSV / JSON writers
	•	Containerization: Docker
	•	Logging: standard logging or structlog

6.2 JavaScript Alternative

If you prefer JS/TS:
	•	Language: Node.js / TypeScript
	•	HTTP Client: axios or native fetch
	•	HTML Parser: cheerio
	•	Queue/Worker: BullMQ or custom queue
	•	Scheduler: node-cron
	•	Storage: SQLite / PostgreSQL

Recommendation Summary

Choose Python if the focus is crawler reliability and fast delivery.
Choose TypeScript only if the team is significantly stronger in JS and wants ecosystem consistency.

⸻

7. Proposed Architecture

7.1 High-Level Flow
	1.	Scheduler triggers a crawl run.
	2.	Runner creates a new run ID.
	3.	Seed URL is added to queue.
	4.	Worker fetches page HTML.
	5.	Parser extracts eligible href values starting with /.
	6.	Each href is normalized to an absolute URL.
	7.	System stores discovery record.
	8.	System checks response status for the normalized URL.
	9.	Random subset or randomized order is added into queue.
	10.	Results are stored and exported as report.
	11.	Summary report is generated when run finishes.

7.2 Main Components
	•	Scheduler
	•	Crawl Runner
	•	URL Queue
	•	HTML Extractor
	•	Status Checker
	•	Result Store
	•	Report Generator
	•	CLI / Admin Runner

⸻

8. Data Model

8.1 crawl_runs
	•	id
	•	started_at
	•	finished_at
	•	seed_url
	•	max_depth
	•	max_pages
	•	total_pages_processed
	•	status
	•	notes

8.2 discovered_links
	•	id
	•	run_id
	•	source_page_url
	•	raw_href
	•	normalized_url
	•	depth
	•	discovered_at
	•	visited_flag

8.3 link_checks
	•	id
	•	run_id
	•	discovered_link_id
	•	request_method
	•	status_code
	•	response_time_ms
	•	final_url
	•	error_message
	•	checked_at

⸻

9. Reporting Requirements

9.1 Detailed Report

Columns:
	•	Run ID
	•	Source Page
	•	Raw Href
	•	Normalized URL
	•	Status Code
	•	Final URL
	•	Response Time (ms)
	•	Depth
	•	Checked At
	•	Error Message

9.2 Summary Report
	•	Total pages crawled
	•	Total eligible links found
	•	Total checked links
	•	Count of 2xx
	•	Count of 3xx
	•	Count of 4xx
	•	Count of 5xx
	•	Count of timeout/errors
	•	Top source pages with most broken links

9.3 Optional Alerts
	•	Notify when 4xx or 5xx exceed threshold
	•	Notify when homepage contains broken links

⸻

10. CLI / Configuration

10.1 Example Config
	•	seed_url
	•	max_depth
	•	max_pages
	•	max_links_per_page
	•	concurrency
	•	timeout_seconds
	•	follow_redirects
	•	respect_robots_txt
	•	randomize_queue
	•	output_format
	•	output_directory

10.2 Example CLI Commands
	•	crawl --seed https://www.jawapos.com --max-depth 3 --max-pages 500
	•	crawl --seed https://www.jawapos.com --randomize-queue true --format csv,json

⸻

11. MVP Definition

MVP Includes
	•	Seed URL input
	•	HTML fetching
	•	Relative-link extraction (href starts with /)
	•	Random traversal
	•	Deduplication
	•	Status code checking
	•	CSV + JSON report generation
	•	CLI execution
	•	Basic logs

MVP Excludes
	•	Full dashboard UI
	•	Distributed crawling
	•	Headless browser rendering
	•	Multi-domain support
	•	Real-time notifications

⸻

12. Risks & Mitigations

Risk 1: Crawl volume becomes too large

Mitigation: set max depth, max pages, and per-page link cap.

Risk 2: Site blocks aggressive crawling

Mitigation: rate limiting, concurrency control, clear user-agent, optional robots compliance.

Risk 3: Duplicate URLs with query strings

Mitigation: canonical normalization and configurable query stripping.

Risk 4: Dynamic content not visible in raw HTML

Mitigation: keep MVP on server-rendered HTML only; add browser automation only if required.

Risk 5: Reports become too large

Mitigation: store in database and export only filtered subsets.

⸻

13. Rollout Plan

Phase 1 — MVP
	•	Build crawler runner
	•	Implement extraction/filtering
	•	Implement status checks
	•	Generate local reports

Phase 2 — Operational Hardening
	•	Add database persistence
	•	Add scheduler
	•	Add retry policies
	•	Add summary metrics

Phase 3 — Monitoring & Alerting
	•	Add dashboard
	•	Add Slack/Email alerts
	•	Add broken-link trend analysis

⸻

14. Acceptance Criteria
	1.	Given a seed URL of https://www.jawapos.com, when the crawler runs, then it must fetch the page successfully or record the fetch error.
	2.	Given HTML containing anchor tags, when links are extracted, then only href values beginning with / are included.
	3.	Given a relative href, when normalized, then the result must be a valid https://www.jawapos.com/... URL.
	4.	Given a normalized URL, when checked, then the system must record its HTTP status code or failure reason.
	5.	Given multiple pages linking to the same URL, when the run executes, then the crawler must avoid duplicate visits according to configured deduplication rules.
	6.	Given a completed run, when the report is generated, then CSV or JSON output must contain source page, normalized URL, and status code.

⸻

15. Suggested Implementation Decision

For this case, I recommend:
	•	Python 3.12
	•	httpx for requests
	•	BeautifulSoup4 for parsing
	•	SQLite for MVP storage
	•	CSV/JSON for export
	•	cron or APScheduler for scheduled background execution
	•	Docker for deployment

This gives the fastest and cleanest path to a maintainable crawler/reporting service.

⸻

16. Notes from Initial Website Review

A quick review of jawapos.com shows the homepage contains many internal navigation links and article/category links that can serve as crawl targets, making relative-link crawling feasible for this use case. (jawapos.com￼)

⸻

17. Future Enhancements
	•	Admin web dashboard
	•	Filter reports by path prefix
	•	Compare current run with previous run
	•	Scheduled broken-link digest
	•	Export to Google Sheets or Slack
	•	Screenshot capture for broken pages
	•	Support multiple site sections or other Jawa Pos network domains
