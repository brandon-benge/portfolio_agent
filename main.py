"""
main.py

Entry point for the Portfolio Agent workflow. Loads configuration, processes portfolio data, generates charts, builds the report, and sends email or creates a downloadable HTML report.
"""

from data_fetcher import fetch_price_history
from retirement_calculator import project_retirement_value
from chart_generator import generate_growth_chart, generate_type_chart, generate_platform_chart, generate_summary_bar_charts, generate_combined_charts
from report_builder import build_email_summary
from email_utils import send_email
from logging_utils import log
import pandas as pd
import yaml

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

with open("params.yaml") as f:
    config = yaml.safe_load(f)
if not validate_config(config):
    log("Invalid configuration. Exiting.", "ERROR")
    exit(1)
if not validate_csv_columns("csv/stock-portfolio.csv", ["symbol", "platform", "units", "type", "owner"]):
    log("Invalid or missing columns in stock-portfolio.csv. Exiting.", "ERROR")
    exit(1)
if not validate_csv_columns("csv/stable-value-accounts.csv", ["platform", "rate_of_return", "current_value", "type", "owner"]):
    log("Invalid or missing columns in stable-value-accounts.csv. Exiting.", "ERROR")
    exit(1)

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
    try:
        df = pd.read_csv("csv/stock-portfolio.csv")
        log("Loaded stock-portfolio.csv", "INFO")
    except Exception as e:
        log(f"Could not load stock-portfolio.csv: {e}", "ERROR")
        return
    # Aggregate units for each unique combination
    df = df.groupby(["symbol", "platform", "type", "owner"], as_index=False)["units"].sum()
    tickers = df["symbol"].unique().tolist()
    log(f"Tickers found: {tickers}", "DEBUG")
    # Use full key for holdings
    holdings = df.set_index(["symbol", "platform", "type", "owner"])["units"].to_dict()
    price_data = fetch_price_history(tickers)
    log("Fetched price history", "INFO")
    chart_path = generate_growth_chart(price_data)
    log("Generated growth chart", "INFO")
    from chart_generator import generate_symbol_pie_chart
    symbol_pie_path = generate_symbol_pie_chart(price_data, df)
    log("Generated symbol pie chart", "INFO")
    # Use the aggregated df for all chart functions
    type_chart_path = generate_type_chart(price_data, df)
    platform_chart_path = generate_platform_chart(price_data, df)
    type_bar_path, platform_bar_path = generate_summary_bar_charts(price_data, df)
    type_combined_path, platform_combined_path = generate_combined_charts(type_chart_path, type_bar_path, platform_chart_path, platform_bar_path)
    log("Generated type/platform charts", "DEBUG")
    # Owner-based charts
    from chart_generator import generate_owner_chart, generate_owner_bar_chart, generate_owner_combined_chart
    owner_line_path = generate_owner_chart(price_data, df)
    owner_bar_path = generate_owner_bar_chart(price_data, df)
    owner_combined_path = generate_owner_combined_chart(owner_line_path, owner_bar_path)
    log("Generated owner charts", "DEBUG")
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
        non_stock_df = pd.read_csv("csv/stable-value-accounts.csv")
        log("Loaded stable-value-accounts.csv", "INFO")
        non_stock_df = non_stock_df.dropna(subset=["current_value", "rate_of_return"])
        non_stock_df["current_value"] = pd.to_numeric(non_stock_df["current_value"], errors="coerce").fillna(0)
        non_stock_df["rate_of_return"] = pd.to_numeric(non_stock_df["rate_of_return"], errors="coerce").fillna(1)
        non_stock_current = non_stock_df["current_value"].sum()
        non_stock_df["projected_value"] = non_stock_df["current_value"] * (non_stock_df["rate_of_return"] ** years_left)
        non_stock_projected = non_stock_df["projected_value"].sum()
    except FileNotFoundError as e:
        log(f"stable-value-accounts.csv not found: {e}", "WARNING")
        non_stock_df = None
        non_stock_current = 0
        non_stock_projected = 0
    except Exception as e:
        log(f"Error processing stable-value-accounts.csv: {e}", "ERROR")
        non_stock_df = None
        non_stock_current = 0
        non_stock_projected = 0

    total_current_value = current_value + non_stock_current
    total_projected_value = projected_value + non_stock_projected
    log(f"Total current value: {total_current_value}", "INFO")
    log(f"Total projected value: {total_projected_value}", "INFO")
    summary_html = build_email_summary(
        total_current_value,
        total_projected_value,
        type_combined_path,
        platform_combined_path,
        percent_increase,
        projected_value_1yr,
        non_stock_df=non_stock_df,
        config=config
    )
    recipients = config["email"]
    if isinstance(recipients, str):
        recipients = [recipients]
    inline_attachments = {
        'symbol_pie': symbol_pie_path,
        'portfolio_chart': chart_path,
        'type_chart': type_chart_path,
        'type_bar': type_bar_path,
        'platform_chart': platform_chart_path,
        'platform_bar': platform_bar_path,
        'owner_chart': owner_line_path,
        'owner_bar': owner_bar_path
    }
    log("Sending email (or generating HTML download)", "INFO")
    send_email(
        None,  # No plain text summary
        chart_path,
        recipients,
        create_download=config.get("create_download", False),
        attachments=inline_attachments,
        config=config,
        html_summary=summary_html
    )
    log("Workflow complete", "DEBUG")

if __name__ == "__main__":
    main()
