from typing import Any, Tuple

"""
chart_generator.py

Generates all portfolio charts (pie, line, bar, combined) for the report. Used for both email and downloadable HTML output.
"""

from logging_utils import log
def generate_symbol_pie_chart(price_data: dict[str, Any], df: Any, output_path: str = "/tmp/symbol_pie.png") -> str:
    """Generate a pie chart of the latest portfolio value by stock symbol."""
    # Calculate latest value for each symbol (sum all units for each symbol)
    symbol_values = {}
    for symbol, prices in price_data.items():
        total_units = df.loc[df['symbol'] == symbol, 'units'].sum()
        value = prices.iloc[-1] * total_units
        symbol_values[symbol] = value
    labels = list(symbol_values.keys())
    sizes = list(symbol_values.values())
    def make_autopct(values):
        def my_autopct(pct):
            total = sum(values)
            val = int(round(pct*total/100.0))
            return f"{pct:.1f}%\n${val:,.0f}"
        return my_autopct
    plt.figure(figsize=(7, 7))
    patches, texts, autotexts = plt.pie(sizes, labels=labels, autopct=make_autopct(sizes), startangle=90, counterclock=False)
    plt.title("Portfolio Allocation by Stock Value", fontsize=16)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path
def generate_owner_chart(price_data: dict[str, Any], df: Any, output_path: str = "/tmp/owner_chart.png") -> str:
    """Generate a line chart of portfolio value by owner over time."""
    # Calculate dollar value for each asset over time
    values = {}
    # Use all columns as key and sum units for each unique combination
    for _, row in df.iterrows():
        key = (row['symbol'], row['platform'], row['type'], row['owner'])
        symbol = row['symbol']
        owner = row['owner']
        units = row['units']
        if symbol in price_data:
            if (owner, symbol) not in values:
                values[(owner, symbol)] = price_data[symbol] * units
            else:
                values[(owner, symbol)] += price_data[symbol] * units
    # Build DataFrame: index=date, columns=owner, values=sum of dollar value
    all_owners = df['owner'].unique()
    owner_df = {o: None for o in all_owners}
    for o in all_owners:
        # Sum all values for this owner across all their symbols
        owner_df[o] = sum(v for (own, s), v in values.items() if own == o)
    owner_df = pd.DataFrame(owner_df)
    ax = owner_df.plot()
    # Add bullet points and value labels at the last date for each owner
    for col in owner_df.columns:
        x = owner_df.index[-1]
        y = owner_df[col].iloc[-1]
        ax.plot(x, y, 'o')
        ax.annotate(f"${y:,.0f}", (x, y), textcoords="offset points", xytext=(0,10), ha='center', fontsize=8, color='black')
    plt.title("Portfolio Value by Owner Over Time")
    plt.ylabel("Value ($)")
    plt.xlabel("Date")
    plt.legend(title="Owner")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path

def generate_owner_bar_chart(price_data: dict[str, Any], df: Any, output_path: str = "/tmp/owner_bar.png") -> str:
    # Calculate latest dollar value for each asset
    latest_values = {}
    for _, row in df.iterrows():
        key = (row['symbol'], row['platform'], row['type'], row['owner'])
        symbol = row['symbol']
        owner = row['owner']
        units = row['units']
        if symbol in price_data:
            value = price_data[symbol].iloc[-1] * units
            latest_values.setdefault(owner, 0)
            latest_values[owner] += value
    # Bar chart by owner
    owner_totals = latest_values
    plt.figure()
    plt.bar(owner_totals.keys(), owner_totals.values(), color='green')
    for i, (k, v) in enumerate(owner_totals.items()):
        plt.text(i, v, f"${v:,.0f}", ha='center', va='bottom', fontsize=9)
    plt.title("Latest Portfolio Value by Owner")
    plt.ylabel("Value ($)")
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path

def generate_owner_combined_chart(owner_line_path: str, owner_bar_path: str) -> str:
    return combine_charts(owner_line_path, owner_bar_path, "/tmp/owner_combined.png")
from PIL import Image
def combine_charts(line_chart_path: str, bar_chart_path: str, output_path: str) -> str:
    # Combine two PNGs side by side
    img1 = Image.open(line_chart_path)
    img2 = Image.open(bar_chart_path)
    # Make heights equal
    h = max(img1.height, img2.height)
    new_img = Image.new('RGB', (img1.width + img2.width, h), (255, 255, 255))
    new_img.paste(img1, (0, 0))
    new_img.paste(img2, (img1.width, 0))
    new_img.save(output_path)
    return output_path
