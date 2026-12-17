"""Build a local Italian atlas from the MASE snapshot and the public ISPRA API."""
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from osgeo import ogr, osr
from qgis.PyQt.QtCore import QLockFile
from qgis.core import QgsApplication

from .bounded_download_service import download_file


class NationalArchiveService:
    # This is the public ISPRA layer path, without a credential.
    QUERY = ('https://sinacloud.isprambiente.it/arcgisgeo/rest/services/geo/'
             'SGI_ISPRA_Litologica100k/MapServer/1/query')  # pragma: allowlist secret
    ATTRIBUTION = 'ISPRA, Carta litologica d’Italia 1:100.000 — CC BY 4.0.'
    CATALOGUE = 'https://geodati.gov.it/resource/id/ispra_rm:Meta_Geo_SV000004_SVD'
    TABLE = 'litologia_ispra_100k'
    FIELDS = ('cod_lito', 'nome_ulf', 'eta_geol', 'litologia', 'classi_litologiche')
    OID = 'SHAPE.fid'
    BATCH = 1500  # Below the documented maximum of 2000 features.
    MAX_FEATURES = 500_000

    def __init__(self, path=None, downloader=download_file):
        self.path = Path(path or Path(QgsApplication.qgisSettingsDirPath()) /
                         'geolichen' / 'carte_nazionali' / 'geolichen-carte-italia.gpkg')
        self.snapshot = Path(__file__).resolve().parents[1] / 'resources' / 'fitoclima_mase.gpkg'
        self.downloader = downloader

    def _query(self, target, cancelled, **params):
        url = self.QUERY + '?' + urlencode(params)
        for attempt in range(2):
            try:
                self.downloader(url, target, cancelled, max_bytes=64_000_000,
                                label='Carta litologica ISPRA', timeout=45)
                break
            except InterruptedError:
                raise
            except OSError:
                if attempt or cancelled():
                    raise
        result = json.loads(target.read_bytes())
        if not isinstance(result, dict) or result.get('error') or result.get('exceededTransferLimit'):
            raise ValueError('ISPRA ha restituito una risposta incompleta. Riprova il download.')
        return result

    def _write_lithology(self, destination, response_file, progress, cancelled):
        progress(0, 'ISPRA · verifico il numero dei poligoni nazionali…')
        count = self._query(response_file, cancelled, f='json', where='1=1', returnCountOnly='true').get('count')
        ids = self._query(response_file, cancelled, f='json', where='1=1', returnIdsOnly='true')
        identifiers = ids.get('objectIds')
        if (type(count) is not int or not 1 <= count <= self.MAX_FEATURES or not isinstance(identifiers, list)
                or len(identifiers) != count or ids.get('objectIdFieldName') != self.OID
                or any(type(value) is not int for value in identifiers)):
            raise ValueError('L’elenco dei poligoni ISPRA è incompleto o ha uno schema inatteso.')

        totals = Counter(identifiers)
        pages = list(self._pages(totals))
        inventory = hashlib.sha256(json.dumps(sorted(totals.items())).encode()).hexdigest()
        cache = self.path.parent / ('lotti-' + inventory)
        cache.mkdir(exist_ok=True)
        dataset = ogr.Open(str(destination), 1)
        if dataset is None:
            raise ValueError('Impossibile scrivere il GeoPackage nazionale.')
        layer = None
        try:
            layer = self._lithology_layer(dataset)
            for index, expected in enumerate(pages, 1):
                progress(round(100 * (index - 1) / len(pages)),
                         f'Carta litologica ISPRA · lotto {index} di {len(pages)}')
                lo, hi = min(expected), max(expected)
                saved = cache / f'{lo}-{hi}.geojson.gz'
                try:
                    with gzip.open(saved, 'rb') as stream:
                        result = json.loads(stream.read(64_000_001))
                    self._checked_features(result, expected)
                except (OSError, EOFError, ValueError):
                    result = self._query(response_file, cancelled, f='geojson',
                                         where=f'{self.OID} >= {lo} AND {self.OID} <= {hi}',
                                         outFields='*', outSR=4326, returnGeometry='true')
                    self._checked_features(result, expected)
                    compressed = response_file.with_suffix('.gz')
                    compressed.write_bytes(gzip.compress(response_file.read_bytes(), compresslevel=3))
                    os.replace(compressed, saved)
                self._append_page(layer, result, expected, cancelled)
            if layer.GetFeatureCount() != count:
                raise ValueError('Il GeoPackage nazionale contiene un numero inatteso di record litologici.')
        finally:
            layer = dataset = None
        return cache

    @classmethod
    def _pages(cls, totals):
        page = Counter()
        size = 0
        for key, count in sorted(totals.items()):
            if count > cls.BATCH:
                raise ValueError('Un identificativo ISPRA supera il limite di record per richiesta.')
            if size + count > cls.BATCH:
                yield page
                page = Counter()
                size = 0
            page[key] = count
            size += count
        if page:
            yield page

    def _lithology_layer(self, dataset):
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(4326)
        layer = dataset.CreateLayer(self.TABLE, crs, ogr.wkbMultiPolygon, options=[
            'IDENTIFIER=Carta litologica d’Italia — ISPRA, 1:100.000',
            'DESCRIPTION=' + self.ATTRIBUTION + ' ' + self.CATALOGUE + ' descrizione = litologia.',
        ])
        if layer is None or layer.CreateField(ogr.FieldDefn('id_poligono_ispra', ogr.OFTInteger64)):
            raise ValueError('Impossibile creare la tabella litologica nel GeoPackage nazionale.')
        for field in (*self.FIELDS, 'descrizione'):
            if layer.CreateField(ogr.FieldDefn(field, ogr.OFTString)):
                raise ValueError('Impossibile scrivere i campi della Carta litologica.')
        return layer

    def _checked_features(self, result, expected):
        features = result.get('features', [])
        if (result.get('type') != 'FeatureCollection' or
                Counter(row.get('properties', {}).get(self.OID) for row in features) != expected):
            raise ValueError('Il lotto ISPRA non contiene tutti i poligoni attesi.')
        return features

    def _append_page(self, layer, result, expected, cancelled):
        features = self._checked_features(result, expected)
        if layer.StartTransaction():
            raise ValueError('Impossibile iniziare la scrittura del lotto ISPRA.')
        definition = layer.GetLayerDefn()
        try:
            for row in features:
                if cancelled():
                    raise InterruptedError('Download delle carte nazionali annullato.')
                attrs = row['properties']
                geometry = ogr.CreateGeometryFromJson(json.dumps(row['geometry']))
                if geometry is None or geometry.GetGeometryName() not in ('POLYGON', 'MULTIPOLYGON'):
                    raise ValueError('La risposta ISPRA contiene una geometria inattesa.')
                feature = ogr.Feature(definition)
                if not geometry.IsEmpty():
                    feature.SetGeometry(ogr.ForceToMultiPolygon(geometry))
                feature.SetField('id_poligono_ispra', attrs[self.OID])
                for field in self.FIELDS:
                    value = attrs.get(field)
                    if value is not None:
                        feature.SetField(field, value)
                if attrs.get('litologia'):
                    feature.SetField('descrizione', attrs['litologia'])
                if layer.CreateFeature(feature):
                    raise ValueError('Impossibile scrivere un record litologico ISPRA.')
            if layer.CommitTransaction():
                raise ValueError('Impossibile completare la scrittura del lotto ISPRA.')
        except Exception:
            layer.RollbackTransaction()
            raise

    def fetch(self, progress, cancelled):
        if self.path.is_file():
            return self.path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path) + '.lock')
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            raise ValueError('Un’altra sessione di QGIS sta preparando le carte nazionali.')
        try:
            if self.path.is_file():
                return self.path
            with TemporaryDirectory(prefix='carte-', dir=self.path.parent) as temp:
                directory = Path(temp)
                destination = directory / self.path.name
                shutil.copyfile(self.snapshot, destination)
                cache = self._write_lithology(destination, directory / 'ispra.json', progress, cancelled)
                if cancelled():
                    raise InterruptedError('Download delle carte nazionali annullato.')
                os.replace(destination, self.path)
            for page in cache.glob('*.geojson.gz'):
                page.unlink(missing_ok=True)
        finally:
            lock.unlock()
        progress(100, 'Carte nazionali conservate per l’uso offline.')
        return self.path
