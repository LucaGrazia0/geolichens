---
name: geolichen-arch-docs
description: >-
  Architecture scout and docs/release helper for GeoLichen (evita duplicazioni,
  cerca helper esistenti, aggiorna CHANGELOG, README, manuale, prepara release).
  Use this skill before adding new utilities in services/ or core/, or when
  updating CHANGELOG.md, README.md, metadata.txt, docs/MANUALE_UTENTE.md,
  or running tools/build_release.py / tools/prepare_release.py — anche per
  richieste in italiano come "esiste già un helper?", "aggiorna changelog",
  o "prepara la release".
---

# GeoLichen Architecture Scout & Docs/Release Helper

Prevent code duplication across the 3-developer team and keep documentation and release metadata aligned.

## Procedure

### 1. Reuse Before Creating (Architecture Scout)
Before writing a new helper in `services/` or `core/`, search for existing shared utilities:
- Geo / geometry helpers: `services/_shared_geo_utils.py`, `core/resolvers/geometry_helpers.py`
- Network / HTTP / Overpass: `services/network_service.py`, `services/overpass_transport.py`
- Storage / cache: `services/storage_service.py`
- QGIS 3/4 compatibility: `core/qgis_compat.py`, `core/enum_utils.py`

### 2. Keep Docs & Release Metadata Aligned
When preparing a release or user-visible change:
- Check version consistency across `metadata.txt`, `docs/MANUALE_UTENTE.md`, `README.md`, and `CHANGELOG.md`.
- Do not commit `dist/` artifacts or cached datasets.
- Use `tools/build_release.py` or `tools/prepare_release.py` (with `tools/check_source.py` passing first).
