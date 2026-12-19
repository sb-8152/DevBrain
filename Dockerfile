# syntax=docker/dockerfile:1

# ---- Frontend build -------------------------------------------------------
FROM node:22-bookworm-slim AS web
WORKDIR /app/frontend
RUN npm install -g pnpm@11
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---- Runtime --------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEVBRAIN_DATA_DIR=/app/data

# git is required by the branch/push workflow; Node keeps the local test
# fallback usable for the bundled JavaScript sample project. The Docker
# sandbox remains optional and is never required for the offline demo.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/app /app/backend/app
COPY demo /app/demo
COPY --from=web /app/frontend/dist /app/frontend/dist

RUN useradd --create-home --shell /bin/bash devbrain \
    && mkdir -p /app/data \
    && chown -R devbrain:devbrain /app

USER devbrain
RUN git config --global user.name "DevBrain Demo" \
    && git config --global user.email "devbrain@example.local"

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/api/health', timeout=3)"

CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]
