"""
history.py

Keeps a dated record of every run so the report can show change over time.

Two CSV files live in `history_dir` (default: history/, git-ignored):

- holdings_history.csv   one row per holding per run date:
                         date, symbol, platform, type, owner, units, price, value
- net_worth_history.csv  one row per run date with the net-worth breakdown

Running more than once on the same day replaces that day's rows, so re-runs
never double count. The price charts in the report multiply *today's* units by
past prices; these files are the only record of what you actually held and
what you were actually worth on a given date.
"""

import os
from datetime import date
from typing import Any, Dict, Optional, Tuple

import pandas as pd

from logging_utils import log

HOLDING_KEY = ["symbol", "platform", "type", "owner"]
HOLDINGS_FILE = "holdings_history.csv"
NET_WORTH_FILE = "net_worth_history.csv"
NET_WORTH_COLUMNS = [
    "date", "investments", "stable_value", "home_value", "mortgage_balance",
    "home_equity", "credit_card_debt", "total_assets", "total_liabilities", "net_worth",
]


def _paths(history_dir: str) -> Tuple[str, str]:
    return (
        os.path.join(history_dir, HOLDINGS_FILE),
        os.path.join(history_dir, NET_WORTH_FILE),
    )


def _replace_date_rows(path: str, new_rows: pd.DataFrame, run_date: str) -> None:
    if os.path.exists(path):
        existing = pd.read_csv(path, dtype={"date": str})
        existing = existing[existing["date"] != run_date]
        combined = pd.concat([existing, new_rows], ignore_index=True)
    else:
        combined = new_rows
    combined = combined.sort_values("date", kind="stable")
    combined.to_csv(path, index=False)


def record_snapshot(
    history_dir: str,
    holdings_df: pd.DataFrame,
    net_worth: Dict[str, float],
    run_date: Optional[str] = None,
) -> None:
    """Write today's holdings and net-worth breakdown to the history files."""
    run_date = run_date or date.today().isoformat()
    os.makedirs(history_dir, exist_ok=True)
    holdings_path, net_worth_path = _paths(history_dir)

    rows = holdings_df[HOLDING_KEY + ["units", "price", "value"]].copy()
    rows.insert(0, "date", run_date)
    _replace_date_rows(holdings_path, rows, run_date)

    nw_row = pd.DataFrame([{"date": run_date, **{k: net_worth.get(k, 0.0) for k in NET_WORTH_COLUMNS[1:]}}])
    _replace_date_rows(net_worth_path, nw_row, run_date)
    log(f"Recorded snapshot for {run_date} in {history_dir}", "INFO")


def load_history(history_dir: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (holdings_history, net_worth_history); empty frames if none yet."""
    holdings_path, net_worth_path = _paths(history_dir)
    holdings = pd.read_csv(holdings_path, dtype={"date": str}) if os.path.exists(holdings_path) else pd.DataFrame(columns=["date"] + HOLDING_KEY + ["units", "price", "value"])
    net_worth = pd.read_csv(net_worth_path, dtype={"date": str}) if os.path.exists(net_worth_path) else pd.DataFrame(columns=NET_WORTH_COLUMNS)
    # Snapshots saved before a column existed (e.g. credit_card_debt) count it as 0.
    for col in NET_WORTH_COLUMNS[1:]:
        if col not in net_worth.columns:
            net_worth[col] = 0.0
        net_worth[col] = pd.to_numeric(net_worth[col], errors="coerce").fillna(0.0)
    return holdings, net_worth


def previous_snapshot(
    history_dir: str, before_date: Optional[str] = None
) -> Tuple[Optional[str], pd.DataFrame, Optional[Dict[str, Any]]]:
    """
    Return the most recent snapshot strictly before `before_date` (default today):
    (date, holdings rows for that date, net-worth row as dict). Date is None if
    there is no earlier snapshot.
    """
    before_date = before_date or date.today().isoformat()
    holdings, net_worth = load_history(history_dir)
    earlier = sorted(d for d in net_worth["date"].unique() if d < before_date)
    if not earlier:
        return None, holdings.iloc[0:0], None
    prev_date = earlier[-1]
    prev_holdings = holdings[holdings["date"] == prev_date]
    prev_nw = net_worth[net_worth["date"] == prev_date].iloc[0].to_dict()
    return prev_date, prev_holdings, prev_nw


def unit_changes(current: pd.DataFrame, previous: pd.DataFrame) -> pd.DataFrame:
    """
    Compare holdings between two snapshots. Returns rows whose units changed,
    including holdings that were added or removed, with columns:
    symbol, platform, type, owner, units_prev, units, units_change, value_change.
    """
    cur = current[HOLDING_KEY + ["units", "value"]]
    prev = previous[HOLDING_KEY + ["units", "value"]].rename(columns={"units": "units_prev", "value": "value_prev"})
    merged = cur.merge(prev, on=HOLDING_KEY, how="outer")
    merged[["units", "value", "units_prev", "value_prev"]] = merged[["units", "value", "units_prev", "value_prev"]].fillna(0.0)
    merged["units_change"] = merged["units"] - merged["units_prev"]
    merged["value_change"] = merged["value"] - merged["value_prev"]
    changed = merged[merged["units_change"].abs() > 1e-9]
    return changed.sort_values("value_change", key=lambda s: s.abs(), ascending=False).reset_index(drop=True)


def import_net_worth_rows(history_dir: str, source_csv: str) -> int:
    """
    Merge net-worth rows from another CSV (e.g. figures backfilled from past
    emailed reports) into history_dir. Dates already recorded are kept as they
    are; only new dates are added. Returns the number of rows added.
    """
    incoming = pd.read_csv(source_csv, dtype={"date": str})
    if "date" not in incoming.columns or "net_worth" not in incoming.columns:
        raise ValueError(f"{source_csv} needs at least 'date' and 'net_worth' columns")
    os.makedirs(history_dir, exist_ok=True)
    _, net_worth_path = _paths(history_dir)
    _, existing = load_history(history_dir)
    have = set(existing["date"]) if not existing.empty else set()
    new_rows = incoming[~incoming["date"].isin(have)]
    if new_rows.empty:
        return 0
    combined = pd.concat([existing, new_rows], ignore_index=True) if not existing.empty else new_rows
    combined = combined.sort_values("date", kind="stable")
    combined.to_csv(net_worth_path, index=False)
    return len(new_rows)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Portfolio Agent history tools.")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="add net-worth rows from a CSV; dates already recorded are left alone")
    imp.add_argument("csv")
    imp.add_argument("--history-dir", default="history")
    args = parser.parse_args()
    csv_path = os.path.expanduser(args.csv)
    if not os.path.isfile(csv_path):
        raise SystemExit(f"File not found: {csv_path}\nCheck the path (in Finder, hold Option and right-click the file, then choose 'Copy as Pathname').")
    try:
        added = import_net_worth_rows(args.history_dir, csv_path)
    except ValueError as e:
        raise SystemExit(str(e))
    print(f"Added {added} row(s) to {os.path.join(args.history_dir, NET_WORTH_FILE)}")
