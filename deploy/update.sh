#!/usr/bin/env bash
# Pull the latest code and rebuild. Run from the repo root on the VPS.
# Uses COMPOSE_FILE from .env (see .env.example).
set -euo pipefail
git pull --ff-only
docker compose up -d --build
docker image prune -f
docker compose ps
