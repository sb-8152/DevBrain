# Deploying DevBrain

DevBrain is a single-container app: FastAPI serves the API and the built React SPA
from the same origin. The container includes Python 3.12, Git, and Node.js so the
offline demo's local Python and JavaScript tests work without Docker-in-Docker.

## Quick start (self-hosted)

Requires Docker Engine and Docker Compose v2.24+ (the compose file uses the
optional `env_file` form).

```bash
# Optional: copy provider settings. With no keys the app runs in stub mode.
cp .env.example .env

docker compose up --build
# open http://localhost:8000
```

The compose file mounts a named volume at `/app/data`. That directory contains
the SQLite database, cloned sample repositories, and bare Git remotes, so it must
persist across container replacement.

A plain `docker run` is also supported:

```bash
docker build -t devbrain:local .
docker run --rm -p 8000:8000 \
  -e DEVBRAIN_FORCE_STUB=1 \
  -v devbrain-data:/app/data \
  devbrain:local
```

`DEVBRAIN_FORCE_STUB=0` plus provider keys switches the demo to real model calls.
The native runtime requires a configured key; Docker sandbox and auto-fix remain
optional and explicitly fall back to local tests when the container has no
access to a Docker daemon.

## Building and publishing an image

```bash
docker build -t ghcr.io/<owner>/devbrain:latest .
docker push ghcr.io/<owner>/devbrain:latest
```

The app listens on `PORT` when set (default `8000`); the health endpoint is
`/api/health`. Most Docker web hosts set `PORT` automatically; the compose file
maps `8000:8000`.

## Public demo options

### Render / Railway / any Docker web service

1. Point the service at this repository and select Dockerfile builds. The app
   honors the host's `PORT` variable and defaults to `8000`.
2. Attach a persistent disk/volume at `/app/data`.
3. Set `DEVBRAIN_FORCE_STUB=1`, `DEVBRAIN_AUTO_SEED=1`, and
   `DEVBRAIN_DATA_DIR=/app/data`.
4. Set the health check path to `/api/health`.

Persistent disks are usually a paid feature. Without one, the SQLite DB and Git
repositories reset whenever the service restarts.

### Fly.io style volume

Create a volume, deploy the image, and pass the environment above. Mount the
volume at `/app/data` before the first boot. Use an internal port of `8000` and
configure the public service to forward HTTPS to it.

### VPS with Docker

```bash
git clone <your fork> DevBrain
cd DevBrain
docker compose up -d --build
```

Put a TLS-terminating reverse proxy (Caddy, Nginx, or Traefik) in front of port
`8000`. Keep the data volume and database backups off the public filesystem.

## Demo-mode cautions

- **There is no real end-user authentication.** The UI and API use a demo identity
  switch (`X-User: delivery` / `X-User: dev`) to demonstrate dual-space boundaries.
  Host it only with synthetic demo data, and put access control or an allow-list in
  front of any public URL.
- **Keep the public demo in stub mode** unless you are prepared to pay for model
  tokens and monitor usage. The stub is deterministic and needs no API keys.
- **Docker sandbox / auto-fix** requires access to a Docker daemon and the sandbox
  images from `docker/sandbox-*.Dockerfile`. Do not mount a host Docker socket
  into a public demo; let the app use its explicit local-test fallback instead.
- **No real patient, hospital, or proprietary source data** belongs in the demo.

## Persistence and upgrades

Back up the mounted `/app/data` directory (SQLite database, `repos/`, and
`remotes/`). To upgrade, rebuild/pull the image and replace the container while
reusing the same volume. Database schema changes in the current release are
additive and rely on the existing create-all bootstrap; review release notes
before replacing an older database.

## Local verification and live deployment boundary

The repository's CI runs backend tests, frontend typecheck/unit tests, the
production frontend build, Playwright browser tests, a container build, and a
container `/api/health` smoke. Actual public hosting, provider keys, a live
Docker sandbox daemon, and live DSH/Claude CLIs are environment resources and are
not provided by the source tree. Configure them in the target deployment; reports
should state explicitly which live checks were performed.

To live-check an external adapter, configure `DSH_RUNTIME_COMMAND` or
`CLAUDE_AGENT_COMMAND` and run the seven-stage smoke with a runtime override:

```bash
.venv/bin/python scripts/real_smoke.py --runtime deepseek-harness
.venv/bin/python scripts/real_smoke.py --runtime claude-agent
```
