"""
interactive_report.py

Builds a single self-contained HTML file (no external scripts or network
access) with filterable, hoverable charts and sortable tables. It is attached
to the email so a reader can open it in any browser and dig deeper than the
static email body allows: email clients strip JavaScript, so interactivity has
to live in the attachment.
"""

import html as html_lib
import json
import math
import os
from typing import Any, Dict, List, Optional

import pandas as pd

TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "interactive_report.html")


def _clean(value: Any) -> Any:
    """Make values JSON-safe: NaN/inf -> None, numpy scalars -> Python."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _records(df: Optional[pd.DataFrame], columns: List[str]) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []
    present = [c for c in columns if c in df.columns]
    return df[present].to_dict(orient="records")


def build_report_data(
    report_date: str,
    retirement_year: Optional[int],
    holdings_df: pd.DataFrame,
    price_data: Dict[str, pd.Series],
    stable_df: Optional[pd.DataFrame],
    properties: List[Dict[str, Any]],
    net_worth: Dict[str, float],
    previous_date: Optional[str],
    previous_holdings: Optional[pd.DataFrame],
    previous_net_worth: Optional[Dict[str, Any]],
    holdings_history: pd.DataFrame,
    net_worth_history: pd.DataFrame,
    platform_links: Optional[Dict[str, str]] = None,
    credit_cards: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    holdings = holdings_df.copy()
    if previous_holdings is not None and not previous_holdings.empty:
        prev = previous_holdings.groupby(["symbol", "platform", "type", "owner"], as_index=False)["units"].sum()
        prev = prev.rename(columns={"units": "units_prev"})
        holdings = holdings.merge(prev, on=["symbol", "platform", "type", "owner"], how="left")
    else:
        holdings["units_prev"] = float("nan")

    prices = {}
    for symbol, series in price_data.items():
        s = series.dropna()
        prices[symbol] = {
            "d": [ts.strftime("%Y-%m-%d") for ts in s.index],
            "c": [round(float(v), 4) for v in s.values],
        }

    stable = []
    if stable_df is not None and not stable_df.empty:
        for _, r in stable_df.iterrows():
            stable.append({
                "platform": str(r.get("platform", "")),
                "type": str(r.get("type", "")),
                "owner": str(r.get("owner", "")),
                "rate": float(r.get("rate_of_return", 1) or 1),
                "value": float(r.get("current_value", 0) or 0),
                "projected": float(r["projected_value"]) if "projected_value" in r else None,
            })

    data = {
        "generated": report_date,
        "retirement_year": retirement_year,
        "net_worth": net_worth,
        "previous": {
            "date": previous_date,
            "net_worth": previous_net_worth,
            "has_units": previous_holdings is not None and not previous_holdings.empty,
        } if previous_date else None,
        "holdings": _records(holdings, ["symbol", "platform", "type", "owner", "units", "price", "value", "change_1y_pct", "units_prev"]),
        "prices": prices,
        "stable": stable,
        "properties": properties,
        "links": platform_links or {},
        "credit_cards": credit_cards or [],
        "history": {
            "net_worth": _records(net_worth_history, list(net_worth_history.columns)),
            "holdings": _records(holdings_history, ["date", "symbol", "platform", "type", "owner", "units", "value"]),
        },
    }
    return _clean(data)


# ---------------------------------------------------------------------------
# Simple view: plain HTML built here, shown when JavaScript doesn't run (most
# phone attachment previewers, e.g. the Gmail app and iOS Quick Look). When
# JavaScript does run, the interactive view replaces it.
# ---------------------------------------------------------------------------

def _e(v: Any) -> str:
    return html_lib.escape("" if v is None else str(v), quote=True)


def _usd(v: Any) -> str:
    v = float(v or 0)
    return ("−" if v < 0 else "") + f"${abs(v):,.0f}"


def _delta(v: float, debt: bool = False) -> str:
    if abs(v) < 0.5:
        return "<span class='sub'>no change</span>"
    good = v < 0 if debt else v > 0
    arrow = "▲" if v > 0 else "▼"
    return f"<span class='{'delta-up' if good else 'delta-down'}'>{arrow} {_usd(abs(v))}</span>"


def _link(text: Any, url: Any) -> str:
    from links import clean_url
    url = clean_url(url) if url else None
    if not url:
        return _e(text)
    return f"<a href='{_e(url)}' target='_blank' rel='noopener noreferrer'>{_e(text)}</a>"


def _link_for(name: Any, links: Dict[str, str]) -> Optional[str]:
    t = str(name).strip().lower()
    for k, v in links.items():
        if str(k).strip().lower() == t:
            return v
    return None


def _two_line(main: str, sub: str) -> str:
    return f"{main}<div class='cell-sub'>{sub}</div>" if sub else main


def _sparkline(points: List[float], width: int = 600, height: int = 140) -> str:
    """Static line chart of net worth over time (no labels inside, scales to width)."""
    if len(points) < 2:
        return ""
    lo, hi = min(points), max(points)
    span = (hi - lo) or 1
    pad = 8
    xs = [pad + i * (width - 2 * pad) / (len(points) - 1) for i in range(len(points))]
    ys = [pad + (height - 2 * pad) * (1 - (v - lo) / span) for v in points]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    dots = "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='3' fill='var(--s1)'/>" for x, y in zip(xs, ys))
    return (f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Net worth over time' "
            f"style='display:block;max-width:100%;height:auto'>"
            f"<line x1='{pad}' x2='{width - pad}' y1='{height - pad}' y2='{height - pad}' stroke='var(--axis)'/>"
            f"<path d='{path}' fill='none' stroke='var(--s1)' stroke-width='2.5' stroke-linejoin='round'/>{dots}</svg>")


def build_static_view(data: Dict[str, Any]) -> str:
    nw = data.get("net_worth") or {}
    prev = (data.get("previous") or {}).get("net_worth") or None
    prev_date = (data.get("previous") or {}).get("date")
    links = data.get("links") or {}
    out: List[str] = []

    out.append("<div class='notice'>This is the simple view. For interactive charts, filters and comparisons, "
               "open this file in a web browser on a computer.</div>")

    # Net worth
    rows = [("Investments", "investments", False), ("Cash &amp; fixed income", "stable_value", False),
            ("Home equity", "home_equity", False)]
    if nw.get("credit_card_debt") or (prev and prev.get("credit_card_debt")):
        rows.append(("Credit cards owed", "credit_card_debt", True))
    body = ""
    for label, key, debt in rows:
        change = f"<td class='num'>{_delta(float(nw.get(key, 0)) - float(prev.get(key, 0) or 0), debt)}</td>" if prev else ""
        body += f"<tr><td>{label}</td><td class='num'>{_usd(nw.get(key))}</td>{change}</tr>"
    since = (f"<div class='sub'>{_delta(float(nw.get('net_worth', 0)) - float(prev.get('net_worth', 0) or 0))} since the last report on {_e(prev_date)}</div>"
             if prev else "")
    head = "<th></th><th class='num'>Value</th>" + ("<th class='num'>Change</th>" if prev else "")
    out.append(
        "<section><h2>Net worth</h2><div class='sub'>Everything you own minus everything you owe</div>"
        f"<div class='hero'>{_usd(nw.get('net_worth'))}</div>{since}"
        f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
        f"<div class='caveat'>Home: {_usd(nw.get('home_value'))} value − {_usd(nw.get('mortgage_balance'))} mortgage.</div>"
        "</section>")

    # Accounts
    totals: Dict[str, Dict[str, Any]] = {}
    for h in data.get("holdings") or []:
        k = str(h.get("platform", "")).strip()
        totals.setdefault(k.lower(), {"name": k, "value": 0.0})["value"] += float(h.get("value") or 0)
    for c in data.get("stable") or []:
        k = str(c.get("platform", "")).strip()
        totals.setdefault(k.lower(), {"name": k, "value": 0.0})["value"] += float(c.get("value") or 0)
    items = [(_link(t["name"], _link_for(t["name"], links)), _usd(t["value"]))
             for t in sorted(totals.values(), key=lambda t: -t["value"])]
    for c in data.get("credit_cards") or []:
        items.append((_link(c.get("name"), c.get("url")) + " <span class='cell-sub'>card</span>", _usd(-float(c.get("balance") or 0))))
    for p in data.get("properties") or []:
        if p.get("mortgage_url") or p.get("mortgage_balance"):
            items.append((_link(f"{p.get('name') or 'Home'} mortgage", p.get("mortgage_url")), _usd(-float(p.get("mortgage_balance") or 0))))
        if p.get("url"):
            items.append((_link(f"{p.get('name') or 'Home'} value estimate", p.get("url")), _usd(p.get("value"))))
    rows_html = "".join(f"<tr><td>{a}</td><td class='num'>{b}</td></tr>" for a, b in items)
    out.append("<section><h2>Your accounts</h2><div class='sub'>Tap a name to open its website.</div>"
               f"<div class='table-wrap'><table><tbody>{rows_html}</tbody></table></div></section>")

    # Investments
    holdings = sorted(data.get("holdings") or [], key=lambda h: -float(h.get("value") or 0))
    inv_total = sum(float(h.get("value") or 0) for h in holdings)
    has_units = bool((data.get("previous") or {}).get("has_units"))
    rows_html = ""
    for h in holdings:
        sub = " · ".join(_e(x) for x in (h.get("platform"), h.get("owner"), h.get("type")) if x)
        units = f"{float(h.get('units') or 0):,.4g}"
        if has_units:
            if h.get("units_prev") is None:
                units += " <span class='cell-sub'>new</span>"
            elif abs(float(h["units"]) - float(h["units_prev"])) > 1e-9:
                d = float(h["units"]) - float(h["units_prev"])
                units += f"<div class='cell-sub {'delta-up' if d > 0 else 'delta-down'}'>{d:+,.4g}</div>"
        rows_html += (f"<tr><td>{_two_line('<b>' + _e(h.get('symbol')) + '</b>', sub)}</td>"
                      f"<td class='num'>{units}</td><td class='num'>{_usd(h.get('value'))}</td></tr>")
    out.append("<section><h2>Investments</h2>"
               f"<div class='summary-line'><strong>{_usd(inv_total)}</strong> across {len(holdings)} holdings</div>"
               "<div class='table-wrap'><table><thead><tr><th>Holding</th><th class='num'>Units</th><th class='num'>Value</th></tr></thead>"
               f"<tbody>{rows_html}</tbody><tfoot><tr><td>Total</td><td></td><td class='num'>{_usd(inv_total)}</td></tr></tfoot></table></div></section>")

    # Change over time
    hist = sorted(data.get("history", {}).get("net_worth") or [], key=lambda r: r.get("date") or "")
    if hist:
        rows_html, last = "", None
        for r in hist:
            v = float(r.get("net_worth") or 0)
            ch = _delta(v - last) if last is not None else ""
            rows_html = f"<tr><td>{_e(r.get('date'))}</td><td class='num'>{_usd(v)}</td><td class='num'>{ch}</td></tr>" + rows_html
            last = v
        out.append("<section><h2>Change over time</h2><div class='sub'>Net worth each time the report ran.</div>"
                   + _sparkline([float(r.get("net_worth") or 0) for r in hist]) +
                   "<div class='table-wrap'><table><thead><tr><th>Date</th><th class='num'>Net worth</th><th class='num'>Change</th></tr></thead>"
                   f"<tbody>{rows_html}</tbody></table></div></section>")

    # Cash & fixed income
    stable = sorted(data.get("stable") or [], key=lambda c: -float(c.get("value") or 0))
    if stable:
        tot = sum(float(c.get("value") or 0) for c in stable)
        rows_html = "".join(
            f"<tr><td>{_two_line(_link(c.get('platform'), _link_for(c.get('platform'), links)), ' · '.join(_e(x) for x in (c.get('type'), c.get('owner')) if x))}</td>"
            f"<td class='num'>{(float(c.get('rate') or 1) - 1) * 100:.1f}%</td><td class='num'>{_usd(c.get('value'))}</td></tr>"
            for c in stable)
        out.append("<section><h2>Cash &amp; fixed income</h2><div class='table-wrap'><table><thead><tr><th>Account</th>"
                   "<th class='num'>Growth /yr</th><th class='num'>Value</th></tr></thead>"
                   f"<tbody>{rows_html}</tbody><tfoot><tr><td>Total</td><td></td><td class='num'>{_usd(tot)}</td></tr></tfoot></table></div></section>")

    # Home
    props = data.get("properties") or []
    if props:
        rows_html = "".join(
            f"<tr><td>{_link(p.get('name') or 'Home', p.get('url'))}</td><td class='num'>{_usd(p.get('value'))}</td>"
            f"<td class='num'>{_link(_usd(p.get('mortgage_balance')), p.get('mortgage_url'))}</td><td class='num'>{_usd(p.get('equity'))}</td></tr>"
            for p in props)
        out.append("<section><h2>Home</h2><div class='table-wrap'><table><thead><tr><th>Property</th><th class='num'>Value</th>"
                   f"<th class='num'>Mortgage</th><th class='num'>Equity</th></tr></thead><tbody>{rows_html}</tbody></table></div></section>")

    # Credit cards
    cards = sorted(data.get("credit_cards") or [], key=lambda c: -float(c.get("balance") or 0))
    if cards:
        tot = sum(float(c.get("balance") or 0) for c in cards)
        interest = sum(float(c.get("monthly_interest") or 0) for c in cards)
        rows_html = "".join(
            f"<tr><td>{_two_line(_link(c.get('name'), c.get('url')), _e(c.get('owner') or ''))}</td><td class='num'>{_usd(c.get('balance'))}</td>"
            f"<td class='num'>{'' if c.get('apr') is None else f'{float(c['apr']) * 100:.2f}%'}</td>"
            f"<td class='num'>{_usd(c.get('monthly_interest')) if c.get('monthly_interest') else ''}</td></tr>"
            for c in cards)
        out.append("<section><h2>Credit cards</h2><div class='table-wrap'><table><thead><tr><th>Card</th><th class='num'>Balance</th>"
                   "<th class='num'>APR</th><th class='num'>Interest /mo</th></tr></thead>"
                   f"<tbody>{rows_html}</tbody><tfoot><tr><td>Total</td><td class='num'>{_usd(tot)}</td><td></td>"
                   f"<td class='num'>{_usd(interest) if interest else ''}</td></tr></tfoot></table></div>"
                   "<div class='caveat'>Interest is estimated as balance × APR ÷ 12, if the balance carries over.</div></section>")
    return "\n".join(out)


def render_interactive_report(data: Dict[str, Any], output_path: str) -> str:
    """Write the interactive HTML report to output_path and return the path."""
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        template = f.read()
    # Escape "</" so data can never close the <script> element it is embedded in.
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("</", "<\\/")
    # Split on the markers once, so nothing in the data can be mistaken for one.
    head, rest = template.split("__STATIC_VIEW__", 1)
    middle, tail = rest.split("__REPORT_DATA__", 1)
    html = head.replace("__REPORT_DATE__", _e(data.get("generated", ""))) + build_static_view(data) + middle + payload + tail
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    return output_path
