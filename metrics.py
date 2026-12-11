"""
metrics.py

Big-picture numbers for the top of the email and the reports: ratios with a
plain-English explanation, an optional Healthy / Watch label, and a few
one-sentence highlights. Computed once here and shared by the email, the
simple view and the interactive report.

Account types are read from the Type column (Sheet or CSV), case-insensitive:
- cash you can reach: bank, checking, savings, money market, cash, CD
- retirement: IRA, Roth, 401k, 403b, 457, pension
A ticker counts as a single company when Yahoo Finance says it is an
"EQUITY"; funds (ETF, mutual fund) are left out of the concentration check.

Credit cards are assumed to be paid in full every month (no interest, no
warning). Set `credit_cards_carry_balance: true` in params.yaml to show an
interest estimate and flag it instead.
"""

from typing import Any, Dict, List, Optional

LIQUID_TYPES = ("bank", "checking", "saving", "money market", "cash", "cd")
RETIREMENT_TYPES = ("ira", "roth", "401k", "401(k)", "403b", "403(b)", "457", "pension", "retirement")

# Healthy / Watch rules
CASH_TO_CARD_MIN = 1.0      # cash should cover card balances at least once
DEBT_TO_ASSETS_MAX = 0.50   # under half of what you own is owed
LTV_MAX = 0.80              # mortgage under 80% of the home's value
SINGLE_STOCK_MAX = 0.10     # no single company above 10% of investments

GOOD, WATCH = "good", "watch"


def _has(type_: Any, words) -> bool:
    t = str(type_ or "").lower()
    return any(w in t for w in words)


def nice_date(iso: Optional[str]) -> str:
    """2026-12-10 -> Dec 10 (with the year when it isn't this year)."""
    from datetime import date
    try:
        d = date.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return str(iso or "")
    return d.strftime("%b ") + str(d.day) + ("" if d.year == date.today().year else d.strftime(", %Y"))


def _money(v: float) -> str:
    return ("−" if v < 0 else "") + f"${abs(v):,.0f}"


def _pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def _change(v: float) -> str:
    if abs(v) < 0.5:
        return "no change"
    return ("▲ " if v > 0 else "▼ ") + _money(abs(v))


