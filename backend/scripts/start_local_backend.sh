#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PYTHON="$BACKEND_DIR/.venv/bin/python"
HOST="${HEREWEGO_HOST:-127.0.0.1}"
PORT="${HEREWEGO_PORT:-8000}"
ADC_FILE="${HOME}/.config/gcloud/application_default_credentials.json"

if [[ ! -x "$PYTHON" ]]; then
  echo "Backend environment is missing. Create backend/.venv and install the project dependencies first." >&2
  exit 1
fi

if [[ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]] && \
    [[ ! -f "$GOOGLE_APPLICATION_CREDENTIALS" ]]; then
  echo "Warning: GOOGLE_APPLICATION_CREDENTIALS does not point to a readable file." >&2
  echo "Image search will be unavailable until the credential path is corrected." >&2
elif [[ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]] && [[ ! -f "$ADC_FILE" ]]; then
  echo "Warning: Google Application Default Credentials were not found." >&2
  echo "Text search will remain available, but image search requires:" >&2
  echo "  gcloud auth application-default login" >&2
fi

cd "$BACKEND_DIR"
echo "Starting herewego API on http://$HOST:$PORT"
exec "$PYTHON" -m uvicorn app.main:app --host "$HOST" --port "$PORT"
