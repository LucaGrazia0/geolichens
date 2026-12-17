"""Public PCN geolithology clipped to the selected area and saved for offline reuse."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

from qgis.core import (QgsApplication, QgsFeature, QgsGeometry, QgsOgcUtils, QgsRectangle,
                       QgsVectorLayer)

from ..core.qgis_compat import GeometryType
from .bounded_download_service import download_file
from .wfs_xml_service import read_feature_collection


class GeolithologyService:
    ENDPOINT = 'http://wms.pcn.minambiente.it/ogc'
    MAP = '/ms_ogc/wfs/Carta_geolitologica.map'
    DATASET = 'GE.CARTAGEOLITOLOGICA'
    LABEL = 'Carta geolitologica'
    FIELD = 'descrizione'
    FIELDS = (FIELD, 'legenda_li', 'famiglia')
    ATTRIBUTION = 'Carta geolitologica d’Italia, MASE / Geoportale Nazionale. Scala 1:500.000.'
    MAX_BYTES = 50_000_000
    MAX_ARCHIVE_BYTES = 150_000_000
    MAX_FEATURES = 5000
    GML = '{http://www.opengis.net/gml}'
    SOURCE = '{http://mapserver.gis.umn.edu/mapserver}'

    def __init__(self, downloader=None, *, cache_dir=None):
        self.downloader = downloader or self._download
        self.cache_dir = Path(cache_dir or Path(QgsApplication.qgisSettingsDirPath()) / 'geolichen' / 'geolithology')

    @classmethod
    def supports_layer(cls, layer):
        return (isinstance(layer, QgsVectorLayer) and layer.isValid() and layer.crs().isValid()
                and layer.geometryType() == GeometryType.Polygon and cls.FIELD in layer.fields().names())

    @classmethod
    def _download(cls, url, path, cancelled):
        download_file(url, path, cancelled, max_bytes=cls.MAX_BYTES, label=cls.LABEL)

    @classmethod
    def _url(cls, box, **options):
        bbox = ','.join(str(value) for value in (box.xMinimum(), box.yMinimum(),
                                                box.xMaximum(), box.yMaximum()))
        params = dict(map=cls.MAP, service='WFS', version='1.1.0', request='GetFeature',
                      typeName=cls.DATASET, bbox=bbox + ',urn:ogc:def:crs:OGC:1.3:CRS84')
        return cls.ENDPOINT + '?' + urlencode(params | options)

    @classmethod
    def _polygon(cls, feature):
        boundary = feature.find(cls.SOURCE + 'boundary')
        if boundary is None or len(boundary) != 1 or boundary[0].get('srsName') != 'EPSG:4326':
            raise ValueError('Sistema di riferimento della Carta geolitologica inatteso.')
        shape = boundary[0]
        if shape.tag == cls.GML + 'Polygon':
            elements = [shape]
        elif shape.tag == cls.GML + 'MultiSurface':
            wrappers = {cls.GML + 'surfaceMember', cls.GML + 'surfaceMembers'}
            elements = [element for wrapper in shape for element in wrapper]
            if (any(wrapper.tag not in wrappers or not len(wrapper) for wrapper in shape)
                    or any(element.tag != cls.GML + 'Polygon' for element in elements)):
                raise ValueError('Superfici GML della Carta geolitologica non riconosciute.')
        else:
            raise ValueError('Geometria della Carta geolitologica non riconosciuta.')
        if not elements or any(node.get('srsName', 'EPSG:4326') != 'EPSG:4326' for node in shape.iter()):
            raise ValueError('Geometria GML vuota o con sistemi di riferimento misti.')
        polygons = []
        for element in elements:
            polygon = QgsOgcUtils.geometryFromGML(ET.tostring(element, encoding='unicode'))
            if polygon.isEmpty() or polygon.type() != GeometryType.Polygon:
                raise ValueError('Poligono GML della Carta geolitologica illeggibile.')
            # The WFS returns latitude/longitude for EPSG:4326 even when the query uses CRS84.
            polygon.get().swapXy()
            if not QgsRectangle(-180, -90, 180, 90).contains(polygon.boundingBox()):
                raise ValueError('Coordinate della Carta geolitologica fuori intervallo.')
            polygons.append(polygon)
        geometry = QgsGeometry.collectGeometry(polygons)
        return geometry if geometry.isGeosValid() else geometry.makeValid()

    @classmethod
    def _layer(cls, document, area, expected, cancelled):
        members = document.findall(cls.GML + 'featureMember')
        if len(members) != expected:
            raise ValueError('Download geolitologico incompleto: il numero di poligoni non coincide con il conteggio WFS.')
        fields = '&'.join(f'field={name}:string' for name in cls.FIELDS)
        layer = QgsVectorLayer(f'MultiPolygon?crs=EPSG:4326&index=yes&{fields}',
                               'GeoLichen — Carta geolitologica temporanea', 'memory')
        features = []
        for member in members:
            if cancelled():
                raise InterruptedError('Download della Carta geolitologica annullato.')
            if len(member) != 1 or member[0].tag != cls.SOURCE + cls.DATASET:
                raise ValueError('Elemento WFS geolitologico non riconosciuto.')
            source = member[0]
            if source.find(cls.SOURCE + cls.FIELD) is None:
                raise ValueError('Campo descrizione assente nella Carta geolitologica.')
            clipped = cls._polygon(source).intersection(area)
            if clipped.lastError():
                raise ValueError('Ritaglio della Carta geolitologica non riuscito.')
            if clipped.type() != GeometryType.Polygon:
                clipped.convertGeometryCollectionToSubclass(GeometryType.Polygon)
            if clipped.isEmpty() or clipped.type() != GeometryType.Polygon:
                continue
            if not clipped.isMultipart():
                clipped.convertToMultiType()
            if not clipped.isGeosValid():
                raise ValueError('Poligono geolitologico ritagliato non valido.')
            feature = QgsFeature(layer.fields())
            feature.setGeometry(clipped)
            feature.setAttributes([(source.findtext(cls.SOURCE + name) or '').strip() for name in cls.FIELDS])
            features.append(feature)
        if not any(feature[cls.FIELD] for feature in features):
            raise ValueError('Nessuna descrizione litologica disponibile dentro l’area di interesse.')
        if not layer.isValid() or not layer.dataProvider().addFeatures(features)[0]:
            raise ValueError('Impossibile creare il layer geolitologico temporaneo.')
        layer.updateExtents()
        layer.setCustomProperty('geolichen/attribution', cls.ATTRIBUTION)
        metadata = layer.metadata()
        metadata.setTitle(cls.LABEL + ' d’Italia — ritaglio')
        metadata.setAbstract(cls.ATTRIBUTION + ' Ritaglio per l’area di interesse.')
        layer.setMetadata(metadata)
        return layer

    def cached(self, area):
        """Only reuse complete downloads that cover the actual polygon, including holes."""
        if area is None or area.isEmpty():
            return None
        ordered = sorted(self.cache_dir.glob('*.json'))
        exact = self.cache_dir / (self._area_key(area) + '.json')
        for sidecar in [exact, *(p for p in ordered if p != exact)]:
            path = sidecar.with_suffix('.geojson')
            try:
                if sidecar.stat().st_size > self.MAX_BYTES or path.stat().st_size > self.MAX_ARCHIVE_BYTES:
                    continue
                metadata = json.loads(sidecar.read_text(encoding='utf-8'))
                if (metadata['endpoint'] != self.ENDPOINT or metadata['dataset'] != self.DATASET
                        or metadata['field'] != self.FIELD):
                    continue
                coverage = QgsGeometry.fromWkt(metadata['coverage'])
                if (coverage.isEmpty() or not coverage.isGeosValid()
                        or not coverage.buffer(1e-10, 4).contains(area)):
                    continue
                if metadata['sha256'] != hashlib.sha256(path.read_bytes()).hexdigest():
                    continue
                layer = QgsVectorLayer(str(path), 'GeoLichen — Carta geolitologica dall’archivio', 'ogr')
                if not self.supports_layer(layer) or layer.featureCount() != metadata['count'] or not layer.featureCount():
                    continue
                layer.setCustomProperty('geolichen/attribution', self.ATTRIBUTION)
                layer.setCustomProperty('geolichen/from_archive', True)
                return layer
            except (OSError, KeyError, TypeError, ValueError):
                continue
        return None

    def _area_key(self, area):
        return hashlib.sha256(area.asWkt(14).encode('utf-8')).hexdigest()

    def _save_archive(self, area, layer, cancelled):
        features = []
        for feature in layer.getFeatures():
            if cancelled():
                raise InterruptedError('Download della Carta geolitologica annullato.')
            features.append(dict(type='Feature', geometry=json.loads(feature.geometry().asJson(12)),
                                 properties=dict(zip(self.FIELDS, feature.attributes()))))
        payload = json.dumps(dict(type='FeatureCollection', features=features), ensure_ascii=False).encode('utf-8')
        if len(payload) > self.MAX_ARCHIVE_BYTES:
            raise ValueError('Archivio geolitologico troppo grande. Scegli un’area più piccola.')
        metadata = dict(endpoint=self.ENDPOINT, dataset=self.DATASET, field=self.FIELD,
                        coverage=area.asWkt(14), count=len(features), attribution=self.ATTRIBUTION,
                        sha256=hashlib.sha256(payload).hexdigest())
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        name = self._area_key(area)
        with TemporaryDirectory(prefix='publish-', dir=self.cache_dir) as temporary:
            data = Path(temporary) / 'layer.geojson'
            sidecar = Path(temporary) / 'layer.json'
            data.write_bytes(payload)
            sidecar.write_text(json.dumps(metadata, ensure_ascii=False), encoding='utf-8')
            if cancelled():
                raise InterruptedError('Download della Carta geolitologica annullato.')
            os.replace(data, self.cache_dir / (name + '.geojson'))
            os.replace(sidecar, self.cache_dir / (name + '.json'))

    def fetch(self, area, progress, cancelled, *, offline=False):
        if cancelled():
            raise InterruptedError('Download della Carta geolitologica annullato.')
        if area is None or area.isEmpty() or area.type() != GeometryType.Polygon or not area.isGeosValid():
            raise ValueError('Area di interesse geolitologica vuota o non valida.')
        progress(0, 'Cerco una Carta geolitologica già conservata…')
        archived = self.cached(area)
        if archived is not None:
            progress(100, 'Carta geolitologica pronta dall’archivio offline.')
            return archived
        if offline:
            raise ValueError('Nessuna Carta geolitologica archiviata copre l’area.')
        box = area.boundingBox()
        with TemporaryDirectory(prefix='geolichen-pcn-') as workspace:
            path = Path(workspace) / 'response.xml'
            progress(10, 'Verifica della copertura geolitologica…')
            self.downloader(self._url(box, resultType='hits'), path, cancelled)
            hits = read_feature_collection(path, self.MAX_BYTES, 'geolitologico')
            try:
                expected = int(hits.attrib['numberOfFeatures'])
            except (KeyError, ValueError) as exc:
                raise ValueError('Il WFS non indica il numero di poligoni geolitologici.') from exc
            if expected < 1:
                raise ValueError('La Carta geolitologica non restituisce poligoni per quest’area.')
            if expected > self.MAX_FEATURES:
                raise ValueError('Troppi poligoni per un solo download: scegli un’area più piccola.')
            progress(30, 'Download e ritaglio della Carta geolitologica…')
            # A small maxFeatures can truncate before the WFS spatial filter.
            self.downloader(self._url(box, maxFeatures=str(self.MAX_FEATURES + 1)), path, cancelled)
            layer = self._layer(read_feature_collection(path, self.MAX_BYTES, 'geolitologico'),
                                area, expected, cancelled)
            self._save_archive(area, layer, cancelled)
            progress(100, 'Carta geolitologica pronta.')
            return layer
