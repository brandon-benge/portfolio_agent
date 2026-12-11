"""
sheet_inputs.py

Reads the portfolio inputs from one shared Google Sheet instead of CSV files
and params.yaml, so the whole family can keep them up to date in Google Drive.

Tabs (header row first; extra columns such as "Notes", blank rows and any
other tabs are ignored):

  Stocks               Symbol | Provider | Units | Type | Owner
  Cash & Fixed Income  Account | Type | Owner | Current Value | Annual Growth %
  Home                 Property | Owner | Estimated Value | Mortgage Balance | Value Link | Mortgage Link
  Providers            Provider | Website
  Credit Cards         Card | Owner | Balance | APR % | Link

params.yaml:

    google_sheet: https://docs.google.com/spreadsheets/d/<id>/edit
    google_service_account_file: ~/.config/portfolio_agent/service-account.json

The program reads the Sheet with read-only access as a Google service account
(see setup.md). Share the Sheet with the service account's email as a Viewer.

Commands:

    python3 sheet_inputs.py check                     # read the Sheet from params.yaml and print it
    python3 sheet_inputs.py template out.xlsx         # starter file to import into Google Sheets
    python3 sheet_inputs.py template out.xlsx --from-config params.yaml   # pre-filled from your CSVs
"""

import argparse
import os
import sys
from typing import Any, Dict, List, Optional

import pandas as pd

from logging_utils import log

STOCKS = "Stocks"
CASH = "Cash & Fixed Income"
HOME = "Home"
PROVIDERS = "Providers"  # older Sheets only; links now live in a Link column on each tab
CREDIT = "Credit Cards"
README = "Read Me"

# internal column -> (header shown in the workbook, other accepted headers)
COLUMNS = {
    STOCKS: [
        ("symbol", "Symbol", ["ticker"]),
        ("platform", "Provider", ["platform", "brokerage", "institution"]),
        ("units", "Units", ["shares", "quantity"]),
        ("type", "Type", ["account type"]),
        ("owner", "Owner", []),
        ("url", "Link", ["login link", "login", "website", "url", "sign-in link", "sign in link", "login url"]),
    ],
    CASH: [
        ("platform", "Account", ["provider", "platform", "institution", "bank"]),
        ("type", "Type", ["account type"]),
        ("owner", "Owner", []),
        ("current_value", "Current Value", ["value", "balance"]),
        ("annual_rate", "Annual Growth %", ["annual growth", "rate", "interest rate", "apy", "rate %"]),
        ("url", "Link", ["login link", "login", "website", "url", "sign-in link", "sign in link", "login url"]),
    ],
    HOME: [
        ("name", "Property", ["name", "home"]),
        ("owner", "Owner", []),
        ("value", "Estimated Value", ["value", "home value"]),
        ("mortgage_balance", "Mortgage Balance", ["mortgage"]),
        ("url", "Value Link", ["value url", "url", "estimate link"]),
        ("mortgage_url", "Mortgage Link", ["mortgage url", "lender link"]),
    ],
    PROVIDERS: [
        ("platform", "Provider", ["platform", "name"]),
        ("url", "Website", ["url", "link", "login"]),
    ],
    CREDIT: [
        ("name", "Card", ["name", "account", "credit card"]),
        ("owner", "Owner", []),
        ("balance", "Balance", ["amount owed", "owed", "current balance"]),
        ("apr", "APR %", ["apr", "interest rate", "rate"]),
        ("url", "Link", ["login link", "login", "website", "url", "sign-in link", "sign in link", "login url"]),
    ],
}
REQUIRED = {
    STOCKS: ["symbol", "platform", "units", "type", "owner"],
    CASH: ["platform", "current_value"],
    HOME: ["value", "mortgage_balance"],
    PROVIDERS: ["platform", "url"],
    CREDIT: ["name", "balance"],
}
TYPE_CHOICES = ["ETF", "Stock", "IRA", "Roth-IRA"]


class WorkbookError(Exception):
    """The Sheet can't be read or doesn't have the expected tabs and columns."""
    pass


def _norm(text: Any) -> str:
    return " ".join(str(text).strip().lower().replace("_", " ").split())


def _find_sheet(sheets: Dict[str, pd.DataFrame], name: str) -> Optional[pd.DataFrame]:
    for sheet_name, df in sheets.items():
        if _norm(sheet_name) == _norm(name):
            return df
    return None


