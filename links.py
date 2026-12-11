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
from typing import Any, Dict, List, Optional, Tuple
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
    url = clean_url(url)
    if not url:
        return safe_text
    return f"<a href=\"{html.escape(url, quote=True)}\" style=\"color:{color};\" target=\"_blank\" rel=\"noopener noreferrer\">{safe_text}</a>"


# ---------------------------------------------------------------------------
# Accounts: one entry per provider + type + owner (e.g. "Merrill IRA",
# "Vanguard ETF" for each owner, "Bank of America Savings Account").
# ---------------------------------------------------------------------------

LINK_COLUMNS = ("url", "link", "login link", "login", "website", "login url")
AccountKey = Tuple[str, str, str]


def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() == ""


def account_key(platform: Any, type_: Any, owner: Any) -> AccountKey:
    return tuple("" if _blank(v) else _norm(v) for v in (platform, type_, owner))  # type: ignore[return-value]


def account_links(*frames: Any) -> Dict[AccountKey, str]:
    """
    Links given on individual rows (the Link column in the Sheet, or a
    url/link column in the CSV files), keyed by account. The first valid link
    for an account wins.
    """
    found: Dict[AccountKey, str] = {}
    for df in frames:
        if df is None or getattr(df, "empty", True) or "platform" not in df.columns:
            continue
        cols = {str(c).strip().lower(): c for c in df.columns}
        col = next((cols[c] for c in LINK_COLUMNS if c in cols), None)
        if col is None:
            continue
        for _, r in df.iterrows():
            if _blank(r.get(col)) or _blank(r.get("platform")):
                continue
            key = account_key(r.get("platform"), r.get("type"), r.get("owner"))
            if key not in found:
                url = clean_url(r.get(col))
                if url:
                    found[key] = url
    return found


def build_accounts(
    holdings_df: Any,
    stable_df: Any,
    links_by_account: Optional[Dict[AccountKey, str]] = None,
    platform_links: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """
    One entry per account, largest first:
    {name, provider, type, owner, value, kind, detail, url}.
    url: the account's own link, else its provider's link, else None.
    """
    links_by_account = links_by_account or {}
    platform_links = platform_links or {}
    accounts: Dict[AccountKey, Dict[str, Any]] = {}

    def add(platform: Any, type_: Any, owner: Any, value: float, kind: str, symbol: Optional[str] = None) -> None:
        key = account_key(platform, type_, owner)
        if key not in accounts:
            provider = "" if _blank(platform) else str(platform).strip()
            t = "" if _blank(type_) or str(type_) == "Unspecified" else str(type_).strip()
            accounts[key] = {
                "name": f"{provider} {t}".strip(), "provider": provider, "type": t,
                "owner": "" if _blank(owner) or str(owner) == "Unspecified" else str(owner).strip(),
                "value": 0.0, "kind": kind, "symbols": {},
                "url": links_by_account.get(key) or link_for(provider, platform_links),
            }
        a = accounts[key]
        a["value"] += float(value or 0)
        if symbol:
            a["symbols"][symbol] = a["symbols"].get(symbol, 0.0) + float(value or 0)

    if holdings_df is not None and not holdings_df.empty:
        for _, r in holdings_df.iterrows():
            add(r.get("platform"), r.get("type"), r.get("owner"), r.get("value"), "investments", str(r.get("symbol")))
    if stable_df is not None and not stable_df.empty:
        for _, r in stable_df.iterrows():
            add(r.get("platform"), r.get("type"), r.get("owner"), r.get("current_value"), "cash")

    out = []
    for a in accounts.values():
        symbols = sorted(a.pop("symbols").items(), key=lambda kv: -kv[1])
        if symbols:
            names = ", ".join(s for s, _ in symbols[:3]) + (f" +{len(symbols) - 3} more" if len(symbols) > 3 else "")
            a["detail"] = f"{len(symbols)} holding{'s' if len(symbols) != 1 else ''}: {names}"
        else:
            a["detail"] = "cash & fixed income"
        out.append(a)
    return sorted(out, key=lambda a: -a["value"])
