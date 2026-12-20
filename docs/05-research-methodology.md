# 05 — Research Methodology

## Research questions

- **RQ1** How do static threshold, EWMA moving average, rolling Z-score and Isolation Forest differ in detection accuracy, false-positive rate and detection delay?
- **RQ2** Does topology-aware correlation group symptoms better than time-only correlation?
- **RQ3** Can temporal order, metric deviation and the dependency graph rank the true root cause at the top?
- **RQ4** Does a correlated incident with RCA reduce the diagnostic effort compared with raw alerts?

## Methods under comparison

**Detectors (RQ1)** — same signals, same windows:
1. Static threshold (per-signal SLO limits, e.g. p95 > 500 ms, error_ratio > 5 %).
2. EWMA band: alert if |x − μ_ewma| > k·σ_ewma (α, k tuned on a validation run).
3. Rolling Z-score over the last 10 min, |z| > 3.
4. Isolation Forest (multivariate: rps, error_ratio, p95, cpu) trained on 30 min of fault-free baseline; contamination tuned.

**Correlation strategies (RQ2)**
- C0 none (1 anomaly = 1 alert) · C1 time window (W = 3 min) · C2 topology (services within ≤ 2 hops in the dependency graph) · C3 combined (time ∧ (topology ∨ shared trace_id)).

**RCA methods (RQ3)**
- M1 *Earliest onset* baseline: the service whose anomaly started first.
- M2 *Weighted evidence score*: `w1·onset_rank + w2·normalized_deviation + w3·graph_position (anomalous service whose downstream deps are healthy) + w4·self_time_share (from spans) + w5·log_error_surge`; factors shown to the user.
- M3 *Personalized PageRank* on the reversed dependency graph, personalization = anomaly scores (MicroRCA-style).

## Experimental protocol

- Scenarios S1–S5 (S6 optional), **≥ 10 runs each** (≥ 50 runs), each run: 10 min warm-up baseline → fault for 5 min → 5 min recovery.
- Constant k6 load (e.g. 20 RPS) with fixed seed; same hardware (desktop PC) for all reported runs.
- Ground truth from `fault_injections`. A second set with **two overlapping faults** is needed to measure false merges.
- Raw telemetry windows are exported per run, so **all methods are evaluated offline on identical data** (replay), not only live.
- Record versions, config and seeds in `experiment_runs.config`.

## Metrics

| Area | Metrics |
|---|---|
| Detection | Event-level Precision, Recall, F1; false positives per hour of fault-free time; detection delay (s) from fault start. A fault counts as detected if any anomaly on an affected service falls in [start, end + 60 s]. |
| Correlation | Incidents per fault (ideal 1.0), false merges (incident mixes two faults), missed correlations (affected services left in separate incidents), alert compression ratio. |
| RCA | Top-1, Top-3 accuracy, Mean Reciprocal Rank. |
| Diagnosis effort (RQ4) | Alerts the engineer must inspect; rank position of the true cause; optional mini user study (3–5 participants, time to correct diagnosis, raw alerts vs. platform). |

## Threats to validity (for the Discussion chapter)

Synthetic lab with 4 services; injected faults are cleaner than real incidents; dependency graph is small; tuning on the same scenarios risks overfitting (mitigate with a separate validation run set); single-machine timing effects.

## Output for the thesis

`experiments/results/*.csv` → notebooks in `experiments/analysis/` → figures (PNG/SVG) + tables pasted into the Word thesis.
