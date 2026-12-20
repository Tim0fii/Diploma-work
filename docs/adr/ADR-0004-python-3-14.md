# ADR-0004: Python 3.14 instead of 3.15
- Status: accepted · Date: 2026-12-20
## Context
Python 3.15.0 was released on 2026-10-09; 3.14 has a full year of ecosystem support.
## Decision
Use Python 3.14.x for platform and Python demo services.
## Consequences
+ Prebuilt wheels for scikit-learn/numpy/pandas and stable OTel instrumentations. − Misses 3.15 features (not needed).
