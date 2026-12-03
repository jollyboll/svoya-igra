#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python -m venv .venv 2>/dev/null || true
if [ -f .venv/bin/activate ]; then source .venv/bin/activate; fi
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
