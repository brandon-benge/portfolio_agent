"""
main.py

Entry point for the Portfolio Agent workflow. Loads configuration, processes portfolio data, generates charts, builds the report, and sends email or creates a downloadable HTML report.
"""

from data_fetcher import fetch_price_history, fetch_quote_types
from retirement_calculator import project_retirement_value
from chart_generator import generate_growth_chart, generate_type_chart, generate_platform_chart, generate_owner_chart, generate_net_worth_chart
from metrics import compute_metrics
from report_builder import build_email_summary
from email_utils import send_email
from logging_utils import log
from net_worth import load_real_estate, load_credit_cards, build_net_worth
from links import load_platform_links, account_links, build_accounts
from history import record_snapshot, previous_snapshot, unit_changes, load_history
from interactive_report import build_report_data, render_interactive_report
from datetime import date
import pandas as pd
import yaml
import sys
import os

def validate_config(config: dict) -> bool:
    """
    Validate required keys and types in the config dict.
    Returns True if valid, False otherwise.
    """
    required_keys = [
        "logging_level", "email", "retirement_year", "use_gmail_smtp",
        "gmail_email", "gmail_keychain_user", "gmail_keychain_service"
    ]
    for key in required_keys:
        if key not in config or config[key] in (None, ""):
            log(f"Missing or empty config key: {key}", "ERROR")
            return False
    if not isinstance(config["retirement_year"], int):
        log("retirement_year must be an integer", "ERROR")
        return False
    if not isinstance(config["email"], (list, str)):
        log("email must be a list or string", "ERROR")
        return False
    return True

def validate_csv_columns(file_path: str, required_columns: list[str]) -> bool:
    """
    Validate that a CSV file contains all required columns.
    Returns True if valid, False otherwise.
    """
    try:
        df = pd.read_csv(file_path, nrows=1)
    except Exception as e:
        log(f"Could not read {file_path}: {e}", "ERROR")
        return False
    for col in required_columns:
        if col not in df.columns:
            log(f"Missing column '{col}' in {file_path}", "ERROR")
            return False
    return True


def load_config(config_path: str = "params.yaml") -> dict:
    if not os.path.isfile(config_path):
        log(f"Config file not found: {config_path}", "ERROR")
        exit(1)
    with open(config_path) as f:
        config = yaml.safe_load(f)
    # Set default CSV paths if not present
    if "stock_portfolio_csv" not in config:
        config["stock_portfolio_csv"] = "csv/stock-portfolio.csv"
    if "stable_value_accounts_csv" not in config:
        config["stable_value_accounts_csv"] = "csv/stable-value-accounts.csv"
    if not validate_config(config):
        log("Invalid configuration. Exiting.", "ERROR")
        exit(1)
    return config

def load_inputs() -> dict:
    """
    Load holdings, cash accounts, real estate and provider links.
    Source: the Google Sheet if `google_sheet` is set, else the CSV files and params.yaml.
    Returns {"stocks": DataFrame, "stable": DataFrame | None, "source": str}; real estate
    and links from the Sheet are placed in config (overriding params.yaml).
    """
    if config.get("google_sheet"):
        from sheet_inputs import read_google_sheet, WorkbookError
        try:
            data = read_google_sheet(config["google_sheet"], config.get("google_service_account_file"))
        except WorkbookError as e:
            log(str(e), "ERROR")
            exit(1)
        if data["real_estate"]:
            config["real_estate"] = data["real_estate"]
        if data["platform_links"]:
            config["platform_links"] = data["platform_links"]
        if data.get("credit_cards") is not None:
            config["credit_cards"] = data["credit_cards"]
        return {"stocks": data["stocks"], "stable": data["stable"], "source": "the Google Sheet"}

    validate_csv_inputs()
    stocks = pd.read_csv(config["stock_portfolio_csv"])
    log(f"Loaded {config['stock_portfolio_csv']}", "INFO")
    try:
        stable = pd.read_csv(config["stable_value_accounts_csv"])
        log(f"Loaded {config['stable_value_accounts_csv']}", "INFO")
    except FileNotFoundError as e:
        log(f"{config['stable_value_accounts_csv']} not found: {e}", "WARNING")
        stable = None
    return {"stocks": stocks, "stable": stable, "source": config["stable_value_accounts_csv"]}


