# Development Log

Source for the thesis chapters *Implementation*, *Deviations from the plan* and *Discussion / Lessons learned*.
Add an entry every time something breaks, takes much longer than planned, or a technology/approach is changed.

## Template

```
### YYYY-MM-DD — <short title>
- Phase: N
- Context: what I was trying to do
- Problem: what went wrong (error message / symptom)
- Root cause: why
- Resolution: what was done (link commit / ADR)
- Time lost: ~h
- Thesis relevance: (implementation detail | deviation | limitation | lesson learned)
```

## Entries

### 2026-12-20 — Idea validation and stack freeze
- Phase: 0 (planning)
- Context: Validating the approved proposal and fixing technology versions.
- Problem: Proposal listed RabbitMQ and Redis, an unspecified dependency map, no defined RCA algorithm, and a human-dependent diagnosis-time experiment.
- Resolution: Redis Streams only (ADR-0001); dependency graph from Tempo service graphs (ADR-0002); Toxiproxy + fault flags for ground truth (ADR-0003); three explicit RCA methods; proxy metrics for RQ4. Versions frozen in docs/02 (Python 3.14, Node 26 LTS, Go 1.27, Prometheus 3.14, Loki 3.7, Tempo 3.x, PostgreSQL 18, Redis 8.8, React 19.3, TS 7.1).
- Thesis relevance: deviation (proposal → final design).

### 2026-12-20 — TypeScript 7.1 incompatible with typescript-eslint → TS 6.0
- Phase: 0
- Context: Scaffolding `web/` with ESLint 10.17 + TypeScript 7.1 as frozen in docs/02.
- Problem: `typescript-eslint@8.76.0` (latest) has peer dependency `typescript >=4.8.4 <6.1.0`; `npm install` would fail with ERESOLVE. `create-vite@9.4.1` now scaffolds TS 7.0 + oxlint instead of ESLint.
- Root cause: TS 7 is the native Go compiler and ships no JavaScript compiler API; typescript-eslint's parser and type-aware rules depend on that API.
- Resolution: Used the fallback that docs/02 planned: `typescript@6.0.3` + ESLint with `strictTypeChecked` rules. ADR-0006, docs/02 §3 and §6 updated.
- Time lost: ~0.5 h
- Thesis relevance: deviation (risk R6 materialised exactly as anticipated; the mitigation worked).

### 2026-12-20 — Python package cannot be named `platform`
- Phase: 0
- Context: docs/04 layout puts the backend in `/platform/` with `api/`, `analytics/`, … as subfolders.
- Problem: An importable top-level package `platform` would shadow Python's standard-library `platform` module (used by uvicorn, httpx, pytest and others).
- Resolution: `platform/` stays as the uv project directory; code lives in `platform/src/sentinel/` (src layout, import name `sentinel`). CLAUDE.md conventions note added.
- Time lost: ~0 h (caught before writing code)
- Thesis relevance: implementation detail.

### 2026-12-20 — uv managed Python fails under sandboxed %APPDATA%
- Phase: 0
- Context: `uv sync` on Windows downloading CPython 3.14.11 into the default `%APPDATA%\uv\python`.
- Problem: `error: Missing expected target directory for Python minor version link at ...\AppData\Roaming\uv\python\cpython-3.14.11-windows-x86_64-none`.
- Root cause: The process ran inside a packaged desktop app that virtualises `%APPDATA%`, so uv could not create the minor-version directory link there. This should not occur in a normal terminal.
- Resolution: `UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.uv-python`. Documented in CLAUDE.md → Commands.
- Time lost: ~0.2 h
- Thesis relevance: lesson learned (Windows dev-environment quirks).

### 2026-12-20 — Image tag pinning findings
- Phase: 0
- Context: Verifying exact tags on Docker Hub / GHCR for `infra/versions.env` (all 13 checked with `docker manifest inspect`).
- Problem: (1) Prometheus 3.14 has only `v3.14.0`; 3.15.1, 3.16.0 and 3.17.0 have since been released, and 3.13.x keeps getting patches (3.13.7). (2) Docker Hub `shopify/toxiproxy` stopped at 2.1.4; newer 2.x releases are only on `ghcr.io/shopify/toxiproxy`. (3) k6 2.x exists, but docs/02 freezes 1.x.
- Resolution: Pinned `prom/prometheus:v3.14.0` as frozen (re-check in Phase 1 whether a newer 3.x minor is needed for OTLP-receiver fixes), `ghcr.io/shopify/toxiproxy:2.13.0`, `grafana/k6:1.8.3`. No major-version changes, so no ADR.
- Time lost: ~0.3 h
- Thesis relevance: implementation detail (reproducibility, NFR-02).

