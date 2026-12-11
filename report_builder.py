
"""
report_builder.py

Builds HTML and text summaries for the portfolio report, including tables and chart embedding. Used for both email and downloadable HTML output.
"""

import pandas as pd
from typing import Optional, Dict, List
from datetime import datetime
from logging_utils import log
from links import html_link, link_for


def build_non_stock_text_table(non_stock_df: pd.DataFrame) -> str:
    """Build a plain text table for non-stock (fixed income) accounts."""
    headers = ["Platform", "Type", "Owner", "Rate", "Current Value", "Projected Value"]
    col_widths = [18, 14, 20, 7, 16, 18]

    def border_row(char: str = '+') -> str:
        return char + char.join('-' * w for w in col_widths) + char + '\n'

    header_row = '|' + '|'.join(f"{h:^{w}}" for h, w in zip(headers, col_widths)) + '|' + '\n'
    data_rows = ''
    for _, row in non_stock_df.iterrows():
        data_rows += (
            '|' + f"{str(row.get('platform','')):<{col_widths[0]}}"
            + '|' + f"{str(row.get('type','')):<{col_widths[1]}}"
            + '|' + f"{str(row.get('owner','')):<{col_widths[2]}}"
            + '|' + f"{row.get('rate_of_return',0):>{col_widths[3]}.4f}"
            + '|' + f"${row.get('current_value',0):>{col_widths[4]-1},.2f}"
            + '|' + f"${row.get('projected_value',0):>{col_widths[5]-1},.2f}" + '|' + '\n'
        )
    total_value = non_stock_df["current_value"].sum() if not non_stock_df.empty else 0
    return (
        "\n\nNon-Stock (Fixed Income) Accounts (Constant Values, update per run):\n"
        + f"Total Value: ${total_value:,.2f}\n"
        + border_row()
        + header_row
        + border_row()
        + data_rows
        + border_row()
        + "\nNOTE: These values are not updated automatically. Please update before each run.\n"
    )


def build_non_stock_html_table(non_stock_df: pd.DataFrame, links: Optional[Dict[str, str]] = None) -> str:
    """Cash and fixed-income accounts: account (type · owner), growth, value, projected."""
    total_value = non_stock_df["current_value"].sum() if not non_stock_df.empty else 0
    rows = ""
    for _, row in non_stock_df.iterrows():
        name = html_link(row.get('platform', ''), link_for(row.get('platform', ''), links or {}))
        sub = " · ".join(str(x) for x in (row.get('type', ''), row.get('owner', '')) if x and str(x) != 'nan')
        growth = (float(row.get('rate_of_return', 1) or 1) - 1) * 100
        rows += (
            f"<tr><td style='{TD}'>{_cell_with_sub(name, sub)}</td>"
            f"<td style='{TD_NUM}'>{growth:.1f}%</td>"
            f"<td style='{TD_NUM}'>${row.get('current_value', 0):,.0f}</td>"
            f"<td style='{TD_NUM}'>${row.get('projected_value', 0):,.0f}</td></tr>"
        )
    rows += (f"<tr><td style='{TD}'><b>Total</b></td><td style='{TD_NUM}'></td>"
             f"<td style='{TD_NUM}'><b>${total_value:,.0f}</b></td><td style='{TD_NUM}'></td></tr>")
    html = f"""
    <h2>Cash &amp; Fixed Income</h2>
    <table cellpadding="6" cellspacing="0" style="{TABLE}">
        <tr><th style='{TH}'>Account</th><th style='{TH_NUM}'>Growth /yr</th><th style='{TH_NUM}'>Value</th><th style='{TH_NUM}'>At retirement</th></tr>
        {rows}
    </table>
    <div style="{NOTE}">Entered by hand in the Sheet (or CSV). Update before each run.</div>
    """
    return html


# Email styles. Tables are full width with few columns and a system font so
# they fit a phone screen; secondary details go on a small second line (SUB).
TH = "background:#333; color:#fff; padding:6px 8px; border:1px solid #555; text-align:left; font-weight:600;"
TH_NUM = TH.replace("text-align:left", "text-align:right")
TD = "padding:6px 8px; border:1px solid #555; text-align:left; vertical-align:top;"
TD_NUM = "padding:6px 8px; border:1px solid #555; text-align:right; vertical-align:top; white-space:nowrap;"
TABLE = ("border-collapse:collapse; width:100%; max-width:640px; font-size:14px; line-height:1.35; "
         "font-variant-numeric:tabular-nums; background:#111; color:#ddd; border:1px solid #444;")
