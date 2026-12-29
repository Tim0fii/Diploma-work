# 02 — Technology Stack and Versions

Status: **Validated 2026-12-20**. Versions were checked against PyPI, npm and official release pages on that date.
Rule for the build: **pin exact versions** (lockfiles + image tags with patch version). Never use `latest`.
A major-version change during development needs an ADR in `docs/adr/` (this becomes thesis material).

> Container image *patch* tags (e.g. `prom/prometheus:v3.14.x`) were not verifiable from the planning
> environment (Docker Hub blocked). **Phase 0 task:** Claude Code runs `docker pull` / checks Docker Hub and
> writes the exact tags into `infra/versions.env`. Use the newest patch of the minor line listed here.
> **Done 2026-12-20:** exact tags are in `infra/versions.env` (the single source of truth for images).

## 1. Telemetry & storage (off-the-shelf — not re-implemented)

| Component | Version line | Image | Why this version |
|---|---|---|---|
| OpenTelemetry Collector **Contrib** | 0.16x (newest) | `otel/opentelemetry-collector-contrib` | Contrib needed for `docker_stats`, `bearertokenauth`, `spanmetrics`. Collector is still 0.x; pin exact. Note: OTLP exporters were renamed in 0.144 — use current names from docs. |
| Prometheus | **3.14.x** (3.x) | `prom/prometheus` | 3.x has a stable native **OTLP receiver** (`--web.enable-otlp-receiver`) → no extra exporter. Native histograms stable since 3.8. |
| Grafana Loki | **3.7.x** (monolithic) | `grafana/loki` | Native OTLP log ingestion. **Not 4.0**: it was still RC in Nov 2026 and removes SSD mode + several options. Re-evaluate in Phase 5 (ADR-0005). |
| Grafana Tempo | **3.x** (3.1, monolithic `-target=all`) | `grafana/tempo` | 3.0 needs Kafka only in microservices mode; monolithic runs in-process. **metrics-generator service graphs** give the dependency graph automatically. 2.9 goes EOL end of 2026. Config differs from 2.x tutorials — use 3.x docs only. |
| Grafana (dev/debug only) | 13.x | `grafana/grafana` | Optional `debug` compose profile for checking raw telemetry. **Not part of the product UI.** |

## 2. Platform backend & analytics

| Component | Version | Notes |
|---|---|---|
| Python | **3.14.x** | 3.15 is out (Oct 2026) but only two months old; scientific wheels and OTel instrumentations are most reliable on 3.14 (ADR-0004). |
| uv | 0.14.x | Package/venv manager, lockfile `uv.lock`. |
| FastAPI | 0.168.x | REST API, OpenAPI docs, dependency injection. |
| Uvicorn | 0.58.x | ASGI server. |
| Pydantic / pydantic-settings | 2.14.x / 2.16.x | Schemas, config from env. |
| SQLAlchemy (async) + Alembic | 2.1.x / 1.20.x | ORM + migrations. Driver: asyncpg 0.32.x. |
| redis-py | 8.2.x | Redis Streams (event bus), cache, rate limits. |
| httpx | 0.29.x | Queries to Prometheus / Loki / Tempo HTTP APIs; URL checks. |
| dnspython | 2.9.x | DNS resolution check for external URL monitoring. |
| PyJWT + pwdlib[argon2] | 2.15.x / 0.4.x | JWT access/refresh tokens, Argon2 password hashing. |
| email-validator | 2.4.x | Needed by Pydantic for e-mail fields. |
| APScheduler | 3.11.x | Periodic jobs (URL checks, analytics ticks). |
| sse-starlette | 4.0.x | Server-Sent Events for live dashboard updates. |
| structlog | 26.1.x | JSON structured logs with trace_id (the platform observes itself too). |
| numpy / pandas / scipy | 2.5.x / 3.1.x / 1.18.x | Time-series windows, statistics. |
| scikit-learn | 1.10.x | Isolation Forest. |
| networkx | 3.7 | Dependency graph, PageRank / random-walk RCA. |
| statsmodels | 0.15.x | Optional: seasonal baselines (only if time). |
| OpenTelemetry Python SDK | 1.46.x / instrumentation 0.67bX | Instrument the platform itself + Python demo services. |
| pytest | 9.2.x | Tests (+ pytest-asyncio). |
| ruff / mypy | 0.17.x / 2.5.x | Lint/format, type checking. |
| matplotlib + JupyterLab | 3.11.x / 4.7.x | Experiment analysis and thesis figures. |

## 3. Frontend

