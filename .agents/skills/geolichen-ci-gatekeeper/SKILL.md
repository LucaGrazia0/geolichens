---
name: geolichen-ci-gatekeeper
description: >-
  Pre-commit, pre-push, security, and PR readiness gatekeeper for GeoLichen
  (controllo qualità, sicurezza, lint, pre-commit, prima di fare push o aprire una PR).
  Use this skill when the user asks to verify changes before committing, pushing,
  or opening a PR, run ruff/bandit/security checks, or diagnose GitHub Actions
  failures (.github/workflows/checks.yml) — anche per richieste in italiano come
  "controlla prima del push", "verifica sicurezza", "controlla il codice".
---

# GeoLichen CI & Security Gatekeeper

Run the same source, lint, security, and release-tool checks enforced by `.github/workflows/checks.yml` before pushing or opening a PR.

## Procedure

### 1. Inspect Working Tree Scope
Run `git status` and `git diff --stat` to identify what changed and ensure no unintended files (`dist/`, `output/`, `data/`, `.cache`, or secrets) are staged.

### 2. Run Fast Local Source & Security Checks
Execute the fast non-QGIS checks from the repository root (Python 3.10+ with `requirements/development.txt` installed):

```sh
python -B tools/check_source.py
ruff check .
python -B tests/regression_security.py
python -B tests/regression_release_tools.py
python -B tools/security_audit.py --report dist/security-audit.json
```

Notes:
- On Windows PowerShell 5.1, run commands sequentially with `;` or one by one (do not use `&&`).
- If `ruff`, `bandit`, or `detect-secrets` is missing in the active Python environment, report which tool is missing rather than skipping silently.

### 3. Evaluate QGIS Runtime Regression Needs
If changes touch `core/`, `services/`, `gui/`, `controllers/`, or `plugin.py`:
- Recommend (or run, if a QGIS Python / OSGeo4W Shell is available) the runtime suite:
  - Windows (OSGeo4W Shell): `python -B tools/run_checks.py --expect-qgis 3.40 --report dist/checks-windows-340.json`
  - macOS: `QT_QPA_PLATFORM=offscreen /Applications/QGIS.app/Contents/MacOS/python -B tools/run_checks.py --report dist/checks-macos.json`
- For pure PyQt6 widget checks (only in a separate Python with PyQt6, never inside QGIS 3): `python -B tests/qt6_widgets.py`.

### 4. Report Verdict
Summarize clearly:
- **PASS / FAIL** for each check actually executed (never claim a check passed without running it).
- Exact file/line and root cause for any failure (e.g., `check_source.py` metadata/manual version mismatch, `ruff` `E9`/`F821`/`F822`/`F823`, or `security_audit.py` findings).
- Confirmation that `dist/` reports generated locally remain untracked/ignored before commit.
