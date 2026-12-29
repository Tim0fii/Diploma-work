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

### 2026-12-26 — Collector 0.167: `batch` processor deprecated, exporters renamed
- Phase: 1
- Context: Writing `infra/otel-collector/config.yaml` from tutorials that use `batch` + `otlp`/`otlphttp` exporters.
- Problem: In contrib 0.167 the `batch` processor is marked *Deprecated*; the OTLP exporters are now `otlp_grpc` / `otlp_http`.
- Root cause: Batching moved into exporterhelper (`sending_queue.batch`), so batching happens per exporter after the queue.
- Resolution: No `batch` processor; every exporter has `sending_queue: {batch: {}}`. Config checked with `otelcol-contrib validate` of the pinned image (golden rule 2).
- Time lost: ~0.3 h
- Thesis relevance: implementation detail (tutorials for older versions are misleading; validate configs with the pinned binary).

### 2026-12-26 — `docker_stats` needs the Docker socket → collector runs as root
- Phase: 1
- Context: Container CPU/memory metrics (needed for S3 CPU saturation and S6 memory leak) via the `docker_stats` receiver.
- Problem: The contrib image runs as UID 10001, while `/var/run/docker.sock` is root-owned (`0660`), so the receiver cannot open the socket without extra privileges (decided up front, not tried as non-root).
- Root cause: Docker Desktop does not expose a stable `docker` group GID that `group_add` could reference on every machine.
- Resolution: `user: "0:0"` for the collector only, socket mounted read-only. Accepted for a local lab; security limitation to note in the thesis (in production use cAdvisor/kubelet stats or a socket proxy that allows only `GET /containers`). A `filter` processor keeps only containers of compose project `sentinel`, and a `transform` copies the compose service label into `service.name`, so container metrics join the service's own telemetry.
- Time lost: ~0.2 h
- Thesis relevance: limitation (security trade-off).

### 2026-12-26 — Python OTel 1.46: logging handler moved to a separate package
- Phase: 1
- Context: Exporting Python `logging` records as OTLP logs with trace context.
- Problem: `from opentelemetry.sdk._logs import LoggingHandler` is deprecated; in 1.46 the SDK logs API is `opentelemetry.sdk.logs` and `LoggingHandler` lives in `opentelemetry-instrumentation-logging` (`opentelemetry.instrumentation.logging.handler`).
- Resolution: Added `opentelemetry-instrumentation-logging==0.67b2` to `lab/pycommon`; root logger gets a stdout handler (with trace_id/span_id) plus the OTLP `LoggingHandler`.
- Time lost: ~0.3 h
- Thesis relevance: implementation detail (logs signal is the youngest OTel signal; APIs still move).

### 2026-12-26 — Toxiproxy hides the database identity in traces
- Phase: 1
- Context: Services reach shop-db through Toxiproxy (ADR-0003); Tempo should show a `shop-db` node in the service graph.
- Problem: DB client spans carry `server.address=toxiproxy`, so Tempo would name the database node "toxiproxy" (and merge both proxied edges).
- Root cause: Tempo names database nodes from `peer.service` → `server.address` → `network.peer.address` → `database_name_attributes`; the proxy is the visible peer.
- Resolution: Collector `transform/shop_db_peer` sets `peer.service="shop-db"` on CLIENT spans with `db.system(.name)=postgresql`. Verified edges `order-service → shop-db` and `inventory-service → shop-db` (connection_type `database`).
- Time lost: ~0.2 h
- Thesis relevance: implementation detail (fault-injection infrastructure must not distort the dependency graph RCA relies on).

### 2026-12-26 — Node ESM: express and pino were not instrumented
- Phase: 1
- Context: api-gateway is ESM (`"type": "module"`), started with `node --import @opentelemetry/auto-instrumentations-node/register`.
- Problem: The trace showed only a generic `POST` server span (no `POST /api/checkout`) and Loki had **no** gateway logs, while http/fetch spans worked.
- Root cause: The register entry point patches only CommonJS `require`. ESM imports of `express`/`pino` need the import-in-the-middle loader hook; http/undici work because they use diagnostics channels. The documented `module.register(@opentelemetry/instrumentation/hook.mjs)` works but prints `DEP0205` on Node 26 (`module.register()` deprecated).
- Resolution: `src/instrumentation.mjs` registers import-in-the-middle 3.7.2's **synchronous** loader (`register-hooks.mjs`, `module.registerHooks`) for `express` and `pino` only, then starts the SDK. Gateway spans are route-named and pino logs reach Loki with trace_id.
- Time lost: ~0.7 h
- Thesis relevance: lesson learned (auto-instrumentation is not automatic for ESM; verify every signal per service, not just "a trace exists").

