#!/usr/bin/env bash
# Back up uploaded files, extracted images and the vector index to ./backups.
set -euo pipefail
mkdir -p backups
ts=$(date +%Y%m%d-%H%M)
for v in app_data qdrant_data; do
  vol=$(docker volume ls -q | grep "_${v}$" | head -1)
  docker run --rm -v "$vol":/v -v "$PWD/backups":/b alpine tar czf "/b/${v}-${ts}.tgz" -C /v .
done
ls -lh backups
