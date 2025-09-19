
"""
retirement_calculator.py

Calculates projected retirement value for the portfolio using compound growth assumptions.
"""

from datetime import datetime
from logging_utils import log

from typing import Dict, Any, Tuple

def project_retirement_value(
    price_data: Dict[str, Any],
    holdings: Dict[tuple, float],
    retirement_year: int
) -> Tuple[float, float]:
    """
    Calculate current and projected retirement value for the portfolio.
    Assumes 6% annual compound growth.
    """
    # Use full key for holdings
    current_value = sum(prices.iloc[-1] * units for (symbol, platform, type_, owner), units in holdings.items() if symbol in price_data for prices in [price_data[symbol]])
    years_left = retirement_year - datetime.today().year
    cagr = 0.06  # Assume 6% compound growth
    projected_value = current_value * ((1 + cagr) ** years_left)
    return current_value, projected_value
