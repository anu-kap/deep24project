#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

BACKEND_PID=""
cleanup() {
  if [ -n "$BACKEND_PID" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  exit 0
}
trap cleanup SIGINT SIGTERM EXIT

echo "Starting backend on http://localhost:4000 ..."
cd "$ROOT/backend"
python3 -m uvicorn main:app --reload --port 4000 &
BACKEND_PID=$!
cd "$ROOT"

# Give backend a moment to bind
sleep 2

echo "Starting frontend on http://localhost:5173 ..."
cd "$ROOT/frontend"
npm run dev
