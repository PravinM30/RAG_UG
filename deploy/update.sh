#!/usr/bin/env bash
# Pull the latest code and rebuild. Run from the repo root on the VPS.
set -euo pipefail
git pull --ff-only
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
docker image prune -f
docker compose -f docker-compose.prod.yml ps
