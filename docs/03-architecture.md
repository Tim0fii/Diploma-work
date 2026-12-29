# 03 — Architecture

## 1. Component view

```
                       ┌──────────────────── Local Lab (profile: lab) ───────────────────┐
 k6 load ──► api-gateway (Node) ──► order-service (Py) ──► toxiproxy ──► shop-db (PG18)  │
                  │                      │                                               │
                  └──► payment-service (Go)   └──► inventory-service (Py) ──► toxiproxy ─┘
                         all services ── OTLP (traces, metrics, logs) ──┐
 Connected apps ── OTLP/HTTP + API key ──► api (checks the key) ────────┤
                                                                        ▼
                                                   OpenTelemetry Collector (contrib)
                                         ┌───────────────┼───────────────┐
                                         ▼               ▼               ▼
                                    Prometheus 3      Loki 3.7        Tempo 3 (+ service graphs
                                    (OTLP receiver)   (OTLP)           → remote-write to Prometheus)
                                         ▲               ▲               ▲
                                         └──── HTTP query APIs ──────────┘
                                                        │
              ┌─────────────────────────────────────────┴───────────────────────────────┐
              │ analytics-worker (Python)                                               │
              │  collector loop → detectors → [Redis Stream: anomalies] → correlator     │
              │  → RCA → [Redis Stream: incident-events] → incident writer (PostgreSQL)  │
              │  URL checker (APScheduler)                                              │
              └─────────────────────────────────────────┬───────────────────────────────┘
                                                        │ PostgreSQL 18 · Redis 8.8
              ┌─────────────────────────────────────────┴───────────────────────────────┐
              │ api (FastAPI): auth/RBAC · services · telemetry proxy · incidents ·      │
              │ monitors · lab control (Toxiproxy + fault flags) · SSE stream · e-mail    │
              └─────────────────────────────────────────┬───────────────────────────────┘
                                                        ▼
                                     web (React 19 + Vite) — dashboard, graph, incidents
```

Two Python processes share one package (`platform/`): `api` (request/response) and `analytics-worker` (loops/consumers).
This keeps NFR-01 without inventing extra services.

## 2. Data flow (incident life)

1. A service handles a request; OTel SDK emits spans, metrics (`http.server.request.duration` histogram) and logs with `trace_id`.
2. Collector batches and routes: metrics → Prometheus `/api/v1/otlp`, logs → Loki `/otlp`, traces → Tempo OTLP.
3. Tempo metrics-generator writes `traces_service_graph_request_*` to Prometheus → dependency edges.
4. Every **15 s** the worker queries per-service signals (window 1 m): `rps`, `error_ratio`, `p95`, `p99`, `cpu`, `mem`, `log_error_rate`, plus per-edge latency/error.
5. Each enabled detector scores the newest point vs. its baseline → `AnomalyEvent` → `XADD anomalies`.
6. Correlator (consumer group) attaches the event to an open incident or opens a new one according to the active strategy.
7. RCA recomputes the ranking whenever an incident gets new evidence → `XADD incident-events`.
8. Incident writer persists, the API pushes SSE, the notifier e-mails subscribers (rate-limited, deduplicated).

## 3. Key interfaces (Python)

```python
class Detector(Protocol):
    name: str
    def fit(self, history: pd.Series | pd.DataFrame) -> None: ...
    def score(self, window: pd.Series | pd.DataFrame) -> DetectionResult  # value, baseline, score, is_anomaly, explanation

class CorrelationStrategy(Protocol):
    def assign(self, event: AnomalyEvent, open_incidents: list[Incident], graph: DependencyGraph) -> Incident | None

class RcaMethod(Protocol):
    def rank(self, incident: Incident, graph: DependencyGraph, signals: SignalStore) -> list[RcaCandidate]  # score + factors
```

## 4. Data model (PostgreSQL, simplified)

| Table | Key columns |
|---|---|
| users | id, email, password_hash, role, is_active, token_version, last_login_at |
| api_keys | id, name, prefix, key_hash, service_scope, created_by, last_used_at, revoked_at |
| services | id, name, source (`lab`/`connected`), language |
| dependency_snapshots | id, captured_at, edges (jsonb) |
| anomaly_events | id, service_id, signal, method, value, baseline, score, explanation, ts, incident_id |
| incidents | id, title, priority, status, assignee_id, strategy, opened_at, resolved_at |
| incident_services | incident_id, service_id, role (`symptom`/`candidate`) |
| rca_results | id, incident_id, method, ranking (jsonb: service, score, factors[]), computed_at |
| incident_timeline | id, incident_id, kind, payload (jsonb), actor_id, ts |
| incident_comments | id, incident_id, author_id, body, ts |
| url_monitors / url_checks | url, interval_s, … / status_code, total_ms, dns_ms, tls_days_left, ok, ts |
| fault_injections | id, scenario, target, params (jsonb), started_at, ended_at, run_id |
| experiment_runs | id, config (jsonb: detector, strategy, rca, seed, versions), started_at, results (jsonb) |
| notifications | id, user_id, incident_id, channel, sent_at |

## 5. Ports (host)

Telemetry backends, the lab collector port and the lab debug ports bind to `127.0.0.1`; *public* ports and the core
services (Postgres, Redis, Mailpit) bind to all interfaces. Containers talk to each other over the compose network.

| Port | Service | Port | Service |
|---|---|---|---|
| 5173 | web (dev) | 4317/4318 | collector OTLP gRPC/HTTP (lab, no auth) |
| 8000 | api, incl. OTLP/HTTP for connected apps at `/api/ingest` — *public* | 4320 | collector OTLP HTTP, only for the api (ADR-0007) |
| 8080 | api-gateway (demo) — *public* | 9090 | Prometheus |
| 8081 / 8082 / 8083 | order / payment / inventory (`/__fault`, debugging) | 3100 | Loki |
| 5432 | platform Postgres | 3200 | Tempo |
| 6379 | Redis | 8474 | Toxiproxy API |
| 8025 / 1025 | Mailpit UI / SMTP | 3001 | Grafana (debug profile) |

shop-db has no host port; services reach it only through Toxiproxy (`toxiproxy:15432` for order-service,
`toxiproxy:15433` for inventory-service), so every DB call can be faulted per edge.

### Service health and dependency edges

Computed on request from the last 2 minutes of telemetry; every state comes with a reason (NFR-06). The limits are
settings (`SENTINEL_HEALTH_*`), not learned baselines; anomaly detection (Phase 3) is separate.

| State | Rule |
|---|---|
| down | no telemetry for 90 s, or ≥ 90 % of the requests fail |
| degraded | ≥ 5 % of the requests fail, or p95 latency ≥ 500 ms |
| healthy | otherwise |
| unknown | Prometheus is unavailable; the services stay listed from PostgreSQL |

Edges use the same limits (`error`, `slow`, `ok`) plus `idle` for edges seen in the last hour without current calls.

## 6. Fault scenarios (ground truth = target service)

| ID | Scenario | Mechanism | True root cause |
|---|---|---|---|
| S1 | DB latency | Toxiproxy `latency` 400 ms on order→shop-db | shop-db (or order-db edge) |
| S2 | Service errors | payment-service fault flag: 40 % HTTP 500 | payment-service |
| S3 | CPU saturation | inventory-service fault flag: busy loop | inventory-service |
| S4 | Cascading failure | Toxiproxy `timeout` on inventory→shop-db → order → gateway | shop-db / inventory edge |
| S5 | Service down | `docker pause payment-service` via API | payment-service |
| S6 (opt.) | Memory leak | order-service fault flag: growing list | order-service |
