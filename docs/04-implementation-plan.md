# 04 — Implementation Plan (for Claude Code)

Defense ≈ July 2027. Plan starts 2026-12-21. Each phase ends with: tests green, `docs/dev-log.md` updated,
ADR written for any deviation, git tag `phase-N`.
Give Claude Code **one phase at a time** (prompt at the end of each phase block).

## Repository layout (monorepo)

```
/CLAUDE.md
/docs/            spec, stack, architecture, plan, methodology, adr/, dev-log.md
/infra/           docker-compose.yml, versions.env, otel-collector/, prometheus/, loki/, tempo/, grafana/, toxiproxy/, k6/
/lab/             api-gateway (node), order-service (py), payment-service (go), inventory-service (py), shop-db init
/platform/        Python package: api/, worker/, analytics/{detectors,correlation,rca}/, db/, clients/, notifications/
/web/             React app
/experiments/     runner CLI, scenarios.yaml, results/, analysis/ notebooks
/.github/workflows/ci.yml
```

---

### Phase 0 — Foundations (Dec 21 – Jan 4)
- Git repo + GitHub, branch protection, conventional commits, pre-commit (ruff, eslint, gofmt).
- Pin exact image tags in `infra/versions.env` (verify on Docker Hub). `.env.example`.
- Skeletons: `platform` (uv), `web` (Vite React TS), CI workflow running lint + empty tests.
- **Done when:** CI green, `docker compose config` valid.
> *Prompt:* “Read CLAUDE.md and docs/. Do Phase 0 from docs/04-implementation-plan.md.”

### Phase 1 — Telemetry pipeline + Lab (Jan 5 – Jan 25)
- Collector config (OTLP in; Prometheus OTLP, Loki OTLP, Tempo out; `docker_stats` receiver; bearer-token auth on a second OTLP receiver for connected apps).
- Prometheus 3 with OTLP receiver; Loki 3.7 monolithic; Tempo 3 monolithic with metrics-generator service graphs → Prometheus remote-write.
- 4 demo services with OTel (traces/metrics/logs with trace_id), fault-flag endpoints `/__fault` (errors, cpu, memory), Toxiproxy in front of shop-db, k6 load.
- **Done when:** a request through the gateway shows one trace across 3 languages, logs carry the same trace_id, `traces_service_graph_request_total` exists in Prometheus.

### Phase 2 — Backend core + UI shell (Jan 26 – Feb 22)
- PostgreSQL models + Alembic; auth (JWT, refresh, Argon2), RBAC, users/API keys admin.
- Clients for Prometheus/Loki/Tempo (timeouts, retries, graceful errors).
- Endpoints: services + health, metrics series, logs, traces, dependency graph.
- Web: login, layout, services overview, service detail (charts), logs, trace waterfall, dependency graph.
- **Done when:** FR-01…FR-08 demoable; API tests ≥ 70 % on new code.

### Phase 3 — Analytics engine (Feb 23 – Apr 5) ← core of the thesis
- Signal collector loop (15 s) + SignalStore (Redis, short history).
- 4 detectors behind the `Detector` interface + explanations; config per signal.
- Redis Streams event bus with consumer groups and acks.
- Correlation strategies C0–C3; RCA methods M1–M3 with factor explanations.
- Lab control API: start/stop scenario S1–S5, writes `fault_injections`.
- **Done when:** S1 live demo produces one incident whose RCA top-1 is correct; unit tests on synthetic series for every detector/strategy/method.

### Phase 4 — Incident workflow, notifications, URL monitoring (Apr 6 – Apr 26)
- Incident lifecycle, priority suggestion, assignee, comments, timeline/audit, dedup.
- SSE live updates; e-mail via SMTP (Mailpit) with rate limit and opt-in.
- URL monitors (HTTP status, total time, DNS time, TLS days left) + anomalies.
- Incident detail page: symptoms, affected graph highlight, RCA ranking with factors, linked logs/traces.
- **Done when:** FR-13…FR-19 demoable end to end; Playwright e2e for the defense demo path.

### Phase 5 — Experiments (Apr 27 – May 24)
- Experiment runner CLI (`experiments/run.py --scenario S1 --runs 10`), telemetry export per run, offline replay evaluator for all detector × strategy × RCA combinations.
- Notebooks → tables & figures. Re-evaluate Loki 4.0 / version bumps only if necessary (ADR).
- **Done when:** results CSVs for ≥ 50 runs + figures for RQ1–RQ4.

### Phase 6 — Hardening & docs (May 25 – Jun 14)
- Bug fixing, README with one-command start, API docs, architecture diagrams, known limitations.
- Thesis writing in Word in parallel (chapters 1–5 can start already in March from these docs).

### Phase 7 — Buffer & defense prep (Jun 15 – July)
- Final thesis edits, slides, rehearsed demo (normal → S1 → incident + RCA → S4 cascading).