### 2026-12-26 — Tempo service graph: paired edges silently missing
- Phase: 1
- Context: Done-criterion `traces_service_graph_request_total` with `dimensions: ["sentinel.source"]` (to tell lab from connected apps).
- Problem: Prometheus had only the virtual `user → api-gateway` edge, although `tempo_metrics_generator_processor_service_graphs_edges` counted 147 edges and remote write reported 0 failed samples. No error in Tempo logs.
- Root cause (empirical): Without the dimension all edges appear; with it, only edges built from a single span (virtual nodes) survive. The client- and server-side copies of the dimension map to the same label and the paired edge is dropped — presumably a label collision in the 3.1 registry.
- Resolution: `enable_client_server_prefix: true` → labels `client_sentinel_source` / `server_sentinel_source`; all edges present (gateway→order, gateway→payment, order→inventory, both DB edges). Bisected by toggling one option at a time.
- Time lost: ~0.5 h
- Thesis relevance: lesson learned (a "metric exists" check is too weak; the smoke test now asserts specific edges).

### 2026-12-26 — Smaller Phase 1 findings
- Phase: 1
- k6 1.x rejects the `randomSeed` option ("unknown field"), so `Math.random()` was unseeded. The script now uses its own mulberry32 PRNG seeded from `SEED` + VU id → reproducible request mix (docs/05).
- Docker Compose 5 refuses a top-level `cpus:` next to `deploy.resources.limits` ("can't set distinct values"); CPU limits moved to `deploy.resources.limits.cpus`.
- `tempo -config.verify` needs an explicit `=true`; Loki/Tempo images are distroless (no shell), so Loki has no container healthcheck and Tempo uses `/tempo -health`.
- Collector at 256 MiB idled near the memory_limiter soft limit (contrib binary ≈ 170 MiB resident); raised to 320 MiB. No data refused.
- Git Bash rewrites `/scripts/...` arguments for `docker compose run` into Windows paths; use `MSYS_NO_PATHCONV=1`.
- Thesis relevance: implementation details.

### 2026-12-26 — `act` cannot run the compose jobs on Windows; `down -v` hit the local stack
- Phase: 1
- Context: Running the CI workflow locally with `act push` before pushing.
- Problem: `lab-e2e` failed: `error mounting ".../infra/prometheus/prometheus.yml" … not a directory`; Loki: `read /etc/loki/loki.yaml: is a directory`. The job's `down -v` also deleted the developer's local `sentinel_*` volumes.
- Root cause: act mounts the repo at `/mnt/c/...` inside its job container; compose hands that path to Docker Desktop's daemon, which cannot see it and bind-mounts an empty directory instead. The CI compose project name equals the local one.
- Resolution: Steps that start containers are skipped under act (`if: ${{ !env.ACT }}`); lint, tests and `compose config` still run locally. The end-to-end check is run directly: `<base> --profile lab up -d --build --wait` + `uv run infra/scripts/smoke_telemetry.py`. On GitHub runners the full jobs run.
- Time lost: ~0.4 h
- Thesis relevance: limitation (local CI emulation is partial on Windows).

