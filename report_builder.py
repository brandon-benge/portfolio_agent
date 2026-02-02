
"""
report_builder.py

Builds HTML and text summaries for the portfolio report, including tables and chart embedding. Used for both email and downloadable HTML output.
"""

import pandas as pd
from typing import Optional, Dict
from datetime import datetime
from logging_utils import log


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


def build_non_stock_html_table(non_stock_df: pd.DataFrame) -> str:
    """Build an HTML table for non-stock (fixed income) accounts."""
    total_value = non_stock_df["current_value"].sum() if not non_stock_df.empty else 0
    html = f"""
    <h2>Non-Stock (Fixed Income) Accounts (Constant Values, update per run):</h2>
    <div style='font-size:1.1em;color:#8f8;'>Total Value: ${total_value:,.2f}</div>
    <table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-family:monospace; background:#111; color:#ddd; border:1px solid #444;">
        <tr style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">
            <th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Platform</th><th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Type</th><th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Owner</th><th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Rate</th><th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Current Value</th><th style="background:#333; color:#fff; padding:8px 10px; border:1px solid #555;">Projected Value</th>
        </tr>
    """
    for _, row in non_stock_df.iterrows():
        html += f"<tr>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>{row.get('platform','')}</td>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>{row.get('type','')}</td>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>{row.get('owner','')}</td>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>{row.get('rate_of_return',0):.4f}</td>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>${row.get('current_value',0):,.2f}</td>"
        html += f"<td style='padding:8px 10px; border:1px solid #555; text-align:left;'>${row.get('projected_value',0):,.2f}</td>"
        html += f"</tr>"
    html += """
    </table>
    <div style="color:#aaa; margin-top:6px; font-style:italic;">NOTE: These values are not updated automatically. Please update before each run.</div>
    """
    return html


