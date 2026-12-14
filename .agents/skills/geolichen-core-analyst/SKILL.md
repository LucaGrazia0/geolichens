---
name: geolichen-core-analyst
description: >-
  Core geometry, scoring, and regression analyst for GeoLichen (analisi logica
  scientifica, score, incertezze, resolver, geocoding OSM, test di regressione).
  Use this skill when modifying core/, core/resolvers/, services/scoring_model.py,
  services/uncertainty_service.py, or services/osm_geocoding_service.py — anche
  per richieste in italiano come "controlla che non cambi lo score", "verifica
  incertezze", o "quali test di regressione servono".
---

# GeoLichen Core & Scoring Regression Analyst

Protect GeoLichen's scientific formulas, uncertainty estimates, and geometry resolution contracts when changing `core/` or `services/`.

## Procedure

### 1. Check Invariant Boundaries
- Inspect `git diff` for any edits to:
  - `services/scoring_model.py` (ranking/scoring formulas)
  - `services/uncertainty_service.py` (uncertainty radius/estimates)
  - `core/resolvers/` and `core/geometry_resolution_engine.py` (geometry contracts)
- If the task is a UI, caching, or network fix, verify these files were **not** altered as a side effect.

### 2. Map Changes to Regression Suites
Identify and run (or recommend running in QGIS Python via `tools/run_checks.py`) the relevant regression tests:
- Scoring / ranking changes: `tests/regression_scoring.py`
- Locality parsing / search changes: `tests/regression_locality_search.py`
- OSM / Photon / Overpass geocoding & cache: `tests/regression_osm_geocoding.py`
- End-to-end ecological analysis: `tests/regression_analysis.py`
- Diagnostics & provenance: `tests/regression_diagnostics.py`

### 3. Report
State clearly:
- Whether scoring, uncertainty, or resolver contracts were touched.
- Which regression tests cover the change and their PASS/FAIL status if executed.