### 2026-12-26 — Phase 1 summary (Telemetry pipeline + Lab)
- Phase: 1
- Delivered: core telemetry services in compose — OTel Collector contrib 0.167 (OTLP in for lab on 4317/4318 and for connected apps on 4319/4320 with Bearer auth; `docker_stats`; exporters to Prometheus OTLP, Loki OTLP, Tempo), Prometheus 3.14 (OTLP + remote-write receivers, exemplars, 24 h retention), Loki 3.7 (monolithic, OTLP, 24 h retention), Tempo 3.1 (monolithic, metrics-generator service graphs + span metrics → Prometheus). Lab profile: api-gateway (Node 26/Express 5), order- and inventory-service (Python 3.14/FastAPI, shared `lab/pycommon`), payment-service (Go 1.27, scratch image), shop-db (PostgreSQL 18, seeded) behind Toxiproxy (one proxy per DB edge). Identical `/__fault` API (errors, cpu, memory; seeded RNG; UTC `applied_at`) in all three languages. k6 load profile (constant arrival rate, seeded). Grafana debug profile with linked datasources. `infra/scripts/smoke_telemetry.py` + CI jobs `lab (lint)` and `lab (end-to-end telemetry)`; pre-commit ruff for `lab/` and `infra/scripts/`.
- Verified locally (clean volumes): smoke test passes — one trace across api-gateway, order, inventory, payment in nodejs/python/go; Loki logs with the same trace_id from all four services; service-graph edges incl. both shop-db edges; `http_server_request_duration_seconds` from all four services; container metrics per service. Fault flags (HTTP 500 cascade to 502, CPU ≈ 100 % of one core, memory capped at `max_mb`), Toxiproxy latency (checkout 0.06 s → 2.2 s) and Bearer auth (401/401/200) checked by hand. k6 20 req/s: 0 % errors, p95 88 ms; whole stack ≈ 0.8 GB RAM. `act push`: all jobs green (container steps skipped, see above).
- Deviations: collector runs as root for `docker_stats`; Tempo needs `enable_client_server_prefix`; gateway uses an explicit ESM preload instead of the plain register entry.
- Not done (by plan): `fault_injections` ground-truth rows are written by the platform's lab-control API in Phase 3; the services only log flag changes with exact UTC timestamps.

### 2026-12-29 — Tempo resets the service-graph counters every 10 seconds
- Phase: 2
- Context: Call rates on the edges of the dependency graph (FR-08).
- Problem: `rate(traces_service_graph_request_total)` gave about 2.7 req/s where about 8 were real, and the `user → api-gateway` edge was often missing. The raw counter went up and down (34, 74, 34, 0, 75, …) although there is only one Tempo instance.
- Root cause: `enable_virtual_node_label: true` in Tempo 3.1.2. The processor appends `virtual_node` to its own copy of `dimensions`; every 10 s Tempo compares that copy with the configuration, sees a difference, and replaces the processor ("replacing metric, counters will be reset" in the log at level info). Found by reading `modules/generator/instance.go` and `servicegraphs.go` at tag v3.1.2.
- Resolution: Option switched off. Virtual nodes are recognised by `connection_type="virtual_node"` and the missing `*_sentinel_source` label on their side. `smoke_platform.py` now compares the call rate of an edge with the request rate of the called service.
- Time lost: ~0.5 h
- Thesis relevance: lesson learned (Phase 1 only checked that the edges exist; the values were wrong. RCA would have used them).

### 2026-12-29 — Calls to a dead service were missing in the dependency graph
- Phase: 2
- Context: `docker pause inventory-service` (scenario S5) while watching the graph.
- Problem: `order-service → inventory-service` stayed "OK" with a falling call rate, although order-service was failing because of it.
- Root cause: A call that times out has no server span. Tempo keeps such an unpaired client span only if it names its peer in one of `peer_attributes`, and HTTP client spans have only `server.address`. Adding `server.address` to `peer_attributes` is not possible: server spans carry it too, so the caller `user` would be renamed to `api-gateway`.
- Resolution: The collector copies `server.address` to `peer.service` on CLIENT spans (`transform/peer_service`). The failed calls now count on the same edge.
- Time lost: ~0.3 h
- Thesis relevance: implementation detail, important for RCA (the edge to the root cause must not disappear during the fault).

### 2026-12-29 — Smaller Phase 2 findings
- Phase: 2
- Tempo's default service-graph buckets start at 100 ms, so every edge had p95 ≈ 95 ms. Own buckets from 1 ms to 10 s.
- Tempo records 0 s as client latency for a caller without telemetry; edge p95 uses the server side for such callers.
- Alembic `timezone = UTC` fails on Windows ("Can't locate timezone: UTC", no tz database); the option was removed.
- React Router does not queue several `setSearchParams` calls like `useState`; the last one won and the text filter was lost. Found by a UI test; filters are now changed in one call.
- @xyflow/react 13 has no `colorMode` property any more; the theme comes from `data-theme` on `<html>`.
- `SameSite=Strict` refresh cookie: the web dev server proxies `/api`, so the browser sees one origin.
- Tempo grew to 455 of 512 MB under 8 req/s; limit raised to 768 MB with `GOMEMLIMIT=500MiB`, so it is not killed during a long experiment.
- Config files are bind-mounted: `docker compose up -d` does not notice a changed file, the container needs a restart.
- Time lost: ~1 h in total
- Thesis relevance: implementation details.

