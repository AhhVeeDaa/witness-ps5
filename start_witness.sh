#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PORT="${WITNESS_PORT:-8788}"
HOST="${WITNESS_HOST:-127.0.0.1}"

cd "$ROOT"
python3 runtime/launch.py --verify-only >/dev/null
echo "Starting WITNESS on http://${HOST}:${PORT}/"
exec python3 runtime/launch.py --host "$HOST" --port "$PORT"