SUB = "color:#999; font-size:12px;"
NOTE = "color:#888; font-size:13px; margin-top:6px;"
IMG = "display:block; width:100%; max-width:600px; height:auto; border:1px solid #ccc; border-radius:8px; background:#fff;"
CAPTION = "color:#888; font-size:13px; margin:4px 0 16px;"


def _cell_with_sub(main: str, sub: str) -> str:
    """Main text with a smaller grey line underneath (e.g. account, then type · owner)."""
    return f"{main}<div style='{SUB}'>{sub}</div>" if sub else main


def _chart(cid: str, caption: str) -> str:
    return f"<img src='cid:{cid}' alt='{caption}' style='{IMG}'><div style='{CAPTION}'>{caption}</div>"


def wrap_email_html(body: str) -> str:
    """Full HTML document around the email body: a viewport tag and a single
    column at most 640px wide, so phones show it at a readable size."""
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'></head>"
        "<body style='margin:0; padding:0;'>"
        "<div style='max-width:640px; margin:0 auto; padding:12px; "
        "font-family:-apple-system, BlinkMacSystemFont, \"Segoe UI\", Roboto, Helvetica, Arial, sans-serif; "
        "font-size:15px; line-height:1.45;'>"
        + body +
        "</div></body></html>"
    )


def _signed_money(v: float) -> str:
    color = "#2ea043" if v > 0 else "#e5534b" if v < 0 else "#888"
    sign = "+" if v > 0 else "-" if v < 0 else ""
    return f"<span style='color:{color}'>{sign}${abs(v):,.0f}</span>"


def build_net_worth_html(
    net_worth: Dict[str, float],
    properties: List[Dict],
    previous_date: Optional[str],
    previous_net_worth: Optional[Dict],
    interactive_filename: Optional[str],
    credit_cards: Optional[List[Dict]] = None,
) -> str:
    """Net-worth headline and breakdown table for the top of the email."""
    credit_cards = credit_cards or []
    prev = previous_net_worth or {}
    has_prev = previous_date is not None and bool(prev)
    headline = f"<h2 style='margin-bottom:0.2em;'>Net Worth: ${net_worth['net_worth']:,.0f}</h2>"
    if has_prev:
        headline += (
            f"<div style='color:#888;margin-bottom:0.8em;'>"
            f"{_signed_money(net_worth['net_worth'] - float(prev.get('net_worth', 0)))} since the last report ({previous_date})</div>"
        )
    rows = [
        ("Investments", "investments", 1),
        ("Cash &amp; fixed income", "stable_value", 1),
        ("Home value" + (f" ({len(properties)} properties)" if len(properties) > 1 else ""), "home_value", 1),
        ("Mortgage", "mortgage_balance", -1),
        ("Credit card debt", "credit_card_debt", -1),
    ]
    change_th = f"<th style='{TH_NUM}'>Change</th>" if has_prev else ""
    if len(properties) == 1:
        p = properties[0]
        rows = [
            (html_link(label, p.get("url")) if key == "home_value" else html_link(label, p.get("mortgage_url")) if key == "mortgage_balance" else label, key, sign)
            for label, key, sign in rows
        ]
    body = ""
    for label, key, sign in rows:
        value = net_worth.get(key, 0.0)
        if key in ("home_value", "mortgage_balance") and not properties:
            continue
        if key == "credit_card_debt" and not credit_cards and not float(prev.get(key, 0) or 0):
            continue
        shown = f"-${value:,.0f}" if sign < 0 and value else f"${value:,.0f}"
        change_td = ""
        if has_prev:
            change_td = f"<td style='{TD_NUM}'>{_signed_money(sign * (value - float(prev.get(key, 0))))}</td>"
        body += f"<tr><td style='{TD}'>{label}</td><td style='{TD_NUM}'>{shown}</td>{change_td}</tr>"
    total_change = f"<td style='{TD_NUM}'><b>{_signed_money(net_worth['net_worth'] - float(prev.get('net_worth', 0)))}</b></td>" if has_prev else ""
    body += f"<tr><td style='{TD}'><b>Net worth</b></td><td style='{TD_NUM}'><b>${net_worth['net_worth']:,.0f}</b></td>{total_change}</tr>"
    html = headline + f"""
    <table cellpadding="6" cellspacing="0" style="{TABLE}">
        <tr><th style='{TH}'></th><th style='{TH_NUM}'>Value</th>{change_th}</tr>
        {body}
    </table>
    """
    if properties:
        equity = net_worth.get("home_equity", 0.0)
        ltv = net_worth["mortgage_balance"] / net_worth["home_value"] * 100 if net_worth.get("home_value") else 0
        html += f"<div style='{NOTE}'>Home equity: ${equity:,.0f} (loan-to-value {ltv:.0f}%). Home value and mortgage are as entered (Google Sheet or params.yaml).</div>"
    if credit_cards:
        html += build_credit_cards_html(credit_cards)
    if interactive_filename:
        html += (
            "<div style='margin:1em 0 1.5em;padding:10px 12px;border:1px solid #557;border-radius:8px;background:#1a1d2b;color:#dde;font-size:14px;'>"
            f"&#128269; <b>Want to dig deeper?</b> Open the attached <b>{interactive_filename}</b> in a web browser "
            "(on a phone: open the attachment, tap Share, then open it in Safari or Chrome). "
            "You can filter by owner, account, type or symbol, tap or hover on the charts for exact values, "
            "sort the tables, and see how net worth and units have changed between reports."
            "</div>"
        )
    return html


