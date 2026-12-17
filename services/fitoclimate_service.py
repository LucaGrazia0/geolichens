"""Official PCN WFS polygons, complete bounded acquisition and persistent reuse.

Macroclimate and thermotype provide indicative vegetation belts for each candidate.
Only WFS 1.0 GML2 lon/lat polygons are accepted; no remote schemas are resolved.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.parse import urlencode

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsGeometry, QgsPointXY, QgsProject, QgsRectangle, QgsVectorLayer)

from ..core.qgis_compat import GeometryType
from ._shared_geo_utils import to_float
from .bounded_download_service import download_file
from .wfs_xml_service import read_feature_collection


class FitoclimateService:
    ENDPOINT = 'http://wms.pcn.minambiente.it/ogc'
    MAP = '/ms_ogc/WFS/Carta_fitoclimatica.map'
    DATASET = 'SU.CARTA_FITOCLIMATICA'
    FIELD = 'd_macrocl1'
    THERMOTYPE_FIELDS = {'mediterraneo': 'd_macrocl1', 'temperato': 'd_macrocl2'}
    REQUIRED_FIELDS = {'d_macrocli', *THERMOTYPE_FIELDS.values()}
    # Indicative vegetation belts. Adjacent classes cover transition zones.
    ITALIC_BELTS_BY_THERMOTYPE = {
        'termomediterraneo': (1, 1), 'mesomediterraneo': (1, 2), 'supramediterraneo': (2, 3),
        'termotemperato': (2, 2), 'mesotemperato': (2, 3), 'supratemperato': (3, 4),
        'orotemperato': (4, 5), 'criorotemperato': (5, 6),
    }
    ATTRIBUTION = ('Carta fitoclimatica d’Italia, MASE / Geoportale Nazionale; '
                   'CNR, Istituto di ecologia e idrologia forestale. Scala 1:250.000. CC BY 4.0.')
    MAX_BYTES = 50_000_000
    MAX_FEATURES = 5000
    MAX_VERTICES = 1_000_000

    def __init__(self, cache_dir=None, downloader=None):
        self.cache_dir = Path(cache_dir or (
            Path(QgsApplication.qgisSettingsDirPath()) / 'geolichen' / 'fitoclimate'))
        self.downloader = downloader or self._download

    @classmethod
    def _download(cls, url, path, cancelled):
        download_file(url, path, cancelled, max_bytes=cls.MAX_BYTES, label='Carta fitoclimatica')

    @staticmethod
    def bounds(box):
        return [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]

    @classmethod
    def supports_layer(cls, layer):
        return (isinstance(layer, QgsVectorLayer) and layer.isValid() and layer.crs().isValid()
                and layer.geometryType() == GeometryType.Polygon
                and cls.REQUIRED_FIELDS.issubset(layer.fields().names()))

    @classmethod
    def candidate_context(cls, feature):
        if feature is None:
            return {}

        def value(field):
            index = feature.fields().lookupField(field)
            text = str(feature[index]).strip() if index >= 0 and feature[index] is not None else ''
            return '' if text.upper() == 'NULL' else text

        macroclimate = value('d_macrocli').lower().removeprefix('macroclima ').strip()
        field = cls.THERMOTYPE_FIELDS.get(macroclimate)
        if field is None:
            return {}
        thermotype = value(field)
        label = f'{macroclimate.capitalize()} · {thermotype}' if thermotype else macroclimate.capitalize()
        return {'fitoclimate_label': label, 'fitoclimate_raw': thermotype,
                'fitoclimate_field': field if thermotype else None,
                'fitoclimate_use': 'indicative_italic_comparison'}

    @classmethod
    def compare_to_italic(cls, thermotype, profile):
        return cls.belt_comparison(thermotype, profile)[1]

    @classmethod
    def belt_comparison(cls, thermotype, profile):
        belts = cls.ITALIC_BELTS_BY_THERMOTYPE.get((thermotype or '').strip().lower())
        if belts is None:
            return 'not_used_no_belt_layer_or_unmapped', 'Non valutabile · termotipo senza corrispondenza'
        lower = to_float(profile.get('italic_altitude_class_min'))
        upper = to_float(profile.get('italic_altitude_class_max'))
        if lower not in range(1, 7) or upper not in range(1, 7) or lower > upper:
            return 'not_used_no_italic_range', 'Non valutabile · intervallo di fasce ITALIC assente o incompleto'
        first, last = belts
        if last < lower or first > upper:
            match, status = 'no', 'Fuori intervallo indicativo'
        elif lower <= first and last <= upper:
            match, status = 'yes', 'Coerente'
        else:
            match, status = 'partial', 'Sovrapposizione parziale'
        species = f'{lower:.0f}' if lower == upper else f'{lower:.0f}–{upper:.0f}'
        mapped = str(first) if first == last else f'{first}–{last}'
        return match, f'{status} · fasce ITALIC {species}, carta ≈ {mapped}'

    def extent(self, geometry, crs, padding=0.0):
        if geometry is None or geometry.isEmpty():
            raise ValueError('Area fitoclimatica vuota.')
        area = QgsGeometry(geometry)
        metric = QgsCoordinateReferenceSystem('EPSG:32632')
        area.transform(QgsCoordinateTransform(crs, metric, QgsProject.instance()))
        box = area.boundingBox()
        values = self.bounds(box)
        if not all(math.isfinite(x) for x in values) or box.width() <= 0 or box.height() <= 0:
            raise ValueError('Area fitoclimatica non valida.')
        if box.area() > 600_000_000_000:
            raise ValueError('Area fitoclimatica troppo grande; seleziona porzioni più piccole.')
        box = QgsRectangle(box.xMinimum() - box.width()*padding/2,
                           box.yMinimum() - box.height()*padding/2,
                           box.xMaximum() + box.width()*padding/2,
                           box.yMaximum() + box.height()*padding/2)
        area = QgsGeometry.fromRect(box)
        area.transform(QgsCoordinateTransform(metric, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()))
        box = area.boundingBox()
        if not QgsRectangle(5, 34, 20, 49).intersects(box):
            raise ValueError('Area fuori dalla copertura italiana della carta fitoclimatica.')
        return box

    def _url(self, box, hits=False):
        params = dict(map=self.MAP, service='WFS', version='1.1.0' if hits else '1.0.0',
                      request='GetFeature', typeName=self.DATASET, srsName='EPSG:4326')
        bbox = ','.join(f'{v:.10f}' for v in self.bounds(box))
        if hits:
            params.update(resultType='hits', bbox=bbox+',urn:ogc:def:crs:OGC:1.3:CRS84')
        else:
            params.update(bbox=bbox, outputFormat='GML2', maxFeatures=str(self.MAX_FEATURES+1))
        return self.ENDPOINT+'?'+urlencode(params)

    @staticmethod
    def _xml(path):
        return read_feature_collection(path, FitoclimateService.MAX_BYTES, 'fitoclimatico')

    def _parse(self, path, box, expected, cancelled):
        root = self._xml(path)
        members = root.findall('{http://www.opengis.net/gml}featureMember')
        if len(members) != expected or not members or len(members) > self.MAX_FEATURES:
            raise ValueError('Risposta WFS vuota o incompleta: numero di poligoni diverso dal conteggio.')
        result, vertices = [], 0
        clip = QgsGeometry.fromRect(box)
        for member in members:
            if cancelled():
                raise InterruptedError('Download fitoclimatico annullato.')
            if len(member) != 1:
                raise ValueError('Feature WFS non valida.')
            feature, properties = member[0], {}
            for item in feature:
                if not list(item):
                    properties[item.tag.rsplit('}', 1)[-1].lower()] = (item.text or '').strip()
            if self.FIELD not in properties:
                raise ValueError('Il servizio non espone il campo d_macrocl1 richiesto.')
            polygons = []
            for polygon in feature.iter('{http://www.opengis.net/gml}Polygon'):
                rings = []
                for kind in ('outerBoundaryIs', 'innerBoundaryIs'):
                    for boundary in polygon.findall('{http://www.opengis.net/gml}'+kind):
                        coords = boundary.find('.//{http://www.opengis.net/gml}coordinates')
                        if coords is None or coords.attrib.get('decimal', '.') != '.' or coords.attrib.get('cs', ',') != ',':
                            raise ValueError('Geometria WFS GML2 non riconosciuta.')
                        points = []
                        for pair in (coords.text or '').split():
                            values = pair.split(',')
                            if len(values) != 2:
                                raise ValueError('Coordinate WFS non riconosciute.')
                            x, y = map(float, values)
                            if not math.isfinite(x+y) or not -180 <= x <= 180 or not -90 <= y <= 90:
                                raise ValueError('Coordinate WFS fuori intervallo.')
                            points.append(QgsPointXY(x, y)); vertices += 1
                            if vertices > self.MAX_VERTICES:
                                raise ValueError('Troppi vertici WFS; seleziona un’area più piccola.')
                        if len(points) < 4 or points[0] != points[-1]:
                            raise ValueError('Anello WFS aperto o vuoto.')
                        rings.append(points)
                if not rings:
                    raise ValueError('Poligono WFS vuoto.')
                polygons.append(rings)
            if not polygons or any(item.attrib.get('srsName', 'EPSG:4326') != 'EPSG:4326'
                                   for item in feature.iter()):
                raise ValueError('Geometria o sistema di riferimento WFS inattesi.')
            geometry = QgsGeometry.fromMultiPolygonXY(polygons)
            if not geometry.isGeosValid():
                geometry = geometry.makeValid()
            geometry = geometry.intersection(clip)
            if geometry.isEmpty() or geometry.type() != QgsGeometry.fromWkt('POLYGON EMPTY').type():
                continue
            result.append(dict(type='Feature', geometry=json.loads(geometry.asJson(12)), properties=properties))
        if not any(row['properties'][self.FIELD] for row in result):
            raise ValueError('Campo d_macrocl1 privo di valori nell’area.')
        return result

    def validate(self, path, required):
        path = Path(path)
        if not path.is_file() or path.stat().st_size > self.MAX_BYTES:
            raise ValueError('Archivio fitoclimatico assente o troppo grande.')
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            meta = data['geolichen']
            bounds = meta['bounds']
            if (meta['dataset'] != self.DATASET or meta['field'] != self.FIELD
                    or meta.get('endpoint') != self.ENDPOINT or meta.get('map') != self.MAP
                    or len(bounds) != 4 or not all(math.isfinite(x) for x in bounds)
                    or not QgsRectangle(*bounds).contains(required)
                    or data['type'] != 'FeatureCollection' or not data['features']):
                raise ValueError('Il file fitoclimatico non copre il buffer o ha provenienza inattesa.')
            if meta['feature_count'] != len(data['features']) or len(data['features']) > self.MAX_FEATURES:
                raise ValueError('Archivio fitoclimatico incompleto.')
            if not all(self.FIELD in row['properties'] for row in data['features']):
                raise ValueError('Campo d_macrocl1 assente nell’archivio.')
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError('Archivio fitoclimatico non valido.') from exc
        layer = QgsVectorLayer(str(path), 'Carta fitoclimatica — d_macrocl1', 'ogr')
        if (not layer.isValid() or self.FIELD not in layer.fields().names()
                or layer.crs() != QgsCoordinateReferenceSystem('EPSG:4326')
                or layer.featureCount() != len(data['features'])
                or layer.geometryType() != QgsGeometry.fromWkt('POLYGON EMPTY').type()):
            raise ValueError('Layer fitoclimatico non leggibile o incompleto.')
        for feature in layer.getFeatures():
            geometry = feature.geometry()
            if geometry.isEmpty() or not geometry.isGeosValid():
                raise ValueError('Archivio fitoclimatico con geometrie non valide.')
        return meta

    def cached(self, geometry, crs, cancelled=None):
        required = self.extent(geometry, crs)
        cancelled = cancelled or (lambda: False)
        for sidecar in sorted(self.cache_dir.glob('*.json')):
            if cancelled():raise InterruptedError('Download fitoclimatico annullato.')
            try:
                info = json.loads(sidecar.read_text())
                path = sidecar.with_suffix('.geojson')
                if info['sha256'] != hashlib.sha256(path.read_bytes()).hexdigest():continue
                meta = self.validate(path, required)
                return dict(path=str(path), from_cache=True, metadata=meta)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def fetch(self, geometry, crs, padding=0.1, progress=None, cancelled=None, *, offline=False):
        progress, cancelled = progress or (lambda *a: None), cancelled or (lambda: False)
        progress(0, 'Verifica carta fitoclimatica già scaricata…')
        archived = self.cached(geometry, crs, cancelled)
        if archived is not None:
            return archived
        if offline:
            raise ValueError('Nessuna Carta fitoclimatica archiviata copre l’area.')
        required, target = self.extent(geometry, crs), self.extent(geometry, crs, padding)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='download-', dir=self.cache_dir) as temporary:
            temporary = Path(temporary)
            progress(10, 'Verifica numero di poligoni fitoclimatici…')
            self.downloader(self._url(target, hits=True), temporary/'hits.xml', cancelled)
            hits = self._xml(temporary/'hits.xml')
            try:expected = int(hits.attrib['numberOfFeatures'])
            except (KeyError, ValueError) as exc:
                raise ValueError('Il WFS non permette di verificare la completezza del download.') from exc
            if not 0 < expected <= self.MAX_FEATURES:
                raise ValueError('Nessun poligono fitoclimatico o area troppo grande; controlla la copertura.')
            progress(30, 'Download poligoni e attributi fitoclimatici…')
            self.downloader(self._url(target), temporary/'features.gml', cancelled)
            features = self._parse(temporary/'features.gml', target, expected, cancelled)
            meta = dict(dataset=self.DATASET, field=self.FIELD, endpoint=self.ENDPOINT, map=self.MAP,
                        bounds=self.bounds(target), feature_count=len(features),
                        downloaded_at=time.time(), attribution=self.ATTRIBUTION, license='CC BY 4.0')
            payload = dict(type='FeatureCollection', features=features, geolichen=meta)
            path = temporary/'complete.geojson'
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
            self.validate(path, required)
            if cancelled():raise InterruptedError('Download fitoclimatico annullato.')
            key = hashlib.sha256(json.dumps([self.MAP, meta['bounds'], self.FIELD]).encode()).hexdigest()
            destination = self.cache_dir/(key+'.geojson')
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            os.replace(path, destination)
            sidecar = temporary/'complete.json'
            sidecar.write_text(json.dumps(dict(sha256=checksum)))
            os.replace(sidecar, destination.with_suffix('.json'))
            progress(100, 'Carta fitoclimatica pronta.')
            return dict(path=str(destination), from_cache=False, metadata=meta)

    def export(self, result, destination):
        destination = Path(destination).resolve()
        source = Path(result['path']).resolve()
        if source == destination:return str(source)
        if destination.exists():
            raise ValueError('Scegli un nome nuovo per conservare la carta fitoclimatica.')
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.geojson', delete=False) as stream:
            temporary = Path(stream.name)
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return str(destination)
