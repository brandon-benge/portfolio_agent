#!/bin/bash
source venv/bin/activate
CONFIG_PATH=${1:-params.yaml}
python main.py "$CONFIG_PATH"
