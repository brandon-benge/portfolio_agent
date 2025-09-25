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
pip install -r requirements.txt
```

## 4. Configure Your Data Files

- Copy the example files and fill in your own data:

```
cp params.example.yaml params.yaml
mkdir -p csv
cp csv/stock-portfolio.example.csv csv/stock-portfolio.csv
cp csv/non_stock_accounts.example.csv csv/stable-value-accounts.csv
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