def generate_summary_bar_charts(
    price_data: dict[str, Any],
    df: Any,
    output_path_type: str = "/tmp/type_bar.png",
    output_path_platform: str = "/tmp/platform_bar.png"
) -> Tuple[str, str]:
    # Calculate latest dollar value for each asset
    latest_values = {}
    # Calculate latest value for each (symbol, type) by summing all units for that symbol/type
    type_latest = {}
    for symbol, prices in price_data.items():
        types = df.loc[df['symbol'] == symbol, 'type'].unique()
        for asset_type in types:
            total_units = df.loc[(df['symbol'] == symbol) & (df['type'] == asset_type), 'units'].sum()
            value = prices.iloc[-1] * total_units
            type_latest.setdefault(asset_type, 0)
            type_latest[asset_type] += value
    plt.figure()
    plt.bar(type_latest.keys(), type_latest.values(), color='skyblue')
    for i, (k, v) in enumerate(type_latest.items()):
        plt.text(i, v, f"${v:,.0f}", ha='center', va='bottom', fontsize=9)
    plt.title("Latest Portfolio Value by Type")
    plt.ylabel("Value ($)")
    plt.tight_layout()
    plt.savefig(output_path_type)
    plt.close()

    # Bar chart by platform (sum all units for each symbol/platform)
    platform_latest = {}
    for symbol, prices in price_data.items():
        platforms = df.loc[df['symbol'] == symbol, 'platform'].unique()
        for platform in platforms:
            total_units = df.loc[(df['symbol'] == symbol) & (df['platform'] == platform), 'units'].sum()
            value = prices.iloc[-1] * total_units
            platform_latest.setdefault(platform, 0)
            platform_latest[platform] += value
    plt.figure()
    plt.bar(platform_latest.keys(), platform_latest.values(), color='orange')
    for i, (k, v) in enumerate(platform_latest.items()):
        plt.text(i, v, f"${v:,.0f}", ha='center', va='bottom', fontsize=9)
    plt.title("Latest Portfolio Value by Platform")
    plt.ylabel("Value ($)")
    plt.tight_layout()
    plt.savefig(output_path_platform)
    plt.close()
    return output_path_type, output_path_platform
def generate_combined_charts(
    type_line_path: str,
    type_bar_path: str,
    platform_line_path: str,
    platform_bar_path: str
) -> Tuple[str, str]:
    type_combined = combine_charts(type_line_path, type_bar_path, "/tmp/type_combined.png")
    platform_combined = combine_charts(platform_line_path, platform_bar_path, "/tmp/platform_combined.png")
    return type_combined, platform_combined
import matplotlib.pyplot as plt
import os
import pandas as pd


def generate_growth_chart(price_data: dict[str, Any], output_path: str = "/tmp/portfolio_chart.png") -> str:
    os.makedirs("output", exist_ok=True)
    plt.figure(figsize=(12, 7))
    for symbol, prices in price_data.items():
        pct_change = prices.pct_change().fillna(0).add(1).cumprod().mul(100)
        pct_change.plot(label=symbol)
    plt.title("Portfolio Growth (Indexed to 100)", fontsize=18)
    plt.ylabel("Growth (%)", fontsize=14)
    plt.xlabel("Date", fontsize=14)
    plt.legend(fontsize=12)
    plt.grid(True)
    plt.xticks(fontsize=12)
    plt.yticks(fontsize=12)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path

def generate_type_chart(price_data: dict[str, Any], df: Any, output_path: str = "/tmp/type_chart.png") -> str:
    # Calculate dollar value for each asset over time
    values = {}
    for symbol, prices in price_data.items():
        # For each type this symbol appears as, sum all units (across all owners/platforms)
        types = df.loc[df['symbol'] == symbol, 'type'].unique()
        for asset_type in types:
            total_units = df.loc[(df['symbol'] == symbol) & (df['type'] == asset_type), 'units'].sum()
            values[(symbol, asset_type)] = prices * total_units
    # Build DataFrame: index=date, columns=type, values=sum of dollar value
    all_types = df['type'].unique()
    type_df = {t: None for t in all_types}
    for t in all_types:
        type_df[t] = sum(v for (s, typ), v in values.items() if typ == t)
    type_df = pd.DataFrame(type_df)
    ax = type_df.plot()
    # Add bullet points and value labels at the last date for each type
    for col in type_df.columns:
        x = type_df.index[-1]
        y = type_df[col].iloc[-1]
        ax.plot(x, y, 'o')
        ax.annotate(f"${y:,.0f}", (x, y), textcoords="offset points", xytext=(0,10), ha='center', fontsize=8, color='black')
    plt.title("Portfolio Value by Type Over Time")
    plt.ylabel("Value ($)")
    plt.xlabel("Date")
    plt.legend(title="Type")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path

def generate_platform_chart(price_data: dict[str, Any], df: Any, output_path: str = "/tmp/platform_chart.png") -> str:
    # Calculate dollar value for each asset over time
    values = {}
    all_dates = set()
    for symbol, prices in price_data.items():
        platforms = df.loc[df['symbol'] == symbol, 'platform'].unique()
        for platform in platforms:
            total_units = df.loc[(df['symbol'] == symbol) & (df['platform'] == platform), 'units'].sum()
            v = prices * total_units
            values[(symbol, platform)] = v
            all_dates.update(v.index)
    # Use sorted union of all dates
    all_dates = sorted(all_dates)
    all_platforms = df['platform'].unique()
    data = {p: [0]*len(all_dates) for p in all_platforms}
    for (symbol, plat), v in values.items():
        v_aligned = v.reindex(all_dates, fill_value=0)
        if plat in data:
            data[plat] = [a + b for a, b in zip(data[plat], v_aligned)]
    platform_df = pd.DataFrame(data, index=all_dates)
    ax = platform_df.plot()
    # Add bullet points and value labels at the last date for each platform
    for col in platform_df.columns:
        x = platform_df.index[-1]
        y = platform_df[col].iloc[-1]
        ax.plot(x, y, 'o')
        ax.annotate(f"${y:,.0f}", (x, y), textcoords="offset points", xytext=(0,10), ha='center', fontsize=8, color='black')
    plt.title("Portfolio Value by Platform Over Time")
    plt.ylabel("Value ($)")
    plt.xlabel("Date")
    plt.legend(title="Platform")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    return output_path