| Component | Version | Notes |
|---|---|---|
| Node.js | **26 LTS** ("Lithium", LTS since Oct 2026) | Build tooling + Node demo service. |
| React / React DOM | 19.3.x | |
| TypeScript | ~~7.1.x~~ → **6.0.x** | Planned TS 7 (native compiler); typescript-eslint 8.76 supports only `<6.1`, so fell back to 6.0.3 in Phase 0 (ADR-0006). |
| Vite | 8.4.x | Dev server / build. |
| Tailwind CSS | 4.3.x | CSS-first config (no `tailwind.config.js` by default in v4). |
| React Router | 8.5.x | Routing. |
| TanStack Query | 5.108.x | Server state, polling. |
| Zustand | 5.1.x | Small client state (auth, filters). |
| Zod | 4.6.x | Runtime validation of API responses. |
| Recharts | 3.11.x | Metric charts. |
| @xyflow/react (React Flow) | 13.1.x | Service dependency graph (the trace waterfall is plain HTML/CSS). |
| lucide-react | 1.94.x | Icons. |
| Vitest / Playwright / ESLint | 5.1.x / 1.66.x / 10.17.x | Unit, e2e (demo flow), lint. |

## 4. Demo microservices (polyglot — shows OTel interoperability)

| Service | Language / framework | OTel (pinned in the lockfiles at scaffold, Phase 1) |
|---|---|---|
| `api-gateway` | Node.js 26 + Express 5.3.0 + pino 10.4.0 | `@opentelemetry/sdk-node` 0.303.0 + auto-instrumentations-node 0.85.0 (http, express, undici, pino); ESM loader via import-in-the-middle 3.7.2 sync hooks |
| `order-service` | Python 3.14 + FastAPI 0.168 + SQLAlchemy 2.1 / asyncpg | SDK 1.46.2; instrumentation-fastapi / -sqlalchemy / -httpx / -logging 0.67b2 (shared `lab/pycommon`) |
| `payment-service` | **Go 1.27** (net/http) | `go.opentelemetry.io/otel` 1.48.0, `otelhttp` 0.73.0, `otelslog` bridge 0.21.1, `otlploghttp` 0.24.0 |
| `inventory-service` | Python 3.14 + FastAPI | same as order |
| `shop-db` | PostgreSQL 18 | via Toxiproxy (fault injection); spans get `peer.service=shop-db` in the collector |

## 5. Data, messaging, infra

| Component | Version | Notes |
|---|---|---|
| PostgreSQL | **18.x** | Platform DB + separate `shop-db` container. Not 19 (released 19 Nov 2026, too fresh). |
| Redis | **8.8.x** | Streams replace RabbitMQ (ADR-0001); also cache & token denylist. |
| Toxiproxy | 2.x (newest) | Deterministic network faults (latency, timeouts, down) with an HTTP API → exact ground truth (ADR-0003). |
| k6 | 1.x (newest) | Constant synthetic traffic for the demo shop. |
| Mailpit | newest | Local SMTP catcher for e-mail notifications in demos. |
| Docker Desktop + Compose v2 | newest | Windows 11 via WSL2 backend. Compose **profiles**: `core`, `lab`, `debug`, `load`. |
| GitHub Actions | — | CI: lint, type-check, tests, compose smoke test. |

## 6. Changes vs. the original proposal (record in thesis “Implementation → Deviations”)

| Proposal | Decision | Reason | ADR |
|---|---|---|---|
| RabbitMQ + Redis | **Redis Streams only** | Redis already needed; Streams give consumer groups + ack; one container less. | 0001 |
| Manual dependency map | **Derived from Tempo service-graph metrics** (+ static fallback YAML) | Automatic, realistic, defensible. | 0002 |
| “Fault simulator” | **Toxiproxy (network) + in-service fault flags (errors/CPU/memory)**, both logged as ground truth | Repeatable, exact start/stop timestamps. | 0003 |
| Isolation Forest “if time permits” | **In MVP** | Cheap with scikit-learn; 4 methods make a stronger comparison. | — |
| Telegram/e-mail | **E-mail (Mailpit) + in-app live notifications** | User chose no Telegram; one channel still required. | — |
| Diagnosis-time user study | **Proxy metrics** (alerts-to-inspect, rank of true cause) + optional mini user study | Human participants may not be available. | — |
| Python (unspecified) | 3.14 | Ecosystem stability. | 0004 |
| Loki (unspecified) | 3.7 not 4.0 | 4.0 was RC; breaking removals. | 0005 |
| TypeScript 7.1 (stack plan) | **TypeScript 6.0** | typescript-eslint does not support the native TS 7 compiler. | 0006 |
| Connected apps → collector with a token | **Connected apps → platform API (API key) → collector** | Keys per application that can be revoked immediately. | 0007 |

## 7. Resource budget

Estimated container RAM in steady state: **~3–4 GB** (Prometheus ~0.4, Tempo ~0.4, Loki ~0.3, collector ~0.15,
2×Postgres ~0.3, Redis ~0.05, 4 demo services ~0.4, backend+worker ~0.5, misc ~0.3).
- Desktop PC (i5-14600K, 24 GB DDR5): comfortable — use for experiments.
- Laptop: give Docker Desktop/WSL2 at least 6 GB (`.wslconfig`: `memory=6GB`). Retention set to 24 h in dev.
