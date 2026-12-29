# ADR-0007: Connected applications send OTLP through the platform API
- Status: accepted
- Date: 2026-12-29
## Context
FR-03 requires that an admin issues and revokes API keys for connected applications. In Phase 1 the collector accepted
their telemetry directly (ports 4319/4320) with **one static bearer token** for everybody. That cannot be revoked per
application, does not show who sent what, and a change needs a collector restart. The collector cannot look up keys in
PostgreSQL: `bearertokenauth` reads tokens from its configuration or a file.
## Decision
The API is an ingest gateway: `POST /api/ingest/v1/{traces,metrics,logs}`.
1. The API key is looked up by its SHA-256 hash (the key is 256 random bits, so a slow password hash is unnecessary).
2. The OTLP body is forwarded **unchanged** to the collector's `otlp/connected` receiver (HTTP, 4320) with an internal
   token that only the API and the collector know. The port is bound to 127.0.0.1.
3. If the key is limited to one service, the API adds the header `x-sentinel-service-scope`, and the collector overwrites
   `service.name` with it. A client cannot set this header itself, so it cannot report as another service.

A standard OpenTelemetry SDK needs only `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS`.
## Alternatives considered
- **Token file for `bearertokenauth`**, written by the API: needs a shared volume and keeps keys in clear text; the
  collector would still not know which key belongs to which service.
- **OIDC / external auth extension**: an identity provider only for this purpose; too much for the scope.
- **Custom collector build with a PostgreSQL extension**: contradicts "off-the-shelf telemetry" and adds a Go build.
## Consequences (positive / negative)
+ Keys work and stop working immediately; last use is visible; the service name can be trusted for scoped keys.
+ Only one public port (8000) for connected applications.
− The API is in the data path: if it is down, connected applications have to retry (OTLP exporters do for HTTP 503).
  The lab does not use this path, so experiments are not affected.
− OTLP over gRPC is not available to connected applications, only OTLP/HTTP (supported by all SDKs).
− Requests are buffered in memory (limit 8 MB per request).