def validate_csv_inputs():
    if not validate_csv_columns(config["stock_portfolio_csv"], ["symbol", "platform", "units", "type", "owner"]):
        log(f"Invalid or missing columns in {config['stock_portfolio_csv']}. Exiting.", "ERROR")
        exit(1)
    if not validate_csv_columns(config["stable_value_accounts_csv"], ["platform", "rate_of_return", "current_value", "type", "owner"]):
        log(f"Invalid or missing columns in {config['stable_value_accounts_csv']}. Exiting.", "ERROR")
        exit(1)

# Accept config path as first argument, else default
if len(sys.argv) > 1:
    config_path = sys.argv[1]
else:
    config_path = "params.yaml"
config = load_config(config_path)

def main() -> None:
    """
    Orchestrates the portfolio reporting workflow:
    - Loads config and portfolio data
    - Aggregates holdings
    - Fetches price history
    - Generates charts
    - Builds HTML/email summary
    - Sends email or creates HTML download
    """
    log("Starting main workflow", "DEBUG")
    inputs = load_inputs()
    df = inputs["stocks"]
    # Aggregate units for each unique combination
    df = df.groupby(["symbol", "platform", "type", "owner"], as_index=False)["units"].sum()
    tickers = df["symbol"].unique().tolist()
    log(f"Tickers found: {tickers}", "DEBUG")
    # Use full key for holdings
    holdings = df.set_index(["symbol", "platform", "type", "owner"])["units"].to_dict()
    price_data = fetch_price_history(tickers)
    log("Fetched price history", "INFO")
    missing = [t for t in tickers if t not in price_data or price_data[t].dropna().empty]
    for t in missing:
        log(f"No price data for {t}; it is left out of all totals.", "WARNING")
    holdings_df = df[~df["symbol"].isin(missing)].copy()
    holdings_df["price"] = holdings_df["symbol"].map(lambda s: float(price_data[s].dropna().iloc[-1]))
    holdings_df["value"] = holdings_df["price"] * holdings_df["units"]
    holdings_df["change_1y_pct"] = holdings_df["symbol"].map(
        lambda s: float(100 * (price_data[s].dropna().iloc[-1] / price_data[s].dropna().iloc[0] - 1))
    )
    chart_path = generate_growth_chart(price_data)
    type_chart_path = generate_type_chart(price_data, df)
    platform_chart_path = generate_platform_chart(price_data, df)
    owner_line_path = generate_owner_chart(price_data, df)
    log("Generated charts", "INFO")
    # Calculate 1-year percent increase
    # Calculate start_value and current_value using full key
    start_value = sum(prices.iloc[0] * units for (symbol, platform, type_, owner), units in holdings.items() if symbol in price_data for prices in [price_data[symbol]])
    current_value, projected_value = project_retirement_value(price_data, holdings, config["retirement_year"])
    if start_value > 0:
        percent_increase = 100 * (current_value - start_value) / start_value
        # Calculate annualized return (CAGR) from 1-year change
        cagr_1yr = (current_value / start_value) ** (1/1) - 1
    else:
        percent_increase = 0.0
        cagr_1yr = 0.06
    years_left = config["retirement_year"] - pd.Timestamp.today().year
    projected_value_1yr = current_value * ((1 + cagr_1yr) ** years_left)
    try:
        non_stock_df = inputs["stable"]
        if non_stock_df is None:
            raise FileNotFoundError("no cash & fixed income accounts")
        non_stock_df = non_stock_df.dropna(subset=["current_value", "rate_of_return"])
        non_stock_df["current_value"] = pd.to_numeric(non_stock_df["current_value"], errors="coerce").fillna(0)
        non_stock_df["rate_of_return"] = pd.to_numeric(non_stock_df["rate_of_return"], errors="coerce").fillna(1)
        non_stock_current = non_stock_df["current_value"].sum()
        non_stock_df["projected_value"] = non_stock_df["current_value"] * (non_stock_df["rate_of_return"] ** years_left)
        non_stock_projected = non_stock_df["projected_value"].sum()
    except FileNotFoundError as e:
        log(f"No cash & fixed income accounts loaded: {e}", "WARNING")
        non_stock_df = None
        non_stock_current = 0
        non_stock_projected = 0
    except Exception as e:
        log(f"Error processing cash & fixed income accounts from {inputs['source']}: {e}", "ERROR")
        non_stock_df = None
        non_stock_current = 0
        non_stock_projected = 0

    total_current_value = current_value + non_stock_current
    total_projected_value = projected_value + non_stock_projected
    log(f"Total current value: {total_current_value}", "INFO")
    log(f"Total projected value: {total_projected_value}", "INFO")

    # Net worth: investments + cash/fixed income + home value - mortgage
    properties = load_real_estate(config)
    platform_links = load_platform_links(config)
    accounts = build_accounts(holdings_df, non_stock_df, account_links(inputs["stocks"], inputs["stable"]), platform_links)
    credit_cards = load_credit_cards(config)
    net_worth = build_net_worth(current_value, non_stock_current, properties, credit_cards)
    log(f"Net worth: {net_worth['net_worth']:,.2f}", "INFO")

    # History: compare with the last recorded run, then record today's snapshot
    today_str = date.today().isoformat()
    history_dir = config.get("history_dir", "history")
    prev_date, prev_holdings, prev_net_worth = previous_snapshot(history_dir, today_str)
    # Backfilled snapshots have totals but no per-holding units; don't compare against those.
    changes_df = unit_changes(holdings_df, prev_holdings) if prev_date and not prev_holdings.empty else None
    if config.get("record_history", True):
        record_snapshot(history_dir, holdings_df, net_worth, today_str)
    holdings_history, net_worth_history = load_history(history_dir)
    net_worth_chart_path = generate_net_worth_chart(net_worth_history)

    # Big-picture ratios and highlights (shared by the email and the report)
    quote_types = fetch_quote_types(holdings_df["symbol"].unique().tolist(), os.path.join(history_dir, "quote_types.json"))
    cards_carry_balance = bool(config.get("credit_cards_carry_balance", False))
    metrics = compute_metrics(
        holdings_df, non_stock_df, net_worth, credit_cards, properties,
        prev_net_worth, prev_date, quote_types, cards_carry_balance,
    )
    sheet_url = config.get("google_sheet") if str(config.get("google_sheet", "")).startswith("https://") else None

    # Interactive report (attached to the email; opened in a browser)
    interactive_path = None
    # The name readers see on the attachment, e.g. "Portfolio report - Dec 11, 2026.html".
    attachment_name = None
    if config.get("interactive_report", True):
        output_dir = config.get("report_output_dir", "output")
        interactive_path = os.path.join(output_dir, f"portfolio_report_{today_str}.html")
        today = date.today()
        attachment_name = f"Portfolio report - {today.strftime('%b')} {today.day}, {today.year}.html"
        report_data = build_report_data(
            report_date=today_str,
            retirement_year=config.get("retirement_year"),
            holdings_df=holdings_df,
            price_data=price_data,
            stable_df=non_stock_df,
            properties=properties,
            credit_cards=credit_cards,
            net_worth=net_worth,
            previous_date=prev_date,
            previous_holdings=prev_holdings,
            previous_net_worth=prev_net_worth,
            holdings_history=holdings_history,
            net_worth_history=net_worth_history,
            platform_links=platform_links,
            accounts=accounts,
            metrics=metrics,
            sheet_url=sheet_url,
        )
        render_interactive_report(report_data, interactive_path)
        log(f"Interactive report written: file://{os.path.abspath(interactive_path)}", "INFO")

    summary_html = build_email_summary(
        total_current_value,
        total_projected_value,
        None,
        None,
        percent_increase,
        projected_value_1yr,
        non_stock_df=non_stock_df,
        config=config,
        holdings_df=holdings_df,
        net_worth=net_worth,
        properties=properties,
        credit_cards=credit_cards,
        previous_date=prev_date,
        previous_net_worth=prev_net_worth,
        changes_df=changes_df,
        interactive_filename=attachment_name,
        links=platform_links,
        accounts=accounts,
        metrics=metrics,
        sheet_url=sheet_url,
        net_worth_chart=net_worth_chart_path is not None,
    )
    recipients = config["email"]
    if isinstance(recipients, str):
        recipients = [recipients]
    inline_attachments = {
        'portfolio_chart': chart_path,
        'type_chart': type_chart_path,
        'platform_chart': platform_chart_path,
        'owner_chart': owner_line_path,
    }
    if net_worth_chart_path:
        inline_attachments['net_worth_chart'] = net_worth_chart_path
    log("Sending email (or generating HTML download)", "INFO")
    send_email(
        None,  # No plain text summary
        chart_path,
        recipients,
        create_download=config.get("create_download", False),
        attachments=inline_attachments,
        config=config,
        html_summary=summary_html,
        file_attachments=[(interactive_path, attachment_name)] if interactive_path else None,
    )
    log("Workflow complete", "DEBUG")

if __name__ == "__main__":
    main()
