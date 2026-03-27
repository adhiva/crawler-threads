"""HTML link extraction and URL normalization."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

# href prefixes to ignore
_IGNORED_PREFIXES = ("javascript:", "mailto:", "tel:", "#")

BASE_DOMAIN = "https://www.jawapos.com"


def _is_internal_link(href: str) -> bool:
    """Check if a link is an internal jawapos.com link.

    Matches:
      - Relative paths starting with '/'
      - Absolute URLs under https://www.jawapos.com
      - Absolute URLs under https://jawapos.com (without www)
    """
    if href.startswith("/"):
        return True
    if href.startswith("https://www.jawapos.com"):
        return True
    if href.startswith("https://jawapos.com"):
        return True
    if href.startswith("http://www.jawapos.com"):
        return True
    if href.startswith("http://jawapos.com"):
        return True
    return False


def _normalize_url(href: str) -> str:
    """Normalize a link to an absolute https://www.jawapos.com URL."""
    if href.startswith("/"):
        normalized = urljoin(BASE_DOMAIN, href)
    elif href.startswith("http://"):
        # Convert http:// to https://
        normalized = "https://" + href[len("http://"):]
    else:
        normalized = href

    # Ensure www. prefix
    normalized = normalized.replace("https://jawapos.com", "https://www.jawapos.com")

    # Strip fragment
    parsed = urlparse(normalized)
    normalized = parsed._replace(fragment="").geturl()

    # Strip trailing slash for consistency (except root)
    if normalized != BASE_DOMAIN + "/" and normalized.endswith("/"):
        normalized = normalized.rstrip("/")

    return normalized


def extract_links(
    html: str,
    page_url: str,
) -> list[tuple[str, str]]:
    """Extract internal links from HTML.

    Finds all <a href="..."> where href is an internal jawapos.com link,
    either relative (starting with '/') or absolute.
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

        # Skip empty hrefs
        if not href:
            continue

        # Skip ignored prefixes
        if any(href.startswith(p) for p in _IGNORED_PREFIXES):
            continue

        # Only keep internal jawapos.com links
        if not _is_internal_link(href):
            continue

        # Normalize to absolute URL
        normalized = _normalize_url(href)

        # Deduplicate within this page
        if normalized in seen:
            continue
        seen.add(normalized)

        results.append((href, normalized))

    return results
