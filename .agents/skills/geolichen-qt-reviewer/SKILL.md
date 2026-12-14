---
name: geolichen-qt-reviewer
description: >-
  QGIS 3.40 (PyQt5) and QGIS 4.2 (PyQt6) compatibility reviewer for GeoLichen
  (verifica interfaccia grafica, finestre, bottoni, dialog, Qt5/Qt6, compatibilità QGIS 3 e 4).
  Use this skill when creating, editing, or reviewing UI/GUI files in gui/,
  controllers/plugin_controller.py, core/qgis_compat.py, tests/qt6_widgets.py,
  or tests/regression_interface.py — anche per richieste in italiano su finestre,
  dock, dialoghi o compatibilità Qt6/QGIS 4.
---

# GeoLichen QGIS 3 / 4 & Qt5 / Qt6 Reviewer

Review UI, controller, and QGIS API bridge changes so they work on both **QGIS 3.40 (PyQt5)** and **QGIS 4.2 (PyQt6)** without monkey-patching Qt or QGIS.

## Review Checklist

### 1. Imports & Namespace
- Ensure all Qt imports use `qgis.PyQt.*` (e.g., `from qgis.PyQt import QtCore, QtWidgets`), never `PyQt5` or `PyQt6` directly.
- Ensure `sip` is imported from `qgis.PyQt` when needed, not standalone `sip`.

### 2. PyQt6 Breaking Patterns
Check changed lines in `gui/` and `controllers/` for patterns that fail in PyQt6:
- **Unscoped enums**: Require scoped enums (e.g., `QtCore.Qt.AlignmentFlag.AlignLeft`, `QtWidgets.QDialog.DialogCode.Accepted`, `QtCore.Qt.DockWidgetArea.RightDockWidgetArea`).
- **Removed `exec_()`**: Always use `.exec()` on `QDialog`, `QMenu`, etc.
- **Signals & Slots**: Verify signal signatures and lambda/slot connections do not rely on deprecated PyQt5 overloads.
- **Enum serialization/comparison**: Reuse `enum_value` from `core/enum_utils.py` where appropriate.

### 3. QGIS 3 vs QGIS 4 API Bridge
- Route QGIS version differences through `core/qgis_compat.py` (such as `FieldType`, `GeometryType`, `LayerType`, `RASTER_IDENTIFY_VALUE`, `RASTER_RESAMPLE_FILTER`, `SHADER_LINEAR`, `ADD_ATTRIBUTES`).
- Do not add ad-hoc `Qgis.QGIS_VERSION_INT` checks scattered across `gui/` or `services/` when a helper belongs in `core/qgis_compat.py`.

### 4. Test Coverage & Verification
- If a new dialog or widget behavior is added in `gui/`, check whether `tests/qt6_widgets.py` (pure PyQt6 widget smoke) and/or `tests/regression_interface.py` (QGIS-dependent UI flow) should cover it.
- Run `ruff check .` and `python -B tools/check_source.py` after edits.
- If a separate PyQt6 environment is available (never inside QGIS 3's Python), run `python -B tests/qt6_widgets.py`.
