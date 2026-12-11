#!/bin/bash

# Load the config to get the venv path
CONFIG_PATH=${1:-params.yaml}

# Extract venv path from config using grep/sed (default to 'venv' if not found)
if [ -f "$CONFIG_PATH" ]; then
    VENV_PATH=$(grep "^python_venv_path:" "$CONFIG_PATH" | sed 's/^python_venv_path:[[:space:]]*//' | tr -d '\r')
    # If empty or not found, use default
    if [ -z "$VENV_PATH" ]; then
        VENV_PATH="venv"
    fi
else
    VENV_PATH="venv"
fi

# Check if virtual environment exists
if [ ! -d "$VENV_PATH" ]; then
    echo "Error: Virtual environment not found at $VENV_PATH"
    echo "Please create it with: python3 -m venv $VENV_PATH"
    exit 1
fi

# Check if activation script exists
if [ ! -f "$VENV_PATH/bin/activate" ]; then
    echo "Error: Virtual environment activation script not found at $VENV_PATH/bin/activate"
    exit 1
fi

# Activate the virtual environment
source "$VENV_PATH/bin/activate"

# Check if required packages are installed, if not install them
python3 -c "import yfinance, yaml, pandas, matplotlib, PIL, gspread, openpyxl" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "Installing required packages..."
    python3 -m pip install -r requirements.txt
    if [ $? -ne 0 ]; then
        echo "Error: Failed to install required packages"
        exit 1
    fi
fi

python3 main.py "$CONFIG_PATH"
