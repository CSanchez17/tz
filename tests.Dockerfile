# Test runner: Playwright e2e + pytest in one container, so a PC with only Docker can run every test.
# Usage: test.bat (Windows) or ./test.sh (WSL/Linux).
FROM mcr.microsoft.com/playwright:v1.66.0-noble
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY backend /app/backend
COPY frontend /app/frontend
CMD ["bash", "-c", "cd /app/backend && .venv/bin/python -m pytest -q && cd /app/frontend && npm run test:e2e -- --reporter=list"]
