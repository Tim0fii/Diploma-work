# ADR-0001: Redis Streams instead of RabbitMQ
- Status: accepted · Date: 2026-12-20
## Context
The proposal used RabbitMQ for asynchronous events and Redis for cache. The event volume in the lab is small (tens of events per minute) and Redis is needed anyway.
## Decision
Use Redis 8.8 Streams (`XADD`, consumer groups, `XACK`, pending-entry reclaim) as the internal event bus (`anomalies`, `incident-events`). No RabbitMQ.
## Alternatives considered
RabbitMQ 4 (richer routing, extra container + ops); Kafka (far too heavy for a diploma MVP); in-process queues (no decoupling between worker stages).
## Consequences
+ One container and one technology less; at-least-once delivery with consumer groups; easy replay for experiments.
− No complex routing/exchanges; durability depends on Redis AOF settings (enable `appendonly yes`).
