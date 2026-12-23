#!/bin/bash
# Starts the database (Docker), the OpenCV engine and the web app. Ctrl+C stops the last two.
set -e
cd "$(dirname "$0")"

for port in 8010 5173; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use, so AirControl is probably running already."
    echo "Try http://localhost:5173, or stop the other copy first (Ctrl+C in its terminal)."
    exit 1
  fi
done

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Open Docker Desktop, wait until it is ready, then try again."
  exit 1
fi
[ -f .env ] || sed "s/change_me/$(openssl rand -hex 16)/" .env.example > .env
if [ ! -d backend/.venv ]; then
  echo "First run: installing the Python packages..."
  python3.12 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
[ -d frontend/node_modules ] || (cd frontend && npm ci)

docker compose up -d --wait

trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010) &
API=$!
until curl -sf http://127.0.0.1:8010/api/health >/dev/null; do
  kill -0 $API 2>/dev/null || { echo "The engine could not start. See the message above."; exit 1; }
  sleep 0.5
done
(cd frontend && exec node node_modules/vite/bin/vite.js) &
echo "AirControl AI: http://localhost:5173"
wait
