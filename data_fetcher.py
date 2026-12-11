
"""
data_fetcher.py

Fetches historical price data for portfolio tickers using yfinance. Handles logging and warning filtering based on config.
"""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import warnings
from logging_utils import log, get_config

config = get_config() or {}


if str(config.get("logging_level", "INFO")).upper() == "ERROR":
    warnings.filterwarnings("ignore")
else:
    warnings.filterwarnings("default")

from typing import Dict, Any

def fetch_price_history(tickers: list[str]) -> Dict[str, Any]:
    """
    Fetch historical price data for a list of tickers over the past year.
    Returns a dict of ticker -> price series.
    """
    end = datetime.today()
    start = end - timedelta(days=365)
    price_history = {}
    for ticker in tickers:
        config_level = str(config.get("logging_level", "INFO")).upper()
        show_progress = False
        if config_level == "INFO":
            print(f"Fetching {ticker}...")
            show_progress = True
        df = yf.download(ticker, start=start, end=end, progress=show_progress)
        log(f"{ticker} columns: {df.columns}", "DEBUG")
        # Handle MultiIndex columns (e.g., ('Close', 'VOO'))
        if isinstance(df.columns, pd.MultiIndex):
            try:
                price_history[ticker] = df[("Close", ticker)]
            except KeyError:
                log(f"'Close' price not found for {ticker} in MultiIndex. Skipping.", "WARNING")
        elif "Adj Close" in df.columns:
            price_history[ticker] = df["Adj Close"]
        elif "Close" in df.columns:
            price_history[ticker] = df["Close"]
        else:
            log(f"No suitable price column found for {ticker}. Skipping.", "WARNING")
    return price_history


def fetch_quote_types(tickers: list[str], cache_path: str | None = None) -> Dict[str, str]:
    """
    What kind of security each ticker is, from Yahoo Finance: "EQUITY" (a single
    company), "ETF", "MUTUALFUND", ... Used to tell single stocks from funds.
    Results are cached in `cache_path` (JSON), since a ticker's kind doesn't
    change. Tickers that can't be looked up are left out.
    """
    import json
    import os
    cached: Dict[str, str] = {}
    if cache_path and os.path.exists(cache_path):
        try:
            with open(cache_path) as f:
                cached = json.load(f)
        except (OSError, ValueError):
            cached = {}
    changed = False
    for ticker in tickers:
        if ticker in cached:
            continue
        try:
            kind = (yf.Ticker(ticker).info or {}).get("quoteType")
        except Exception as e:  # network or parsing problems: skip this ticker
            log(f"Could not look up what kind of security {ticker} is: {e}", "DEBUG")
            kind = None
        if kind:
            cached[ticker] = str(kind).upper()
            changed = True
    if cache_path and changed:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
            with open(cache_path, "w") as f:
                json.dump(cached, f, indent=1, sort_keys=True)
        except OSError as e:
            log(f"Could not save {cache_path}: {e}", "DEBUG")
    return {t: cached[t] for t in tickers if t in cached}
