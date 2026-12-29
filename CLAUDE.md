# CLAUDE.md — Sentinel (Intelligent Observability & Incident Management Platform)

Diploma project. Everything (code, comments, docs, commits, UI text) is in **English**.

## Read first
- `docs/01-project-specification.md` — requirements (FR-xx / NFR-xx IDs)
- `docs/02-technology-stack.md` — pinned versions. **Do not change a major version without writing an ADR.**
- `docs/03-architecture.md` — components, data model, ports, fault scenarios
- `docs/04-implementation-plan.md` — phases. **Work on one phase only, the one the user names.**
- `docs/05-research-methodology.md` — experiments that the code must make possible

## Golden rules
1. Use only off-the-shelf storage (Prometheus, Loki, Tempo). Our code = analytics, correlation, RCA, incidents, UI.
2. Config for Tempo 3.x / Loki 3.7 / Prometheus 3.x / Collector contrib must follow the docs **of that exact version** (Tempo 3 config differs from 2.x tutorials).
3. Pin versions: lockfiles committed, image tags with patch version in `infra/versions.env`. Never `latest`.
4. Every detection and RCA result must carry a human-readable explanation (NFR-06).
5. All timestamps UTC `timestamptz`; convert only in the browser.
6. No secrets in git. `.env.example` only.
7. Ground truth matters: anything that injects a fault MUST write `fault_injections` with exact start/end.

## Logging decisions and problems (thesis material — mandatory)
- When something fails, needs a workaround, or a technology is replaced: append an entry to `docs/dev-log.md` using its template.
- When a design/technology decision changes: add `docs/adr/ADR-NNNN-title.md` (template in `docs/adr/ADR-0000-template.md`) and update the table in `docs/02-technology-stack.md` §6.
- At the end of each phase: summary entry in `docs/dev-log.md`, then git tag `phase-N`.

## Conventions
- Python 3.14, managed by `uv`; `ruff` (lint+format), `mypy --strict` on `platform/analytics`, `pytest`.
- Async SQLAlchemy 2.1 + Alembic migrations (never edit applied migrations).
- Python package lives in `platform/src/sentinel/` (import name `sentinel`; a package named `platform` would shadow the stdlib module). Paths below like `platform/api/...` mean `platform/src/sentinel/api/...`.
- FastAPI routers per domain under `platform/api/routers/`; Pydantic v2 schemas; dependency-injected services.
- Web: React 19 + TS strict, TanStack Query for server state, Zod-validated API responses, Tailwind 4.
- Go: standard `net/http`, `gofmt`, `go vet`. Node: ESM, Express 5.
- Conventional commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`). Small commits.
- Tests accompany every analytics algorithm (synthetic series with known anomalies).

## Commands
Run from the repo root. One-time: `Copy-Item .env.example .env`. Image tags come from `infra/versions.env`
(compose fails loudly if it is not passed, so `latest` is never pulled).
- Compose base: `docker compose --env-file infra/versions.env --env-file .env -f infra/docker-compose.yml`
- Start core: `<base> up -d --wait` · Start lab: `<base> --profile lab up -d` · Debug UI (Grafana): add `--profile debug`
- Validate: `<base> config --quiet`
- Backend: `cd platform; uv sync; uv run pytest; uv run ruff check .; uv run ruff format --check .; uv run mypy` (pytest needs Postgres and Redis from the running stack; it uses its own database `sentinel_test` and Redis DB 15)
- Web: `cd web; npm ci; npm run dev` / `npm test` / `npm run lint` / `npm run typecheck`
- Pre-commit hooks (once per clone): `cd platform; uv run pre-commit install`
- Lab end-to-end check (Phase 1 done criteria): `<base> --profile lab up -d --build --wait`, then `uv run infra/scripts/smoke_telemetry.py`
- Platform check (Phase 2 done criteria), same stack: `uv run infra/scripts/smoke_platform.py`
- API: http://localhost:8000/api/docs · Web: http://localhost:5173 · first login: `SENTINEL_ADMIN_EMAIL` / `SENTINEL_ADMIN_PASSWORD` from `.env`
- API without Docker (stop the `api` container first): `cd platform; uv run python -m sentinel.cli migrate; uv run uvicorn --factory sentinel.api.main:create_app --reload`
- New migration: `cd platform; uv run alembic revision --autogenerate -m "..."` (`tests/test_db.py` fails when models and migrations differ)
- Load: `<base> --profile lab --profile load up -d` (env `K6_RATE`, `K6_DURATION`, `K6_SEED`); fault flags: `PUT localhost:808{0..3}/__fault/{errors,cpu,memory}`, `DELETE .../__fault`
- Run the GitHub Actions CI locally before pushing: `act push` (Docker must be running; runner image pinned in `.actrc`). On Windows act skips the steps that start containers (bind mounts break); stop the local stack first, run the lab check above directly.
- Windows note: if `uv` fails installing Python under `%APPDATA%`, set `UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.uv-python` (see dev-log 2026-12-20).

## Environment
- Dev machines: Windows 11 + Docker Desktop (WSL2). Laptop and desktop (i5-14600K, 24 GB). Keep total container RAM ≈ 3–4 GB.
- Use LF line endings (`.gitattributes`) — shell scripts and configs break with CRLF inside containers.
