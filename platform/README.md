# platform — Sentinel backend

One Python package (`sentinel`), two processes (docs/03 §1):

| Process | Entry point | Role |
|---|---|---|
| `api` | `uvicorn sentinel.api.main:app` | REST API, auth/RBAC, telemetry proxy, incidents, lab control, SSE |
| `analytics-worker` | `python -m sentinel.worker` (Phase 3) | signal loop → detectors → correlation → RCA |

```
src/sentinel/
  api/            FastAPI app; routers/ per domain
  worker/         analytics-worker process
  analytics/      detectors/, correlation/, rca/   (mypy --strict, tests with synthetic series)
  db/             SQLAlchemy models + Alembic       (Phase 2)
  clients/        Prometheus / Loki / Tempo HTTP clients (Phase 2)
  notifications/  e-mail + SSE fan-out              (Phase 4)
```

The import package is `sentinel`, not `platform`: a top-level `platform` package would shadow the
Python standard-library module of the same name.

## Commands

```powershell
uv sync                         # create .venv from uv.lock (Python 3.14)
uv run pytest                   # tests
uv run ruff check .             # lint
uv run ruff format --check .    # format check
uv run mypy                     # strict type check
uv run uvicorn sentinel.api.main:app --reload --port 8000
```
