# 01 — Project Specification (validated)

**Title:** Design and Implementation of an Intelligent Observability and Incident Management Platform for Microservice-Based Systems
**Research topic:** Evaluation of Intelligent Event Correlation and Root Cause Analysis Methods for Incident Detection in Microservice Architectures
**Working name of the software:** *Sentinel* (rename freely)
**Defense:** ~July 2027 · **Language of code, docs and thesis:** English

## 1. Idea validation — verdict

The idea is **feasible and well-scoped for a bachelor/master diploma** provided the scope rules below are respected.
Strengths: storage is off-the-shelf (Prometheus/Loki/Tempo) so effort goes into the novel part
(detection → correlation → RCA → incident workflow); controlled fault injection gives real ground truth, which makes the
research part measurable.

Risks found during validation and how they are handled:

| # | Risk | Mitigation |
|---|---|---|
| R1 | Too many containers for a laptop | Compose profiles; ~3–4 GB budget; experiments on the desktop PC. |
| R2 | RabbitMQ + Redis overlap | Redis Streams only (ADR-0001). |
| R3 | RCA becomes “magic” | Three explicitly defined, explainable algorithms compared on ground truth (see 05). |
| R4 | No ground truth → no Precision/Recall | Every fault is injected via API and logged with start/stop timestamps (ADR-0003). |
| R5 | “Time to diagnose” needs humans | Proxy metrics + optional mini user study (3–5 people). |
| R6 | Fast-moving tool versions (Tempo 3.0, Loki 4.0, TS 7) | Pin exact versions; config only from matching docs; ADR for any upgrade. |
| R7 | Infra metrics (CPU/RAM) on Docker Desktop for Windows | Collector `docker_stats` receiver via docker.sock; fallback: SDK process/runtime metrics. |
| R8 | Scope creep (K8s, auto-remediation, multi-tenant) | Explicitly out of scope (§5). |

## 2. Operating modes

1. **Local Lab** (primary): 4 demo services + shop DB + load generator + fault injection.
2. **External URL monitoring**: HTTP status, response time, DNS resolution time, TLS certificate expiry. No internal telemetry.
3. **Connected applications**: owner sends OTLP to the platform collector with an API key (bearer token). Same analytics as Lab.

## 3. Functional requirements

IDs are referenced from tests and from the thesis traceability table.

**Auth & roles**
- FR-01 Users log in with e-mail + password; JWT access (15 min) + refresh (7 d) tokens.
- FR-02 Roles: `admin` (users, API keys, lab control), `engineer` (incidents, monitors), `viewer` (read-only).
- FR-03 Admin creates/deactivates users and issues/revokes API keys for connected apps.

**Monitoring**
- FR-04 Service list with health status (healthy / degraded / down) computed from RED metrics.
- FR-05 Per-service charts: request rate, error ratio, latency p50/p95/p99, CPU, memory (selectable range).
- FR-06 Log viewer per service (Loki query), filter by level, text, trace_id; click trace_id → trace view.
- FR-07 Trace search (by service, duration, error) and trace waterfall view of spans.
- FR-08 Dependency graph (React Flow) auto-derived from traces; edges coloured by error/latency state.

**Analytics**
- FR-09 Anomaly detection on per-service signals with 4 selectable methods: static threshold, moving average (EWMA band), rolling Z-score, Isolation Forest.
- FR-10 Every anomaly stores: signal, observed value, baseline, threshold/score, method, explanation text.
- FR-11 Event correlation groups anomalies into incidents; strategy configurable (none / time / topology / combined).
- FR-12 RCA ranks candidate root-cause services with a score and a list of contributing factors; confidence is shown as a relative score, never as certainty.

**Incidents**
- FR-13 Incident fields: title, priority P1–P4 (auto-suggested, editable), status New → Investigating → Resolved, assignee, affected services, symptoms, RCA ranking, timeline.
- FR-14 Comments and full change history (audit trail).
- FR-15 Deduplication: repeated anomalies on an open incident update it instead of creating a new one.

**Notifications**
- FR-16 In-app live notifications (SSE) for new/changed incidents.
- FR-17 E-mail notifications (SMTP; Mailpit in dev), with per-user opt-in and rate limiting.

**External monitoring**
- FR-18 Engineer adds a URL with interval (≥30 s); platform stores check results and raises anomalies (down, latency spike, cert expiring < 14 d).

**Lab & experiments**
- FR-19 Admin starts/stops fault scenarios from the UI or API; each injection is stored as ground truth (scenario, target, parameters, start, end).
- FR-20 Experiment runner (CLI) executes N repetitions of each scenario and exports results (CSV/JSON) for evaluation.

## 4. Non-functional requirements

- NFR-01 Modular: collection, analytics, API, UI are separate processes/packages.
- NFR-02 Reproducible: `docker compose --profile lab up` starts everything; versions pinned.
- NFR-03 Resilient: backend degrades gracefully if Prometheus/Loki/Tempo is unavailable (clear UI state, retries with backoff).
- NFR-04 Security: JWT auth on all API routes, RBAC, Argon2 hashing, API keys stored hashed, CORS restricted, no secrets in repo (`.env.example` only).
- NFR-05 Time: all timestamps stored in UTC (`timestamptz`), rendered in the browser’s time zone.
- NFR-06 Explainability: every detection and RCA result shows *why*.
- NFR-07 Performance (lab scale): anomaly detection latency ≤ 30 s after a fault starts for clear faults; UI pages load < 2 s.
- NFR-08 Quality: backend test coverage ≥ 70 % for analytics package; CI green on main.
- NFR-09 Self-observability: the platform’s own backend is instrumented with OTel.

## 5. Scope

**MVP (must):** Lab with 4 services, OTel → Prometheus/Loki/Tempo, dashboard, logs, traces, dependency graph,
4 detectors, correlation (4 strategies), RCA (3 methods), incident workflow, in-app + e-mail notifications,
login + roles, URL monitoring, ≥ 5 fault scenarios, experiment runner, evaluation.

**Out of scope (state in thesis as future work):** Kubernetes/Terraform, auto-remediation, multi-organisation tenancy,
Telegram/Slack, arbitrary third-party integrations, guaranteed root-cause identification, LLM-based analysis.