### 2026-12-29 — Smoke test failed on GitHub but not locally: empty service registry
- Phase: 2
- Context: First push of Phase 2; the job `lab (end-to-end telemetry)` failed in `smoke_platform.py`, all other jobs were green.
- Problem: `GET /api/services/order-service/metrics` returned HTTP 404. Not visible locally, where the database was already filled; with an empty `services` table it failed in 1 of 6 local runs.
- Root cause: Services were registered only when somebody requested the service list. The checks run in parallel, so the metrics request could come first. A direct link to a new service had the same problem.
- Resolution: The endpoint looks an unknown service up in the telemetry before it answers 404; test added. Reproduced with a second compose project (`-p sentinel-ci`) with empty volumes.
- Time lost: ~0.3 h
- Thesis relevance: lesson learned (test on a clean environment; a filled development database hides order dependencies).

### 2026-12-29 — A service sometimes had no container metrics after a clean start
- Phase: 2
- Context: Repeating the CI run with empty volumes to check the fix above.
- Problem: In 2 of 4 clean starts one check failed or `inventory-service` had no CPU and memory metrics at all, permanently and without an error in the collector log.
- Root cause: Race in the `docker_stats` receiver (contrib 0.167). `start()` loads the container list, and only then `ContainerEventLoop` subscribes to Docker events since "now". A container started in between is in neither. `inventory-service` and `payment-service` were started together with the collector.
- Resolution: The collector has a health check that passes 5 s after its start, and the lab (shop-db first) waits for it. This is a delay, not a real readiness probe: the image has no shell or HTTP client. If the collector is restarted while other containers start, the race is still possible.
- Time lost: ~0.3 h
- Thesis relevance: lesson learned (missing data looks like "no anomaly"; experiment runs must check that every service has all signals before a fault is injected).

### 2026-12-29 — New traces appear in the search only after 30 seconds
- Phase: 2
- Context: Clean-start runs of `smoke_platform.py`; the trace search was sometimes empty although the trace could be opened by its ID.
- Problem: Measured three times: readable by ID after 2 s, found by search after 30 s.
- Root cause: `query_frontend.query_end_cutoff` (default 30 s in Tempo 3) leaves the newest part of the range out of every search, so that results are complete. The smoke test searched only once.
- Resolution: Cutoff set to 10 s (`live_store.max_trace_idle` is 5 s); the smoke test waits for the result.
- Time lost: ~0.2 h
- Thesis relevance: implementation detail (delay of the traces signal; relevant for detection delay if trace search is used as evidence).

### 2026-12-29 — Phase 2 summary (Backend core + UI shell)
- Phase: 2
- Delivered (backend): PostgreSQL models and migration (users, api_keys, services); login with JWT access tokens (15 min) and rotating refresh tokens (7 d, HttpOnly cookie, Redis denylist), Argon2, login throttling; roles viewer < engineer < admin; user and API-key administration; OTLP ingest gateway for connected applications (ADR-0007); clients for Prometheus, Loki and Tempo with retries, a total time budget and typed errors; endpoints for services with health, metric history, logs, traces and the dependency graph. The `api` container applies migrations and creates the first admin.
- Delivered (web): login, service overview, service page with charts (or the same data as a table), log viewer with links to traces, trace search and waterfall, dependency graph with a table of all edges, administration of users and API keys. Filters are part of the URL. Times are shown in the browser's time zone.
- Verified: 65 backend tests against real PostgreSQL and Redis (94 % coverage), 22 web tests, both smoke tests on the live lab. Checked in the browser with load: payment-service with 40 % errors (degraded, red edges), `docker pause inventory-service` (callers degrade first, the paused service is "down" after 90 s), Loki stopped (clear message, other pages keep working).
- Deviations: connected applications use OTLP/HTTP through the API instead of the collector directly (ADR-0007).
- Not done, on purpose: tables for incidents, faults and monitors come with their phases; the platform does not instrument itself with OpenTelemetry yet (NFR-09); no static YAML fallback for the graph (ADR-0002); the web app runs as a dev server, a production container is still to do. The health limits are fixed settings, not learned baselines.
