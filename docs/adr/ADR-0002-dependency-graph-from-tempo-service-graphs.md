# ADR-0002: Dependency graph derived from Tempo service graphs
- Status: accepted · Date: 2026-12-20
## Context
Correlation (topology strategy) and RCA need a service dependency graph. A hand-maintained map gets stale and is unrealistic for connected apps.
## Decision
Enable Tempo metrics-generator `service-graphs` processor, remote-write to Prometheus, and build the graph from `traces_service_graph_request_total` / `..._failed_total` / latency histograms. Snapshot the graph to PostgreSQL periodically. A static YAML fallback exists for services without traces.
## Alternatives considered
Static YAML only; computing edges in our backend from raw spans (re-implements Tempo); Collector `servicegraph` connector (viable fallback if Tempo generator misbehaves).
## Consequences
+ Automatic, realistic, includes edge latency/error data used by RCA.
− Edges appear only after traffic flows; graph may miss rarely-used calls; depends on correct span kinds (client/server) in all three languages.
