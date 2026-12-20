# ADR-0005: Loki 3.7 instead of 4.0
- Status: accepted (re-evaluate in Phase 5) · Date: 2026-12-20
## Context
Loki 4.0 was in release-candidate stage in November 2026 and removes Simple Scalable mode, legacy stores and several config options.
## Decision
Use Loki 3.7.x in monolithic mode with TSDB/v13 schema and filesystem storage. Upgrading later is low-risk because only monolithic mode and TSDB are used.
## Consequences
+ Stable, many working examples. − Will not be the newest major at defense time; document in thesis.
