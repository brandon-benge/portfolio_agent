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

    credit_cards:
      - name: Visa
        owner: Owner1
        balance: 1500        # current balance owed
        apr: 24.99           # optional, percent
        url: https://...     # optional

Update the values whenever you have a new estimate or statement; each run
records them in the history so you can see the trend. With a Google Sheet,
these come from its Home and Credit Cards tabs instead.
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


def apr_to_fraction(apr: Any) -> Optional[float]:
    """APR as a fraction: 24.99 or "24.99%" -> 0.2499; 0.2499 stays. Blank -> None."""
    if apr is None or (isinstance(apr, float) and apr != apr) or str(apr).strip() == "":
        return None
    text = str(apr).replace(",", "").strip()
    explicit_pct = text.endswith("%")
    try:
        value = float(text.rstrip("%"))
    except ValueError:
        log(f"Ignoring APR '{apr}': not a number", "WARNING")
        return None
    fraction = value / 100 if explicit_pct or abs(value) > 1 else value
    if fraction > 0.6:
        log(f"APR of {fraction:.0%} looks too high; check the credit card entry", "WARNING")
    return fraction


def load_credit_cards(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return a cleaned list of credit cards from config['credit_cards']."""
    raw = config.get("credit_cards") or []
    if isinstance(raw, dict):
        raw = [raw]
    cards = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            log(f"Ignoring credit_cards entry #{i + 1}: expected a mapping", "WARNING")
            continue
        try:
            balance = abs(float(str(item.get("balance", 0) or 0).replace("$", "").replace(",", "")))
        except (TypeError, ValueError):
            log(f"Ignoring credit_cards entry #{i + 1}: balance must be a number", "WARNING")
            continue
        apr = apr_to_fraction(item.get("apr"))
        cards.append({
            "name": str(item.get("name") or f"Card {i + 1}"),
            "owner": str(item.get("owner") or ""),
            "balance": balance,  # owed amounts are stored as positive numbers
            "apr": apr,
            "monthly_interest": balance * apr / 12 if apr else None,
            "url": clean_url(item.get("url")),
        })
    return cards


def build_net_worth(
    investments: float,
    stable_value: float,
    properties: List[Dict[str, Any]],
    credit_cards: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, float]:
    """Combine all asset classes and liabilities into a single breakdown."""
    home_value = sum(p["value"] for p in properties)
    mortgage = sum(p["mortgage_balance"] for p in properties)
    credit_card_debt = sum(c["balance"] for c in (credit_cards or []))
    total_assets = investments + stable_value + home_value
    total_liabilities = mortgage + credit_card_debt
    return {
        "investments": investments,
        "stable_value": stable_value,
        "home_value": home_value,
        "mortgage_balance": mortgage,
        "home_equity": home_value - mortgage,
        "credit_card_debt": credit_card_debt,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "net_worth": total_assets - total_liabilities,
    }
