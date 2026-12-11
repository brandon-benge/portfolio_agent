"""
report_builder.py

Builds the HTML email. Big picture first, details after:

1. Highlights: a few plain-English sentences
2. Net worth, four tiles and what it's made of
3. A button to the Google Sheet (where every input is updated)
4. Key ratios, each with an explanation and a Healthy / Watch label
5. Net worth over time
6. The details: net worth breakdown, accounts, units changed, credit cards,
   retirement projection, cash & fixed income, investments (bars and charts)

Email apps strip scripts, so everything here is static HTML with inline
styles, one column at most 640px wide so it reads well on a phone. The
attached interactive report is where people dig deeper.
"""

import html as _html
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from chart_generator import value_bars
from links import clean_url, html_link, link_for
from metrics import nice_date

# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
TEXT, SUB, LINE, PAGE, CARD_BG = "#191919", "#666666", "#e6e6e6", "#f4f4f4", "#ffffff"
UP, DOWN, WARN, BLUE = "#006c10", "#c02c2d", "#8a5a00", "#257de0"
SERIES = {"investments": "#257de0", "cash": "#00b894", "home": "#f47230"}

CARD = f"background:{CARD_BG}; border:1px solid {LINE}; border-radius:12px; padding:16px; margin:0 0 12px;"
LABEL = f"font-size:12px; font-weight:600; letter-spacing:.05em; text-transform:uppercase; color:{SUB}; margin:0 0 10px;"
TABLE = "width:100%; border-collapse:collapse; font-size:14px; line-height:1.35; font-variant-numeric:tabular-nums;"
TH = f"padding:6px 4px 6px 0; border-bottom:1px solid {LINE}; color:{SUB}; font-size:12px; font-weight:600; text-align:left;"
TH_NUM = TH.replace("text-align:left", "text-align:right") + " padding-left:8px;"
TD = f"padding:8px 4px 8px 0; border-bottom:1px solid {LINE}; text-align:left; vertical-align:top;"
TD_NUM = f"padding:8px 0 8px 8px; border-bottom:1px solid {LINE}; text-align:right; vertical-align:top; white-space:nowrap;"
SUBLINE = f"color:{SUB}; font-size:12px;"
NOTE = f"color:{SUB}; font-size:13px; margin-top:8px;"
IMG = "display:block; width:100%; max-width:608px; height:auto; margin:4px 0 0;"


def _e(v: Any) -> str:
    return _html.escape("" if v is None else str(v))


def _money(v: float) -> str:
    v = float(v or 0)
    return ("−" if v < 0 else "") + f"${abs(v):,.0f}"


def _delta(v: float, debt: bool = False, neutral: bool = False) -> str:
    """▲/▼ change. Green is good, red is bad; `neutral` keeps it grey (e.g. card balances paid monthly)."""
    if abs(v) < 0.5:
        return f"<span style='color:{SUB}'>no change</span>"
    arrow = "▲" if v > 0 else "▼"
    if neutral:
        color = SUB
    else:
        good = v < 0 if debt else v > 0
        color = UP if good else DOWN
    return f"<span style='color:{color}'>{arrow}&nbsp;{_money(abs(v))}</span>"


def _two_line(main: str, sub: str) -> str:
    return f"{main}<div style='{SUBLINE}'>{sub}</div>" if sub else main


def _card(inner: str, label: Optional[str] = None) -> str:
    return f"<div style='{CARD}'>" + (f"<div style='{LABEL}'>{label}</div>" if label else "") + inner + "</div>"


def _table(head: List[tuple], rows: List[List[str]], foot: Optional[List[str]] = None) -> str:
    """head: [(label, numeric)], rows: cells as HTML."""
    hs = "".join(f"<th style='{TH_NUM if num else TH}'>{lab}</th>" for lab, num in head)
    body = ""
    for r in rows:
        body += "<tr>" + "".join(f"<td style='{TD_NUM if head[i][1] else TD}'>{c}</td>" for i, c in enumerate(r)) + "</tr>"
    if foot:
        body += "<tr>" + "".join(f"<td style='{(TD_NUM if head[i][1] else TD)}font-weight:700;border-bottom:0'>{c}</td>" for i, c in enumerate(foot)) + "</tr>"
    return f"<table role='presentation' cellpadding='0' cellspacing='0' style='{TABLE}'><tr>{hs}</tr>{body}</table>"


