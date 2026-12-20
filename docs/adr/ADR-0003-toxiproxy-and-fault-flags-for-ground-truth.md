# ADR-0003: Toxiproxy + in-service fault flags as fault injector
- Status: accepted · Date: 2026-12-20
## Context
Experiments need repeatable faults with exact start/end timestamps (ground truth). Chaos Mesh (proposal reference) requires Kubernetes.
## Decision
Network faults (latency, timeout, connection down) via Toxiproxy HTTP API placed between services and shop-db; application faults (HTTP 500 ratio, CPU burn, memory growth) via authenticated `/__fault` endpoints in each demo service; service-down via Docker pause. The platform lab API orchestrates them and writes `fault_injections`.
## Alternatives considered
Chaos Mesh / Litmus (need K8s); Pumba (Docker-level, less precise); random sleeps in code only (not realistic for network faults).
## Consequences
+ Deterministic, scriptable, exact ground truth, works on Docker Desktop.
− Faults are cleaner than production incidents (threat to validity). Docker pause needs docker.sock access for the API container (restrict to lab profile).
