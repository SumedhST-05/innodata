# Deployment Guide

## Production Architecture

The production stack in `docker-compose.prod.yml` runs three services:
1. **`postgres`**: PostgreSQL 16 with persistent volume storage and readiness healthchecks.
2. **`backend`**: FastAPI + Uvicorn (2 workers, non-root user `10001:10001`, JSON logs, PostgreSQL driver `psycopg[binary]`).
3. **`frontend`**: Multi-stage React/Vite production bundle served by `nginx:1.27-alpine`, proxying `/api/*` and `/health` to `backend:8000`.

## Steps to Deploy

### 1. Build the Sandbox Execution Image

Before running challenge validation in containers, build the hardened sandbox image:

```bash
docker build -f docker/sandbox.Dockerfile -t coding-task-factory-sandbox:latest .
```

### 2. Configure Production Environment

Create `.env` from `.env.example` and set strong production values:
- Set `POSTGRES_PASSWORD` (required by `docker-compose.prod.yml`).
- Set `ALLOW_LOCAL_REPO_IMPORT=false` on shared/networked hosts.
- Configure `CORS_ORIGINS` to your exact deployment origin(s).
- Optionally set `AI_PROVIDER=openai`, `AI_MODEL=gpt-4o-mini`, and `AI_API_KEY=...` (or leave `AI_PROVIDER=local` for deterministic repository-grounded generation).

### 3. Launch Production Stack

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Verify health:

```bash
curl -f http://localhost/health
```

## Security Checklist Before Exposure

- Terminate TLS/HTTPS via a reverse proxy or load balancer in front of Nginx.
- Restrict access to `/var/run/docker.sock` and use dedicated sandbox host nodes or rootless Docker / gVisor / Kata Containers in multi-tenant environments.
- Keep `ALLOW_LOCAL_REPO_IMPORT=false` unless running in a trusted single-user workspace with `ALLOWED_LOCAL_REPO_ROOTS` configured.
- Ensure authentication/RBAC is added in front of the dashboard before exposing to untrusted public networks.
