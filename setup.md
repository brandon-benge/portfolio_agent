# Project Setup Guide

Follow the steps in order. Step 5 is the only place you choose between two options. Everything else applies to everyone.

**Overview**

1. Clone the repository
2. Create a virtual environment
3. Install dependencies
4. Create `params.yaml` and set up Gmail
5. Choose where your data lives: **Option A, Google Sheet (recommended)** *or* **Option B, local CSV files**
6. Run it

The [Reference](#reference) section at the end covers optional settings (home and mortgage, credit cards, provider links, history, custom config path). You don't need it to get running.

> On a Mac, use `python3` (and `python3 -m pip`), not `python` or `pip`.

## 1. Clone the Repository

```sh
git clone https://github.com/brandon-benge/portfolio_agent.git
cd portfolio_agent
```

## 2. Create and Activate a Virtual Environment

```sh
python3 -m venv venv
source venv/bin/activate
```

## 3. Install Dependencies

```sh
python3 -m pip install -r requirements.txt
```

## 4. Create `params.yaml` and Set Up Gmail

`params.yaml` holds your settings (email, retirement year, Gmail). You need it whichever option you pick in step 5. It's git-ignored, so it never leaves your computer.

```sh
cp params.example.yaml params.yaml
```

Open `params.yaml` and fill in your email address(es) and retirement year.

### Store the Gmail app password in the macOS Keychain

The report is sent through Gmail. The password goes in the Keychain. **Never put it in `params.yaml` or any other file.**

1. **Create a Gmail app password:** go to https://myaccount.google.com/apppasswords (2-Step Verification must be on) and create one with any name, e.g. "portfolio agent". Google shows a 16-character password once.
2. **Save it in the Keychain:**
   ```sh
   security add-generic-password -a <your-mac-username> -s gmail_email -w '<your-app-password>'
   ```
   Replace `<your-mac-username>` with your Mac login name (run `whoami` if unsure) and `<your-app-password>` with the password from step 1.
3. **Check it's stored** (this should print the password):
   ```sh
   security find-generic-password -a <your-mac-username> -s gmail_email -w
   ```
4. **In `params.yaml`:**
   ```yaml
   use_gmail_smtp: true
   gmail_email: youraddress@gmail.com
   gmail_keychain_user: your-mac-username   # your Mac login name
   gmail_keychain_service: gmail_email      # the -s name used above
   ```

## 5. Choose Where Your Data Lives

Pick **one**:

| | Option A: Google Sheet (recommended) | Option B: Local CSV files |
|---|---|---|
| Where data lives | One Google Sheet you and your family edit | CSV files plus `params.yaml` on this computer |
| Who can edit | Anyone you share the Sheet with | Only you, on this computer |
| One-time setup | About 10 minutes | About 2 minutes |

**How the program decides:** if `params.yaml` has a `google_sheet:` line, it reads the Sheet and ignores the CSV files. If not, it reads the CSV files. That one line is the only switch. In Option A the setup script adds it for you. To go back to CSV files, delete or comment out (`#`) that line.

### Option A: Google Sheet (recommended)

All inputs (stocks, cash and fixed income, home and mortgage, provider links, credit cards) live in one Google Sheet. The program only ever has read-only access to it.

#### A1. Create the Sheet

1. Make a starter file:
   ```sh
   python3 sheet_inputs.py template portfolio-inputs.xlsx
   ```
   If you already have CSV files from Option B, pre-fill it from them instead:
   `python3 sheet_inputs.py template portfolio-inputs.xlsx --from-config params.yaml`
2. Upload `portfolio-inputs.xlsx` to https://drive.google.com. Right-click it and choose **Open with > Google Sheets**, then **File > Save as Google Sheets**. Delete the uploaded .xlsx afterwards so there's only one copy.
3. The Sheet has these tabs: **Stocks**, **Cash & Fixed Income**, **Home**, **Credit Cards** (plus **Read Me**). Fill in your data. Keep the tab names and header rows. Extra columns like *Notes* are fine.
4. Optional: share it with your family as **Editors** (the **Share** button, top right).

Skip A1 if you already have the Sheet.

#### A2. Copy the Sheet's link

Open the Sheet in your browser and copy the whole address from the address bar. It looks like this:

```
https://docs.google.com/spreadsheets/d/1a2B3c4D5e6F7g8H9i0JkLmNoPqRsTuVwXyZ/edit#gid=0
                                       └──────────── the Sheet ID ────────┘
```

The **Sheet ID** is the long part between `/d/` and the next `/`. Wherever this guide shows `https://docs.google.com/spreadsheets/d/<id>/edit`, paste your whole copied link. Anything after the ID, such as `/edit#gid=0`, is fine to leave in.

#### A3. Give the program read-only access (one time)

The program signs in as a Google *service account*: a robot account that can only see files you share with it. (A personal Google login would need re-approving every 7 days for a personal script like this. A service-account key doesn't.)

**Automatic (recommended):**

1. Install the Google Cloud CLI:
   ```sh
   brew install --cask google-cloud-sdk
   ```
   It asks for confirmation: type `y` and press Return. It may also ask for your Mac password (nothing shows as you type; that's normal). When it finishes, **close Terminal and open a new window**, `cd` back to the project folder, and run `source venv/bin/activate` again.
2. Run the setup script with the link from A2 (keep the quotes):
   ```sh
   ./setup_google.sh --sheet "https://docs.google.com/spreadsheets/d/<id>/edit"
   ```
   A browser opens for you to sign in to Google and click **Allow**. The script then creates a Google Cloud project, turns on the Sheets API, creates a read-only service account, saves its key to `~/.config/portfolio_agent/service-account.json` (readable only by you), and adds these two lines to `params.yaml`:
   ```yaml
   google_sheet: https://docs.google.com/spreadsheets/d/<id>/edit
   google_service_account_file: ~/.config/portfolio_agent/service-account.json
   ```
   It's safe to run again. Run `./setup_google.sh --help` for options.
3. At the end, the script prints an email address ending in `iam.gserviceaccount.com`. In the Sheet, click **Share**, paste that address, set it to **Viewer**, untick **Notify people**, and click **Share**.
4. Check that it works:
   ```sh
   python3 sheet_inputs.py check params.yaml
   ```
   It lists what it read from each tab. If it says *permission denied*, step 3 hasn't been done yet.

If this is your first Google Cloud project and the script says it couldn't create one, open https://console.cloud.google.com/ once to accept the terms, then run the script again.

<details>
<summary><b>Manual alternative</b> (instead of steps 1–2 above, if you'd rather click through the Cloud Console)</summary>

1. Go to https://console.cloud.google.com/ and create a project (e.g. "portfolio-agent").
2. **APIs & Services > Library**: enable **Google Sheets API**.
3. **IAM & Admin > Service Accounts > Create service account** (any name, no roles needed).
4. Open it, then **Keys > Add key > Create new key > JSON**. A .json file downloads.
5. Move the key somewhere private, outside this project, and lock it down:
   ```sh
   mkdir -p ~/.config/portfolio_agent
   mv ~/Downloads/<downloaded-key>.json ~/.config/portfolio_agent/service-account.json
   chmod 600 ~/.config/portfolio_agent/service-account.json
   ```
6. Add these two lines to `params.yaml`, using your link from A2:
   ```yaml
   google_sheet: https://docs.google.com/spreadsheets/d/<id>/edit
   google_service_account_file: ~/.config/portfolio_agent/service-account.json
   ```
7. Continue with steps 3 and 4 above (share with the service account's email, then check). The email is shown on the service account's page in the Console.

</details>

Treat the key file like a password. Anyone who has it can read the Sheet. To revoke access, delete the key in the Cloud Console or unshare the Sheet.

**Tips for editing the Sheet:** keep *Annual Growth %* formatted as a percentage (e.g. 4.50%). Change *Units* when you buy, sell or vest shares; each report records them, so changes show up over time.

You're done with step 5. Go to [step 6](#6-run-it).

### Option B: Local CSV files

1. Copy the example CSV files:
   ```sh
   mkdir -p csv
   cp csv/stock-portfolio.example.csv csv/stock-portfolio.csv
   cp csv/stable-value-accounts.example.csv csv/stable-value-accounts.csv
   ```
2. Edit the two CSV files with your holdings and cash/fixed-income accounts.
3. Make sure `params.yaml` has **no** `google_sheet:` line (the example has it commented out, which is fine).
4. Optional: keep the CSV files somewhere else by adding their full paths to `params.yaml`:
   ```yaml
   stock_portfolio_csv: /full/path/to/your/stock-portfolio.csv
   stable_value_accounts_csv: /full/path/to/your/stable-value-accounts.csv
   ```
   Without these lines, the program uses `csv/stock-portfolio.csv` and `csv/stable-value-accounts.csv`. Relative paths are relative to the project folder.

In Option B, the home and mortgage, credit cards and provider links go in `params.yaml` (see [Reference](#reference)).

## 6. Run It

```sh
./run.sh
```

It installs anything missing, builds the report and emails it.

---

## Reference

Optional settings. Each one says where it goes for Option A (Sheet) and Option B (CSV).

**Sheet tabs win:** with Option A, the Sheet's tabs are used and the matching `params.yaml` settings are ignored. The exceptions: an empty **Home** tab, empty *Link* columns, or a missing **Credit Cards** tab falls back to `params.yaml`. (An empty Credit Cards tab means no card debt.)

### Net worth: home and mortgage

- **Option A:** the **Home** tab.
- **Option B:** in `params.yaml`:
  ```yaml
  real_estate:
    - name: Primary home
      value: 500000
      mortgage_balance: 300000
      owner: Joint
  ```

Net worth = investments + cash/fixed income + home value − mortgage − credit card debt. Update the numbers whenever you have a new estimate or statement. They appear at the top of the email and in the interactive report. The retirement projection covers investments and cash only, not the home.

### Credit card debt

- **Option A:** the **Credit Cards** tab: *Card*, *Owner*, *Balance* (amount owed, as a positive number), and optionally *APR %* and *Link*. If your Sheet was made before this tab existed, add a tab named **Credit Cards** with the header row `Card | Owner | Balance | APR % | Link`.
- **Option B:** `credit_cards:` in `params.yaml` (see `params.example.yaml`).

Balances count against net worth. By default the report assumes cards are **paid in full each month**: it shows the current statement balances as "paid in full monthly", with no interest estimate and no warning. If you ever carry a balance, add `credit_cards_carry_balance: true` to `params.yaml`; the report then shows each card's estimated monthly interest (balance × APR ÷ 12), the change since the last report, and a Watch note.

### Key ratios

The email's **Key ratios** card marks each ratio ✓ Healthy or ⚠ Watch using common rules of thumb: cash at least 1× card balances, debt under 50% of assets, loan-to-value under 80%, and no single company (not counting funds like VOO) over 10% of investments. Liquid net worth and retirement share are shown for context, without a label.

### Links to your providers

- **Option A:** the *Link* column on the **Stocks** and **Cash & Fixed Income** tabs (it can also be headed *Login Link*). Each row's link is used for that account (provider + type + owner), so every account in "Your accounts" is clickable. (A **Providers** tab from an older Sheet is still read, but you can delete it once the Link columns are filled in.)
- **Option B:** in `params.yaml`:
  ```yaml
  platform_links:
    Fidelity: https://www.fidelity.com/
    Vanguard: https://investor.vanguard.com/
  ```

"Your Accounts" lists each **account** separately: provider + type + owner, e.g. *Merrill IRA*, *Merrill Roth-IRA*, *Merrill Stock*, *Vanguard ETF* (one per owner) and each cash row. An account uses the Link on any of its rows. Without one, it uses any Link given for the same provider. So one link per provider is enough, and you can add a different link where an account has its own page. In Option B, a `link` column in the CSV files works the same way, and `platform_links` names must match the *platform* in your holdings (case doesn't matter). A home entry can also have a `url` (a home-value estimate page) and a `mortgage_url` (your mortgage servicer). Links appear in the email's "Your Accounts" list and tables, and in the interactive report. Providers without a link are still listed, so you can see what's missing. Only `http://` and `https://` links are accepted. Use the address you'd type yourself, not one copied from an email.

### History and the interactive report

Both options work the same way here.

- Each run saves a dated snapshot to `history/` (git-ignored): `holdings_history.csv` (units, price and value per holding) and `net_worth_history.csv`. Re-running on the same day replaces that day's snapshot. These files are your record of change over time, so back them up and don't delete them.
- The email includes an attachment named like `Portfolio report - Dec 11, 2026.html` (a box near the top of the email points to it). Open it in a web browser (desktop works best; on a phone, save it to Files and open it in Safari). You can filter by owner, platform, type or symbol, hover over charts, sort tables, and compare any two past reports. A copy is also saved in `output/` as `portfolio_report_YYYY-MM-DD.html`.
- To add past figures (for example, totals backfilled from older emailed reports), run `python3 history.py import past.csv`. It adds rows for dates not already recorded and never overwrites existing ones.
- Settings: `record_history`, `history_dir`, `interactive_report`, `report_output_dir` (see `params.example.yaml`).

### Using a different config file

```sh
./run.sh /path/to/your/params.yaml
```

Without an argument, `params.yaml` in the project folder is used. The setup script takes `--config /path/to/your/params.yaml` too.

## Notes

- `params.yaml`, `csv/*`, `history/` and `output/` are git-ignored and stay on your computer. Don't share them.
- The service-account key lives outside the project, in `~/.config/portfolio_agent/`, and never goes in the repository.