### 2026-12-20 — Phase 0 summary (Foundations)
- Phase: 0
- Delivered: git repo (`main`), `.gitattributes` (LF), `.editorconfig`, `.gitignore`; `infra/versions.env` with 13 verified image tags; `infra/docker-compose.yml` (core: PostgreSQL 18.7, Redis 8.8.6, Mailpit 1.35.1 with healthchecks and memory limits; images use `${VAR:?}` so `latest` can never be pulled); `.env.example`; `platform/` uv project (Python 3.14.11, FastAPI `/healthz`, ruff + mypy --strict + pytest, `uv.lock`); `web/` Vite 8 + React 19.3 + TS 6.0 + Tailwind 4.3 + ESLint 10 + Vitest 5 (`package-lock.json`); `.github/workflows/ci.yml` (platform, web, compose config + smoke); `.pre-commit-config.yaml` (hygiene, conventional commits, ruff, eslint, gofmt).
- Verified locally: ruff/format/mypy/pytest green (100 % coverage of the skeleton), eslint/typecheck/vitest/build green, all pre-commit hooks pass, `docker compose config` valid, core services healthy with `up --wait` (~53 MiB RAM total).
- Not done: GitHub remote, first CI run, branch protection (need the author's GitHub account). Tag `phase-0` is set only after the first green CI run, because "CI green" is the phase exit criterion.
- Deviations: TS 6.0 instead of 7.1 (ADR-0006); `platform/src/sentinel` layout.

### 2026-12-26 — First CI run: platform job failed in "Set up job"
- Phase: 0
- Context: First push to GitHub; `web` and `compose` jobs green, `platform` red after 4 s.
- Problem: `Error: Unable to resolve action astral-sh/setup-uv@v10, unable to find version v10`.
- Root cause: `astral-sh/setup-uv` publishes only full version tags (`v10.4.2`), no floating major tag like `actions/*` do. I wrote the workflow from the "latest release" number without checking the tag existed.
- Resolution: All actions pinned to commit SHAs with a version comment (`checkout` v7.0.1, `setup-node` v7.2.0, `setup-uv` v10.4.2). This also matches golden rule 3 (pin exact versions). Reproduced and verified locally with `act` 0.2.99 (`.actrc` pins the runner image `catthehacker/ubuntu:act-24.04-20261222`).
- Time lost: ~1 h
- Thesis relevance: lesson learned (pin CI actions by SHA; run workflows locally with act before pushing).

### 2026-12-26 — `SENTINEL_CORS_ORIGINS` from .env.example crashed the API
- Phase: 0
- Context: Running the CI workflow locally with act, which loads the repo's `.env` into the job environment.
- Problem: `pydantic_settings.exceptions.SettingsError: error parsing value for field "cors_origins" from source "EnvSettingsSource"` during test collection.
- Root cause: pydantic-settings decodes `list[str]` env values as JSON; `.env.example` documents a plain URL (`http://localhost:5173`). The API would have failed at startup with the shipped example config. GitHub CI did not catch it because no `.env` exists there.
- Resolution: `cors_origins: Annotated[list[str], NoDecode]` plus a validator that splits comma-separated values; `tests/test_config.py` covers default, single, multiple and trailing-comma input.
- Time lost: ~0.3 h
- Thesis relevance: implementation detail (config handling); lesson learned (test with the real example env).

### 2026-12-26 — Moving the repo folder broke the venv and git hooks
- Phase: 0
- Context: Repo moved from `Downloads\Diploma work` to `Documents\diploma\Diploma work`.
- Problem: `uv run pytest` silently executed the old copy's source code; the pre-commit hook pointed at the old interpreter.
- Root cause: On Windows, venv console-script launchers (`pytest.exe`, …) and `.git/hooks/pre-commit` embed absolute interpreter paths.
- Resolution: Delete and recreate `platform/.venv` (`uv sync`), re-run `uv run pre-commit install`. Never copy a `.venv`; recreate it from `uv.lock`.
- Time lost: ~0.2 h
- Thesis relevance: lesson learned (Windows dev environment).
