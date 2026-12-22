#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH="$PWD/shared:$PWD/backend" .venv/bin/uvicorn app.main:app --app-dir backend --reload --port 8000
