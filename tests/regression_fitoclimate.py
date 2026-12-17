"""Offline WFS fixtures: completeness, safe parsing, archive reuse and ecology."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from osgeo import ogr
from qgis.PyQt.QtCore import QSettings
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry,
                       QgsPointXY, QgsProject, QgsRectangle, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('geolichen', ROOT/'__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(spec); sys.modules['geolichen'] = package; spec.loader.exec_module(package)
from geolichen.services.fitoclimate_service import FitoclimateService
from geolichen.services.habitat_suitability_service import HabitatSuitabilityService
from geolichen.services.ecology_engine import EcologyEngine


def collection(box, value='crioromediterraneo', field='d_macrocl1', srs='EPSG:4326'):
    x0,y0,x1,y1 = box
    coords = f'{x0},{y0} {x1},{y0} {x1},{y1} {x0},{y1} {x0},{y0}'
    return f'''<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs"
      xmlns:gml="http://www.opengis.net/gml" xmlns:ms="http://mapserver.gis.umn.edu/mapserver">
      <gml:featureMember><ms:SU.CARTA_FITOCLIMATICA>
      <ms:boundary><gml:MultiPolygon srsName="{srs}"><gml:polygonMember><gml:Polygon>
      <gml:outerBoundaryIs><gml:LinearRing><gml:coordinates>{coords}</gml:coordinates></gml:LinearRing></gml:outerBoundaryIs>
      </gml:Polygon></gml:polygonMember></gml:MultiPolygon></ms:boundary>
      <ms:{field}>{value}</ms:{field}><ms:d_macrocl2>criorotemperato</ms:d_macrocl2>
      <ms:d_macrocli>macroclima temperato</ms:d_macrocli>
      </ms:SU.CARTA_FITOCLIMATICA></gml:featureMember></wfs:FeatureCollection>'''


class FitoclimateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.calls = []
        self.area = QgsGeometry.fromRect(QgsRectangle(10.4,46.17,10.43,46.20))
        self.crs = QgsCoordinateReferenceSystem('EPSG:4326')
        self.service = FitoclimateService(self.directory/'cache', self.download)

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()
        self.temp.cleanup()

    def download(self, url, path, cancelled):
        self.calls.append(url)
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query['map'], ['/ms_ogc/WFS/Carta_fitoclimatica.map'])
        if query.get('resultType') == ['hits']:
            path.write_text('<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" numberOfFeatures="1"/>')
        else:
            path.write_text(collection(list(map(float,query['bbox'][0].split(',')))))

    def test_download_preserves_requested_field_related_attributes_and_attribution(self):
        result = self.service.fetch(self.area,self.crs)
        self.assertFalse(result['from_cache']); self.assertEqual(len(self.calls),2)
        self.assertEqual(result['metadata']['field'],'d_macrocl1')
        data=json.loads(Path(result['path']).read_text())
        self.assertEqual(data['features'][0]['properties']['d_macrocl1'],'crioromediterraneo')
        self.assertEqual(data['features'][0]['properties']['d_macrocl2'],'criorotemperato')
        self.assertIn('CC BY 4.0',data['geolichen']['attribution'])

    def test_polygon_holes_do_not_assign_a_class_inside_the_hole(self):
        data = collection([10.4,46.17,10.43,46.20])
        hole = '<gml:innerBoundaryIs><gml:LinearRing><gml:coordinates>10.41,46.18 10.42,46.18 10.42,46.19 10.41,46.19 10.41,46.18</gml:coordinates></gml:LinearRing></gml:innerBoundaryIs>'
        data = data.replace('</gml:Polygon>',hole+'</gml:Polygon>')
        path = self.directory/'hole.gml';path.write_text(data)
        row = self.service._parse(path,QgsRectangle(10.4,46.17,10.43,46.20),1,lambda:False)[0]
        geometry = QgsGeometry.fromWkt(ogr.CreateGeometryFromJson(json.dumps(row['geometry'])).ExportToWkt())
        self.assertFalse(geometry.contains(QgsGeometry.fromPointXY(QgsPointXY(10.415,46.185))))
        self.assertTrue(geometry.contains(QgsGeometry.fromPointXY(QgsPointXY(10.405,46.175))))

    def test_persistent_archive_reuses_coverage_without_network_or_redating(self):
        result=self.service.fetch(self.area,self.crs)
        inner=QgsGeometry.fromRect(QgsRectangle(10.405,46.175,10.425,46.195))
        service=FitoclimateService(self.service.cache_dir,lambda *a:self.fail('Unexpected network'))
        again=service.fetch(inner,self.crs)
        self.assertTrue(again['from_cache']);self.assertEqual(result['path'],again['path'])
        self.assertEqual(result['metadata']['downloaded_at'],again['metadata']['downloaded_at'])

    def test_larger_or_moved_area_does_not_use_partial_archive(self):
        first=self.service.fetch(self.area,self.crs)
        second=self.service.fetch(QgsGeometry.fromRect(QgsRectangle(10.5,46.17,10.6,46.3)),self.crs)
        self.assertFalse(second['from_cache']);self.assertNotEqual(first['path'],second['path'])
        self.assertEqual(len(self.calls),4)

    def test_manual_export_keeps_provenance_and_rejects_uncovered_buffer(self):
        result=self.service.fetch(self.area,self.crs)
        path=self.service.export(result,self.directory/'saved.geojson')
        self.assertEqual(self.service.validate(path,self.service.extent(self.area,self.crs))['license'],'CC BY 4.0')
        other=self.service.extent(QgsGeometry.fromRect(QgsRectangle(11,46,11.1,46.1)),self.crs)
        with self.assertRaises(ValueError):self.service.validate(path,other)
        with self.assertRaises(ValueError):self.service.export(result,path)

    def test_corrupted_archive_is_not_silently_reused(self):
        result=self.service.fetch(self.area,self.crs);Path(result['path']).write_text('corrupt')
        again=self.service.fetch(self.area,self.crs)
        self.assertFalse(again['from_cache']);self.assertEqual(len(self.calls),4)

    def test_empty_or_truncated_result_never_creates_archive(self):
        for expected in (0,2):
            with self.subTest(expected=expected):
                path=self.directory/'fixture.gml';path.write_text(collection([10.4,46.17,10.43,46.2]))
                with self.assertRaises(ValueError):self.service._parse(path,QgsRectangle(10.4,46.17,10.43,46.2),expected,lambda:False)
        self.assertFalse(list(self.service.cache_dir.glob('*.geojson')))

    def test_http_200_provider_error_does_not_disclose_database_details(self):
        def error(url,path,cancelled):
            path.write_text('<ServiceExceptionReport><ServiceException>Database connection failed password=fixture-only</ServiceException></ServiceExceptionReport>')
        self.service.downloader=error
        with self.assertRaises(ValueError) as caught:self.service.fetch(self.area,self.crs)
        self.assertNotIn('password',str(caught.exception));self.assertNotIn('fixture-only',str(caught.exception))
        self.assertFalse(list(self.service.cache_dir.glob('*.geojson')))

    def test_entities_and_malformed_xml_are_rejected(self):
        path=self.directory/'bad.xml'
        for data in (b'<!DOCTYPE x [<!ENTITY x SYSTEM "file:///private/none">]><x/>',b'<broken',
                     '<!DOCTYPE x><x/>'.encode('utf-16'),b'<?xml version="1.0" encoding="UTF-7"?><x/>'):
            path.write_bytes(data)
            with self.assertRaises(ValueError):self.service._xml(path)

    def test_missing_field_wrong_crs_and_open_rings_are_rejected(self):
        path=self.directory/'bad.gml';bounds=[10.4,46.17,10.43,46.2]
        variants=[collection(bounds,field='other'),collection(bounds,srs='EPSG:3857'),collection(bounds).replace('10.4,46.17</gml:coordinates>','10.41,46.18</gml:coordinates>')]
        for text in variants:
            path.write_text(text)
            with self.assertRaises(ValueError):self.service._parse(path,QgsRectangle(*bounds),1,lambda:False)

    def test_source_latin1_encoding_preserves_accented_attributes(self):
        text=collection([10.4,46.17,10.43,46.2]).replace('</ms:SU.CARTA_FITOCLIMATICA>',
            '<ms:d_classe>Classe di umidità</ms:d_classe></ms:SU.CARTA_FITOCLIMATICA>')
        path=self.directory/'latin.gml'
        path.write_bytes(('<?xml version="1.0" encoding="ISO-8859-1"?>'+text).encode('iso-8859-1'))
        rows=self.service._parse(path,QgsRectangle(10.4,46.17,10.43,46.2),1,lambda:False)
        self.assertEqual(rows[0]['properties']['d_classe'],'Classe di umidità')

    def test_unavailable_or_excessive_count_stops_before_polygon_download(self):
        for value in ('0','5001','unknown'):
            calls=[]
            def download(url,path,cancelled):
                calls.append(url)
                path.write_text('<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" numberOfFeatures="'+value+'"/>')
            self.service.downloader=download
            with self.assertRaises(ValueError):self.service.fetch(self.area,self.crs)
            self.assertEqual(len(calls),1)
        self.assertFalse(list(self.service.cache_dir.glob('*.geojson')))

    def test_database_refusal_at_count_is_reported_without_internal_details(self):
        def refuse(url, path, cancelled):
            path.write_text('<ExceptionReport><ExceptionText>connection refused on private-db'
                            '</ExceptionText></ExceptionReport>')
        self.service.downloader = refuse
        with self.assertRaisesRegex(ValueError, 'database cartografico') as error:
            self.service.fetch(self.area, self.crs)
        self.assertNotIn('private-db', str(error.exception))

    def test_thermotype_is_selected_by_macroclimate(self):
        layer = QgsVectorLayer('Polygon?field=d_macrocli:string&field=d_macrocl1:string&field=d_macrocl2:string',
                               'Fitoclima', 'memory')
        feature = QgsFeature(layer.fields())
        for macroclimate, expected_field, expected_label in [
            ('macroclima temperato', 'd_macrocl2', 'Temperato · supratemperato'),
            ('macroclima mediterraneo', 'd_macrocl1', 'Mediterraneo · supramediterraneo'),
            ('macroclima indeterminato', None, None),
            (None, None, None),
        ]:
            with self.subTest(macroclimate=macroclimate):
                feature.setAttributes([macroclimate, 'supramediterraneo', 'supratemperato'])
                context = self.service.candidate_context(feature)
                self.assertEqual(context.get('fitoclimate_field'), expected_field)
                self.assertEqual(context.get('fitoclimate_label'), expected_label)
        feature.setAttributes(['macroclima temperato', 'supramediterraneo', None])
        self.assertEqual(self.service.candidate_context(feature)['fitoclimate_label'], 'Temperato')

    def test_cancel_and_network_failure_preserve_previous_complete_archive(self):
        result=self.service.fetch(self.area,self.crs);original=Path(result['path']).read_bytes()
        def fail(url,path,cancelled):path.write_bytes(b'partial');raise OSError('HTTP 502')
        self.service.downloader=fail
        with self.assertRaises(OSError):self.service.fetch(QgsGeometry.fromRect(QgsRectangle(11,46,11.1,46.1)),self.crs)
        with self.assertRaises(InterruptedError):self.service.fetch(self.area,self.crs,cancelled=lambda:True)
        self.assertEqual(Path(result['path']).read_bytes(),original)
        self.assertFalse(list(self.service.cache_dir.glob('download-*')))

    def test_fitoclimate_supplies_belt_without_changing_altitudinal_filters_and_scores(self):
        result=self.service.fetch(self.area,self.crs)
        layer=QgsVectorLayer(result['path'],'Fitoclimate fixture','ogr')
        service=HabitatSuitabilityService(EcologyEngine())
        point=QgsPointXY(10.415,46.185)
        plain=service._build_env_for_point(point)
        extra=service._build_env_for_point(point,fitoclimate_layer=layer)
        for key in plain.keys() - {'vegetation_belt', 'vegetation_belt_raw'}:
            self.assertEqual(plain[key], extra[key], key)
        self.assertEqual(extra['fitoclimate_label'],'Temperato · criorotemperato')
        self.assertEqual(extra['vegetation_belt'], 'criorotemperato')
        self.assertIsNone(service._vegetation_belt_altitude_range(extra['fitoclimate_raw']))
        profile={'scientific_name':'Synthetic test species','substrata':['rocks'],'rock_type':'siliceo',
                 'italic_altitude_class_min': 4, 'italic_altitude_class_max': 5}
        first=service.find_best_point(self.area,profile,grid_step_m=1000,create_layer=False,_adaptive_refinement=False)
        second=service.find_best_point(self.area,profile,fitoclimate_layer=layer,grid_step_m=1000,_adaptive_refinement=False)
        self.assertEqual([(r['point'].x(),r['point'].y(),r['score']) for r in first['features']],
                         [(r['point'].x(),r['point'].y(),r['score']) for r in second['features']])
        self.assertEqual({row['fitoclima'] for row in second['layer'].getFeatures()}, {'Temperato · criorotemperato'})
        self.assertEqual({row['veget_belt'] for row in second['layer'].getFeatures()}, {'criorotemperato'})
        self.assertEqual({row['belt_match'] for row in second['layer'].getFeatures()}, {'partial'})
        self.assertEqual({row['fit_italic'] for row in second['layer'].getFeatures()},
                         {'Sovrapposizione parziale · fasce ITALIC 4–5, carta ≈ 5–6'})

    def test_compare_to_italic_uses_only_valid_ordinal_belts(self):
        for termotype, lower, upper, status in [
            ('orotemperato', 4, 5, 'Coerente'),
            ('orotemperato', 3, 4, 'Sovrapposizione parziale'),
            ('orotemperato', 1, 3, 'Fuori intervallo indicativo'),
            ('termomediterraneo', '1', '2', 'Coerente'),
            ('orotemperato', 4, None, 'Non valutabile'),
            ('orotemperato', 1900, 2500, 'Non valutabile'),
            ('termotipo sconosciuto', 1, 6, 'Non valutabile'),
        ]:
            with self.subTest(termotype=termotype, lower=lower, upper=upper):
                text = self.service.compare_to_italic(termotype,
                    {'italic_altitude_class_min': lower, 'italic_altitude_class_max': upper})
                self.assertTrue(text.startswith(status + ' ·'), text)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='geolichen_fitoclimate_tests_') as profile:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,profile)
        app=QgsApplication([],True,profile);app.initQgis()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,profile)
        with patch.object(QgsApplication,'qgisSettingsDirPath',return_value=profile):unittest.main()
