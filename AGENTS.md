# GeoLichen — Project Rules for Team & Agents

GeoLichen is a QGIS plugin (Python) for ecologically assisted georeferencing of historical lichen records. It must run cleanly on both **QGIS 3.40 (PyQt5)** and **QGIS 4.2 (PyQt6)**, targeting Python 3.9+ (`pyproject.toml`).

## Core Invariants

1. **QGIS 3 / 4 & Qt5 / Qt6 Compatibility**
   - Always import Qt modules from `qgis.PyQt` (never `PyQt5` or `PyQt6` directly in plugin code).
   - Use `core/qgis_compat.py` for QGIS API differences across 3.22+ and 4.x rather than monkey-patching Qt or QGIS.
   - Use scoped enums compatible with PyQt6 (e.g., `Qt.AlignmentFlag.AlignLeft`, `QDialog.DialogCode.Accepted`) and `dialog.exec()` instead of `exec_()`.
   - Never install `PyQt6` inside the QGIS 3 Python environment.

2. **Scientific & Domain Stability**
   - Do not modify scoring formulas (`services/scoring_model.py`), uncertainty calculations (`services/uncertainty_service.py`), or geometry resolution contracts (`core/resolvers/`) as a side effect of UI, caching, or network changes.
   - Any intentional change to scoring, uncertainty, or locality parsing must be accompanied by updates/verification in the corresponding regression tests (`tests/regression_scoring.py`, `tests/regression_analysis.py`, `tests/regression_locality_search.py`).

3. **Security & Release Hygiene**
   - Never commit secrets, API keys, cached datasets, or `dist/` build artifacts.
   - Never add TLS verification bypasses (`verify=False`, `ssl._create_unverified_context`) or unvalidated redirects.
   - Keep `metadata.txt` and `docs/MANUALE_UTENTE.md` version references aligned when preparing releases.

4. **Code Style & Reuse**
   - `ruff` checks correctness errors (`E9`, `F821`, `F822`, `F823` in `pyproject.toml`); avoid sweeping reformatting unrelated to your task.
   - Reuse existing shared helpers (e.g., `services/_shared_geo_utils.py`, `services/network_service.py`, `services/storage_service.py`, `core/qgis_compat.py`) instead of duplicating utilities across `services/` or `core/`.

## Team Skills (`.agents/skills/`)

- `geolichen-ci-gatekeeper`: Run before pushing or opening a PR to execute local source, lint, security, and release-tool checks and verify CI readiness.
- `geolichen-qt-reviewer`: Run when modifying `gui/`, `controllers/plugin_controller.py`, or `core/qgis_compat.py` to catch PyQt5/PyQt6 and QGIS 3/4 compatibility issues.
- `geolichen-core-analyst`: Run when modifying `core/`, `core/resolvers/`, `services/scoring_model.py`, `services/uncertainty_service.py`, or `services/osm_geocoding_service.py` to protect scientific invariants and map regression tests.
- `geolichen-arch-docs`: Run before adding new utilities in `services/` or `core/` to reuse existing helpers, or when updating `CHANGELOG.md`, `README.md`, `metadata.txt`, and release packages.
