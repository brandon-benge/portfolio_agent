# Portfolio Agent

Portfolio Agent is a secure, automated portfolio reporting tool for multi-owner, multi-platform investment tracking. It aggregates holdings, fetches historical prices, generates insightful charts (including pie, line, and bar graphs), and produces a visually rich HTML or email report. The workflow is designed for privacy, robust charting, and easy reporting—ideal for individuals or families managing complex portfolios.

## Features
- Reads holdings, cash accounts, home/mortgage and provider links from a shared Google Sheet (or local CSV files)
- Fetches historical prices and calculates growth metrics
- Phone-friendly email: a one-minute summary, key ratios (cash ÷ card balances, debt ÷ assets, loan-to-value, liquid net worth, retirement share, largest single stock) marked Healthy or Watch, a net worth trend, and a button to update the Google Sheet
- Bar and line charts for portfolio analysis, styled to read well on a phone
- Supports secure email delivery via Gmail SMTP (with macOS Keychain integration)
- Downloadable HTML report with all charts embedded
- Net worth: includes home value, mortgage and credit card debt alongside investments and cash
- Change over time: records a dated snapshot of units and net worth on every run, and shows what changed since the last report
- Interactive HTML report attached to the email (filters, hover tooltips, sortable tables, compare any two reports)
- Clickable links to each provider's website in the email and the interactive report
- Configurable via `params.yaml`
- Logging with adjustable verbosity

## Getting Started
To get started, please see the [setup.md](setup.md) file for installation, configuration, and usage instructions.

---

**Note:** This project is intended for personal use and requires Python 3.8+ and a few common data science libraries. All sensitive information is kept out of version control for your security.