def _bars(values: Dict[str, float], total_label: str = "") -> str:
    """Horizontal HTML bars (sharp on any screen): name and value, bar, share."""
    rows = ""
    for b in value_bars(values):
        width = max(1, round(b["width"] * 100))
        rows += (
            f"<tr><td style='padding:6px 0 2px;font-size:14px'>{_e(b['name'])}</td>"
            f"<td style='padding:6px 0 2px;text-align:right;font-size:14px;white-space:nowrap'>{_money(b['value'])}"
            f" <span style='color:{SUB};font-size:12px'>{b['share'] * 100:.0f}%</span></td></tr>"
            f"<tr><td colspan='2' style='padding:0 0 4px'><table role='presentation' cellpadding='0' cellspacing='0' style='width:{width}%;border-collapse:collapse'>"
            f"<tr><td style='height:8px;background:{b['color']};border-radius:4px;font-size:0;line-height:0'>&nbsp;</td></tr></table></td></tr>"
        )
    return f"<table role='presentation' cellpadding='0' cellspacing='0' style='width:100%;border-collapse:collapse'>{rows}</table>"


def _chart(cid: str, alt: str, caption: str = "") -> str:
    out = f"<img src='cid:{cid}' alt='{_e(alt)}' style='{IMG}'>"
    if caption:
        out += f"<div style='{NOTE}'>{caption}</div>"
    return out


def wrap_email_html(body: str) -> str:
    """Full HTML document: a viewport tag and one column at most 640px wide."""
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta name='color-scheme' content='light'></head>"
        f"<body style='margin:0; padding:0; background:{PAGE};'>"
        f"<div style='max-width:640px; margin:0 auto; padding:12px; font-family:{FONT}; font-size:15px; line-height:1.45; color:{TEXT};'>"
        + body + "</div></body></html>"
    )


# ---------------------------------------------------------------------------
# Big picture
# ---------------------------------------------------------------------------

def build_highlights_html(metrics: Dict[str, Any]) -> str:
    items = ""
    for h in metrics.get("highlights") or []:
        icon = "⚠&nbsp;" if h.get("status") == "watch" else ""
        items += f"<li style='margin:0 0 8px'>{icon}<b>{_e(h['bold'])}</b> {_e(h['text'])}</li>"
    return _card(f"<ul style='margin:0;padding-left:20px'>{items}</ul>", "In one minute") if items else ""