def _standardize(df: pd.DataFrame, sheet: str, path: str) -> pd.DataFrame:
    """Rename headers to internal names, drop blank rows, check required columns."""
    rename = {}
    for col in df.columns:
        n = _norm(col)
        for key, header, aliases in COLUMNS[sheet]:
            if n == _norm(header) or n == _norm(key) or n in (_norm(a) for a in aliases):
                rename[col] = key
                break
    df = df.rename(columns=rename)
    keys = [k for k, _, _ in COLUMNS[sheet]]
    df = df[[c for c in keys if c in df.columns]]
    df = df.dropna(how="all")
    missing = [k for k in REQUIRED[sheet] if k not in df.columns]
    if missing:
        headers = {k: h for k, h, _ in COLUMNS[sheet]}
        raise WorkbookError(f"Tab '{sheet}' in {path} is missing column(s): {', '.join(headers[m] for m in missing)}")
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
    return df.reset_index(drop=True)


def _to_number(series: pd.Series, sheet: str, column: str) -> pd.Series:
    def clean(v):
        if not isinstance(v, str):
            return v
        v = v.replace("$", "").replace(",", "").strip()
        if v.endswith("%"):  # "4.5%" typed as text -> fraction, unambiguous
            try:
                return float(v[:-1]) / 100
            except ValueError:
                return v
        return v
    cleaned = series.map(clean)
    numbers = pd.to_numeric(cleaned, errors="coerce")
    bad = series[numbers.isna() & series.notna()]
    for v in bad:
        log(f"'{sheet}': could not read '{v}' in {column} as a number; treating it as blank", "WARNING")
    return numbers


def _rate_to_multiplier(rate: Any) -> float:
    """
    'Annual Growth %' -> yearly multiplier used by the projection (4.5% -> 1.045).
    A percent-formatted cell arrives as a fraction (0.045); a plain number above
    1 is read as a percentage (4.5). Blank means no growth. Format the column as
    a percentage (the template does) so a 0.5% rate isn't mistaken for 50%.
    """
    if rate is None or pd.isna(rate):
        return 1.0
    rate = float(rate)
    fraction = rate / 100 if abs(rate) > 1 else rate
    if abs(fraction) > 0.25:
        log(f"Annual growth of {fraction:.0%} looks high; check the Cash & Fixed Income sheet", "WARNING")
    return 1 + fraction


SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def _rows_to_frame(rows: List[List[Any]]) -> pd.DataFrame:
    """First row is the header; ragged rows are padded; empty strings become blank."""
    if not rows:
        return pd.DataFrame()
    header = [str(h).strip() for h in rows[0]]
    width = len(header)
    body = [list(r[:width]) + [None] * (width - len(r)) for r in rows[1:]]
    df = pd.DataFrame(body, columns=header)
    df = df.loc[:, [h != "" for h in header]]
    return df.replace({"": None})


def fetch_google_sheet(sheet_ref: str, service_account_file: str) -> Dict[str, pd.DataFrame]:
    """Download every tab of a Google Sheet (by URL or ID) as raw tables."""
    import gspread
    from gspread.utils import ValueRenderOption

    key_path = os.path.expanduser(str(service_account_file or ""))
    if not key_path or not os.path.isfile(key_path):
        raise WorkbookError(
            f"Service account key file not found: '{service_account_file}'. "
            "Set google_service_account_file in params.yaml (see setup.md)."
        )
    try:
        gc = gspread.service_account(filename=key_path, scopes=SCOPES)
        sh = gc.open_by_url(sheet_ref) if str(sheet_ref).startswith("http") else gc.open_by_key(str(sheet_ref))
        tables = {}
        for ws in sh.worksheets():
            # Unformatted values: numbers arrive as numbers, percent cells as fractions (4.5% -> 0.045)
            tables[ws.title] = _rows_to_frame(ws.get(value_render_option=ValueRenderOption.unformatted))
        return tables
    except gspread.exceptions.SpreadsheetNotFound:
        import json
        try:
            email = json.load(open(key_path)).get("client_email", "the service account")
        except Exception:
            email = "the service account"
        raise WorkbookError(
            f"Google Sheet not found or not shared. Share it with {email} as a Viewer, and check google_sheet in params.yaml."
        )
    except gspread.exceptions.APIError as e:
        raise WorkbookError(f"Google Sheets API error: {e}. Check that the Google Sheets API is enabled for the service account's project.")


def read_google_sheet(sheet_ref: str, service_account_file: str) -> Dict[str, Any]:
    """Fetch the Sheet and parse it into the program's input shapes."""
    return parse_tables(fetch_google_sheet(sheet_ref, service_account_file), "the Google Sheet")


