#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PYTHON="$BACKEND_DIR/.venv/bin/python"
PORT="${HEREWEGO_PORT:-8000}"

if [[ ! -x "$PYTHON" ]]; then
  echo "Backend environment is missing. Create backend/.venv and install the project dependencies first." >&2
  exit 1
fi

if [[ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]]; then
  if [[ ! -f "$GOOGLE_APPLICATION_CREDENTIALS" ]]; then
    echo "GOOGLE_APPLICATION_CREDENTIALS does not point to a readable file." >&2
    exit 1
  fi
elif ! command -v gcloud >/dev/null 2>&1 || \
    ! gcloud auth application-default print-access-token >/dev/null 2>&1; then
  echo "Google Cloud credentials are unavailable." >&2
  echo "Run: gcloud auth application-default login" >&2
  exit 1
fi

cd "$BACKEND_DIR"
echo "Starting herewego API on http://0.0.0.0:$PORT"
exec "$PYTHON" -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