def build_overview_html(net_worth: Dict[str, float], previous_date: Optional[str], previous_net_worth: Optional[Dict],
                        report_date: str, cards_carry_balance: bool, credit_cards: List[Dict]) -> str:
    prev = previous_net_worth or {}
    has_prev = previous_date is not None and bool(prev)
    nw = float(net_worth.get("net_worth", 0))
    head = (f"<div style='font-size:13px;color:{SUB}'>Net worth · {_e(report_date)}</div>"
            f"<div style='font-size:34px;font-weight:700;line-height:1.15'>{_money(nw)}</div>")
    if has_prev:
        d = nw - float(prev.get("net_worth", 0) or 0)
        base = float(prev.get("net_worth", 0) or 0)
        pct = f" ({d / base * 100:+.1f}%)" if base else ""
        head += f"<div style='font-size:14px'>{_delta(d)}<span style='color:{SUB}'>{pct} since {_e(nice_date(previous_date))}</span></div>"

    def tile(label, value, key, note="", debt=False, neutral=False, show_change=True):
        d = _delta(float(value) - float(prev.get(key, 0) or 0), debt, neutral) if has_prev and show_change else ""
        return (f"<td style='width:50%;padding:5px;vertical-align:top'><div style='border:1px solid {LINE};border-radius:10px;padding:10px 12px'>"
                f"<div style='font-size:13px;color:{SUB}'>{label}</div><div style='font-size:19px;font-weight:650'>{_money(value)}</div>"
                f"<div style='font-size:12px'>{d}{(' ' if d and note else '')}<span style='color:{SUB}'>{note}</span></div></div></td>")

    t_inv = tile("Investments", net_worth.get("investments", 0), "investments")
    t_cash = tile("Cash &amp; fixed income", net_worth.get("stable_value", 0), "stable_value")
    t_home = tile("Home equity", net_worth.get("home_equity", 0), "home_equity")
    if credit_cards or float(net_worth.get("credit_card_debt", 0) or 0):
        t_cards = tile("Credit card balances", net_worth.get("credit_card_debt", 0), "credit_card_debt",
                       "" if cards_carry_balance else "paid in full monthly", debt=True, show_change=cards_carry_balance)
    else:
        t_cards = "<td style='width:50%;padding:5px'></td>"
    tiles = (f"<table role='presentation' cellpadding='0' cellspacing='0' style='width:100%;border-collapse:collapse;margin:10px 0 6px'>"
             f"<tr>{t_inv}{t_cash}</tr><tr>{t_home}{t_cards}</tr></table>")

    parts = [("Investments", float(net_worth.get("investments", 0) or 0), SERIES["investments"]),
             ("Cash", float(net_worth.get("stable_value", 0) or 0), SERIES["cash"]),
             ("Home equity", max(0.0, float(net_worth.get("home_equity", 0) or 0)), SERIES["home"])]
    parts = [p for p in parts if p[1] > 0]
    total = sum(v for _, v, _ in parts) or 1
    cells = "".join(
        f"<td style='width:{v / total * 100:.1f}%;height:12px;background:{c};{'border-left:2px solid #fff;' if i else ''}font-size:0;line-height:0'>&nbsp;</td>"
        for i, (_, v, c) in enumerate(parts))
    legend = " &nbsp; ".join(
        f"<span style='white-space:nowrap'><span style='display:inline-block;width:10px;height:10px;border-radius:2px;background:{c};vertical-align:-1px'></span> {n} {v / total * 100:.0f}%</span>"
        for n, v, c in parts)
    bar = (f"<div style='font-size:12px;color:{SUB};margin:8px 0 4px'>What it's made of (before card balances)</div>"
           f"<table role='presentation' cellpadding='0' cellspacing='0' style='width:100%;border-collapse:collapse'><tr>{cells}</tr></table>"
           f"<div style='font-size:12px;color:{SUB};margin-top:6px'>{legend}</div>")
    return _card(head + tiles + bar)


def build_sheet_button_html(sheet_url: Optional[str], interactive_filename: Optional[str]) -> str:
    out = ""
    sheet_url = clean_url(sheet_url)
    if sheet_url:
        out += (f"<table role='presentation' cellpadding='0' cellspacing='0' style='width:100%;margin:0 0 6px'><tr>"
                f"<td style='background:{BLUE};border-radius:10px;text-align:center'>"
                f"<a href='{_e(sheet_url)}' style='display:block;padding:13px 16px;color:#ffffff;font-weight:600;font-size:16px;text-decoration:none'>"
                "✏️&nbsp; Update the numbers in the Google Sheet</a></td></tr></table>")
        out += (f"<div style='font-size:13px;color:{SUB};text-align:center;margin:0 0 6px'>Units, cash balances, home value, mortgage, "
                "credit cards and links all come from the Sheet. Update it before the next report.</div>")
    return out