def parse_tables(sheets: Dict[str, pd.DataFrame], path: str) -> Dict[str, Any]:
    """
    Turn raw tabs into {"stocks": DataFrame, "stable": DataFrame | None,
    "real_estate": [dict], "platform_links": {name: url}}, the shapes the rest
    of the program already uses. `path` only labels error messages.

    Provider links come from the Link column on the Stocks and Cash & Fixed
    Income tabs (the first link given for a provider wins). A Providers tab,
    from Sheets made before the Link columns existed, is still read and fills
    in providers that have no Link on those tabs.
    """
    stocks_raw = _find_sheet(sheets, STOCKS)
    if stocks_raw is None:
        raise WorkbookError(f"{path} has no '{STOCKS}' tab")
    stocks = _standardize(stocks_raw, STOCKS, path)
    stocks["units"] = _to_number(stocks["units"], STOCKS, "Units")
    stocks = stocks.dropna(subset=["symbol", "units"])
    stocks["symbol"] = stocks["symbol"].astype(str).str.upper()
    for col in ["platform", "type", "owner"]:
        stocks[col] = stocks[col].fillna("Unspecified").astype(str)

    links: Dict[str, str] = {}

    def add_links(df: pd.DataFrame) -> None:
        if "url" not in df.columns:
            return
        for _, r in df.dropna(subset=["platform", "url"]).iterrows():
            key = str(r["platform"]).strip()
            if key.lower() not in {k.lower() for k in links}:
                links[key] = str(r["url"]).strip()

    add_links(stocks)

    stable = None
    cash_raw = _find_sheet(sheets, CASH)
    if cash_raw is not None:
        cash = _standardize(cash_raw, CASH, path)
        cash["current_value"] = _to_number(cash["current_value"], CASH, "Current Value")
        cash = cash.dropna(subset=["platform", "current_value"])
        add_links(cash)
        rates = _to_number(cash["annual_rate"], CASH, "Annual Growth %") if "annual_rate" in cash.columns else pd.Series([None] * len(cash))
        cash["rate_of_return"] = [_rate_to_multiplier(r) for r in rates]
        for col in ["type", "owner"]:
            cash[col] = cash[col].fillna("").astype(str) if col in cash.columns else ""
        keep = ["platform", "rate_of_return", "current_value", "type", "owner"] + (["url"] if "url" in cash.columns else [])
        stable = cash[keep].reset_index(drop=True)

    real_estate: List[Dict[str, Any]] = []
    home_raw = _find_sheet(sheets, HOME)
    if home_raw is not None:
        home = _standardize(home_raw, HOME, path)
        home["value"] = _to_number(home["value"], HOME, "Estimated Value")
        home["mortgage_balance"] = _to_number(home["mortgage_balance"], HOME, "Mortgage Balance")
        home = home.dropna(subset=["value"])
        for _, r in home.iterrows():
            real_estate.append({
                "name": r.get("name") if pd.notna(r.get("name")) else None,
                "owner": r.get("owner") if pd.notna(r.get("owner")) else None,
                "value": float(r["value"]),
                "mortgage_balance": float(r["mortgage_balance"]) if pd.notna(r["mortgage_balance"]) else 0.0,
                "url": r.get("url") if pd.notna(r.get("url")) else None,
                "mortgage_url": r.get("mortgage_url") if pd.notna(r.get("mortgage_url")) else None,
            })

    prov_raw = _find_sheet(sheets, PROVIDERS)
    if prov_raw is not None:
        prov = _standardize(prov_raw, PROVIDERS, path).dropna(subset=["platform", "url"])
        for _, r in prov.iterrows():
            key = str(r["platform"]).strip()
            if key.lower() not in {k.lower() for k in links}:
                links[key] = str(r["url"]).strip()

    credit_cards = None  # None = no tab, so params.yaml credit_cards still apply
    credit_raw = _find_sheet(sheets, CREDIT)
    if credit_raw is not None:
        cc = _standardize(credit_raw, CREDIT, path)
        cc["balance"] = _to_number(cc["balance"], CREDIT, "Balance")
        cc = cc.dropna(subset=["name", "balance"])
        credit_cards = []
        for _, r in cc.iterrows():
            credit_cards.append({
                "name": r["name"],
                "owner": r.get("owner") if pd.notna(r.get("owner")) else None,
                "balance": float(r["balance"]),
                "apr": r.get("apr") if pd.notna(r.get("apr")) else None,
                "url": r.get("url") if pd.notna(r.get("url")) else None,
            })

    log(f"Loaded {path}: {len(stocks)} stock rows, {0 if stable is None else len(stable)} cash rows, "
        f"{len(real_estate)} properties, {len(links)} provider links, "
        f"{0 if credit_cards is None else len(credit_cards)} credit cards", "INFO")
    return {"stocks": stocks.reset_index(drop=True), "stable": stable, "real_estate": real_estate,
            "platform_links": links, "credit_cards": credit_cards}