def compute_metrics(
    holdings_df: Any,
    stable_df: Any,
    net_worth: Dict[str, float],
    credit_cards: Optional[List[Dict[str, Any]]] = None,
    properties: Optional[List[Dict[str, Any]]] = None,
    previous_net_worth: Optional[Dict[str, Any]] = None,
    previous_date: Optional[str] = None,
    quote_types: Optional[Dict[str, str]] = None,
    cards_carry_balance: bool = False,
) -> Dict[str, Any]:
    """Return {"ratios": [...], "highlights": [...], "numbers": {...}, "cards_carry_balance": bool}."""
    credit_cards = credit_cards or []
    properties = properties or []
    quote_types = quote_types or {}

    investments = float(net_worth.get("investments", 0) or 0)
    stable_total = float(net_worth.get("stable_value", 0) or 0)
    card_debt = float(net_worth.get("credit_card_debt", 0) or 0)
    assets = float(net_worth.get("total_assets", 0) or 0)
    liabilities = float(net_worth.get("total_liabilities", 0) or 0)
    home_value = float(net_worth.get("home_value", 0) or 0)
    mortgage = float(net_worth.get("mortgage_balance", 0) or 0)

    cash_liquid = cash_retirement = 0.0
    if stable_df is not None and not stable_df.empty:
        for _, r in stable_df.iterrows():
            v = float(r.get("current_value", 0) or 0)
            if _has(r.get("type"), RETIREMENT_TYPES):
                cash_retirement += v
            elif _has(r.get("type"), LIQUID_TYPES):
                cash_liquid += v

    inv_retirement = 0.0
    by_symbol: Dict[str, float] = {}
    if holdings_df is not None and not holdings_df.empty:
        for _, r in holdings_df.iterrows():
            v = float(r.get("value", 0) or 0)
            if _has(r.get("type"), RETIREMENT_TYPES):
                inv_retirement += v
            by_symbol[str(r.get("symbol"))] = by_symbol.get(str(r.get("symbol")), 0.0) + v
    inv_taxable = investments - inv_retirement
    liquid_net_worth = inv_taxable + cash_liquid - card_debt

    ratios: List[Dict[str, Any]] = []

    def add(key, label, display, explain, formula, status=None, value=None):
        ratios.append({"key": key, "label": label, "display": display, "status": status,
                       "explain": explain, "formula": formula, "value": value})

    if card_debt > 0:
        r = cash_liquid / card_debt
        add("cash_to_card", "Cash ÷ card balances", f"{r:.1f}×",
            f"Bank, savings and money market could pay the card balances {r:.1f} times over.",
            f"{_money(cash_liquid)} cash ÷ {_money(card_debt)} card balances",
            GOOD if r >= CASH_TO_CARD_MIN else WATCH, r)
    elif credit_cards:
        add("cash_to_card", "Cash ÷ card balances", "No balance", "Nothing owed on cards right now.", "", GOOD, None)

    if assets > 0:
        r = liabilities / assets
        add("debt_to_assets", "Debt ÷ assets", _pct(r),
            "Share of everything you own that is owed (mortgage and cards). Under 50% is comfortable.",
            f"{_money(liabilities)} owed ÷ {_money(assets)} owned",
            GOOD if r < DEBT_TO_ASSETS_MAX else WATCH, r)

    if home_value > 0:
        r = mortgage / home_value
        add("ltv", "Loan-to-value", _pct(r),
            "Mortgage ÷ the home's estimated value. Under 80% is typical.",
            f"{_money(mortgage)} mortgage ÷ {_money(home_value)} home value",
            GOOD if r < LTV_MAX else WATCH, r)

    add("liquid_net_worth", "Liquid net worth", _money(liquid_net_worth),
        "What you could reach without selling the home or touching retirement accounts.",
        f"{_money(inv_taxable)} non-retirement investments + {_money(cash_liquid)} cash − {_money(card_debt)} card balances",
        None, liquid_net_worth)

    savings = investments + stable_total
    if savings > 0:
        r = (inv_retirement + cash_retirement) / savings
        add("retirement_share", "Retirement share", _pct(r),
            "Of investments and cash, the part in IRA, Roth or 401k accounts.",
            f"{_money(inv_retirement + cash_retirement)} retirement ÷ {_money(savings)} investments and cash",
            None, r)

    stocks = {s: v for s, v in by_symbol.items() if quote_types.get(s) == "EQUITY"}
    if stocks and investments > 0:
        sym, v = max(stocks.items(), key=lambda kv: kv[1])
        r = v / investments
        add("largest_stock", "Largest single stock", f"{sym} {_pct(r)}",
            "Share of investments in one company (funds like VOO aren't counted). Over 10% is concentrated.",
            f"{_money(v)} in {sym} ÷ {_money(investments)} investments",
            GOOD if r <= SINGLE_STOCK_MAX else WATCH, r)

    interest = sum(float(c.get("monthly_interest") or 0) for c in credit_cards)
    if cards_carry_balance and interest > 0:
        add("card_interest", "Card interest", f"${interest:,.0f}/mo",
            f"About ${interest * 12:,.0f} a year while balances carry over.",
            "Each card's balance × APR ÷ 12", WATCH, interest)

    # ---- highlights: a few plain sentences, most important first ----
    highlights: List[Dict[str, Any]] = []
    nw = float(net_worth.get("net_worth", 0) or 0)
    prev = previous_net_worth or {}
    if prev and previous_date:
        d = nw - float(prev.get("net_worth", 0) or 0)
        base = float(prev.get("net_worth", 0) or 0)
        when = nice_date(previous_date)
        pct = f" ({d / base * 100:+.1f}%)" if base else ""
        text = f"{_change(d)}{pct} since {when}"
        # Every part of net worth, as its own change, so the parts add up to the total.
        prev_cards = float(prev.get("credit_card_debt", 0) or 0)
        # Backfilled snapshots have no card balances, so a first balance is not a real change.
        cards_unrecorded = prev_cards < 0.5
        moves = [
            ("Investments", investments - float(prev.get("investments", 0) or 0)),
            ("Cash and fixed income", stable_total - float(prev.get("stable_value", 0) or 0)),
            ("Home equity", float(net_worth.get("home_equity", 0) or 0) - float(prev.get("home_equity", 0) or 0)),
        ]
        phrases = [(abs(v), f"{name} {'rose' if v > 0 else 'fell'} {_money(abs(v))}")
                   for name, v in moves if abs(v) >= 0.5]
        card_move = card_debt - prev_cards
        if cards_unrecorded and card_debt >= 0.5:
            phrases.append((card_debt, f"Card balances ({_money(card_debt)}) weren't in the {when} numbers, so they count as new"))
        elif abs(card_move) >= 0.5:
            tail = "" if cards_carry_balance else " (paid in full monthly)"
            phrases.append((abs(card_move), f"Card balances are {_money(abs(card_move))} {'higher' if card_move > 0 else 'lower'} this statement{tail}"))
        phrases.sort(key=lambda p: -p[0])
        if abs(d) >= 0.5 and phrases:
            parts = [p for _, p in phrases[:4]]
            text += ". " + "; ".join([parts[0]] + [p[0].lower() + p[1:] for p in parts[1:]])
        highlights.append({"bold": f"Net worth is {_money(nw)},", "text": text + ".", "status": None})
    else:
        highlights.append({"bold": f"Net worth is {_money(nw)}.", "text": "Changes will show from the next report.", "status": None})

    by_key = {r["key"]: r for r in ratios}
    if "cash_to_card" in by_key and by_key["cash_to_card"]["value"]:
        r = by_key["cash_to_card"]
        highlights.append({"bold": f"Cash covers card balances {r['display']}.",
                           "text": f"{_money(cash_liquid)} in bank, savings and money market vs {_money(card_debt)} on cards"
                                   + ("." if cards_carry_balance else ", which are paid in full each month."),
                           "status": r["status"] if r["status"] == WATCH else None})
    if "debt_to_assets" in by_key:
        text = f"of everything you own" + (f"; the mortgage is {by_key['ltv']['display']} of the home's value." if "ltv" in by_key else ".")
        highlights.append({"bold": f"Debt is {by_key['debt_to_assets']['display']}", "text": text,
                           "status": by_key["debt_to_assets"]["status"] if by_key["debt_to_assets"]["status"] == WATCH else None})
    for r in ratios:
        if r["status"] == WATCH and r["key"] == "largest_stock":
            sym, share = r["display"].split(" ", 1)
            highlights.append({"bold": f"{sym} is {share} of investments,", "text": "the largest single company.", "status": WATCH})
        if r["status"] == WATCH and r["key"] == "card_interest":
            highlights.append({"bold": f"Card interest is about {r['display']}", "text": "while balances carry over.", "status": WATCH})
        if r["status"] == WATCH and r["key"] == "ltv":
            highlights.append({"bold": f"The mortgage is {r['display']} of the home's value,", "text": "above the typical 80%.", "status": WATCH})

    return {
        "ratios": ratios,
        "highlights": highlights[:5],
        "cards_carry_balance": bool(cards_carry_balance),
        "numbers": {
            "cash_liquid": cash_liquid, "cash_retirement": cash_retirement,
            "investments_taxable": inv_taxable, "investments_retirement": inv_retirement,
            "liquid_net_worth": liquid_net_worth,
        },
    }