def build_credit_cards_html(credit_cards: List[Dict]) -> str:
    """Small table of credit card balances, APRs and estimated monthly interest."""
    total = sum(c["balance"] for c in credit_cards)
    interest = sum(c["monthly_interest"] or 0 for c in credit_cards)
    rows = ""
    for c in sorted(credit_cards, key=lambda c: -c["balance"]):
        apr = f"{c['apr'] * 100:.2f}%" if c.get("apr") is not None else ""
        mi = f"${c['monthly_interest']:,.0f}" if c.get("monthly_interest") else ""
        rows += (
            f"<tr><td style='{TD}'>{_cell_with_sub(html_link(c['name'], c.get('url')), html_link(c.get('owner') or '', None))}</td>"
            f"<td style='{TD_NUM}'>${c['balance']:,.0f}</td><td style='{TD_NUM}'>{apr}</td><td style='{TD_NUM}'>{mi}</td></tr>"
        )
    rows += (
        f"<tr><td style='{TD}'><b>Total</b></td><td style='{TD_NUM}'><b>${total:,.0f}</b></td>"
        f"<td style='{TD_NUM}'></td><td style='{TD_NUM}'><b>{f'${interest:,.0f}' if interest else ''}</b></td></tr>"
    )
    note = ""
    if interest:
        note = (f"<div style='{NOTE}'>Estimated interest if these balances carry over: about ${interest:,.0f} a month "
                "(balance × APR ÷ 12). Balances paid in full each month don't accrue interest.</div>")
    return f"""
    <h3 style='margin-bottom:0.3em;'>Credit Cards</h3>
    <table cellpadding="6" cellspacing="0" style="{TABLE}">
        <tr><th style='{TH}'>Card</th><th style='{TH_NUM}'>Balance</th><th style='{TH_NUM}'>APR</th><th style='{TH_NUM}'>Interest /mo</th></tr>
        {rows}
    </table>{note}
    """


