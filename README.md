# Sentinel — Intelligent Observability & Incident Management Platform

Diploma project. It collects OpenTelemetry traces, metrics and logs from microservices (Prometheus, Loki, Tempo),
detects anomalies, correlates them into incidents and ranks root-cause candidates with human-readable explanations.

Start with `docs/01-project-specification.md`; the phase plan is `docs/04-implementation-plan.md`.

## Repository layout

| Path | Contents |
|---|---|
| `docs/` | specification, stack, architecture, plan, methodology, ADRs, dev-log |
| `infra/` | `docker-compose.yml`, `versions.env` (pinned image tags), telemetry configs |
| `platform/` | Python backend (`sentinel` package): API, analytics worker |
| `web/` | React UI |
| `lab/` | demo microservices (Phase 1) |
| `experiments/` | experiment runner and analysis (Phase 5) |

## Quick start (Windows 11 + Docker Desktop)

Prerequisites: Docker Desktop, git, [uv](https://docs.astral.sh/uv/) 0.14, Node.js 26 LTS.

```powershell
Copy-Item .env.example .env
docker compose --env-file infra/versions.env --env-file .env -f infra/docker-compose.yml up -d --wait
```

```powershell
cd platform; uv sync; uv run pytest
```

```powershell
cd web; npm ci; npm run dev
```

More commands are in `CLAUDE.md` → *Commands*.