# ---------------------------------------------------------------------------
# Creating a starter file (import it into Google Sheets)
# ---------------------------------------------------------------------------

def write_workbook(
    path: str,
    stocks: Optional[pd.DataFrame] = None,
    stable: Optional[pd.DataFrame] = None,
    real_estate: Optional[List[Dict[str, Any]]] = None,
    platform_links: Optional[Dict[str, str]] = None,
    credit_cards: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Write a formatted .xlsx with the expected tabs, to upload to Google Drive
    and open as a Google Sheet. Uses example rows for anything not given.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    if stocks is None or stocks.empty:
        stocks = pd.DataFrame([
            {"symbol": "VOO", "platform": "Fidelity", "units": 10, "type": "ETF", "owner": "Owner1"},
            {"symbol": "VTI", "platform": "Vanguard", "units": 20, "type": "Roth-IRA", "owner": "Owner2"},
        ])
    if stable is None or stable.empty:
        stable = pd.DataFrame([
            {"platform": "Example Bank", "type": "Savings", "owner": "Owner1", "current_value": 10000, "rate_of_return": 1.04},
        ])
    if not real_estate:
        real_estate = [{"name": "Primary home", "owner": "Joint", "value": 500000, "mortgage_balance": 300000}]
    from links import clean_url
    link_lookup = {}
    for name, url in (platform_links or {}).items():
        url = clean_url(url)
        if url:
            link_lookup.setdefault(str(name).strip().lower(), url)
    linked = set()

    def link_once(provider: Any) -> Optional[str]:
        """The provider's link on its first row only; one link per provider is enough."""
        key = str(provider).strip().lower()
        if key in linked:
            return None
        linked.add(key)
        return link_lookup.get(key)

    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="2F5597")
    money = '"$"#,##0'

    def sheet(title, headers, rows, widths, formats=None):
        ws = wb.create_sheet(title)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center")
        for row in rows:
            ws.append(row)
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        for col_letter, fmt in (formats or {}).items():
            for r in range(2, max(ws.max_row, 2) + 200):
                ws[f"{col_letter}{r}"].number_format = fmt
        ws.freeze_panes = "A2"
        return ws

    ws = sheet(STOCKS, ["Symbol", "Provider", "Units", "Type", "Owner", "Link", "Notes"],
               [[r["symbol"], r["platform"], float(r["units"]), r["type"], r["owner"], link_once(r["platform"]), None]
                for _, r in stocks.iterrows()],
               [12, 18, 12, 14, 14, 40, 40])
    dv = DataValidation(type="list", formula1='"' + ",".join(TYPE_CHOICES) + '"', allow_blank=True, showErrorMessage=False)
    ws.add_data_validation(dv)
    dv.add("D2:D500")

    sheet(CASH, ["Account", "Type", "Owner", "Current Value", "Annual Growth %", "Link", "Notes"],
          [[r["platform"], r.get("type", ""), r.get("owner", ""), float(r["current_value"]), float(r.get("rate_of_return", 1) or 1) - 1,
            link_once(r["platform"]), None]
           for _, r in stable.iterrows()],
          [22, 14, 14, 16, 16, 40, 40], {"D": money, "E": "0.00%"})

    sheet(HOME, ["Property", "Owner", "Estimated Value", "Mortgage Balance", "Value Link", "Mortgage Link", "Notes"],
          [[p.get("name"), p.get("owner"), float(p.get("value", 0)), float(p.get("mortgage_balance", 0)), p.get("url"), p.get("mortgage_url"), None]
           for p in real_estate],
          [20, 12, 18, 18, 40, 40, 30], {"C": money, "D": money})

    if credit_cards is None:
        credit_cards = [{"name": "Example Visa", "owner": "Owner1", "balance": 0, "apr": 0.2499}]
    from net_worth import apr_to_fraction
    sheet(CREDIT, ["Card", "Owner", "Balance", "APR %", "Link", "Notes"],
          [[c.get("name"), c.get("owner"), float(c.get("balance", 0) or 0), apr_to_fraction(c.get("apr")), c.get("url"), None]
           for c in credit_cards],
          [22, 14, 16, 12, 40, 30], {"C": money, "D": "0.00%"})

    readme = wb.active
    readme.title = README
    lines = [
        ("Portfolio Agent: inputs", True),
        ("", False),
        ("Update this Sheet before each report. The program reads it straight from Google Drive.", False),
        ("Keep the tab names and the header rows as they are. The program finds columns by their header names.", False),
        ("", False),
        ("Stocks: one row per holding. Type: ETF, Stock, IRA, Roth-IRA (or your own).", False),
        ("   Change Units when you buy, sell or vest shares. Each report records units, so you can see change over time.", False),
        ("Cash & Fixed Income: savings, CDs, etc. Update Current Value before each run. Annual Growth % is used for the retirement projection.", False),
        ("Home: estimated value and remaining mortgage. Update them when you get a new estimate or statement. Links are optional.", False),
        ("Link columns (optional): the provider's website, which becomes a clickable link in the email and the interactive report.", False),
        ("   Each provider + type + owner is listed as its own account (e.g. Merrill IRA, Merrill Roth-IRA). An account uses the Link on any of its rows;", False),
        ("   without one, it uses any Link given for the same provider. So one link per provider is enough, and you can add more where accounts differ.", False),
        ("Credit Cards: current balance owed on each card (as a positive number). It counts against net worth. APR % and Link are optional.", False),
        ("", False),
        ("Extra columns (like Notes), blank rows and extra tabs are ignored.", False),
    ]
    for text, bold in lines:
        readme.append([text])
        if bold:
            readme.cell(row=readme.max_row, column=1).font = Font(bold=True, size=14)
    readme.column_dimensions["A"].width = 130

    wb.save(path)
    return path