def build_report_box_html(attachment_name: Optional[str]) -> str:
    """A clear pointer to the attached interactive report."""
    if not attachment_name:
        return ""
    body = (f"<div style='font-size:16px;font-weight:600;color:{TEXT};margin-bottom:6px'>📊&nbsp; Full interactive report is attached</div>"
            f"<div style='font-size:14px;color:{TEXT};line-height:1.45'>Open <b>{_e(attachment_name)}</b> at the bottom of this email. "
            "It's a web page made by your portfolio program, so it opens in your browser; no sign-in or app needed.</div>"
            f"<div style='font-size:13px;color:{SUB};line-height:1.45;margin-top:6px'>Inside: filter by owner, account or symbol, "
            "hover or tap the charts for exact values, and compare any two reports. Best on a computer; a phone shows a simpler version if the charts can't run.</div>")
    return (f"<div style='background:#eef5fd;border:1px solid #cfe2fa;border-radius:12px;padding:14px 16px;margin:0 0 14px'>{body}</div>")


def build_ratios_html(metrics: Dict[str, Any]) -> str:
    rows = ""
    for r in metrics.get("ratios") or []:
        status = ""
        if r.get("status") == "good":
            status = f"<div style='font-size:12px;color:{UP};font-weight:600'>✓ Healthy</div>"
        elif r.get("status") == "watch":
            status = f"<div style='font-size:12px;color:{WARN};font-weight:600'>⚠ Watch</div>"
        rows += (f"<tr><td style='padding:9px 0;border-top:1px solid {LINE};vertical-align:top'><b>{_e(r['label'])}</b>"
                 f"<div style='{SUBLINE}'>{_e(r['explain'])}</div></td>"
                 f"<td style='padding:9px 0 9px 10px;border-top:1px solid {LINE};text-align:right;vertical-align:top;white-space:nowrap'>"
                 f"<div style='font-size:17px;font-weight:650'>{_e(r['display'])}</div>{status}</td></tr>")
    if not rows:
        return ""
    return _card(f"<table role='presentation' cellpadding='0' cellspacing='0' style='width:100%;border-collapse:collapse'>{rows}</table>", "Key ratios")


# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------

def build_net_worth_html(net_worth: Dict[str, float], properties: List[Dict], previous_date: Optional[str],
                         previous_net_worth: Optional[Dict], credit_cards: List[Dict], cards_carry_balance: bool) -> str:
    prev = previous_net_worth or {}
    has_prev = previous_date is not None and bool(prev)
    p0 = properties[0] if len(properties) == 1 else {}
    lines = [
        ("Investments", "investments", 1, None),
        ("Cash &amp; fixed income", "stable_value", 1, None),
        ("Home value" + (f" ({len(properties)} properties)" if len(properties) > 1 else ""), "home_value", 1, p0.get("url")),
        ("Mortgage", "mortgage_balance", -1, p0.get("mortgage_url")),
        ("Credit card balances", "credit_card_debt", -1, None),
    ]
    rows = []
    for label, key, sign, url in lines:
        value = float(net_worth.get(key, 0.0) or 0)
        if key in ("home_value", "mortgage_balance") and not properties:
            continue
        if key == "credit_card_debt" and not credit_cards and not float(prev.get(key, 0) or 0):
            continue
        name = html_link(_html.unescape(label), url) if url else label
        row = [name, _money(sign * value)]
        if has_prev:
            if key == "credit_card_debt" and not cards_carry_balance:
                row.append(f"<span style='color:{SUB}'>—</span>")  # paid in full monthly: no trend
            else:
                row.append(_delta(sign * (value - float(prev.get(key, 0) or 0))))
        rows.append(row)
    head = [("", False), ("Value", True)] + ([("Change", True)] if has_prev else [])
    foot = ["Net worth", _money(net_worth["net_worth"])] + ([_delta(net_worth["net_worth"] - float(prev.get("net_worth", 0) or 0))] if has_prev else [])
    note = ""
    if properties:
        ltv = net_worth["mortgage_balance"] / net_worth["home_value"] * 100 if net_worth.get("home_value") else 0
        note = (f"<div style='{NOTE}'>Home equity {_money(net_worth.get('home_equity', 0))} (loan-to-value {ltv:.0f}%). "
                "Home value and mortgage are as entered in the Sheet.</div>")
    if has_prev:
        note = f"<div style='{NOTE}'>Change is since the last report on {_e(nice_date(previous_date))}.</div>" + note
    return _card(_table(head, rows, foot) + note, "Net worth breakdown")


