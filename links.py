"""
links.py

Web links to the providers that hold your money, so the email and the
interactive report can link straight to each account's site.

Config shape (params.yaml):

    platform_links:
      Fidelity: https://digital.fidelity.com/prgw/digital/login/full-page
      Vanguard: https://investor.vanguard.com/
      ExampleBank: https://www.examplebank.com/login

Keys must match the `platform` values in your CSV files (matching ignores
case and surrounding spaces). Real-estate entries can also carry `url` (e.g. a
home-value estimate page) and `mortgage_url` (your mortgage servicer).

Only http:// and https:// links are accepted.
"""

import html
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from logging_utils import log


def clean_url(url: Any) -> Optional[str]:
    """Return the URL if it is a well-formed http(s) link, else None."""
    if not url:
        return None
    url = str(url).strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        log(f"Ignoring link '{url}': only http:// and https:// URLs are allowed", "WARNING")
        return None
    return url


def _norm(name: Any) -> str:
    return str(name).strip().lower()


def load_platform_links(config: Dict[str, Any]) -> Dict[str, str]:
    """Return {platform name as written in config: url} for valid entries."""
    raw = config.get("platform_links") or {}
    if not isinstance(raw, dict):
        log("platform_links must be a mapping of platform name to URL", "WARNING")
        return {}
    links = {}
    for name, url in raw.items():
        cleaned = clean_url(url)
        if cleaned:
            links[str(name).strip()] = cleaned
    return links


def link_for(platform: Any, links: Dict[str, str]) -> Optional[str]:
    """Look up a platform's URL, ignoring case and surrounding spaces."""
    target = _norm(platform)
    for name, url in links.items():
        if _norm(name) == target:
            return url
    return None


def html_link(text: Any, url: Optional[str], color: str = "#2f7fd8") -> str:
    """Escaped HTML for `text`, wrapped in a link when a URL is known."""
    safe_text = html.escape(str(text))
    if not url:
        return safe_text
    return f"<a href=\"{html.escape(url, quote=True)}\" style=\"color:{color};\" target=\"_blank\" rel=\"noopener noreferrer\">{safe_text}</a>"