def build_accounts_html(
    accounts: List[Dict],
    properties: List[Dict],
    credit_cards: Optional[List[Dict]] = None,
) -> str:
    """Every account (provider + type + owner) with its value and a link, for quick access."""
    import html as _html
    rows, missing = "", []
    for a in accounts:
        sub = " · ".join(x for x in (_html.escape(a.get("owner") or ""), _html.escape(a.get("detail") or "")) if x)
        rows += (f"<tr><td style='{TD}'>{_cell_with_sub(html_link(a['name'], a.get('url')), sub)}</td>"
                 f"<td style='{TD_NUM}'>${a['value']:,.0f}</td></tr>")
        if not a.get("url"):
            missing.append(a["name"])
    for c in credit_cards or []:
        rows += (f"<tr><td style='{TD}'>{_cell_with_sub(html_link(c['name'], c.get('url')), 'credit card')}</td>"
                 f"<td style='{TD_NUM}'>-${c['balance']:,.0f}</td></tr>")
    for p in properties:
        name = p.get("name") or "Home"
        if p.get("mortgage_url") or p.get("mortgage_balance"):
            rows += (f"<tr><td style='{TD}'>{_cell_with_sub(html_link(name + ' mortgage', p.get('mortgage_url')), 'owed')}</td>"
                     f"<td style='{TD_NUM}'>-${float(p.get('mortgage_balance') or 0):,.0f}</td></tr>")
        if p.get("url"):
            rows += (f"<tr><td style='{TD}'>{_cell_with_sub(html_link(name + ' value estimate', p.get('url')), 'estimated value')}</td>"
                     f"<td style='{TD_NUM}'>${float(p.get('value') or 0):,.0f}</td></tr>")
    if not rows:
        return ""
    out = (f"<h2>Your Accounts</h2><table cellpadding='6' cellspacing='0' style='{TABLE}'>"
           f"<tr><th style='{TH}'>Account</th><th style='{TH_NUM}'>Value</th></tr>{rows}</table>")
    if missing:
        out += (f"<div style='{NOTE}'>No link set for: " + ", ".join(_html.escape(m) for m in missing)
                + ". Add a Link on one of their rows in the Sheet.</div>")
    return out


def build_changes_html(previous_date: str, changes_df: Optional[pd.DataFrame], limit: int = 10, links: Optional[Dict[str, str]] = None) -> str:
    """List holdings whose units changed since the previous snapshot."""
    html = f"<h2>Units Changed Since {previous_date}</h2>"
    if changes_df is None or changes_df.empty:
        return html + f"<div style='{NOTE}'>No changes in units held.</div>"
    rows = ""
    for _, r in changes_df.head(limit).iterrows():
        du = r["units_change"]
        color = "#6d6" if du > 0 else "#f77"
        rows += (
            f"<tr><td style='{TD}'>{_cell_with_sub('<b>' + html_link(r['symbol'], None) + '</b>', html_link(r['platform'], link_for(r['platform'], links or {})) + ' · ' + html_link(r['owner'], None))}</td>"
            f"<td style='{TD_NUM}'>{r['units_prev']:,.4g}</td><td style='{TD_NUM}'>{r['units']:,.4g}</td>"
            f"<td style='{TD_NUM}'><span style='color:{color}'>{du:+,.4g}</span></td></tr>"
        )
    more = ""
    if len(changes_df) > limit:
        more = f"<div style='{NOTE}'>…and {len(changes_df) - limit} more in the attached report.</div>"
    return html + f"""
    <table cellpadding="6" cellspacing="0" style="{TABLE}">
        <tr><th style='{TH}'>Holding</th><th style='{TH_NUM}'>Then</th><th style='{TH_NUM}'>Now</th><th style='{TH_NUM}'>Change</th></tr>
        {rows}
    </table>{more}
    """