def _load_from_config(config_path: str) -> Dict[str, Any]:
    import yaml
    with open(config_path) as f:
        config = yaml.safe_load(f) or {}
    base = os.path.dirname(os.path.abspath(config_path))

    def resolve(p):
        p = os.path.expanduser(p)
        return p if os.path.isabs(p) else os.path.join(base, p)

    stock_csv = resolve(config.get("stock_portfolio_csv", "csv/stock-portfolio.csv"))
    stable_csv = resolve(config.get("stable_value_accounts_csv", "csv/stable-value-accounts.csv"))
    stocks = pd.read_csv(stock_csv) if os.path.exists(stock_csv) else None
    stable = pd.read_csv(stable_csv) if os.path.exists(stable_csv) else None
    from net_worth import load_real_estate
    real_estate = load_real_estate(config)
    links = config.get("platform_links") or {}
    cards = config.get("credit_cards") or None
    print(f"Read {stock_csv if stocks is not None else 'no stock CSV'}, {stable_csv if stable is not None else 'no stable-value CSV'}, "
          f"{len(real_estate)} properties and {len(links)} links from {config_path}")
    return {"stocks": stocks, "stable": stable, "real_estate": real_estate, "platform_links": links, "credit_cards": cards}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Portfolio Agent Google Sheet inputs.")
    sub = parser.add_subparsers(dest="command", required=True)
    tpl = sub.add_parser("template", help="write a starter .xlsx to import into Google Sheets")
    tpl.add_argument("output", help="path of the .xlsx file to create")
    tpl.add_argument("--from-config", help="pre-fill from this params.yaml and the CSV files it points to")
    tpl.add_argument("--force", action="store_true", help="overwrite the file if it exists")
    check = sub.add_parser("check", help="read the Google Sheet named in params.yaml and print what the program will use")
    check.add_argument("config", nargs="?", default="params.yaml")
    args = parser.parse_args(argv)

    if args.command == "template":
        if os.path.exists(args.output) and not args.force:
            print(f"{args.output} already exists; pass --force to overwrite it.")
            return 1
        data = _load_from_config(args.from_config) if args.from_config else {}
        write_workbook(args.output, **data)
        print(f"Created {args.output}. Upload it to Google Drive and open it with Google Sheets "
              "(or in a new Sheet: File > Import > Upload > Replace spreadsheet).")
        return 0

    import yaml
    with open(args.config) as f:
        config = yaml.safe_load(f) or {}
    if not config.get("google_sheet"):
        print(f"[ERROR] google_sheet is not set in {args.config}")
        return 1
    try:
        data = read_google_sheet(config["google_sheet"], config.get("google_service_account_file"))
    except WorkbookError as e:
        print(f"[ERROR] {e}")
        return 1
    print("Stocks:\n", data["stocks"].to_string(index=False))
    if data["stable"] is not None:
        print("\nCash & fixed income:\n", data["stable"].to_string(index=False))
    print("\nHome:", data["real_estate"])
    print("\nProvider links:", data["platform_links"] or "none found. Add a column headed 'Link' on the Stocks and "
          "Cash & Fixed Income tabs, with each provider's website on one of its rows.")
    print("\nCredit cards:", data["credit_cards"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
