"""HTML link extraction and URL normalization."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

# href prefixes to ignore
_IGNORED_PREFIXES = ("javascript:", "mailto:", "tel:", "#", "")

BASE_DOMAIN = "https://www.jawapos.com"


def extract_links(
    html: str,
    page_url: str,
) -> list[tuple[str, str]]:
    """Extract internal relative links from HTML.

    Finds all <a href="..."> where href starts with '/'.
    Normalises each into an absolute URL under the base domain.

    Args:
        html: Raw HTML string of the page.
        page_url: The URL of the page being parsed (for context only).

    Returns:
        List of (raw_href, normalized_url) tuples.
    """
    soup = BeautifulSoup(html, "lxml")
    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    for tag in soup.find_all("a", href=True):
        href: str = tag["href"].strip()

        # Skip ignored prefixes
        if any(href.startswith(p) for p in _IGNORED_PREFIXES):
            continue

        # Only keep links that start with '/'
        if not href.startswith("/"):
            continue

        # Normalize: /some/path -> https://www.jawapos.com/some/path
        normalized = urljoin(BASE_DOMAIN, href)

        # Strip fragment
        parsed = urlparse(normalized)
        normalized = parsed._replace(fragment="").geturl()

        # Strip trailing slash for consistency (except root)
        if normalized != BASE_DOMAIN + "/" and normalized.endswith("/"):
            normalized = normalized.rstrip("/")

        # Deduplicate within this page
        if normalized in seen:
            continue
        seen.add(normalized)

        results.append((href, normalized))

    return results
