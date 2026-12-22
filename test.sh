#!/usr/bin/env bash
# Runs every test (pytest + Playwright e2e) inside a container, so only Docker is needed. The running app is not touched.
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Docker is not installed or not on PATH."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start it with: sudo systemctl start docker"; exit 1; }

echo "Building the test image - slow the first time..."
docker build --network=host -q -f tests.Dockerfile -t traderz-tests . >/dev/null
if docker run --rm traderz-tests; then echo; echo "ALL TESTS PASSED"; else echo; echo "SOME TESTS FAILED, see above"; exit 1; fi
