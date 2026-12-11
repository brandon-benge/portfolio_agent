#!/usr/bin/env bash
#
# setup_google.sh: one-time setup so Portfolio Agent can read its inputs
# from a Google Sheet.
#
# What it does (safe to re-run; it reuses anything that already exists):
#   1. Signs you in to Google with the gcloud CLI (opens a browser) if needed
#   2. Creates a Google Cloud project, or uses the one you name with --project
#   3. Enables the Google Sheets API (free; no billing needed)
#   4. Creates a service account, a robot account that can only read what
#      you share with it
#   5. Saves its key to ~/.config/portfolio_agent/service-account.json (owner-only)
#   6. Writes google_service_account_file (and google_sheet, if given) to params.yaml
#   7. Prints the service account's email: share your Sheet with it as Viewer
#
# Requires the Google Cloud CLI:  brew install --cask google-cloud-sdk
#
# Usage:
#   ./setup_google.sh [--sheet URL] [--project PROJECT_ID] [--config params.yaml]
#                     [--key PATH] [--account-name NAME] [--new-key]
#
#   --sheet URL         the Google Sheet with your inputs (adds google_sheet to the config)
#   --project ID        use this existing project instead of creating one
#   --config PATH       config file to update (default: params.yaml)
#   --key PATH          where to save the key (default: ~/.config/portfolio_agent/service-account.json)
#   --account-name NAME service account name (default: portfolio-reader)
#   --new-key           create a new key even if the key file already exists
#
set -euo pipefail

SHEET_URL=""
PROJECT_ID=""
CONFIG="params.yaml"
KEY_PATH="$HOME/.config/portfolio_agent/service-account.json"
SA_NAME="portfolio-reader"
NEW_KEY=0
STATE_FILE="$HOME/.config/portfolio_agent/gcp-project"

die() { echo "ERROR: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --sheet) SHEET_URL="${2:-}"; shift 2 ;;
    --project) PROJECT_ID="${2:-}"; shift 2 ;;
    --config) CONFIG="${2:-}"; shift 2 ;;
    --key) KEY_PATH="${2:-}"; shift 2 ;;
    --account-name) SA_NAME="${2:-}"; shift 2 ;;
    --new-key) NEW_KEY=1; shift ;;
    -h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "Unknown option: $1 (see --help)" ;;
  esac
done

if [ -n "$SHEET_URL" ]; then
  case "$SHEET_URL" in
    https://docs.google.com/spreadsheets/d/*) ;;
    *) die "--sheet must be a Google Sheets link (https://docs.google.com/spreadsheets/d/...)" ;;
  esac
fi
case "$SA_NAME" in
  *[!a-z0-9-]*|"") die "--account-name may only contain lowercase letters, digits and hyphens" ;;
esac

command -v gcloud >/dev/null 2>&1 || die "The Google Cloud CLI (gcloud) is not installed. Install it with:
    brew install --cask google-cloud-sdk
then open a new Terminal window and run this script again."
command -v python3 >/dev/null 2>&1 || die "python3 is required"

# 1. Sign in --------------------------------------------------------------
step "Checking Google sign-in"
ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null | head -n 1 || true)"
if [ -z "$ACCOUNT" ]; then
  echo "A browser window will open. Sign in with the Google account that owns your Sheet."
  gcloud auth login
  ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' | head -n 1)"
fi
[ -n "$ACCOUNT" ] || die "Not signed in to Google."
echo "Signed in as $ACCOUNT"

# 2. Project --------------------------------------------------------------
step "Setting up the Google Cloud project"
if [ -z "$PROJECT_ID" ] && [ -f "$STATE_FILE" ]; then
  PROJECT_ID="$(head -n 1 "$STATE_FILE")"
  echo "Reusing the project from a previous run: $PROJECT_ID"
fi
if [ -n "$PROJECT_ID" ]; then
  gcloud projects describe "$PROJECT_ID" --format='value(projectId)' >/dev/null 2>&1 \
    || die "Project '$PROJECT_ID' was not found, or $ACCOUNT cannot access it."
else
  PROJECT_ID="portfolio-agent-$(python3 -c 'import secrets; print(secrets.token_hex(3))')"
  echo "Creating project $PROJECT_ID"
  if ! gcloud projects create "$PROJECT_ID" --name="Portfolio Agent"; then
    die "Could not create a project. If this is your first Google Cloud project, open
    https://console.cloud.google.com/ once to accept the terms of service, then re-run."
  fi