def build_html_summary(
    current_value: float,
    percent_increase: float,
    min_val: float,
    max_val: float,
    retirement_str: str,
    projection_note: str,
    non_stock_df: Optional[pd.DataFrame] = None,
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
    <div style="font-size:1.1em;font-weight:bold;color:#ccc;margin-bottom:1em;">
        📈 You're on track for retirement in <strong>{retirement_year_display or 'N/A'}</strong> with a projected value between <strong>${min_val:,.2f}</strong> and <strong>${max_val:,.2f}</strong>, growing <strong>{percent_increase:+.2f}%</strong> over the last year.
    </div>
    """

    html = summary_block + f"""
    <div style='width:100%;display:flex;flex-direction:row;justify-content:flex-start;align-items:flex-start;gap:32px;margin-bottom:2em;'>
        <div style='flex:0 0 320px;min-width:220px;max-width:320px;text-align:left;'>
            <img src=\"cid:symbol_pie\" alt=\"Portfolio by Symbol\" style=\"max-width:320px; width:100%; height:auto; margin-bottom:8px; display:block; margin-left:0; margin-right:auto;\"/>
            <div style=\"font-size: 0.9em; color: #555; margin-bottom: 0; text-align:left;\">Pie chart: Portfolio value by stock symbol</div>
        </div>
        <div style='flex:1 1 420px;min-width:320px;max-width:520px;text-align:center;display:flex;flex-direction:column;align-items:center;'>
            <img src='cid:portfolio_chart' style='max-width:420px;max-height:320px;border:2px solid #888;border-radius:10px;background:#fff; display:block;' alt='Portfolio Growth'>
            <div style="font-size: 0.9em; color: #555; margin-bottom: 0; text-align:center;">Portfolio Growth (Indexed to 100)</div>
        </div>
    </div>
    <h2>Portfolio Summary</h2>
    <ul>
        <li><b>Current Value:</b> ${current_value:,.2f}</li>
        <li><b>1-Year Change:</b> {percent_increase:+.2f}%</li>
        <li><b>Projected Retirement Value:</b> ${min_val:,.2f} to ${max_val:,.2f}{retirement_str}<br><span style='font-size:smaller;color:#666'>{projection_note}</span></li>
    </ul>
    """

    # Append non-stock accounts section if available
    if non_stock_df is not None and not non_stock_df.empty:
        html += build_non_stock_html_table(non_stock_df)

    # Calculate and display stock portfolio value summary (current value in dollars)
    stock_portfolio_value = None
    etf_value = 0
    ira_value = 0
    try:
        import pandas as pd
        import yaml
        import os
        config_path = "params.yaml"
        if os.path.exists(config_path):
            with open(config_path) as f:
                config = yaml.safe_load(f)
            stock_csv = config.get("stock_portfolio_csv", "csv/stock-portfolio.csv")
            if os.path.exists(stock_csv):
                stock_df = pd.read_csv(stock_csv)
                if not stock_df.empty and "symbol" in stock_df.columns and "units" in stock_df.columns and "type" in stock_df.columns:
                    import yfinance as yf
                    for idx, row in stock_df.iterrows():
                        symbol = row["symbol"]
                        units = row["units"]
                        type_ = str(row["type"]).strip().lower()
                        try:
                            ticker = yf.Ticker(symbol)
                            price = ticker.history(period="1d")["Close"][-1]
                            value = units * price
                            if type_ == "etf":
                                etf_value += value
                            elif type_ in ["ira", "roth-ira"]:
                                ira_value += value
                            else:
                                etf_value += value  # Default to spendable if not IRA
                        except Exception:
                            pass
                    stock_portfolio_value = etf_value + ira_value
    except Exception:
        pass

    # Append additional investments section
    html += """
    <h2>Additional Investments:</h2>
    """
    if stock_portfolio_value is not None and stock_portfolio_value > 0:
        html += (
            f"<div style='font-size:1.1em;color:#8cf;'>"
            f"Stock Portfolio Total Current Value: ${stock_portfolio_value:,.2f} &nbsp;|&nbsp; "
            f"Spendable Now (ETF): ${etf_value:,.2f} &nbsp;|&nbsp; "
            f"Retirement (IRA/Roth-IRA): ${ira_value:,.2f}"
            f"</div>"
        )
    html += """
    <table style='width:100%;border-collapse:separate;border-spacing:32px 0;'>
        <tr>
            <td style='vertical-align:top;text-align:left;'>
                <img src='cid:type_chart' style='max-width:420px;max-height:260px;border:2px solid #888;border-radius:10px;background:#fff; display:block; margin-left:0;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;text-align:left;'>By Type (Line)</div>
            </td>
            <td style='vertical-align:top;text-align:center;'>
                <img src='cid:type_bar' style='max-width:320px;max-height:220px;border:2px solid #888;border-radius:10px;background:#fff;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;'>By Type (Bar)</div>
            </td>
        </tr>
        <tr>
            <td style='vertical-align:top;text-align:left;'>
                <img src='cid:platform_chart' style='max-width:420px;max-height:260px;border:2px solid #888;border-radius:10px;background:#fff; display:block; margin-left:0;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;text-align:left;'>By Platform (Line)</div>
            </td>
            <td style='vertical-align:top;text-align:center;'>
                <img src='cid:platform_bar' style='max-width:320px;max-height:220px;border:2px solid #888;border-radius:10px;background:#fff;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;'>By Platform (Bar)</div>
            </td>
        </tr>
        <tr>
            <td style='vertical-align:top;text-align:left;'>
                <img src='cid:owner_chart' style='max-width:420px;max-height:260px;border:2px solid #888;border-radius:10px;background:#fff; display:block; margin-left:0;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;text-align:left;'>By Owner (Line)</div>
            </td>
            <td style='vertical-align:top;text-align:center;'>
                <img src='cid:owner_bar' style='max-width:320px;max-height:220px;border:2px solid #888;border-radius:10px;background:#fff;'>
                <div style='font-size:1em;color:#222;margin-top:0.5em;'>By Owner (Bar)</div>
            </td>
        </tr>
    </table>
    """

    # Append a metadata/footer section. This includes the date the report was generated,
    # the retirement year (if available), and the growth assumption used in projections.
    today_str = datetime.now().strftime("%Y-%m-%d")
    footer = "<div style='margin-top:1.5em;font-size:0.8em;color:#888;'>Generated on: " + today_str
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
    config: Optional[Dict] = None
) -> str:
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
        non_stock_df=non_stock_df
    )

    # The original code replaced some HTML lines to add the projection note inline.
    # This is now handled directly in build_html_summary for clarity.

    return html
