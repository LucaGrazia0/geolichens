"""Conservative cleanup of known downloaded caches in the current QGIS profile.

No recursive folder deletion, arbitrary paths, confirmed locality archives or
manual datasets. A preview is an immutable list; new/changed files are skipped.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import re

from qgis.core import QgsApplication


@dataclass(frozen=True)
class CacheEntry:
    path: Path
    group: str
    dataset: bool
    size: int
    identity: tuple


class CacheCleanupService:
    RULES = (
        ('Località Photon', 'geolichen/photon_cache', r'[a-f0-9]{64}\.json', False),
        ('Sentieri OSM', 'geolichen_cache/osm_trails', r'[a-f0-9]{64}\.json(?:\.coverage\.json)?', False),
        ('Geometrie località OSM', 'geolichen_cache/osm_search_geometry', r'[a-f0-9]{64}\.json', False),
        ('Risposte ITALIC', 'geolichen', r'italic_cache\.json', False),
        ('DEM automatici', 'geolichen/tinitaly_dem', r'[a-f0-9]{64}\.(?:json|tif(?:\.aux\.xml|\.ovr)?)', True),
        ('Carte fitoclimatiche automatiche', 'geolichen/fitoclimate', r'[a-f0-9]{64}\.(?:json|geojson)', True),
    )

    def __init__(self, profile=None):
        self.profile = Path(profile or QgsApplication.qgisSettingsDirPath()).resolve()

    @staticmethod
    def _normalized(path):
        return os.path.normcase(os.path.abspath(str(path)))

    def _safe(self, path):
        try:
            path.relative_to(self.profile)
            # Reject symlinks/junctions at every level, including links inside the profile.
            return self._normalized(path.resolve()) == self._normalized(path)
        except (OSError, ValueError, RuntimeError):
            return False

    @staticmethod
    def _identity(path):
        stat = path.lstat()
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)

    def scan(self, protected_paths=()):
        protected = {self._normalized(Path(p).resolve()) for p in protected_paths if p}
        protected_dirs = {path for path in protected if Path(path).is_dir()}
        protected_stems = set()
        for path in protected:
            file = Path(path)
            match = re.match(r'^([a-f0-9]{64})\.', file.name)
            if match:
                protected_stems.add((self._normalized(file.parent), match.group(1)))
        entries, kept, errors = [], [], []
        for group, relative, pattern, dataset in self.RULES:
            folder = self.profile / relative
            if not self._safe(folder) or not folder.is_dir():
                continue
            try:
                files = list(folder.iterdir())
            except OSError:
                errors.append(group)
                continue
            for path in sorted(files):
                if not re.fullmatch(pattern, path.name) or not self._safe(path) or path.is_symlink() or not path.is_file():
                    continue
                try:
                    identity = self._identity(path)
                    item = CacheEntry(path, group, dataset, identity[2], identity)
                    match = re.match(r'^([a-f0-9]{64})\.', path.name)
                    key = (self._normalized(path.parent), match.group(1)) if match else None
                    if (self._normalized(path) in protected or key in protected_stems
                            or any(self._normalized(path).startswith(folder + os.sep) for folder in protected_dirs)):
                        kept.append(item)
                    else:
                        entries.append(item)
                except OSError:
                    errors.append(group)
        return dict(entries=entries, protected=kept, errors=errors)

    def clear(self, preview, protected_paths=()):
        # Rescan: reject injected paths and honor protections added since the preview.
        current = {item.path: item for item in self.scan(protected_paths)['entries']}
        removed, total, skipped, errors, paths = 0, 0, 0, [], []
        for item in preview:
            fresh = current.get(item.path)
            if fresh is None or fresh != item:
                skipped += 1
                continue
            try:
                if not self._safe(item.path) or item.path.is_symlink() or self._identity(item.path) != item.identity:
                    skipped += 1
                    continue
                item.path.unlink()
                removed += 1
                total += item.size
                paths.append(str(item.path))
            except OSError:
                errors.append(item.group)
        return dict(removed=removed, bytes=total, skipped=skipped, errors=errors, paths=paths)