def build_accounts_html(accounts: List[Dict], properties: List[Dict], credit_cards: Optional[List[Dict]] = None) -> str:
    rows, missing = [], []
    for a in accounts:
        sub = " · ".join(x for x in (_e(a.get("owner") or ""), _e(a.get("detail") or "")) if x)
        rows.append([_two_line(html_link(a["name"], a.get("url")), sub), _money(a["value"])])
        if not a.get("url"):
            missing.append(a["name"])
    for c in credit_cards or []:
        rows.append([_two_line(html_link(c["name"], c.get("url")), "credit card"), _money(-float(c["balance"]))])
    for p in properties:
        name = p.get("name") or "Home"
        if p.get("mortgage_url") or p.get("mortgage_balance"):
            rows.append([_two_line(html_link(name + " mortgage", p.get("mortgage_url")), "owed"), _money(-float(p.get("mortgage_balance") or 0))])
        if p.get("url"):
            rows.append([_two_line(html_link(name + " value estimate", p.get("url")), "estimated value"), _money(p.get("value") or 0)])
    if not rows:
        return ""
    out = _table([("Account", False), ("Value", True)], rows)
    out += f"<div style='{NOTE}'>Tap an account to open its website.</div>"
    if missing:
        out += f"<div style='{NOTE}'>No link set for: " + ", ".join(_e(m) for m in missing) + ". Add a Login Link on one of their rows in the Sheet.</div>"
    return _card(out, "Your accounts")


def build_changes_html(previous_date: str, changes_df: Optional[pd.DataFrame], limit: int = 10, links: Optional[Dict[str, str]] = None) -> str:
    """Holdings whose units changed since the previous report."""
    if changes_df is None or changes_df.empty:
        return _card(f"<div style='color:{SUB}'>No changes in units held.</div>", f"Units changed since {_e(nice_date(previous_date))}")
    rows = []
    for _, r in changes_df.head(limit).iterrows():
        du = r["units_change"]
        rows.append([
            _two_line(f"<b>{_e(r['symbol'])}</b>", html_link(r['platform'], link_for(r['platform'], links or {})) + " · " + _e(r['owner'])),
            f"{r['units_prev']:,.4g}", f"{r['units']:,.4g}",
            f"<span style='color:{UP if du > 0 else DOWN}'>{du:+,.4g}</span>",
        ])
    more = f"<div style='{NOTE}'>…and {len(changes_df) - limit} more in the attached report.</div>" if len(changes_df) > limit else ""
    return _card(_table([("Holding", False), ("Then", True), ("Now", True), ("Change", True)], rows) + more,
                 f"Units changed since {_e(nice_date(previous_date))}")


def build_credit_cards_html(credit_cards: List[Dict], cards_carry_balance: bool) -> str:
    total = sum(float(c["balance"]) for c in credit_cards)
    rows = []
    for c in sorted(credit_cards, key=lambda c: -float(c["balance"])):
        apr = f"{c['apr'] * 100:.2f}%" if c.get("apr") is not None else ""
        row = [_two_line(html_link(c["name"], c.get("url")), _e(c.get("owner") or "")), _money(c["balance"]), apr]
        if cards_carry_balance:
            row.append(_money(c["monthly_interest"]) if c.get("monthly_interest") else "")
        rows.append(row)
    head = [("Card", False), ("Balance", True), ("APR", True)] + ([("Interest /mo", True)] if cards_carry_balance else [])
    foot = ["Total", _money(total), ""]
    if cards_carry_balance:
        interest = sum(float(c.get("monthly_interest") or 0) for c in credit_cards)
        foot.append(_money(interest) if interest else "")
        note = f"<div style='{NOTE}'>Interest is estimated as balance × APR ÷ 12 while balances carry over.</div>"
    else:
        note = f"<div style='{NOTE}'>Current statement balances, paid in full each month.</div>"
    return _card(_table(head, rows, foot) + note, "Credit cards")


