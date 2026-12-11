"""
chart_generator.py

Line charts for the email, drawn as PNGs in one consistent style:
- the validated categorical palette, assigned in a fixed order (largest series
  first) and never cycled; past 8 series the rest fold into "Other"
- 2px lines, recessive grid, no chart titles (the email supplies headings)
- dollar axes ($250K, $1.2M) and wide shapes that read well on a phone

Bar and pie charts are not drawn here: the email shows them as HTML bars,
which stay sharp at any size.
"""

import os
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

from logging_utils import log

# Light-mode categorical palette (same as the interactive report), fixed order.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#8c8c8c"
TEXT, SUB, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
OUT_DIR = os.environ.get("PORTFOLIO_CHART_DIR", "/tmp")


def _money_axis(v: float, _pos: Any = None) -> str:
    a = abs(v)
    if a >= 1e6:
        s = f"${a / 1e6:.2f}".rstrip("0").rstrip(".") + "M"
    elif a >= 1e3:
        s = f"${a / 1e3:.0f}K"
    else:
        s = f"${a:.0f}"
    return ("−" if v < 0 else "") + s


def _money(v: float) -> str:
    return ("−" if v < 0 else "") + f"${abs(v):,.0f}"


def _figure(height: float = 2.6):
    fig, ax = plt.subplots(figsize=(4.6, height), dpi=280)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.grid(axis="y", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(colors=SUB, labelsize=8.5, length=0, pad=3)
    ax.yaxis.set_major_locator(mticker.MaxNLocator(4))
    return fig, ax


def _date_axis(ax, index) -> None:
    span = (index[-1] - index[0]).days if len(index) > 1 else 0
    if span > 200:
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10] if span > 400 else [12, 3, 6, 9]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b ’%y"))
    else:
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=5))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))


def _save(fig, name: str) -> str:
    path = os.path.join(OUT_DIR, name)
    fig.tight_layout(pad=0.5)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def _lines(frame: pd.DataFrame, name: str, money: bool = True, end_labels: bool = True) -> str:
    """Plot each column of `frame` (index = dates) as a line, largest last value first."""
    frame = frame.dropna(how="all")
    order = list(frame.iloc[-1].sort_values(ascending=False).index)
    if len(order) > len(PALETTE):
        keep, rest = order[:len(PALETTE) - 1], order[len(PALETTE) - 1:]
        frame = frame[keep].assign(Other=frame[rest].sum(axis=1))
        order = keep + ["Other"]
    fig, ax = _figure()
    for i, col in enumerate(order):
        color = OTHER if col == "Other" else PALETTE[i]
        s = frame[col].dropna()
        ax.plot(s.index, s.values, color=color, linewidth=2, solid_capstyle="round", label=str(col))
        ax.scatter(s.index[-1:], s.values[-1:], s=14, color=color, zorder=3, edgecolors="white", linewidths=1)
    if money:
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(_money_axis))
    _date_axis(ax, frame.index)
    if len(order) > 1:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=min(len(order), 4), frameon=False,
                  fontsize=8.5, labelcolor=SUB, handlelength=1.2, columnspacing=1.0, borderaxespad=0.2)
    if end_labels and money and len(order) <= 4:
        last = frame.index[-1]
        for i, col in enumerate(order):
            v = frame[col].dropna().iloc[-1]
            ax.annotate(_money_axis(v), (last, v), xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=8.5, color=TEXT)
        ax.set_xlim(frame.index[0], frame.index[-1] + (frame.index[-1] - frame.index[0]) * 0.16)
    return _save(fig, name)


def _group_values(price_data: Dict[str, Any], df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Daily value of today's units per `key` (type, platform or owner)."""
    series: Dict[str, pd.Series] = {}
    for _, row in df.iterrows():
        sym = row["symbol"]
        if sym not in price_data:
            continue
        v = price_data[sym].dropna() * float(row["units"])
        g = str(row[key])
        series[g] = v if g not in series else series[g].add(v, fill_value=0)
    frame = pd.DataFrame(series).sort_index().ffill()
    return frame


def generate_type_chart(price_data: Dict[str, Any], df: pd.DataFrame) -> str:
    return _lines(_group_values(price_data, df, "type"), "type_chart.png")


def generate_platform_chart(price_data: Dict[str, Any], df: pd.DataFrame) -> str:
    return _lines(_group_values(price_data, df, "platform"), "platform_chart.png")


def generate_owner_chart(price_data: Dict[str, Any], df: pd.DataFrame) -> str:
    return _lines(_group_values(price_data, df, "owner"), "owner_chart.png")


def generate_growth_chart(price_data: Dict[str, Any]) -> str:
    """Each holding's price indexed to 100 at the start of the year."""
    frame = pd.DataFrame({s: p.dropna() / p.dropna().iloc[0] * 100 for s, p in price_data.items() if not p.dropna().empty}).sort_index().ffill()
    path = _lines(frame, "portfolio_chart.png", money=False)
    return path


def generate_net_worth_chart(net_worth_history: pd.DataFrame) -> Optional[str]:
    """Net worth at each recorded report. None until there are two reports."""
    if net_worth_history is None or len(net_worth_history) < 2:
        return None
    h = net_worth_history.sort_values("date")
    idx = pd.to_datetime(h["date"])
    fig, ax = _figure(height=2.1)
    ax.plot(idx, h["net_worth"], color=PALETTE[0], linewidth=2, solid_capstyle="round", marker="o",
            markersize=3.5, markeredgecolor="white", markeredgewidth=0.8)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(_money_axis))
    _date_axis(ax, list(idx))
    v = float(h["net_worth"].iloc[-1])
    ax.annotate(_money_axis(v), (idx.iloc[-1], v), xytext=(0, 8), textcoords="offset points", ha="right", fontsize=8.5, color=TEXT)
    return _save(fig, "net_worth_chart.png")


def value_bars(values: Dict[str, float], top: int = 8) -> List[Dict[str, Any]]:
    """Rows for an HTML bar list: largest first, beyond `top` folded into Other."""
    items = sorted(((str(k), float(v)) for k, v in values.items() if v), key=lambda kv: -kv[1])
    if len(items) > top:
        items = items[:top - 1] + [("Other", sum(v for _, v in items[top - 1:]))]
    total = sum(v for _, v in items) or 1
    biggest = max((v for _, v in items), default=1) or 1
    return [{"name": k, "value": v, "share": v / total, "width": v / biggest,
             "color": OTHER if k == "Other" else PALETTE[0]} for k, v in items]
