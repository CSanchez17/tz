#!/usr/bin/env bash
# Rebuilds and redeploys the Traderz stack (PostgreSQL + app) from a WSL/Linux shell. Data in the pgdata volume is kept.
set -euo pipefail
cd "$(dirname "$0")"
export BUILDX_NO_DEFAULT_ATTESTATIONS=1   # no provenance manifest, so unchanged code gives the same image ID

command -v docker >/dev/null || { echo "Docker is not installed or not on PATH."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start it with: sudo systemctl start docker"; exit 1; }
[ -f backend/.env ] || echo "Note: backend/.env not found, starting with defaults."

echo "Building and starting the stack..."
if ! docker compose up -d --build --remove-orphans --wait; then
  echo "Deploy failed. Recent app logs:"
  docker compose logs --tail 50 app
  exit 1
fi

# Compose can keep the old app container after a rebuild (seen with Docker Engine's containerd image store), so check.
if [ "$(docker compose ps -q app | xargs docker inspect -f '{{.Image}}')" != "$(docker image inspect -f '{{.Id}}' traderz:latest)" ]; then
  echo "App container runs an older image, recreating it..."
  docker compose up -d --no-deps --force-recreate --wait app
fi

docker image prune -f >/dev/null
docker compose ps
echo
echo "Traderz is up: http://localhost:${APP_PORT:-8500}"