def build_retirement_html(current_value: float, percent_increase: float, min_val: float, max_val: float,
                          retirement_year: Optional[Any], projection_note: str) -> str:
    rows = [
        ["Current value (investments + cash, excludes home)", _money(current_value)],
        ["1-year change", f"{percent_increase:+.2f}%"],
        ["Projected at retirement" + (f" ({_e(retirement_year)})" if retirement_year else ""), f"{_money(min_val)} – {_money(max_val)}"],
    ]
    lead = ""
    if retirement_year:
        lead = (f"<div style='margin:0 0 8px'>📈 On track for retirement in <b>{_e(retirement_year)}</b> with a projected "
                f"<b>{_money(min_val)}</b> to <b>{_money(max_val)}</b>, growing <b>{percent_increase:+.2f}%</b> over the last year.</div>")
    return _card(lead + _table([("", False), ("", True)], rows) + f"<div style='{NOTE}'>{_e(projection_note)}</div>", "Retirement projection")


def build_non_stock_html_table(non_stock_df: pd.DataFrame, links: Optional[Dict[str, str]] = None) -> str:
    """Cash and fixed-income accounts: account (type · owner), growth, value, projected."""
    total_value = non_stock_df["current_value"].sum() if not non_stock_df.empty else 0
    rows = []
    for _, row in non_stock_df.sort_values("current_value", ascending=False).iterrows():
        name = html_link(row.get('platform', ''), link_for(row.get('platform', ''), links or {}))
        sub = " · ".join(_e(x) for x in (row.get('type', ''), row.get('owner', '')) if x and str(x) != 'nan')
        growth = (float(row.get('rate_of_return', 1) or 1) - 1) * 100
        rows.append([_two_line(name, sub), f"{growth:.1f}%", _money(row.get('current_value', 0)), _money(row.get('projected_value', 0))])
    table = _table([("Account", False), ("Growth /yr", True), ("Value", True), ("At retirement", True)], rows,
                   ["Total", "", _money(total_value), ""])
    return _card(table + f"<div style='{NOTE}'>Entered by hand in the Sheet. Update before each report.</div>", "Cash &amp; fixed income")


def build_investments_html(holdings_df: Optional[pd.DataFrame]) -> str:
    if holdings_df is None or holdings_df.empty:
        return ""
    total = float(holdings_df["value"].sum())
    retirement = float(holdings_df[holdings_df["type"].astype(str).str.lower().isin(["ira", "roth-ira"])]["value"].sum())
    spendable = total - retirement
    split = _table([("", False), ("", True)], [
        ["Spendable now (non-retirement)", _money(spendable)],
        ["Retirement (IRA / Roth-IRA)", _money(retirement)],
    ], ["Stock portfolio", _money(total)])

    def group(key):
        return holdings_df.groupby(key)["value"].sum().to_dict()

    caption = "Today's units at each day's closing price over the past year."
    out = _card(split, "Investments")
    out += _card(_bars(group("symbol")), "By symbol")
    out += _card(_bars(group("type")) + "<div style='height:12px'></div>" + _chart("type_chart", "Value by type over time", caption), "By type")
    out += _card(_bars(group("platform")) + "<div style='height:12px'></div>" + _chart("platform_chart", "Value by platform over time", caption), "By platform")
    out += _card(_bars(group("owner")) + "<div style='height:12px'></div>" + _chart("owner_chart", "Value by owner over time", caption), "By owner")
    out += _card(_chart("portfolio_chart", "Each holding's price, indexed to 100",
                        "Each holding's price, indexed to 100 a year ago: above 100 means it went up."), "Price performance")
    return out


# ---------------------------------------------------------------------------
# Whole email
# ---------------------------------------------------------------------------

