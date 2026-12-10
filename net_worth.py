"""
net_worth.py

Reads real-estate assets and their mortgages from the config and combines them
with the investment and stable-value totals into a net-worth breakdown.

Config shape (params.yaml):

    real_estate:
      - name: Primary home
        value: 500000             # estimated market value
        mortgage_balance: 300000  # remaining principal
        owner: Joint              # optional
        url: https://...          # optional: page with the home's value estimate
        mortgage_url: https://... # optional: your mortgage servicer's site

Update `value` and `mortgage_balance` whenever you have a new estimate or
statement; each run records them in the history so you can see the trend.
"""

from typing import Any, Dict, List, Optional

from logging_utils import log
from links import clean_url


def load_real_estate(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return a cleaned list of property dicts from config['real_estate']."""
    raw = config.get("real_estate") or []
    if isinstance(raw, dict):
        raw = [raw]
    properties = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            log(f"Ignoring real_estate entry #{i + 1}: expected a mapping", "WARNING")
            continue
        try:
            value = float(item.get("value", 0) or 0)
            mortgage = float(item.get("mortgage_balance", 0) or 0)
        except (TypeError, ValueError):
            log(f"Ignoring real_estate entry #{i + 1}: value and mortgage_balance must be numbers", "WARNING")
            continue
        properties.append({
            "name": str(item.get("name") or f"Property {i + 1}"),
            "owner": str(item.get("owner") or "Joint"),
            "value": value,
            "mortgage_balance": mortgage,
            "equity": value - mortgage,
            "url": clean_url(item.get("url")),
            "mortgage_url": clean_url(item.get("mortgage_url")),
        })
    return properties


def build_net_worth(
    investments: float,
    stable_value: float,
    properties: List[Dict[str, Any]],
    other_liabilities: Optional[float] = 0.0,
) -> Dict[str, float]:
    """Combine all asset classes and liabilities into a single breakdown."""
    home_value = sum(p["value"] for p in properties)
    mortgage = sum(p["mortgage_balance"] for p in properties)
    total_assets = investments + stable_value + home_value
    total_liabilities = mortgage + (other_liabilities or 0.0)
    return {
        "investments": investments,
        "stable_value": stable_value,
        "home_value": home_value,
        "mortgage_balance": mortgage,
        "home_equity": home_value - mortgage,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "net_worth": total_assets - total_liabilities,
    }
