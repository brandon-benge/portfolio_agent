# Project Setup Guide

This guide will help you set up your own local environment for this project without exposing sensitive data.

## 1. Clone the Repository

```
git clone https://github.com/brandon-benge/portfolio_agent.git
cd portfolio_agent
```

## 2. Create and Activate a Virtual Environment

```
python3 -m venv venv
source venv/bin/activate
```

## 3. Install Dependencies

```
python3 -m pip install -r requirements.txt
```

## 4. Keep Your Inputs in a Shared Google Sheet (recommended)

All inputs (stocks, cash & fixed income, home and mortgage, provider links) can live in one Google Sheet that you and your family edit together. The program reads it with read-only access each time it runs.

### 4a. Create the Sheet

1. Make a starter file. If you already use the CSV files, pre-fill it from them:
   ```
   python3 sheet_inputs.py template portfolio-inputs.xlsx --from-config params.yaml
   ```
   (or `python3 sheet_inputs.py template portfolio-inputs.xlsx` for example rows only).
2. Upload it to Google Drive. Right-click it and choose **Open with > Google Sheets**, then **File > Save as Google Sheets**. Delete the uploaded .xlsx afterwards so there's only one copy.
3. Tabs: **Stocks**, **Cash & Fixed Income**, **Home**, **Providers**, **Credit Cards** (plus a **Read Me**). Keep the tab names and header rows. Extra columns like *Notes* are fine.
4. Share the Sheet with your family as **Editors**.

### 4b. Give the program read-only access (one time)

The program signs in as a Google *service account*, a robot account that can only see what you share with it. A personal Google login would need re-approving every 7 days for a personal script like this. A service account key doesn't.

**Automatic (recommended):**

1. Install the Google Cloud CLI, then open a new Terminal window:
   ```sh
   brew install --cask google-cloud-sdk
   ```