def build_html_summary(
    current_value: float,
    percent_increase: float,
    min_val: float,
    max_val: float,
    retirement_year: Optional[Any],
    projection_note: str,
    non_stock_df: Optional[pd.DataFrame] = None,
    holdings_df: Optional[pd.DataFrame] = None,
    net_worth: Optional[Dict[str, float]] = None,
    properties: Optional[List[Dict]] = None,
    previous_date: Optional[str] = None,
    previous_net_worth: Optional[Dict] = None,
    changes_df: Optional[pd.DataFrame] = None,
    interactive_filename: Optional[str] = None,
    links: Optional[Dict[str, str]] = None,
    credit_cards: Optional[List[Dict]] = None,
    accounts: Optional[List[Dict]] = None,
    metrics: Optional[Dict[str, Any]] = None,
    sheet_url: Optional[str] = None,
    net_worth_chart: bool = False,
) -> str:
    metrics = metrics or {}
    properties = properties or []
    credit_cards = credit_cards or []
    carry = bool(metrics.get("cards_carry_balance"))
    today = datetime.now().strftime("%b %-d, %Y")

    html = f"<div style='font-size:13px;color:{SUB};margin:4px 2px 10px'>Portfolio report · {today}</div>"
    html += build_highlights_html(metrics)
    if net_worth is not None:
        html += build_overview_html(net_worth, previous_date, previous_net_worth, today, carry, credit_cards)
    html += build_sheet_button_html(sheet_url, interactive_filename)
    html += build_report_box_html(interactive_filename)
    html += build_ratios_html(metrics)
    if net_worth_chart:
        html += _card(_chart("net_worth_chart", "Net worth over time", "Net worth at each report."), "Net worth over time")

    html += f"<div style='{LABEL}margin:22px 2px 10px'>Details</div>"
    if net_worth is not None:
        html += build_net_worth_html(net_worth, properties, previous_date, previous_net_worth, credit_cards, carry)
    if accounts is None:
        from links import build_accounts
        accounts = build_accounts(holdings_df, non_stock_df, None, links)
    html += build_accounts_html(accounts, properties, credit_cards)
    if previous_date is not None and changes_df is not None:
        html += build_changes_html(previous_date, changes_df, links=links)
    if credit_cards:
        html += build_credit_cards_html(credit_cards, carry)
    html += build_retirement_html(current_value, percent_increase, min_val, max_val, retirement_year, projection_note)
    if non_stock_df is not None and not non_stock_df.empty:
        html += build_non_stock_html_table(non_stock_df, links)
    html += build_investments_html(holdings_df)
    html += (f"<div style='margin:16px 2px;font-size:12px;color:{SUB}'>Generated {datetime.now().strftime('%Y-%m-%d')}"
             + (f" · Retirement year {_e(retirement_year)}" if retirement_year else "")
             + " · Projection assumes 6% annual growth or your 1-year return · Prices from Yahoo Finance</div>")
    if interactive_filename:
        html += (f"<div style='margin:4px 2px 16px;font-size:14px;color:{TEXT}'>⬇&nbsp; The full report, <b>{_e(interactive_filename)}</b>, "
                 "is attached below. Open it in your browser.</div>")
    return html


def build_email_summary(
    current_value: float,
    projected_value: float,
    type_bar_path: Optional[str],
    platform_bar_path: Optional[str],
    percent_increase: float,
    projected_value_1yr: float,
    non_stock_df: Optional[pd.DataFrame] = None,
    config: Optional[Dict] = None,
    **extra,
) -> str:
    """Build the email HTML. `extra` is passed through to build_html_summary."""
    min_val = min(projected_value, projected_value_1yr)
    max_val = max(projected_value, projected_value_1yr)
    retirement_year = (config or {}).get("retirement_year")
    projection_note = "The range uses both 6% annual growth and your 1-year return, compounded until retirement."
    html = build_html_summary(
        current_value=current_value,
        percent_increase=percent_increase,
        min_val=min_val,
        max_val=max_val,
        retirement_year=retirement_year,
        projection_note=projection_note,
        non_stock_df=non_stock_df,
        **extra,
    )
    return wrap_email_html(html)
