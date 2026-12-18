"""Prepared AOI coverage and project-lived temporary layer fixtures."""
import gc
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QCoreApplication, QEvent
from qgis.core import (QgsApplication,QgsProject,QgsGeometry,QgsRectangle,QgsCoordinateReferenceSystem,QgsVectorLayer)

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('geolichen',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
package=importlib.util.module_from_spec(spec);sys.modules['geolichen']=package;spec.loader.exec_module(package)
from geolichen.services.area_data_service import AreaDataService
from geolichen.services.geolithology_service import GeolithologyService


def geolithology_response(box):
    west, south, east, north = box
    ring = f'{south} {west} {south} {east} {north} {east} {north} {west} {south} {west}'
    return f'''<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs"
                 xmlns:gml="http://www.opengis.net/gml" xmlns:m="http://mapserver.gis.umn.edu/mapserver">
      <gml:featureMember><m:GE.CARTAGEOLITOLOGICA>
        <m:boundary><gml:MultiSurface srsName="EPSG:4326"><gml:surfaceMembers>
          <gml:Polygon><gml:exterior><gml:LinearRing><gml:posList srsDimension="2">{ring}</gml:posList>
          </gml:LinearRing></gml:exterior></gml:Polygon>
        </gml:surfaceMembers></gml:MultiSurface></m:boundary>
        <m:descrizione>Graniti e granodioriti</m:descrizione><m:legenda_li>Rocce intrusive</m:legenda_li>
      </m:GE.CARTAGEOLITOLOGICA></gml:featureMember></wfs:FeatureCollection>'''


def download_geolithology_fixture(url, path, cancelled):
    params = parse_qs(urlparse(url).query)
    if params.get('resultType') == ['hits']:
        path.write_text('<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" numberOfFeatures="1"/>')
    else:
        path.write_text(geolithology_response(list(map(float, params['bbox'][0].split(',')[:4]))))


class OnlineAreaTests(unittest.TestCase):
    def setUp(self):
        self.project=QgsProject()
        self.service=AreaDataService(self.project)
        self.area=QgsGeometry.fromRect(QgsRectangle(10,46,10.1,46.1))
        self.crs=QgsCoordinateReferenceSystem('EPSG:4326')
    def tearDown(self):
        self.project.clear()
        # This fixture owns a standalone project, never the QGIS singleton.
        # Release its QObject and connected Python callbacks before app shutdown.
        sip.delete(self.project)
        self.service = None
        self.project = None

    def layer(self):
        return QgsVectorLayer('LineString?crs=EPSG:4326','Temporary trails','memory')

    def test_area_is_required_before_any_source_can_be_used(self):
        with self.assertRaisesRegex(ValueError,'Definisci prima'):self.service.require('trails',self.area)

    def test_prepared_layer_covers_smaller_buffer_but_not_outside_area(self):
        self.service.set_area(self.area,self.crs)
        layer=self.service.publish('trails',self.layer())
        inner=QgsGeometry.fromRect(QgsRectangle(10.02,46.02,10.03,46.03))
        self.assertIs(self.service.require('trails',inner),layer)
        with self.assertRaisesRegex(ValueError,'esce'):self.service.require('trails',QgsGeometry.fromRect(QgsRectangle(11,46,11.1,46.1)))

    def test_changed_area_requires_download_again_even_if_old_layer_exists(self):
        self.service.set_area(self.area,self.crs);self.service.publish('trails',self.layer())
        self.service.set_area(QgsGeometry.fromRect(QgsRectangle(10,46,10.2,46.2)),self.crs)
        with self.assertRaisesRegex(ValueError,'Scarica prima'):self.service.require('trails',self.area)

    def test_missing_role_does_not_turn_partial_download_into_ready_data(self):
        self.service.set_area(self.area,self.crs);self.service.publish('trails',self.layer())
        with self.assertRaises(ValueError):self.service.require('fitoclimate',self.area)

    def test_temporary_copy_is_independent_of_original_cache_file(self):
        with tempfile.TemporaryDirectory() as cache:
            source=Path(cache)/'cache.tif';source.write_bytes(b'complete fixture')
            path=Path(self.service.copy_file(source,'temporary.tif'))
            source.unlink();self.assertEqual(path.read_bytes(),b'complete fixture')
            self.project.clear();self.assertFalse(path.exists())

    def test_new_service_instance_reuses_project_layers_after_plugin_reload(self):
        self.service.set_area(self.area,self.crs);layer=self.service.publish('trails',self.layer())
        again=AreaDataService(self.project)
        self.assertIs(again.require('trails',self.area),layer)

    def test_unknown_roles_and_invalid_layer_are_rejected(self):
        self.service.set_area(self.area,self.crs)
        with self.assertRaises(ValueError):self.service.publish('unknown',self.layer())

    def test_layers_from_another_qgis_session_are_not_claimed_ready(self):
        self.service.set_area(self.area,self.crs)
        layer=self.service.publish('trails',self.layer())
        layer.setCustomProperty('geolichen/area_session','previous-session')
        self.assertIsNone(self.service.layer('trails'))
        with self.assertRaises(ValueError):self.service.require('trails',self.area)

    def test_invalid_area_crs_is_rejected_without_overwriting_valid_area(self):
        self.service.set_area(self.area,self.crs)
        original=self.service.area().asWkt(14)
        with self.assertRaises(ValueError):self.service.set_area(self.area,QgsCoordinateReferenceSystem())
        self.assertEqual(self.service.area().asWkt(14),original)

    def test_geolithology_decodes_lat_lon_and_clips_to_the_polygon_not_its_extent(self):
        area = QgsGeometry.fromWkt('POLYGON ((10 46,10.1 46,10 46.1,10 46))')
        urls = []

        def download(url, path, cancelled):
            urls.append(parse_qs(urlparse(url).query))
            download_geolithology_fixture(url, path, cancelled)

        with tempfile.TemporaryDirectory() as archived_dir:
            service = GeolithologyService(download, cache_dir=archived_dir)
            layer = service.fetch(area, lambda *_: None, lambda: False)
            def no_network(*args):
                raise AssertionError('The offline mode must not contact the WFS')
            restarted = GeolithologyService(no_network, cache_dir=archived_dir)
            archived = restarted.fetch(area, lambda *_: None, lambda: False, offline=True)
            self.assertTrue(archived.customProperty('geolichen/from_archive'))
            self.assertEqual(next(archived.getFeatures())['descrizione'], 'Graniti e granodioriti')
            outside_polygon = QgsGeometry.fromRect(QgsRectangle(10.075,46.075,10.09,46.09))
            with self.assertRaisesRegex(ValueError, 'copre l’area'):
                restarted.fetch(outside_polygon, lambda *_: None, lambda: False, offline=True)
        self.assertEqual(urls[0]['version'], ['1.1.0'])
        self.assertTrue(urls[0]['bbox'][0].endswith('CRS84'))
        self.assertEqual(urls[1]['maxFeatures'], [str(GeolithologyService.MAX_FEATURES + 1)])
        self.assertEqual(layer.featureCount(), 1)
        feature = next(layer.getFeatures())
        self.assertEqual(feature['descrizione'], 'Graniti e granodioriti')
        self.assertAlmostEqual(feature.geometry().area(), area.area(), places=10)
        self.assertTrue(feature.geometry().intersects(area))

    def test_geolithology_rejects_truncated_or_schema_changed_download(self):
        xml = geolithology_response([10, 46, 10.1, 46.1])
        service = GeolithologyService()
        from xml.etree import ElementTree
        with self.assertRaisesRegex(ValueError, 'incompleto'):
            root = ElementTree.fromstring(xml)  # nosec B314 -- fixed synthetic fixture.
            service._layer(root, self.area, 2, lambda: False)
        with self.assertRaisesRegex(ValueError, 'Campo descrizione assente'):
            changed_xml = xml.replace('m:descrizione', 'm:altro')
            root = ElementTree.fromstring(changed_xml)  # nosec B314 -- fixed synthetic fixture.
            service._layer(root, self.area, 1, lambda: False)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='geolichen_online_area_') as profile:
        app = QgsApplication([], False, profile)
        app.initQgis()
        result = unittest.main(exit=False).result
        gc.collect()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        if not result.wasSuccessful():
            raise SystemExit(1)