def build_html_summary(
    current_value: float,
    percent_increase: float,
    min_val: float,
    max_val: float,
    retirement_str: str,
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
) -> str:
    """Build the HTML summary for the email report.

    Includes an executive summary at the top, a portfolio summary section,
    optional non-stock account table, additional charts, and a footer with
    metadata about the report.
    """
    # Build an executive summary at the top of the report. Extract the retirement year from
    # the provided retirement string if present. This displays a high‑level overview of key
    # metrics like the projected retirement range and growth over the past year.
    retirement_year_display = ""
    if retirement_str:
        parts = retirement_str.split(":")
        if len(parts) > 1:
            retirement_year_display = parts[-1].strip()
    summary_block = f"""
    <div style="font-size:1.05em;font-weight:bold;margin:1em 0;">
        📈 You're on track for retirement in <strong>{retirement_year_display or 'N/A'}</strong> with a projected value between <strong>${min_val:,.2f}</strong> and <strong>${max_val:,.2f}</strong>, growing <strong>{percent_increase:+.2f}%</strong> over the last year.
    </div>
    """

    html = ""
    if net_worth is not None:
        html += build_net_worth_html(net_worth, properties or [], previous_date, previous_net_worth, interactive_filename, credit_cards)
    if accounts is None:
        from links import build_accounts
        accounts = build_accounts(holdings_df, non_stock_df, None, links)
    html += build_accounts_html(accounts, properties or [], credit_cards)
    if previous_date is not None and changes_df is not None:
        html += build_changes_html(previous_date, changes_df, links=links)
    html += summary_block + f"""
    <h2>Charts</h2>
    """ + _chart("symbol_pie", "Portfolio value by symbol") + _chart("portfolio_chart", "Portfolio growth (indexed to 100)") + f"""
    <h2>Retirement Portfolio Summary</h2>
    <ul>
        <li><b>Current Value (investments + cash, excludes home):</b> ${current_value:,.2f}</li>
        <li><b>1-Year Change:</b> {percent_increase:+.2f}%</li>
        <li><b>Projected Retirement Value:</b> ${min_val:,.2f} to ${max_val:,.2f}{retirement_str}<br><span style='font-size:smaller;color:#888'>{projection_note}</span></li>
    </ul>
    """

    # Append non-stock accounts section if available
    if non_stock_df is not None and not non_stock_df.empty:
        html += build_non_stock_html_table(non_stock_df, links)

    # Split the stock portfolio into spendable (taxable) vs retirement accounts,
    # using the values already computed in main.py (no second price lookup).
    stock_portfolio_value = None
    etf_value = 0
    ira_value = 0
    if holdings_df is not None and not holdings_df.empty:
        for _, row in holdings_df.iterrows():
            type_ = str(row["type"]).strip().lower()
            if type_ in ["ira", "roth-ira"]:
                ira_value += row["value"]
            else:
                etf_value += row["value"]
        stock_portfolio_value = etf_value + ira_value

    # Append additional investments section
    html += """
    <h2>Investments by Type, Platform and Owner</h2>
    """
    if stock_portfolio_value is not None and stock_portfolio_value > 0:
        html += (
            f"<div style='margin-bottom:12px;'>"
            f"Stock portfolio: <b>${stock_portfolio_value:,.0f}</b><br>"
            f"Spendable now (non-retirement): <b>${etf_value:,.0f}</b><br>"
            f"Retirement (IRA/Roth-IRA): <b>${ira_value:,.0f}</b>"
            f"</div>"
        )
    html += """
    """ + "".join(_chart(cid, cap) for cid, cap in [
        ("type_chart", "By type over time"), ("type_bar", "By type today"),
        ("platform_chart", "By platform over time"), ("platform_bar", "By platform today"),
        ("owner_chart", "By owner over time"), ("owner_bar", "By owner today"),
    ]) + """
    """

    # Append a metadata/footer section. This includes the date the report was generated,
    # the retirement year (if available), and the growth assumption used in projections.
    today_str = datetime.now().strftime("%Y-%m-%d")
    footer = "<div style='margin-top:1.5em;font-size:12px;color:#888;'>Generated on: " + today_str
    if retirement_year_display:
        footer += " | Retirement Year: " + retirement_year_display
    footer += " | Growth assumption: 6% annual growth</div>"
    html += footer

    return html


def build_email_summary(
    current_value: float,
    projected_value: float,
    type_bar_path: str,
    platform_bar_path: str,
    percent_increase: float,
    projected_value_1yr: float,
    non_stock_df: Optional[pd.DataFrame] = None,
    config: Optional[Dict] = None,
    **extra,
) -> str:
    """Build the email HTML. `extra` is passed through to build_html_summary
    (holdings_df, net_worth, properties, previous_date, previous_net_worth,
    changes_df, interactive_filename, links, credit_cards)."""
    min_val = min(projected_value, projected_value_1yr)
    max_val = max(projected_value, projected_value_1yr)
    retirement_year = None
    retirement_str = ""
    if config is not None:
        retirement_year = config.get('retirement_year')
        if retirement_year:
            retirement_str = f"\n    - Expected Year of Retirement: {retirement_year}"
    projection_note = "This projection shows a range using both 6% annual growth and your 1-year return, compounded until retirement."

    non_stock_block = ""
    if non_stock_df is not None and not non_stock_df.empty:
        non_stock_block = build_non_stock_text_table(non_stock_df)

    html = build_html_summary(
        current_value=current_value,
        percent_increase=percent_increase,
        min_val=min_val,
        max_val=max_val,
        retirement_str=retirement_str,
        projection_note=projection_note,
        non_stock_df=non_stock_df,
        **extra,
    )

    return wrap_email_html(html)
