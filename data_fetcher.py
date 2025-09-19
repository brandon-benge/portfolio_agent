
"""
data_fetcher.py

Fetches historical price data for portfolio tickers using yfinance. Handles logging and warning filtering based on config.
"""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import warnings
import yaml
from logging_utils import log

with open("params.yaml") as f:
    config = yaml.safe_load(f)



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
