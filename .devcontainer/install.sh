#!/bin/bash
set -euo pipefail
if ! command -v pdftotext >/dev/null; then
    sudo apt-get update
    sudo apt-get install --no-install-recommends -y poppler-utils
fi
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python prepare_model.py
