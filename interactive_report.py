"""
interactive_report.py

Builds a single self-contained HTML file (no external scripts or network
access) with filterable, hoverable charts and sortable tables. It is attached
to the email so a reader can open it in any browser and dig deeper than the
static email body allows: email clients strip JavaScript, so interactivity has
to live in the attachment.
"""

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
        "previous": {"date": previous_date, "net_worth": previous_net_worth} if previous_date else None,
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


def render_interactive_report(data: Dict[str, Any], output_path: str) -> str:
    """Write the interactive HTML report to output_path and return the path."""
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        template = f.read()
    # Escape "</" so data can never close the <script> element it is embedded in.
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("</", "<\\/")
    html = template.replace("__REPORT_DATE__", str(data.get("generated", ""))).replace("__REPORT_DATA__", payload)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    return output_path
