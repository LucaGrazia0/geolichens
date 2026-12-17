"""Synthetic numeric DEMs: coverage, persistence, rejection and UI integration."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from zipfile import ZipFile

import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import QSettings, Qt
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsGeometry, QgsPointXY, QgsProject, QgsRasterLayer, QgsRectangle)

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('geolichen', ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(spec)
sys.modules['geolichen'] = package
spec.loader.exec_module(package)
from geolichen.services.tinitaly_dem_service import TinitalyDemService
from geolichen.services.habitat_suitability_service import HabitatSuitabilityService
from geolichen.services.ecology_engine import EcologyEngine
from geolichen.controllers.plugin_controller import PluginController
from geolichen.gui.main_dock import MainDock
from geolichen.gui.dem_area_map_tool import DemAreaMapTool
from smoke_qgis import Iface


def raster(path, bounds, kind=gdal.GDT_Float32, epsg=32632, empty=False):
    x0, y0, x1, y1 = bounds
    width, height = int(round((x1-x0)/10)), int(round((y1-y0)/10))
    ds = gdal.GetDriverByName('GTiff').Create(str(path), width, height, 1, kind)
    ds.SetGeoTransform((x0, 10, 0, y1, 0, -10))
    crs = osr.SpatialReference(); crs.ImportFromEPSG(epsg); ds.SetProjection(crs.ExportToWkt())
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(-9999 if kind == gdal.GDT_Float32 else 0)
    values = np.full((height, width), -9999 if empty else 1200, dtype=np.float32)
    if not empty and kind == gdal.GDT_Float32:
        values += np.arange(width, dtype=np.float32)[None, :]
    band.WriteArray(values); ds = None


class DemTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.calls = []
        def download(url, path, cancelled):
            self.calls.append(url)
            query = parse_qs(urlparse(url).query)
            subsets = query['subset']
            import re
            coords = [list(map(float, re.findall(r'[-\d.]+', value))) for value in subsets]
            raster(path, [coords[0][0], coords[1][0], coords[0][1], coords[1][1]])
        self.service = TinitalyDemService(self.directory / 'cache', download)
        self.crs = QgsCoordinateReferenceSystem('EPSG:32632')
        self.area = QgsGeometry.fromRect(QgsRectangle(600000, 5100000, 601000, 5101000))

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()
        self.temporary.cleanup()

    def test_padding_is_ten_percent_dimensions_and_native_neighbours(self):
        box = self.service.extent(self.area, self.crs, .1)
        self.assertEqual(self.service.bounds(box), [599940, 5099940, 601060, 5101060])

    def test_persistent_archive_and_contained_buffer_avoid_network(self):
        result = self.service.fetch(self.area, self.crs)
        stamp = Path(result['path']).stat().st_mtime_ns
        inner = QgsGeometry.fromRect(QgsRectangle(600020, 5100020, 600980, 5100980))
        service = TinitalyDemService(self.directory / 'cache', lambda *args: self.fail('unexpected network'))
        again = service.fetch(inner, self.crs)
        self.assertTrue(again['from_cache'])
        self.assertEqual(again['path'], result['path'])
        self.assertEqual(Path(again['path']).stat().st_mtime_ns, stamp)
        self.assertIn('CC BY 4.0', again['metadata']['attribution'])

    def test_larger_area_does_not_use_partial_archive(self):
        self.service.fetch(self.area, self.crs)
        bigger = QgsGeometry.fromRect(QgsRectangle(600000, 5100000, 602000, 5102000))
        self.assertFalse(self.service.fetch(bigger, self.crs)['from_cache'])
        self.assertEqual(len(self.calls), 2)

    def test_buffer_archives_full_square_and_only_downloads_missing_neighbour(self):
        def official_zip(url, path, cancelled):
            self.calls.append(url)
            tile = Path(url).stem
            x, y = int(tile[4:6]) * 10000, int(tile[1:4]) * 10000
            tif = path.with_suffix('.tif')
            ds = gdal.GetDriverByName('GTiff').Create(str(tif), 5010, 5010, 1, gdal.GDT_Float32,
                                                       options=['COMPRESS=DEFLATE', 'TILED=YES'])
            ds.SetGeoTransform((x-50, 10, 0, y+50050, 0, -10))
            ds.SetProjection(self.crs.toWkt())
            ds.GetRasterBand(1).SetNoDataValue(-9999)
            ds.GetRasterBand(1).Fill(1200)
            ds = None
            with ZipFile(path, 'w') as archive:
                archive.write(tif, f'{tile}/{tif.name}')
            tif.unlink()

        self.service.official_downloader = official_zip
        first = QgsGeometry.fromRect(QgsRectangle(600100, 5100100, 600900, 5100900))
        same_square = QgsGeometry.fromRect(QgsRectangle(640000, 5103000, 640500, 5103500))
        adjacent = QgsGeometry.fromRect(QgsRectangle(649900, 5100200, 650100, 5100900))
        result = self.service.fetch_official(first, self.crs)
        self.assertEqual(result['metadata']['bounds'], [599950, 5099950, 650050, 5150050])
        self.assertEqual(result['metadata']['official_tiles'], ['w51060_s10'])
        self.assertEqual(len(self.calls), 1)

        service = TinitalyDemService(self.service.cache_dir, official_downloader=official_zip)
        reused = service.fetch_official(same_square, self.crs)
        self.assertTrue(reused['from_cache'])
        self.assertEqual(reused['path'], result['path'])
        self.assertEqual(len(self.calls), 1)

        crossed = service.fetch_official(adjacent, self.crs)
        self.assertFalse(crossed['from_cache'])
        self.assertEqual(crossed['metadata']['official_tiles'], ['w51060_s10', 'w51065_s10'])
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(self.calls[-1].endswith('/w51065_s10/w51065_s10.zip'))
        service.validate(crossed['path'], service.extent(adjacent, self.crs))

    def test_trimmed_official_tile_is_reused_and_cannot_pad_uncovered_buffer(self):
        bounds = [607000, 5105000, 608400, 5106200]

        def official_zip(url, path, cancelled):
            self.calls.append(url)
            tif = path.with_suffix('.tif')
            raster(tif, bounds)
            with ZipFile(path, 'w') as archive:
                archive.write(tif, tif.name)
            tif.unlink()

        self.service.official_downloader = official_zip
        covered = QgsGeometry.fromRect(QgsRectangle(607100, 5105100, 608300, 5106100))
        first = self.service.fetch_official(covered, self.crs)
        self.assertEqual(first['metadata']['bounds'], bounds)
        self.assertEqual(first['metadata']['official_tiles'], ['w51060_s10'])
        self.assertTrue(self.service.fetch_official(covered, self.crs)['from_cache'])

        partial = QgsGeometry.fromRect(QgsRectangle(607900, 5105100, 608500, 5106100))
        with self.assertRaisesRegex(ValueError, 'non coprono interamente il buffer'):
            self.service.fetch_official(partial, self.crs)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(list(self.service.cache_dir.glob('*.tif'))), 1)

    def test_official_tile_easting_names_across_one_million(self):
        names = [name for name, _ in self.service._official_tiles_for(QgsRectangle(999900, 4500200, 1050100, 4500900))]
        self.assertEqual(names, ['w45095_s10', 'w45010_s10', 'e45005_s10'])

    def test_tile_mosaic_preserves_native_numeric_values(self):
        self.service.TILE_SIDE = 500
        result = self.service.fetch(self.area, self.crs)
        self.assertGreater(len(self.calls), 1)
        self.service.validate(result['path'], self.service.extent(self.area, self.crs))
        self.assertTrue(all(urlparse(url).hostname == 'tinitaly.pi.ingv.it' for url in self.calls))

    def test_byte_rendering_is_rejected(self):
        path = self.directory / 'image.tif'
        box = self.service.extent(self.area, self.crs)
        raster(path, self.service.bounds(box), kind=gdal.GDT_Byte)
        with self.assertRaises(ValueError):
            self.service.validate(path, box)

    def test_wrong_crs_is_rejected(self):
        path = self.directory / 'wrong.tif'; box = self.service.extent(self.area, self.crs)
        raster(path, self.service.bounds(box), epsg=32633)
        with self.assertRaises(ValueError):self.service.validate(path, box)

    def test_cancellation_leaves_no_complete_cache(self):
        with self.assertRaises(InterruptedError):
            self.service.fetch(self.area, self.crs, cancelled=lambda: True)
        self.assertFalse(list(self.service.cache_dir.glob('*.json')))
        self.assertFalse(list(self.service.cache_dir.glob('download-*')))

    def test_http_failure_preserves_previous_cache_and_cleans_partial(self):
        first = self.service.fetch(self.area, self.crs)
        original = Path(first['path']).read_bytes()
        def fail(url, path, cancelled):
            path.write_bytes(b'partial'); raise OSError('HTTP 502')
        self.service.downloader = fail
        bigger = QgsGeometry.fromRect(QgsRectangle(600000, 5100000, 603000, 5103000))
        with self.assertRaises(OSError):self.service.fetch(bigger, self.crs)
        self.assertEqual(original, Path(first['path']).read_bytes())
        self.assertFalse(list(self.service.cache_dir.glob('download-*')))

    def test_corrupted_archive_is_not_reused(self):
        result = self.service.fetch(self.area, self.crs)
        Path(result['path']).write_bytes(b'corrupted')
        self.assertFalse(self.service.fetch(self.area, self.crs)['from_cache'])
        self.assertEqual(len(self.calls), 2)

    def test_only_nodata_is_not_published(self):
        def empty(url, path, cancelled):
            box = self.service.extent(self.area, self.crs, .1)
            raster(path, self.service.bounds(box), empty=True)
        self.service.downloader = empty
        with self.assertRaises(ValueError):self.service.fetch(self.area, self.crs)
        self.assertFalse(list(self.service.cache_dir.glob('*.json')))

    def test_manual_export_survives_new_service_and_is_readable_by_engine(self):
        result = self.service.fetch(self.area, self.crs)
        exported = self.service.export(result, self.directory / 'manual.tif')
        dataset = gdal.Open(exported)
        self.assertIn('INGV', dataset.GetMetadataItem('ATTRIBUTION'))
        dataset = None
        layer = QgsRasterLayer(exported, 'Manual DEM', 'gdal')
        point = QgsGeometry.fromPointXY(QgsPointXY(600500, 5100500))
        point.transform(QgsCoordinateTransform(self.crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()))
        engine = HabitatSuitabilityService(EcologyEngine())
        self.assertGreater(engine._sample_raster_value(layer, point.asPoint()), 1200)
        self.assertIsNotNone(engine._dem_neighbour_values(layer, point.asPoint()))
        TinitalyDemService().validate(exported, self.service.extent(self.area, self.crs))

    def test_ui_hides_endpoint_and_offers_manual_area_capture(self):
        iface = Iface(); dock = MainDock(iface)
        self.assertFalse(hasattr(dock, 'txtGeocoderUrl'))
        self.assertEqual(dock.cmbDemMode.count(), 3)
        self.assertTrue(dock.btnDownloadDemArea.isHidden())
        dock.cmbDemMode.setCurrentIndex(dock.cmbDemMode.findData('manual'))
        self.assertFalse(dock.btnDownloadDemArea.isHidden())
        tool = DemAreaMapTool(iface.canvas)
        tool.clear(); tool.deleteLater(); dock.deleteLater(); iface.window.close()

    def test_local_mode_does_not_request_data(self):
        iface = Iface(); dock = MainDock(iface)
        controller = PluginController(iface, dock)
        dock.cmbDemMode.setCurrentIndex(dock.cmbDemMode.findData('local'))
        controller._fetch_tinitaly = lambda *args: self.fail('unexpected download')
        self.assertTrue(controller._ensure_tinitaly_dem(self.area))
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_manual_mode_uses_saved_file_and_rejects_outside_area(self):
        result = self.service.fetch(self.area, self.crs)
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        dock.cmbDemMode.setCurrentIndex(dock.cmbDemMode.findData('manual'))
        QgsProject.instance().writeEntry('GeoLichen', 'manual_dem_path', result['path'])
        controller._warn = lambda message: None
        geometry = QgsGeometry(self.area)
        geometry.transform(QgsCoordinateTransform(self.crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()))
        self.assertTrue(controller._ensure_tinitaly_dem(geometry))
        self.assertTrue(controller._selected_dem_layers())
        outside = QgsGeometry.fromRect(QgsRectangle(11, 45, 11.01, 45.01))
        self.assertFalse(controller._ensure_tinitaly_dem(outside))
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_successful_confirmation_hides_managed_dem_but_keeps_sampling_and_file(self):
        result = self.service.fetch(self.area, self.crs)
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        managed = controller._register_tinitaly_layer(result['path'], manual=True)
        local = QgsRasterLayer(result['path'], 'User local DEM', 'gdal')
        QgsProject.instance().addMapLayer(local)
        root = QgsProject.instance().layerTreeRoot()
        self.assertFalse(root.findLayer(managed.id()).isVisible())
        root.findLayer(managed.id()).setItemVisibilityChecked(True)
        # Use the real write path on an editable point table.
        from qgis.core import QgsFeature, QgsField, QgsVectorLayer
        from geolichen.core.qgis_compat import FieldType
        table = QgsVectorLayer('Point?crs=EPSG:4326', 'Confirmation test', 'memory')
        table.dataProvider().addAttributes([QgsField('longitude', FieldType.Double)])
        table.updateFields()
        feature = QgsFeature(table.fields()); feature.setAttributes([0.0])
        table.dataProvider().addFeatures([feature]); feature = next(table.getFeatures())
        controller._append_confirmed_result = lambda *args: None
        controller._write_confirmed_point_to_feature(table, feature, {'x_field': 'longitude', 'x': 10.4}, QgsPointXY(10.4,46))
        self.assertFalse(root.findLayer(managed.id()).isVisible())
        self.assertTrue(root.findLayer(local.id()).isVisible())
        self.assertTrue(Path(result['path']).exists())
        self.assertIn(managed, controller._selected_dem_layers())
        # Raster sampling is independent of canvas visibility.
        point = QgsGeometry.fromPointXY(QgsPointXY(600500, 5100500))
        point.transform(QgsCoordinateTransform(self.crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()))
        self.assertIsNotNone(controller._sample_dem_layer_at_point(managed, point.asPoint(), QgsCoordinateReferenceSystem('EPSG:4326')))
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_failed_confirmation_does_not_hide_dem(self):
        result = self.service.fetch(self.area, self.crs)
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        managed = controller._register_tinitaly_layer(result['path'])
        QgsProject.instance().layerTreeRoot().findLayer(managed.id()).setItemVisibilityChecked(True)
        from qgis.core import QgsFeature, QgsVectorLayer
        table = QgsVectorLayer('Point?crs=EPSG:4326', 'Invalid table', 'memory')
        with self.assertRaises(ValueError):
            controller._write_confirmed_point_to_feature(table, QgsFeature(), {'x_field':'missing','x':10}, QgsPointXY(10,46))
        self.assertTrue(QgsProject.instance().layerTreeRoot().findLayer(managed.id()).isVisible())
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_dem_footprints_hidden_on_registration_reuse_and_project_restore(self):
        result = self.service.fetch(self.area, self.crs)
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        managed = controller._register_tinitaly_layer(result['path'])
        root = QgsProject.instance().layerTreeRoot()
        self.assertFalse(root.findLayer(managed.id()).isVisible())
        root.findLayer(managed.id()).setItemVisibilityChecked(True)
        self.assertIs(controller._register_tinitaly_layer(result['path']), managed)
        self.assertFalse(root.findLayer(managed.id()).isVisible())
        local = QgsRasterLayer(result['path'], 'Local untouched', 'gdal')
        QgsProject.instance().addMapLayer(local)
        root.findLayer(managed.id()).setItemVisibilityChecked(True)
        controller._load_dem_settings()
        self.assertFalse(root.findLayer(managed.id()).isVisible())
        self.assertTrue(root.findLayer(local.id()).isVisible())
        self.assertTrue(managed.isValid())
        self.assertTrue(Path(result['path']).exists())
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_region_choice_survives_reload_and_updates_both_overpass_clients(self):
        from geolichen.services.overpass_provider import DRESEL_REGIONS
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        endpoint = dict(DRESEL_REGIONS)['Asia']
        dock.cmbOsmRegion.setCurrentIndex(dock.cmbOsmRegion.findData(endpoint))
        self.assertEqual(controller.osm_trail_service.endpoints, (endpoint,))
        self.assertEqual(controller.initial_boundary_service.osm_search_geometry_service.endpoints, (endpoint,))
        controller._load_dem_settings()
        self.assertEqual(dock.cmbOsmRegion.currentData(), endpoint)
        # A previous dock cannot override the saved project region.
        dock.restore_session_state({'cmbOsmRegion': ('combo', 'Dresel — Europa')})
        self.assertEqual(dock.cmbOsmRegion.currentData(), endpoint)
        controller.cleanup(); dock.deleteLater(); iface.window.close()

    def test_stale_record_during_download_cannot_continue(self):
        result = self.service.fetch(self.area, self.crs)
        iface = Iface(); dock = MainDock(iface); controller = PluginController(iface, dock)
        dock.cmbDemMode.setCurrentIndex(dock.cmbDemMode.findData('automatic'))
        controller._analysis_record_key = ('source', 1)
        def changed(*args):
            controller._analysis_record_key = ('source', 2)
            return result
        controller._fetch_tinitaly = changed
        controller._selected_feature = lambda: None
        controller._warn = lambda message: None
        self.assertFalse(controller._ensure_tinitaly_dem(self.area))
        self.assertIsNone(controller._tinitaly_layer)
        controller.cleanup(); dock.deleteLater(); iface.window.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='geolichen_dem_tests_') as profile:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, profile)
        app = QgsApplication([], True, profile); app.initQgis()
        # QGIS may restore NativeFormat during initialization on macOS.
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, profile)
        with patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=profile):
            unittest.main()
