"""Official TINItaly tiles and numeric WCS extracts with verified local reuse.

No WMS rendered pixels are accepted as elevations. Network traffic uses QGIS
proxy/TLS settings. Public dataset attribution is retained in cache metadata.
"""
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import time
from urllib.parse import urlencode
from zipfile import BadZipFile, ZipFile

from osgeo import gdal
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform, QgsGeometry,
                       QgsProject, QgsRectangle)


class TinitalyDemService:
    ENDPOINT = 'https://tinitaly.pi.ingv.it/TINItaly_1_1/wcs'
    COVERAGE = 'TINItaly_1_1__tinitaly_dem'
    DATASET = 'TINITALY 1.1'
    ATTRIBUTION = ('Tarquini S., Isola I., Favalli M., Battistini A., Dotta G. (2023). '
                   'TINITALY 1.1, INGV. https://doi.org/10.13127/tinitaly/1.1 · CC BY 4.0')
    CELL = 10.0
    TILE_SIDE = 20000.0
    OFFICIAL_TILE_ROOT = 'https://tinitaly.pi.ingv.it/data_1.1'
    OFFICIAL_TILE_SIDE = 50000
    OFFICIAL_ARCHIVE_BYTES = 110_000_000
    # Tile IDs published in the INGV TINItaly 1.1 download catalog.
    OFFICIAL_TILES = frozenset('''
        e41005 e42005 e42010 e42505 e42510 e42515 e43010 e43015 e43020 e43510
        e43515 e44005 e44010 e44015 e44505 e44510 e44515 e44520 e44525 e44530
        e45005 e45010 e45015 e45020 e45025 e45505 e45510 e45515 e45520 e46005
        e46505 w39080 w39580 w40510 w40575 w40595 w41010 w41085 w41090 w41095
        w41510 w41580 w41585 w41590 w41595 w42010 w42075 w42080 w42085 w42090
        w42095 w42510 w42585 w42595 w43010 w43040 w43045 w43050 w43545 w43550
        w44040 w44045 w44050 w44055 w44510 w44540 w44545 w44550 w44555 w45010
        w45040 w45045 w45050 w45055 w45080 w45085 w45090 w45095 w45510 w45540
        w45550 w45580 w45585 w45590 w45595 w46010 w46075 w46080 w46085 w46090
        w46095 w46510 w46560 w46565 w46570 w46575 w46580 w46585 w46590 w46595
        w47055 w47060 w47065 w47070 w47075 w47080 w47085 w47090 w47555 w47560
        w47565 w47570 w47575 w47580 w47585 w48055 w48060 w48065 w48070 w48075
        w48080 w48085 w48535 w48540 w48545 w48550 w48555 w48560 w48565 w48570
        w48575 w48580 w49030 w49035 w49040 w49045 w49050 w49055 w49060 w49065
        w49070 w49075 w49530 w49535 w49540 w49545 w49550 w49555 w49560 w49565
        w49570 w49575 w50030 w50035 w50040 w50045 w50050 w50055 w50060 w50065
        w50070 w50075 w50530 w50535 w50540 w50545 w50550 w50555 w50560 w50565
        w50570 w50575 w50580 w50585 w51040 w51045 w51050 w51055 w51060 w51065
        w51070 w51075 w51080 w51085 w51555 w51560 w51565 w51570 w51575 w51580
        w51585 w52065 w52070
    '''.split())
    MAX_CELLS = 400_000_000
    MAX_RESPONSE_BYTES = 24_000_000
    ITALY_BOUNDS = QgsRectangle(312500, 3930000, 1320000, 5222500)

    def __init__(self, cache_dir=None, downloader=None, official_downloader=None):
        self.cache_dir = Path(cache_dir or (
            Path(QgsApplication.qgisSettingsDirPath()) / 'geolichen' / 'tinitaly_dem'))
        self.downloader = downloader or self._download
        self.official_downloader = official_downloader or self._download_official_zip
        self._verified_files = {}

    def extent(self, geometry, source_crs, padding=0.0):
        if geometry is None or geometry.isEmpty():
            raise ValueError('Area DEM vuota.')
        projected = QgsGeometry(geometry)
        projected.transform(QgsCoordinateTransform(
            source_crs, QgsCoordinateReferenceSystem('EPSG:32632'), QgsProject.instance()))
        box = projected.boundingBox()
        values = [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]
        if not all(math.isfinite(v) for v in values) or box.width() <= 0 or box.height() <= 0:
            raise ValueError('Estensione DEM non valida.')
        # 10% refers to full width/height, i.e. 5% on each side, not 10% area.
        dx, dy = box.width() * padding / 2, box.height() * padding / 2
        # One native cell outside the analysis area supports terrain neighbours.
        box = QgsRectangle(
            math.floor((box.xMinimum() - dx - self.CELL) / self.CELL) * self.CELL,
            math.floor((box.yMinimum() - dy - self.CELL) / self.CELL) * self.CELL,
            math.ceil((box.xMaximum() + dx + self.CELL) / self.CELL) * self.CELL,
            math.ceil((box.yMaximum() + dy + self.CELL) / self.CELL) * self.CELL)
        if not self.ITALY_BOUNDS.intersects(box):
            raise ValueError('L’area è fuori dalla copertura TINItaly per l’Italia.')
        cells = int(round(box.width() / self.CELL)) * int(round(box.height() / self.CELL))
        if cells > self.MAX_CELLS:
            raise ValueError('Area DEM troppo grande: seleziona porzioni più piccole (massimo 1,6 GB non compressi).')
        return box

    @staticmethod
    def bounds(box):
        return [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]

    @staticmethod
    def digest(path):
        h = hashlib.sha256()
        with open(path, 'rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        return h.hexdigest()

    def validate(self, path, required=None, require_data=False):
        dataset = gdal.Open(str(path), gdal.GA_ReadOnly)
        if dataset is None:
            raise ValueError('Il server non ha restituito un raster DEM leggibile.')
        try:
            band = dataset.GetRasterBand(1)
            crs = dataset.GetSpatialRef()
            expected = QgsCoordinateReferenceSystem('EPSG:32632')
            actual = QgsCoordinateReferenceSystem(crs.ExportToWkt()) if crs else None
            transform = dataset.GetGeoTransform()
            if (dataset.GetDriver().ShortName != 'GTiff' or dataset.RasterCount != 1
                    or band.DataType != gdal.GDT_Float32 or actual != expected
                    or abs(transform[1] - self.CELL) > 1e-6
                    or abs(transform[5] + self.CELL) > 1e-6
                    or abs(transform[2]) > 1e-9 or abs(transform[4]) > 1e-9):
                raise ValueError('DEM TINItaly non valido: richiesto GeoTIFF Float32, EPSG:32632, celle 10 m.')
            box = QgsRectangle(transform[0], transform[3] + dataset.RasterYSize * transform[5],
                               transform[0] + dataset.RasterXSize * transform[1], transform[3])
            if required is not None and not box.contains(required):
                raise ValueError('Il DEM ricevuto non copre tutta l’area richiesta.')
            if band.GetNoDataValue() != -9999.0:
                raise ValueError('Valore NoData TINItaly inatteso.')
            if require_data:
                import numpy as np
                sample = band.ReadAsArray(buf_xsize=min(512, dataset.RasterXSize),
                                          buf_ysize=min(512, dataset.RasterYSize))
                if sample is None or not np.any(np.isfinite(sample) & (sample != -9999.0)):
                    raise ValueError('TINItaly non contiene quote valide nell’area richiesta.')
            return self.bounds(box)
        finally:
            dataset = None

    def _cached(self, required, cancelled, *, official=False, tile=None):
        candidates = []
        for sidecar in self.cache_dir.glob('*.json'):
            try:
                data = json.loads(sidecar.read_text(encoding='utf-8'))
                if data.get('dataset') != self.DATASET or data.get('coverage') != self.COVERAGE:
                    continue
                if official and not data.get('official_tiles'):
                    continue
                if tile is not None and data.get('official_tiles') != [tile]:
                    continue
                box = QgsRectangle(*data['bounds'])
                # With a tile ID, required is its nominal grid square. Coastal and
                # border GeoTIFFs can legitimately cover only part of that square.
                if (box.intersects(required) if tile is not None else box.contains(required)):
                    candidates.append((box.area(), sidecar, data))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        for _, sidecar, data in sorted(candidates, key=lambda row: row[0]):
            if cancelled():
                raise InterruptedError('Download DEM annullato.')
            path = sidecar.with_suffix('.tif')
            try:
                stat = path.stat()
                identity = (stat.st_size, stat.st_mtime_ns, data['sha256'])
                if self._verified_files.get(str(path)) != identity:
                    if self.digest(path) != data['sha256']:
                        continue
                    self._verified_files[str(path)] = identity
                if self.validate(path, None if tile is not None else required) != data['bounds']:
                    continue
                return path, data
            except (OSError, ValueError, RuntimeError, KeyError):
                continue
        return None

    def _official_tiles_for(self, required):
        side = self.OFFICIAL_TILE_SIDE
        west, south, east, north = self.bounds(required)
        for x in range(math.floor(west / side) * side, math.ceil(east / side) * side, side):
            for y in range(math.floor(south / side) * side, math.ceil(north / side) * side, side):
                # INGV uses w…10 at 1,000 km E and e…05 at 1,050 km E.
                easting_code = f'w{y // 10000:03d}10' if x == 1_000_000 else (
                    f'e{y // 10000:03d}{(x - 1_000_000) // 10000:02d}' if x > 1_000_000
                    else f'w{y // 10000:03d}{x // 10000:02d}'
                )
                if easting_code in self.OFFICIAL_TILES:
                    yield easting_code + '_s10', QgsRectangle(x, y, x + side, y + side)

    def _publish_official(self, source, name, bounds, tiles, cancelled):
        key = hashlib.sha256(json.dumps([self.DATASET, name, tiles]).encode()).hexdigest()
        destination = self.cache_dir / (key + '.tif')
        metadata = {'dataset': self.DATASET, 'coverage': self.COVERAGE, 'endpoint': self.OFFICIAL_TILE_ROOT,
                    'official_tiles': tiles, 'bounds': bounds, 'crs': 'EPSG:32632',
                    'resolution_m': self.CELL, 'downloaded_at': time.time(),
                    'attribution': self.ATTRIBUTION, 'sha256': self.digest(source)}
        if cancelled():
            raise InterruptedError('Download DEM annullato.')
        sidecar = source.with_suffix('.json')
        sidecar.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        os.replace(source, destination)
        os.replace(sidecar, destination.with_suffix('.json'))
        return destination, metadata

    def _fetch_official_tile(self, tile, nominal_extent, work, cancelled):
        cached = self._cached(nominal_extent, cancelled, tile=tile)
        if cached:
            return cached[0], cached[1], False
        source = work / f'{tile}.zip'
        raster = work / f'{tile}.tif'
        self.official_downloader(f'{self.OFFICIAL_TILE_ROOT}/{tile}/{tile}.zip', source, cancelled)
        try:
            with ZipFile(source) as archive:
                members = [member for member in archive.infolist()
                           if not member.is_dir() and PurePosixPath(member.filename).name == raster.name]
                if len(members) != 1 or not 0 < members[0].file_size <= self.OFFICIAL_ARCHIVE_BYTES:
                    raise ValueError(f'Tessera TINItaly {tile}: GeoTIFF ufficiale assente o non valido.')
                with archive.open(members[0]) as content, raster.open('wb') as output:
                    while block := content.read(1024 * 1024):
                        if cancelled():
                            raise InterruptedError('Download DEM annullato.')
                        output.write(block)
        except BadZipFile as exc:
            raise ValueError(f'Tessera TINItaly {tile}: archivio ZIP non valido.') from exc
        bounds = self.validate(raster)
        if not QgsRectangle(*bounds).intersects(nominal_extent):
            raise ValueError(f'Tessera TINItaly {tile}: estensione effettiva fuori dal riquadro di catalogo.')
        path, metadata = self._publish_official(raster, tile, bounds, [tile], cancelled)
        source.unlink()
        return path, metadata, True

    def fetch_official(self, geometry, source_crs, progress=None, cancelled=None):
        progress = progress or (lambda value, text: None)
        cancelled = cancelled or (lambda: False)
        required = self.extent(geometry, source_crs)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        progress(0, 'Verifica tessere TINItaly già archiviate…')
        cached = self._cached(required, cancelled, official=True)
        if cached:
            return {'path': str(cached[0]), 'from_cache': True, 'metadata': cached[1]}
        tiles = list(self._official_tiles_for(required))
        if not tiles:
            raise ValueError('Nessuna tessera ufficiale TINItaly copre l’area del buffer.')
        paths = []
        footprints = []
        downloaded = False
        with tempfile.TemporaryDirectory(prefix='download-', dir=self.cache_dir) as directory:
            work = Path(directory)
            for index, (tile, nominal_extent) in enumerate(tiles):
                if cancelled():
                    raise InterruptedError('Download DEM annullato.')
                progress(round(index * 90 / len(tiles)), f'Tessera TINItaly {tile} ({index + 1}/{len(tiles)})…')
                path, metadata, acquired = self._fetch_official_tile(tile, nominal_extent, work, cancelled)
                downloaded |= acquired
                actual = QgsRectangle(*metadata['bounds'])
                if actual.contains(required):
                    progress(100, 'Tessera ufficiale TINItaly disponibile sul computer.')
                    return {'path': str(path), 'from_cache': not downloaded, 'metadata': metadata}
                paths.append(str(path))
                footprints.append(QgsGeometry.fromRect(actual))

            progress(93, 'Unione delle tessere attorno al buffer…')
            # BuildVRT can pad any requested rectangle with NoData. Check the real
            # tile bounds before creating a raster with that advertised extent.
            coverage = QgsGeometry.unaryUnion(footprints)
            if not coverage.contains(QgsGeometry.fromRect(required)):
                raise ValueError('Le tessere TINItaly disponibili non coprono interamente il buffer e il margine per il terreno.')
            vrt = gdal.BuildVRT(str(work / 'buffer.vrt'), paths, outputBounds=self.bounds(required),
                                srcNodata=-9999, VRTNodata=-9999)
            if vrt is None:
                raise ValueError('Impossibile unire le tessere TINItaly del buffer.')
            mosaic = work / 'buffer.tif'
            output = gdal.Translate(str(mosaic), vrt, format='GTiff',
                                    creationOptions=['TILED=YES', 'COMPRESS=DEFLATE', 'PREDICTOR=3'])
            if output is None:
                raise ValueError('Impossibile salvare il mosaico TINItaly del buffer.')
            output.SetMetadataItem('ATTRIBUTION', self.ATTRIBUTION)
            output = vrt = None
            bounds = self.validate(mosaic, required, require_data=True)
            path, metadata = self._publish_official(mosaic, bounds, bounds, [name for name, _ in tiles], cancelled)
        progress(100, 'DEM TINItaly disponibile sul computer.')
        return {'path': str(path), 'from_cache': not downloaded, 'metadata': metadata}

    def fetch(self, geometry, source_crs, padding=0.1, progress=None, cancelled=None):
        progress = progress or (lambda value, text: None)
        cancelled = cancelled or (lambda: False)
        required = self.extent(geometry, source_crs)
        target = self.extent(geometry, source_crs, padding)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        progress(0, 'Verifica DEM TINItaly già scaricati…')
        cached = self._cached(required, cancelled)
        if cached:
            return {'path': str(cached[0]), 'from_cache': True, 'metadata': cached[1]}
        tiles = []
        x = target.xMinimum()
        while x < target.xMaximum():
            y = target.yMinimum()
            while y < target.yMaximum():
                tiles.append(QgsRectangle(x, y, min(x + self.TILE_SIDE, target.xMaximum()),
                                          min(y + self.TILE_SIDE, target.yMaximum())))
                y += self.TILE_SIDE
            x += self.TILE_SIDE
        key = hashlib.sha256(json.dumps([self.DATASET, self.bounds(target)]).encode()).hexdigest()
        destination = self.cache_dir / (key + '.tif')
        with tempfile.TemporaryDirectory(prefix='download-', dir=str(self.cache_dir)) as work:
            work = Path(work)
            paths = []
            for index, tile in enumerate(tiles):
                if cancelled():
                    raise InterruptedError('Download DEM annullato.')
                progress(int(index * 85 / len(tiles)), f'Download TINItaly: porzione {index + 1}/{len(tiles)}…')
                params = [('service', 'WCS'), ('version', '2.0.1'), ('request', 'GetCoverage'),
                          ('coverageId', self.COVERAGE), ('format', 'image/tiff'),
                          ('subset', f'E({tile.xMinimum():.0f},{tile.xMaximum():.0f})'),
                          ('subset', f'N({tile.yMinimum():.0f},{tile.yMaximum():.0f})')]
                path = work / f'{index}.tif'
                self.downloader(self.ENDPOINT + '?' + urlencode(params), path, cancelled)
                self.validate(path, tile)
                paths.append(str(path))
            progress(88, 'Preparazione del DEM locale…')
            vrt = gdal.BuildVRT(str(work / 'mosaic.vrt'), paths)
            if vrt is None:
                raise ValueError('Impossibile preparare il mosaico DEM.')
            def checkpoint(fraction, message, user_data):
                progress(88 + int(fraction * 11), 'Preparazione del DEM locale…')
                return 0 if cancelled() else 1
            output = gdal.Translate(str(work / 'complete.tif'), vrt, format='GTiff',
                                    creationOptions=['TILED=YES', 'COMPRESS=DEFLATE', 'PREDICTOR=3',
                                                     'BIGTIFF=IF_SAFER'], callback=checkpoint)
            if output is None or cancelled():
                raise InterruptedError('Preparazione DEM annullata.')
            output.SetMetadataItem('ATTRIBUTION', self.ATTRIBUTION)
            output.SetMetadataItem('LICENSE', 'CC BY 4.0')
            output.SetMetadataItem('SOURCE', 'https://doi.org/10.13127/tinitaly/1.1')
            output = None
            vrt = None
            bounds = self.validate(work / 'complete.tif', target, require_data=True)
            data = {'dataset': self.DATASET, 'coverage': self.COVERAGE, 'endpoint': self.ENDPOINT,
                    'bounds': bounds, 'crs': 'EPSG:32632', 'resolution_m': self.CELL,
                    'downloaded_at': time.time(), 'attribution': self.ATTRIBUTION,
                    'sha256': self.digest(work / 'complete.tif')}
            if cancelled():
                raise InterruptedError('Download DEM annullato.')
            (work / 'complete.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
            os.replace(work / 'complete.tif', destination)
            os.replace(work / 'complete.json', destination.with_suffix('.json'))
        progress(100, 'DEM TINItaly disponibile sul computer.')
        return {'path': str(destination), 'from_cache': False, 'metadata': data}

    @staticmethod
    def export(result, destination):
        destination = Path(destination)
        if destination.resolve() == Path(result['path']).resolve():
            return str(destination)
        # A failed copy must not replace an existing user file with a partial raster.
        with tempfile.NamedTemporaryFile(dir=str(destination.parent), suffix='.tif', delete=False) as stream:
            temporary = Path(stream.name)
        try:
            shutil.copyfile(result['path'], temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return str(destination)

    @classmethod
    def _download(cls, url, path, cancelled):
        from .bounded_download_service import download_file
        download_file(url, path, cancelled, max_bytes=cls.MAX_RESPONSE_BYTES, label='TINItaly DEM')

    @classmethod
    def _download_official_zip(cls, url, path, cancelled):
        from .bounded_download_service import download_file
        download_file(url, path, cancelled, max_bytes=cls.OFFICIAL_ARCHIVE_BYTES,
                      timeout=180, label='tessera ufficiale TINItaly')