2. From the project folder, run (paste your Sheet's link):
   ```sh
   ./setup_google.sh --sheet "https://docs.google.com/spreadsheets/d/<id>/edit"
   ```
   It opens a browser for you to sign in to Google. Then it creates a project, enables the Sheets API, creates a read-only service account, saves its key to `~/.config/portfolio_agent/service-account.json` (readable only by you), and updates `params.yaml`. It's safe to re-run. Run `./setup_google.sh --help` for options.
3. Share the Sheet with the email address the script prints (it ends in `iam.gserviceaccount.com`) as **Viewer**.
4. Check it: `python3 sheet_inputs.py check params.yaml`

If this is your first Google Cloud project and the script says it couldn't create one, open https://console.cloud.google.com/ once to accept the terms, then run it again.

**Manual (if you'd rather click through it):**

1. Go to https://console.cloud.google.com/ and create a project (e.g. "portfolio-agent").
2. **APIs & Services > Library**: enable **Google Sheets API**.
3. **IAM & Admin > Service Accounts > Create service account** (any name, no roles needed).
4. Open it, go to **Keys > Add key > Create new key > JSON**. A .json file downloads.
5. Move the key somewhere private, outside this project, and lock it down:
   ```sh
   mkdir -p ~/.config/portfolio_agent
   mv ~/Downloads/<downloaded-key>.json ~/.config/portfolio_agent/service-account.json
   chmod 600 ~/.config/portfolio_agent/service-account.json
   ```
6. Share the Google Sheet with the service account's email as **Viewer**.
7. In `params.yaml`:
   ```yaml
   google_sheet: https://docs.google.com/spreadsheets/d/<id>/edit
   google_service_account_file: ~/.config/portfolio_agent/service-account.json
   ```
8. Check it: `python3 sheet_inputs.py check params.yaml`

Treat the key file like a password. Anyone who has it can read the Sheet. To revoke access, delete the key in the Cloud Console or unshare the Sheet.

**Tips for editing the Sheet:** keep *Annual Growth %* formatted as a percentage (e.g. 4.50%). Change *Units* when you buy, sell or vest shares; each report records them, so changes show up over time.

## 4-alt. Or Configure Local Data Files

- Copy the example files and fill in your own data:

```
cp params.example.yaml params.yaml
mkdir -p csv
cp csv/stock-portfolio.example.csv csv/stock-portfolio.csv
cp csv/stable-value-accounts.example.csv csv/stable-value-accounts.csv
```
- Edit `params.yaml` and the CSV files in the `csv/` directory with your own email, retirement year, and portfolio info.

## 4.1. Customizing Data File Locations

You can now specify the full path to your portfolio CSV files in `params.yaml`. This allows you to keep your data files anywhere on your system, not just in the project directory.

Add or edit these keys in your `params.yaml`:

```yaml
stock_portfolio_csv: /full/path/to/your/stock-portfolio.csv
stable_value_accounts_csv: /full/path/to/your/stable-value-accounts.csv
```

- If these keys are not set, the defaults are:
  - `csv/stock-portfolio.csv`
  - `csv/stable-value-accounts.csv`
- You can use absolute or relative paths.
- This applies to both running with `./run.sh` and calling `main.py` directly.

## 4.2. Passing a Custom Config File

You can also pass a custom config file to the workflow:

```
./run.sh /path/to/your/params.yaml
```

If no config file is provided, `params.yaml` in the project root is used by default.

## 4.3. Net Worth (Home and Mortgage)

With the Google Sheet, use the **Home** tab. Otherwise, add your home's estimated value and remaining mortgage balance to `params.yaml`:

```yaml
real_estate:
  - name: Primary home
    value: 500000
    mortgage_balance: 300000
    owner: Joint
```

Net worth = investments + cash/fixed income + home value − mortgage − credit card debt. Update the two numbers whenever you have a new estimate or statement. They appear at the top of the email and in the interactive report. The retirement projection still covers investments and cash only, not the home.

## 4.3.1. Credit Card Debt

With the Google Sheet, use the **Credit Cards** tab: *Card*, *Owner*, *Balance* (amount owed, as a positive number), and optionally *APR %* and *Link*. Without the Sheet, use `credit_cards:` in `params.yaml` (see `params.example.yaml`). Balances count against net worth. The email and interactive report show each card, its APR and estimated monthly interest (balance × APR ÷ 12), and each run records the total, so you can watch it go down.

If your Sheet was created before this tab existed, add a tab named **Credit Cards** with the header row `Card | Owner | Balance | APR % | Link`. Without that tab, the program uses `credit_cards` from `params.yaml`, if any.

## 4.4. Links to Your Providers

With the Google Sheet, use the **Providers** tab. Otherwise, add each provider's website so you can click straight through to see the money:

```yaml
platform_links:
  Fidelity: https://www.fidelity.com/
  Vanguard: https://investor.vanguard.com/
```

- Names must match the `platform` column in your CSV files (case doesn't matter).
- A `real_estate` entry can also have `url` (a home-value estimate page) and `mortgage_url` (your mortgage servicer).
- The links appear in the email's "Your Accounts" list and in the tables, and in the interactive report's "Your accounts" section, which also shows how much is at each provider. Providers without a link are listed so you know what's missing.
- Only `http://` and `https://` links are accepted. Use the address you'd type yourself, not one copied from an email.

## 4.5. History and the Interactive Report

- Each run saves a dated snapshot to `history/` (git-ignored): `holdings_history.csv` (units, price and value per holding) and `net_worth_history.csv`. Re-running on the same day replaces that day's snapshot. These files are your record of change over time, so back them up and don't delete them. Update the units in `stock-portfolio.csv` when you buy, sell or vest shares. The next report will show what changed.
- The email includes an attachment, `portfolio_report_YYYY-MM-DD.html`. Open it in a web browser (desktop works best; on a phone, save it to Files and open it in Safari) to filter by owner, platform, type or symbol, hover over charts, sort tables, and compare any two past reports. A copy is also saved in `output/`.
- To add past figures (for example, totals backfilled from older emailed reports), run `python3 history.py import past.csv`. It adds rows for dates not already recorded and never overwrites existing ones.
- Settings: `record_history`, `history_dir`, `interactive_report`, `report_output_dir` (see `params.example.yaml`).

## 5. Run the Project

```
./run.sh
```


## 6. Set Up Gmail SMTP Password in macOS Keychain

To securely send email via Gmail SMTP, you must store your Gmail app password in the macOS Keychain. **Never put your password in `params.yaml` or any file.**

### Steps:

1. **Generate an app password for Gmail:**
   - Go to https://myaccount.google.com/security
   - Under "Signing in to Google," select "App passwords" (you may need to enable 2-Step Verification first).
   - Generate a new app password for "Mail" and "Mac" (or any name you choose).

2. **Add your Gmail app password to the Keychain:**
   - Open Terminal and run:
     ```sh
     security add-generic-password -a <your-mac-username> -s gmail_email -w '<your-app-password>'
     ```
   - Replace `<your-mac-username>` with your Mac login name (e.g., `brandonbenge`).
   - Replace `<your-app-password>` with the password you generated in step 1.

3. **Verify the password is stored:**
   - Run:
     ```sh
     security find-generic-password -a <your-mac-username> -s gmail_email -w
     ```
   - This should print your app password.

4. **Your `params.yaml` should have:**
   ```yaml
   use_gmail_smtp: true
   gmail_email: youraddress@gmail.com
   gmail_keychain_user: your-mac-username   # Your Mac login name
   gmail_keychain_service: gmail_email      # The service name you used in the keychain command (should be 'gmail_email')
   ```

**Never put your password in `params.yaml`.**

The application will automatically fetch the password from your keychain using your username and service name when sending email via Gmail SMTP.

## Notes
- The files `params.yaml` and all files in the `csv/` directory are in `.gitignore` and will not be tracked by git.
- Do not share your customized `params.yaml` or any CSV files in the `csv/` directory.
- For email functionality, you may need to configure SMTP settings in your code or use a mock for local testing.
