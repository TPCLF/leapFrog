#!/usr/bin/env bash
set -euo pipefail

# ensure we're running in a Python virtual environment
if [[ -z "${VIRTUAL_ENV-}" ]]; then
    echo "ERROR: no Python virtual environment detected."
    echo "Create one with: python3 -m venv .venv && source .venv/bin/activate"
    exit 1
fi

uvicorn app.main:app --host "${ORCH_HOST:-0.0.0.0}" --port "${ORCH_PORT:-8000}"
