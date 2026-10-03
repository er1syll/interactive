#!/usr/bin/env bash
# Local dev launcher for TwinLab.
#
# Starts PostgreSQL (Docker, port 5433), applies migrations, seeds demo data
# (backend/seed_data; safe to re-run), then runs the
# FastAPI backend (:8000) and the Vite frontend (:5173). Ctrl+C stops the apps;
# the database container keeps running (stop it with: docker compose stop db).
#
# Requires: Docker, uv, npm.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

# --- Preflight ---------------------------------------------------------------
for tool in docker uv npm; do
  if ! command -v "$tool" >/dev/null; then
    echo "✗ $tool not found. Install it first (see README → Run locally)."
    exit 1
  fi
done
if ! docker info >/dev/null 2>&1; then
  echo "✗ Docker is not running. Start Docker Desktop and try again."
  exit 1
fi
# Leftovers from a previous run make Vite or uvicorn fail confusingly. Refuse to start.
for port in 8000 5173; do
  if pids_on_port="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null)" && [ -n "$pids_on_port" ]; then
    echo "✗ Port $port is already in use, probably by a previous run. Stop it with:"
    echo "    kill $(echo "$pids_on_port" | tr '\n' ' ')"
    exit 1
  fi
done

# --- Database ----------------------------------------------------------------
echo "→ Starting PostgreSQL (TimescaleDB + pgvector) on :5433"
( cd "$ROOT" && docker compose --progress quiet up -d --wait db )

echo "→ Installing backend dependencies"
( cd "$BACKEND" && uv sync --quiet )

echo "→ Applying database migrations"
( cd "$BACKEND" && uv run --quiet alembic upgrade head )

echo "→ Seeding the twin catalog, Lab 1 and demo users"
( cd "$BACKEND" && uv run --quiet python -m app.seed )

if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "→ Installing frontend dependencies"
  ( cd "$FRONTEND" && npm ci --no-fund --no-audit )
fi

# --- Processes ---------------------------------------------------------------
pids=()
cleanup() {
  trap - EXIT
  echo ""
  echo "Shutting down (the database keeps running)..."
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# `exec` makes $! the real server process, so cleanup actually stops it.
echo "→ Starting backend on :8000"
( cd "$BACKEND" && exec ./.venv/bin/uvicorn app.main:app --port 8000 --reload --log-level warning ) &
pids+=($!)

echo "→ Starting frontend on :5173"
( cd "$FRONTEND" && exec ./node_modules/.bin/vite --port 5173 --strictPort ) &
pids+=($!)

echo -n "→ Waiting for backend"
for _ in $(seq 1 30); do
  curl -sf -o /dev/null http://localhost:8000/api/health && break
  echo -n "."
  sleep 1
done
echo ""
if ! curl -sf -o /dev/null http://localhost:8000/api/health; then
  echo "✗ Backend didn't come up. Check the output above for errors."
  exit 1
fi
echo "✓ Backend is up:  http://localhost:8000/api/docs"
echo "✓ Open the app:   http://localhost:5173"
echo "──────────────────────────────────────────────────────────────"

wait