fi
mkdir -p "$(dirname "$STATE_FILE")"
echo "$PROJECT_ID" > "$STATE_FILE"

# 3. APIs -----------------------------------------------------------------
step "Enabling the Google Sheets API"
gcloud services enable sheets.googleapis.com iam.googleapis.com --project "$PROJECT_ID"

# 4. Service account ------------------------------------------------------
SA_EMAIL="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
step "Setting up the service account $SA_EMAIL"
if gcloud iam service-accounts describe "$SA_EMAIL" --project "$PROJECT_ID" >/dev/null 2>&1; then
  echo "Already exists"
else
  gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT_ID" \
    --display-name="Portfolio Agent (read-only Sheets access)"
fi

# 5. Key ------------------------------------------------------------------
step "Saving the service account key"
if [ -f "$KEY_PATH" ] && [ "$NEW_KEY" -eq 0 ]; then
  KEY_EMAIL="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("client_email",""))' "$KEY_PATH" 2>/dev/null || true)"
  if [ "$KEY_EMAIL" = "$SA_EMAIL" ]; then
    echo "Key already saved at $KEY_PATH (use --new-key to replace it)"
  else
    die "$KEY_PATH already exists for a different account ($KEY_EMAIL).
    Move it away, pass --key with another path, or pass --new-key to replace it."
  fi
else
  mkdir -p "$(dirname "$KEY_PATH")"
  chmod 700 "$(dirname "$KEY_PATH")"
  TMP_KEY="$(dirname "$KEY_PATH")/.new-key.$$"
  trap 'rm -f "$TMP_KEY"' EXIT
  # A brand-new service account can take a few seconds to become usable.
  tries=0
  until (umask 077; gcloud iam service-accounts keys create "$TMP_KEY" \
          --iam-account "$SA_EMAIL" --project "$PROJECT_ID" >/dev/null 2>&1); do
    tries=$((tries + 1))
    [ "$tries" -lt 6 ] || die "Could not create a key for $SA_EMAIL. Run this script again in a minute."
    echo "Waiting for the new account to be ready..."
    sleep 5
  done
  mv -f "$TMP_KEY" "$KEY_PATH"
  chmod 600 "$KEY_PATH"
  echo "Saved to $KEY_PATH (readable only by you)"
fi

# 6. Config ---------------------------------------------------------------
step "Updating $CONFIG"
if [ ! -f "$CONFIG" ]; then
  if [ -f params.example.yaml ] && [ "$CONFIG" = "params.yaml" ]; then
    cp params.example.yaml "$CONFIG"
    echo "Created $CONFIG from params.example.yaml. Fill in your email settings too."
  else
    die "$CONFIG not found (pass --config with the path to your params.yaml)"
  fi
fi
# Show the key path with ~ so the config stays portable between users
KEY_FOR_CONFIG="$KEY_PATH"
case "$KEY_PATH" in "$HOME"/*) KEY_FOR_CONFIG="~${KEY_PATH#"$HOME"}" ;; esac
python3 - "$CONFIG" "$KEY_FOR_CONFIG" "$SHEET_URL" <<'PY'
import re, sys
path, key, sheet = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(path).read()

def set_key(text, name, value):
    line = f"{name}: {value}"
    pattern = re.compile(rf"^#?\s*{name}:.*$", re.M)
    if pattern.search(text):
        return pattern.sub(lambda m: line, text, count=1)
    return text.rstrip("\n") + "\n" + line + "\n"

text = set_key(text, "google_service_account_file", key)
if sheet:
    text = set_key(text, "google_sheet", sheet)
open(path, "w").write(text)
PY
echo "Set google_service_account_file: $KEY_FOR_CONFIG"
[ -z "$SHEET_URL" ] || echo "Set google_sheet: $SHEET_URL"

# 7. Next steps -----------------------------------------------------------
cat <<EOF

Done. One step left that only you can do:

  Share your Google Sheet with this address as a Viewer:

      $SA_EMAIL

  (In the Sheet: Share > add the address > Viewer > uncheck "Notify people" > Share)

EOF
if [ -z "$SHEET_URL" ] && ! grep -qE '^google_sheet:' "$CONFIG"; then
  echo "Then add your Sheet's link to $CONFIG:"
  echo "      google_sheet: https://docs.google.com/spreadsheets/d/<id>/edit"
  echo
fi
echo "Then check that it works:"
echo "      python3 sheet_inputs.py check $CONFIG"
