"""One explicit AOI for all online layer downloads and project-lived data."""
import json
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
import math

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry,
                       QgsProject, QgsFeatureRequest, QgsCsException, QgsProviderRegistry,
                       QgsVectorLayer)

from ..core.qgis_compat import GeometryType


class AreaDataService:
    LABELS = {'dem': 'il DEM', 'trails': 'i sentieri OSM', 'fitoclimate': 'la carta fitoclimatica',
              'geology': 'la carta geolitologica'}
    ARCHIVE_LAYERS = {
        'fitoclimate': ('fitoclima', 'Carta fitoclimatica — Italia', ('d_macrocli', 'd_macrocl1', 'd_macrocl2')),
        'geology': ('geologia', 'Carta geologica — Lombardia', ('LITOLOGIA',)),
        'soil': ('suoli', 'Carta pedologica — Lombardia', ('PH_1M',)),
    }
    NATIONAL_ARCHIVE_LAYERS = {
        'fitoclimate': ('fitoclima_mase', 'Carta fitoclimatica d’Italia — MASE / CNR', ARCHIVE_LAYERS['fitoclimate'][2]),
        'geology': ('litologia_ispra_100k', 'Carta litologica d’Italia — ISPRA, 1:100.000', ('descrizione',)),
    }

    def __init__(self, project=None):
        self.project = project or QgsProject.instance()
        # The workspace belongs to the project, so reloading the plugin cannot
        # delete a temporary raster still being sampled by QGIS.
        if not hasattr(self.project, '_geolichen_area_session_token'):
            self.project._geolichen_area_session_token = uuid4().hex
            def new_session():
                self.project._geolichen_area_session_token = uuid4().hex
            self.project.cleared.connect(new_session)
        if not hasattr(self.project, '_geolichen_area_workspaces'):
            self.project._geolichen_area_workspaces = []

    def area(self):
        wkt = self.project.readEntry('GeoLichen', 'online_area_wkt', '')[0]
        geometry = QgsGeometry.fromWkt(wkt) if wkt else None
        return geometry if geometry is not None and not geometry.isEmpty() else None

    @staticmethod
    def polygon_from_layer(layer):
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or layer.geometryType() != GeometryType.Polygon:
            raise ValueError('Scegli un layer poligonale caricato nel progetto.')
        request = QgsFeatureRequest().setNoAttributes()
        features = layer.getSelectedFeatures(request) if layer.selectedFeatureCount() else layer.getFeatures(request)
        polygons = []
        for feature in features:
            geometry = feature.geometry()
            if geometry.isEmpty():
                continue
            if not geometry.isGeosValid():
                geometry = geometry.makeValid()
            if not geometry.isEmpty() and geometry.type() == GeometryType.Polygon:
                polygons.append(geometry)
        if not polygons:
            raise ValueError('Il layer o la selezione non contiene poligoni validi.')
        result = QgsGeometry.unaryUnion(polygons) if len(polygons) > 1 else polygons[0]
        if result.isEmpty() or result.type() != GeometryType.Polygon or not result.isGeosValid():
            raise ValueError('Impossibile costruire un’area valida con i poligoni scelti.')
        return result

    def set_area(self, geometry, crs):
        if geometry is None:
            raise ValueError('Area di interesse assente.')
        result = QgsGeometry(geometry)
        if (result.isEmpty() or not result.isGeosValid()
                or result.type() != QgsGeometry.fromWkt('POLYGON EMPTY').type()):
            raise ValueError('Area di interesse vuota o non valida.')
        if not crs.isValid():
            raise ValueError('CRS dell’area di interesse non valido.')
        try:
            result.transform(QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem('EPSG:4326'), self.project))
        except QgsCsException as exc:
            raise ValueError('Impossibile trasformare l’area in WGS84.') from exc
        box = result.boundingBox()
        if (not all(math.isfinite(x) for x in (box.xMinimum(),box.yMinimum(),box.xMaximum(),box.yMaximum()))
                or box.xMinimum() < -180 or box.xMaximum() > 180
                or box.yMinimum() < -90 or box.yMaximum() > 90):
            raise ValueError('Coordinate dell’area fuori intervallo.')
        self.project.writeEntry('GeoLichen', 'online_area_wkt', result.asWkt(14))
        return result

    def layer(self, role):
        identifier = self.project.readEntry('GeoLichen', 'online_area_layer/' + role, '')[0]
        layer = self.project.mapLayer(identifier) if identifier else None
        if (layer is not None and layer.isValid() and layer.customProperty('geolichen/area_role', '') == role
                and layer.customProperty('geolichen/area_session', '') == self.project._geolichen_area_session_token):
            return layer
        return None

    def require(self, role, geometry):
        area, layer = self.area(), self.layer(role)
        if area is None:
            raise ValueError('Definisci prima l’area di interesse in Configurazione → Dati online.')
        if layer is None or layer.customProperty('geolichen/area_wkt', '') != area.asWkt(14):
            raise ValueError('Scarica prima ' + self.label(role) + ' per l’area di interesse selezionata.')
        if geometry is None or geometry.isEmpty() or not area.buffer(1e-10, 4).contains(geometry):
            raise ValueError('Il buffer esce dall’area di interesse: definisci e scarica un’area più ampia.')
        return layer

    @staticmethod
    def label(role):
        return AreaDataService.LABELS[role]

    def workspace(self):
        path = Path(tempfile.mkdtemp(prefix='geolichen-area-'))
        self.project._geolichen_area_workspaces.append(path)
        def cleanup():
            shutil.rmtree(path, ignore_errors=True)
            if path in self.project._geolichen_area_workspaces:
                self.project._geolichen_area_workspaces.remove(path)
            for signal in (self.project.cleared,
                           QCoreApplication.instance().aboutToQuit if QCoreApplication.instance() is not None else None):
                if signal is not None:
                    try:signal.disconnect(cleanup)
                    except (TypeError,RuntimeError):pass
        self.project.cleared.connect(cleanup)
        if QCoreApplication.instance() is not None:
            QCoreApplication.instance().aboutToQuit.connect(cleanup)
        return path

    def copy_file(self, path, name):
        target = self.workspace()/name
        shutil.copyfile(path, target)
        return str(target)

    def publish(self, role, layer, file_path='', metadata=None):
        if role not in self.LABELS or self.area() is None or not layer.isValid():
            raise ValueError('Layer o area temporanei non validi.')
        layer.setCustomProperty('geolichen/area_session', self.project._geolichen_area_session_token)
        layer.setCustomProperty('geolichen/area_role', role)
        layer.setCustomProperty('geolichen/area_wkt', self.area().asWkt(14))
        layer.setCustomProperty('geolichen/area_data_file', str(file_path))
        layer.setCustomProperty('geolichen/area_metadata', json.dumps(metadata or {}))
        self.project.addMapLayer(layer)
        self.project.writeEntry('GeoLichen', 'online_area_layer/' + role, layer.id())
        return layer

    def info(self, role, geometry):
        layer = self.require(role, geometry)
        path = str(layer.customProperty('geolichen/area_data_file', ''))
        if not path or not Path(path).is_file():
            raise ValueError('File temporaneo non più disponibile: scarica nuovamente i dati dell’area.')
        return dict(path=path, from_cache=True,
                    metadata=json.loads(str(layer.customProperty('geolichen/area_metadata', '{}'))))

    def environment_archive_layer(self, path, role, *, national=False):
        path = Path(path).resolve()
        if path.suffix.lower() != '.gpkg' or not path.is_file():
            raise ValueError('Archivio ambientale GeoPackage non disponibile.')
        specs = self.NATIONAL_ARCHIVE_LAYERS if national else self.ARCHIVE_LAYERS
        table, name, fields = specs[role]
        uri = QgsProviderRegistry.instance().encodeUri('ogr', {'path': str(path), 'layerName': table})
        layer = next((item for item in self.project.mapLayers().values()
                      if isinstance(item, QgsVectorLayer) and item.source() == uri), None)
        if layer is None:
            layer = QgsVectorLayer(uri, name, 'ogr')
        if (not layer.isValid() or not layer.crs().isValid() or layer.featureCount() <= 0
                or layer.geometryType() != GeometryType.Polygon
                or not set(fields).issubset(layer.fields().names())):
            raise ValueError(f'Archivio ambientale incompleto: verifica il layer «{table}» e i campi {", ".join(fields)}.')
        return layer

    @staticmethod
    def memory_copy(layer, name):
        result = layer.materialize(QgsFeatureRequest())
        if not result.isValid():
            raise ValueError('Impossibile creare il layer temporaneo.')
        result.setName(name)
        for key in layer.customPropertyKeys():
            result.setCustomProperty(key, layer.customProperty(key))
        result.setMetadata(layer.metadata())
        return result
