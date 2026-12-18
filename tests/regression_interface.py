"""QGIS regression checks for the collapsible UI, grid policy and centroid exit.

Run with the QGIS Python interpreter; fixtures are generated in a temporary folder.
No live geocoder, ITALIC service or specimen dataset is used.
"""

import copy
import gc
import importlib.util
import math
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from qgis.PyQt.QtCore import QCoreApplication, QEvent, QSettings, Qt, QTimer
from qgis.PyQt.QtWidgets import QDialog, QLabel
from qgis.core import (
    NULL, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsProject, QgsRasterLayer,
    QgsVectorLayer,
)
from osgeo import gdal
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from smoke_qgis import Iface

ROOT = Path(__file__).resolve().parents[1]
TEMP = None
APP = None
PROFILE = {
    'scientific_name': 'Test species', 'substrata': ['rocks'],
    'rock_type': 'siliceo', 'ecology_traits': 'siliceous rocks',
    'source': 'temporary test fixture', 'ecology_raw': {},
}


def metric_buffer(radius, center=None):
    from geolichen.services._shared_geo_utils import local_metric_crs
    wgs = QgsCoordinateReferenceSystem('EPSG:4326')
    center = center or QgsPointXY(10.2, 46.05)
    metric = local_metric_crs(center)
    point = QgsGeometry.fromPointXY(center)
    point.transform(QgsCoordinateTransform(wgs, metric, QgsProject.instance()))
    geometry = point.buffer(radius, 48)
    geometry.transform(QgsCoordinateTransform(metric, wgs, QgsProject.instance()))
    return geometry


class InterfaceRegression(unittest.TestCase):
    def setUp(self):
        import geolichen
        from geolichen.models.input_mapping_model import InputMappingModel
        self.iface = Iface()
        self.records = QgsVectorLayer('None', 'Temporary records', 'memory')
        provider = self.records.dataProvider()
        provider.addAttributes([QgsField(n, FieldType.String) for n in
                                ('record_id', 'municipality', 'locality', 'scientific_name')]
                               + [QgsField(n, FieldType.Double) for n in ('longitude', 'latitude', 'quota_dem')])
        self.records.updateFields()
        row = QgsFeature(self.records.fields())
        row.setAttributes(['TEST-1', 'Test town', 'Test locality', 'Test species', None, None, None])
        provider.addFeatures([row])
        QgsProject.instance().addMapLayer(self.records)
        self.feature = next(self.records.getFeatures())
        self.records.selectByIds([self.feature.id()])
        self.iface.activeLayer = lambda: self.records
        self.iface.canvas.setDestinationCrs(QgsCoordinateReferenceSystem('EPSG:4326'))
        self.plugin = geolichen.classFactory(self.iface)
        self.plugin.initGui()
        self.plugin.run()
        self.c = self.plugin.controller
        from geolichen.services.confirmed_localities_service import ConfirmedLocalitiesService
        self.c.geocoding_service.archive = ConfirmedLocalitiesService(Path(TEMP) / (self._testMethodName + '-localities.json'))
        self.dock = self.plugin.dock
        self.c.mapping = InputMappingModel(record_id='record_id', municipality='municipality',
                                           locality='locality', scientific_name='scientific_name')
        self.c.input_layer = self.records
        self.c.active_layer = self.records
        self.dock.cmbDemMode.setCurrentIndex(self.dock.cmbDemMode.findData('local'))
        self.dock.chkUseOsmTrails.setChecked(False)
        self.errors = []
        self.c._warn = self.errors.append

    def tearDown(self):
        self.plugin.unload()
        self.iface.window.close()
        self.iface.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QgsProject.instance().removeAllMapLayers()
        APP.processEvents()

    def bind_geometry(self, geometry, mode='automatic', radius=None):
        self.c.current_feature = self.feature
        self.c._analysis_record_key = (self.records.id(), self.feature.id())
        self.c.search_geometry_mode = mode
        self.c.manual_search_radius_m = radius
        self.c.search_extent = QgsGeometry(geometry)
        self.c.current_boundary = QgsGeometry(geometry)
        self.c._create_locality_context('Test town', 'Test locality')
        self.c._sync_locality_extents(search_extent=self.c.search_extent)

    def automatic_analysis(self, radius, action=None):
        from geolichen.services.geocoding_service import GeocodingResult
        boundary = metric_buffer(radius)
        result = GeocodingResult(ok=True, feature={
            'center': [10.2, 46.05], 'text': 'Test locality',
            'place_name': 'Test locality', 'place_type': ['locality'],
        }, matched_source='locality')
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', return_value=result), \
             patch.object(self.c, '_select_geocoding_candidate_if_needed', side_effect=lambda candidate: candidate) as choose, \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary),
             }), patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
            (action or self.c.analyze_selected_record)()
        choose.assert_called_once_with(result)
        self.assertFalse(self.errors, self.errors)
        self.assertIsNotNone(self.c.current_environment_result)
        return boundary

    def test_prepared_label_preserves_original_and_deadwood_evidence(self):
        from geolichen.models.input_mapping_model import InputMappingModel
        from geolichen.services.specimen_table_service import SpecimenTableService
        from geolichen.services.substrate_resolution_service import SubstrateResolutionService

        source = QgsVectorLayer('None?field=cartellino:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        label = 'Monte Pornina, comune di Vione; ca. 1.900 m; su legno marcio di larice'
        feature.setAttributes([label])
        row = SpecimenTableService().prepare_row(feature, InputMappingModel(), 'cartellino', 1)
        self.assertEqual(row['localita'], 'Monte Pornina')
        self.assertEqual(row['comune'], 'Vione')
        self.assertEqual(row['quota'], 'ca. 1900 m')
        self.assertEqual(self.c.habitat_suitability_service._parse_altitude_value(row['quota']), 1900)
        self.assertEqual(row['cartellino_originale'], label)
        resolver = SubstrateResolutionService()
        self.assertEqual(resolver.resolve(substrate=row['substrato']).wood_condition, 'deadwood')
        self.assertFalse(resolver.resolve(substrate='legno').wood_condition)
        self.assertFalse(resolver.resolve(notes='su roccia presso legno morto').wood_condition)
        self.assertFalse(resolver.resolve(substrate='roccia', italic_profile={'substrata': ['dead wood']}).wood_condition)

        area = metric_buffer(150)
        surveys = QgsVectorLayer('Polygon?crs=EPSG:4326', 'Rilievi legno morto', 'memory')
        polygon = QgsFeature(surveys.fields())
        polygon.setGeometry(metric_buffer(25))
        self.assertTrue(surveys.dataProvider().addFeatures([polygon])[0])
        outside = QgsPointXY(10.201, 46.05)
        result = self.c.habitat_suitability_service.find_best_point(
            area, {'substrate_group': 'lignicolous', 'wood_condition': 'deadwood'},
            deadwood_layer=surveys, _candidate_points=[outside, QgsPointXY(10.2, 46.05)],
            create_layer=False, _adaptive_refinement=False)
        inside_row = next(candidate for candidate in result['features'] if candidate['env'].get('deadwood_source'))
        outside_row = next(candidate for candidate in result['features'] if not candidate['env'].get('deadwood_source'))
        self.assertEqual(inside_row['env']['ecological_evidence']['tree_forest']['score'], 95.0)
        self.assertIsNone(outside_row['env']['ecological_evidence']['tree_forest']['score'])

    def test_preparation_reads_locality_as_cartellino_even_when_map_repeats_it(self):
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        from geolichen.services.specimen_table_service import SpecimenTableService

        source = QgsVectorLayer('None?field=locality:string&field=verbatimIdentification:string'
                                '&field=specimenID:string&field=verbatimElevation:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        source_text = 'Monte Pornina, comune di Vione, 300 m a nord della malga, ca. 1900 m, su legno morto'
        feature.setAttributes([source_text, 'Testus species', '001', None])
        dialog = FieldMappingDialog(source.fields().names(), prepare=True)
        for key in ('municipality', 'substrate', 'elevation'):
            combo = dialog.combos[key]
            combo.setCurrentIndex(combo.findData('locality'))
        dialog.label_combo.setCurrentIndex(dialog.label_combo.findData('locality'))
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        row = SpecimenTableService().prepare_row(feature, dialog.get_mapping(), 'locality', 1)
        self.assertEqual(row['localita'], 'Monte Pornina, 300 m a nord della malga')
        self.assertEqual(row['comune'], 'Vione')
        self.assertEqual(row['quota'], 'ca. 1900 m')
        self.assertEqual(row['substrato'], 'legno morto')
        self.assertEqual(row['cartellino_originale'], source_text)
        self.assertEqual(json.loads(row['gl_fonti_lettura'])['quota'], 'locality')

    def test_preparation_extracts_embedded_fields_from_different_unknown_columns(self):
        from geolichen.models.input_mapping_model import InputMappingModel
        from geolichen.services.specimen_table_service import REVIEW, SpecimenTableService

        source = QgsVectorLayer('None?field=uno:string&field=due:string&field=tre:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        feature.setAttributes(['Locality: Monte Fleons, alt. 2100 m; 46°38′30″N 12°44′50″E',
                               'Taxon: Testus species; habitat: beech forest; raccolto su micaschist',
                               'Specimen ID: A-19; Date: 17.8.1996; collected by: J. Example'])
        row = SpecimenTableService().prepare_row(feature, InputMappingModel(), None, 1)
        self.assertEqual(row['localita'], 'Monte Fleons')
        self.assertEqual(row['taxon'], 'Testus species')
        self.assertEqual(row['record_id'], 'A-19')
        self.assertEqual(row['quota'], '2100 m')
        self.assertEqual(row['roccia'], 'micascisto')
        self.assertEqual(row['habitat_cartellino'], 'faggeta')
        self.assertEqual(row['data_cartellino'], '17.8.1996')
        self.assertEqual(row['raccoglitore'], 'J. Example')
        self.assertAlmostEqual(row['lat_cartellino_dec'], 46.641666667, places=8)
        self.assertEqual(row['gl_stato'], REVIEW)
        self.assertEqual(json.loads(row['gl_fonti_lettura'])['substrato'], 'due')

    def test_preparation_preserves_conflicting_elevation_and_ignores_path_offsets(self):
        from geolichen.models.input_mapping_model import InputMappingModel
        from geolichen.services.specimen_table_service import REVIEW, SpecimenTableService

        source = QgsVectorLayer('None?field=locality:string&field=verbatimElevation:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        feature.setAttributes(['Monte Fleons, 500 m unterhalb der Malga, 2100 m', '1900 m'])
        row = SpecimenTableService().prepare_row(feature, InputMappingModel(), None, 1)
        self.assertEqual(row['quota'], '1900 m')
        self.assertIn('500 m unterhalb', row['localita'])
        self.assertNotIn('2100 m', row['localita'])
        self.assertIn('Quote discordanti', row['gl_import_note'])
        self.assertEqual(row['gl_stato'], REVIEW)

    def test_herbarium_import_preserves_originals_and_distinguishes_source_coordinates(self):
        from geolichen.services.field_mapper_service import FieldMapperService
        from geolichen.services.specimen_table_service import SpecimenTableService, REVIEW
        from geolichen.services.specimen_batch_service import is_work_table

        fields = ['specimenID', 'imageName', 'verbatimIdentification', 'locality', 'habitat',
                  'verbatim_substratum', 'verbatimElevation', 'verbatimLatitude',
                  'verbatimLongitude', 'new_identification']
        source = QgsVectorLayer('None' + ''.join(('?' if i == 0 else '&') + f'field={name}:string'
                                                   for i, name in enumerate(fields)), 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        locality = 'Italien, Friuli: Conconello am NE Stadtrand von Trieste'
        feature.setAttributes(['0007', 'example.jpg', 'Aspicilia flavida', locality, 'Buchen-Tannen-Fichtenwald',
                               'morschen Strünken', 'um 1.900 m', '46°38′30″N',
                               '12°44′50″E', 'Eiglera flavida (Hepp.) Haf.'])
        service = SpecimenTableService()
        mapping = FieldMapperService().suggest_mapping(fields)
        row = service.prepare_row(feature, mapping, None, 1)
        self.assertEqual(row['record_id'], '0007')
        self.assertEqual(row['localita_originale'], locality)
        self.assertEqual(row['localita_ricerca'], 'Conconello')
        self.assertIn('al margine nord-est di Trieste', row['localita'])
        self.assertEqual(row['esposizione_cartellino'], '')
        self.assertEqual(row['substrato'], 'ceppaie marcescenti')
        self.assertEqual(service.substrates.resolve(substrate=row['substrato']).wood_condition, 'deadwood')
        self.assertEqual(row['quota'], 'ca. 1900 m')
        self.assertEqual(row['taxon_originale'], 'Aspicilia flavida')
        self.assertEqual(row['taxon'], 'Eiglera flavida (Hepp.) Haf.')
        self.assertEqual(row['gl_stato'], REVIEW)
        self.assertAlmostEqual(row['lat_cartellino_dec'], 46.641666667, places=8)
        layer = service.write([row], Path(TEMP) / 'herbarium-transcriptions.gpkg')
        self.assertTrue(is_work_table(layer))
        saved = next(layer.getFeatures())
        self.assertEqual(saved['longitude'], NULL)
        self.assertEqual(saved['latitude'], NULL)
        self.assertAlmostEqual(saved['lon_cartellino_dec'], 12.747222222, places=8)
        constraints = self.c.record_constraints_service.extract_record_constraints(
            saved, FieldMapperService().suggest_mapping(layer.fields().names()))
        self.assertIsNone(constraints['record_aspect'])
        self.assertIsNone(service.prepare_row(QgsFeature(source.fields()), mapping, None, 2))

    def test_transcription_geometry_and_translation_keep_ambiguous_values_for_review(self):
        from geolichen.services.herbarium_transcription_service import (
            explicit_exposures, normalize_transcribed_elevation, parse_angle,
        )
        from geolichen.services.specimen_table_service import SpecimenTableService

        self.assertEqual(explicit_exposures('a nord-est di Trieste', 'Slope exposed to the N'), {'N'})
        self.assertEqual(explicit_exposures('SO-exponierte Trockenhänge', 'esposto a NO'), {'SE', 'NW'})
        self.assertIsNone(parse_angle('46°38′10-15″N', 'latitude'))
        self.assertIsNone(parse_angle('46°60′N', 'latitude'))
        self.assertIsNone(parse_angle('12°12′N', 'longitude'))
        self.assertEqual(normalize_transcribed_elevation('± 1.850–2.100 m'), 'ca. 1850 - 2100 m')
        self.assertEqual(normalize_transcribed_elevation("2300' - 3000'"), '')
        coordinates = SpecimenTableService._transcription_coordinates('UTM WGS84 32T 649245', '5124913')
        self.assertIn('EPSG:32632', coordinates[2])
        self.assertIsNone(SpecimenTableService._transcription_coordinates('805100', '151800'))

    def test_prepared_table_uses_specimen_headers_and_keeps_detailed_substrate(self):
        from geolichen.models.input_mapping_model import InputMappingModel
        from geolichen.services.specimen_batch_service import is_work_table, save_result
        from geolichen.services.specimen_table_service import SpecimenTableService, stored_input_fields

        source = QgsVectorLayer('None?field=cartellino:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        feature.setAttributes(['Taxon: Testus species; Località: Dolomiten, Passo Pordoi; '
                               '1900–2100 m; su legno marcio di Larix; habitat: beech forest'])
        service = SpecimenTableService()
        row = service.prepare_row(feature, InputMappingModel(), None, 1)
        layer = service.write([row], Path(TEMP) / 'specimen-model.gpkg')
        self.assertTrue(is_work_table(layer))
        self.assertEqual(layer.fields().names()[:11], [
            'fid', 'record_id', 'Taxon', 'Località', 'Comune', 'Area cartellino', 'Substrato',
            'Roccia', 'Forofita (epifiti)', 'Quota', 'Note',
        ])
        saved = next(layer.getFeatures())
        self.assertEqual(saved['Località'], 'Passo Pordoi')
        self.assertEqual(saved['Area cartellino'], 'Dolomiti')
        self.assertEqual(saved['Forofita (epifiti)'], 'Larix')
        self.assertEqual(saved['Substrato'], 'Legno morto')
        self.assertIn('faggeta', saved['Note'])
        self.assertEqual((saved['quota_min_m'], saved['quota_max_m']), (1900, 2100))
        mapping = InputMappingModel(**stored_input_fields(layer))
        constraints = self.c.record_constraints_service.extract_record_constraints(saved, mapping)
        self.assertEqual(constraints['substrate_raw'], 'legno marcio di Larix')
        saved['Substrato'] = 'Suolo'
        constraints = self.c.record_constraints_service.extract_record_constraints(saved, mapping)
        self.assertEqual(constraints['substrate_raw'], 'Suolo')
        save_result(layer, saved.id(), {'incertezza_gbif_m': 325, 'incertezza_modello_m': 87})
        confirmed = layer.getFeature(saved.id())
        self.assertEqual((confirmed['inc_loc_m'], confirmed['inc_geo_m']), (325, 87))

    def test_sequence_uses_real_pipeline_and_refers_wrong_locality(self):
        from qgis.PyQt.QtWidgets import QProgressDialog
        from geolichen.services.geocoding_service import GeocodingResult
        from geolichen.services.osm_trail_service import OsmTrailResult
        from geolichen.services.specimen_table_service import DONE, READY, REVIEW, SpecimenTableService

        path = Path(TEMP) / 'batch-synthetic.gpkg'
        layer = SpecimenTableService().write([
            {'gl_id': 'GL-01', 'gl_stato': READY, 'localita': 'Monte Pornina', 'comune': 'Vione', 'taxon': 'Test species'},
            {'gl_id': 'GL-02', 'gl_stato': READY, 'localita': 'Foppe di Braone', 'comune': 'Braone', 'taxon': 'Test species'},
        ], path)
        QgsProject.instance().addMapLayer(layer)
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(layer.id()))
        self.dock.btnRunSpecimenBatch.click()
        dialog = self.c._batch_dialog
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.layer_id, layer.id())
        self.assertTrue(dialog.isVisible())
        dialog.preview.setChecked(False)
        confirmed = {'center': [10.2, 46.05], 'text': 'Monte Pornina', 'place_name': 'Monte Pornina, Vione',
                     'place_type': ['poi'], '_geolichen_confirmed_locality': True}
        wrong = {'center': [10.2, 46.05], 'text': 'Municipio di Braone', 'place_name': 'Municipio di Braone',
                 'place_type': ['poi'], 'properties': {'city': 'Braone', 'osm_value': 'townhall'}}
        boundary = metric_buffer(85)
        self.dock.cmbOsmTrailMode.setCurrentIndex(self.dock.cmbOsmTrailMode.findData('buffer'))
        self.dock.chkUseOsmTrails.setChecked(True)

        def finish_download(geometry, crs, *, feedback):
            progress = next(item for item in self.iface.mainWindow().findChildren(QProgressDialog)
                            if item.windowTitle() == 'GeoLichen — Sentieri Dresel')
            progress.show()
            APP.processEvents()
            self.assertFalse(feedback.isCanceled())
            payload = {'elements': [{'type': 'way', 'id': 64, 'tags': {'highway': 'path'},
                                    'geometry': [{'lon': 10.198, 'lat': 46.05}, {'lon': 10.202, 'lat': 46.05}]}]}
            trails, count, warning = self.c.osm_trail_service._parse_to_layer(payload, geometry)
            return OsmTrailResult(success=True, layer=trails, feature_count=count, warning=warning)

        def lookup(*, locality_context, **kwargs):
            self.assertTrue(self.c.geocoding_service.cache_only)
            candidate = confirmed if locality_context.municipality == 'Vione' else wrong
            return GeocodingResult(ok=True, feature=candidate, candidates=[candidate], matched_source='locality')

        with patch.object(self.c.osm_trail_service, 'fetch', side_effect=finish_download) as download, \
             patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', side_effect=lookup), \
             patch.object(self.c, '_select_geocoding_candidate_if_needed') as user_dialog, \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary),
             }), patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            dialog._start()
            for _ in range(10):
                APP.processEvents()
                if not dialog.running:
                    break
            self.assertFalse(dialog.running)
            self.assertEqual(download.call_count, 1)
            self.assertEqual(dialog.completed, 2)
            user_dialog.assert_not_called()
        self.dock.chkUseOsmTrails.setChecked(False)

        saved = QgsVectorLayer(f'{path}|layername=campioni_geolichen', 'Rilettura', 'ogr')
        rows = {feature['gl_id']: feature for feature in saved.getFeatures()}
        self.assertEqual(rows['GL-01']['gl_stato'], DONE, rows['GL-01']['gl_dettaglio'])
        self.assertAlmostEqual(rows['GL-01']['longitude'], 10.2, places=2)
        self.assertEqual(rows['GL-02']['gl_stato'], REVIEW, rows['GL-02']['gl_dettaglio'])
        self.assertIn('Municipio di Braone', rows['GL-02']['gl_dettaglio'])
        self.assertEqual(rows['GL-02']['longitude'], NULL)

        selected = {'center': [10.2, 46.05], 'text': 'Foppe di Braone', 'place_name': 'Foppe di Braone',
                    'place_type': ['locality']}
        confirmed_by_user = GeocodingResult(ok=True, feature=selected, candidates=[selected], matched_source='locality')
        dialog.review_localities.setChecked(True)
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', side_effect=lookup), \
             patch.object(self.c, '_select_geocoding_candidate_if_needed',
                          return_value=confirmed_by_user) as selector, \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary),
             }), patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            dialog._start()
            for _ in range(10):
                APP.processEvents()
                if not dialog.running:
                    break
            self.assertFalse(dialog.running)
            self.assertTrue(selector.call_args.kwargs['allow_interactive_search'])
            self.assertEqual(layer.getFeature(rows['GL-02'].id())['gl_stato'], DONE)

    def test_batch_locality_dialog_distinguishes_cancel_from_skip(self):
        from qgis.PyQt.QtWidgets import QDialogButtonBox
        from geolichen.gui.candidate_selector_dialog import CandidateSelectorDialog
        from geolichen.services.geocoding_service import GeocodingResult
        from geolichen.services.specimen_table_service import DONE, MANUAL_REVIEW_DETAIL, READY, REVIEW, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': 'GL-01', 'gl_stato': READY, 'localita': 'Monte Pornina'},
            {'gl_id': 'GL-02', 'gl_stato': READY, 'localita': 'Passo Rolle'},
        ], Path(TEMP) / 'batch-cancel-locality.gpkg')
        QgsProject.instance().addMapLayer(layer)
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(layer.id()))
        self.dock.btnRunSpecimenBatch.click()
        batch = self.c._batch_dialog
        batch.review_localities.setChecked(True)
        responses = iter(('cancel', 'skip', 'cancel', 'manual'))
        sample = {'center': [10.2, 46.05], 'text': 'Località dubbia', 'place_type': ['locality']}

        def choose(dialog):
            self.assertTrue(dialog.batch_review)
            action = next(responses)
            if action == 'skip':
                dialog.skip_button.click()
            elif action == 'manual':
                dialog.manual_button.click()
            else:
                dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()
            return dialog.result()

        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality',
                          return_value=GeocodingResult(ok=True, feature=sample, candidates=[sample])) as lookup, \
             patch.object(CandidateSelectorDialog, 'exec', new=choose), \
             patch.object(self.c, 'find_habitat_suitability_point') as rank:
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertFalse(batch.running)
            self.assertEqual(lookup.call_count, 1)
            self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [READY, READY])

            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertFalse(batch.running)
            self.assertEqual(lookup.call_count, 3)
            self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [REVIEW, READY])

            batch.retry.setChecked(False)
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertFalse(batch.running)
            self.assertEqual(lookup.call_count, 4)
            rank.assert_not_called()
        self.assertTrue(batch.isVisible())
        self.assertTrue(batch.stop.isEnabled())
        self.assertFalse(self.dock.manualGeometrySection.content.isHidden())
        self.assertTrue(self.dock.btnManualPoint.isEnabled())
        self.assertEqual(layer.selectedFeatureIds(), [2])
        self.assertEqual(layer.getFeature(2)['gl_dettaglio'], MANUAL_REVIEW_DETAIL)
        self.assertTrue(all(feature['longitude'] == NULL for feature in layer.getFeatures()))
        self.c._write_confirmed_point_to_feature(
            layer, layer.getFeature(2), {'x_field': 'longitude', 'y_field': 'latitude', 'x': 10.2, 'y': 46.05})
        self.assertEqual(layer.getFeature(2)['gl_stato'], DONE)
        self.dock.btnRunSpecimenBatch.click()
        self.assertIs(self.c._batch_dialog, batch)
        self.assertTrue(batch.isVisible())

    def test_batch_download_restores_explicit_button_state(self):
        from qgis.PyQt.QtWidgets import QProgressDialog
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog

        batch = SpecimenBatchDialog(self.c, self.records, self.iface.mainWindow())
        self.c._batch_dialog = batch
        self.c._batch_dialog_active = True
        self.dock.setEnabled(False)
        self.dock.btnManualLine.setEnabled(False)

        def finish_dem(*args, **kwargs):
            progress = next(item for item in self.iface.mainWindow().findChildren(QProgressDialog)
                            if item.windowTitle() == 'GeoLichen — DEM TINItaly')
            progress.show()
            APP.processEvents()
            return {'from_cache': True}

        with patch.object(self.c.tinitaly_dem_service, 'fetch', side_effect=finish_dem):
            self.c._fetch_tinitaly(metric_buffer(80), QgsCoordinateReferenceSystem('EPSG:4326'), 0.1)
        self.dock.setEnabled(True)
        self.assertFalse(batch.stop_requested)
        self.assertTrue(self.dock.btnManualPoint.isEnabled())
        self.assertFalse(self.dock.btnManualLine.isEnabled())

    def test_batch_resumes_after_manual_map_point_and_saved_preview(self):
        from geolichen.gui.candidate_selector_dialog import CandidateSelectorDialog
        from geolichen.services.geocoding_service import GeocodingResult
        from geolichen.services.specimen_table_service import DONE, MANUAL_REVIEW_DETAIL, READY, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': 'GL-01', 'gl_stato': READY, 'localita': 'Località da risolvere', 'taxon': 'Test species'},
            {'gl_id': 'GL-02', 'gl_stato': READY, 'localita': 'Passo Rolle', 'taxon': 'Test species'},
        ], Path(TEMP) / 'batch-manual-map.gpkg')
        QgsProject.instance().addMapLayer(layer)
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(layer.id()))
        self.dock.btnRunSpecimenBatch.click()
        batch = self.c._batch_dialog
        batch.review_localities.setChecked(True)
        confirmed = {'center': [10.2, 46.05], 'text': 'Passo Rolle', 'place_name': 'Passo Rolle',
                     'place_type': ['poi'], '_geolichen_confirmed_locality': True}

        def lookup(*, locality_context, **kwargs):
            if locality_context.locality == 'Passo Rolle':
                return GeocodingResult(ok=True, feature=confirmed, candidates=[confirmed], matched_source='locality')
            return GeocodingResult(error='Nessuna corrispondenza')

        def choose(dialog):
            dialog.manual_button.click()
            return dialog.result()

        boundary = metric_buffer(85)
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', side_effect=lookup) as search, \
             patch.object(CandidateSelectorDialog, 'exec', new=choose), \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                'search_extent': boundary, 'documented_extent': QgsGeometry(boundary),
             }), patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            batch.start.click()
            APP.processEvents()
            self.assertFalse(batch.running)
            self.assertEqual(layer.getFeature(1)['gl_dettaglio'], MANUAL_REVIEW_DETAIL)

            self.dock.txtManualBuffer.setText('85')
            self.dock.btnManualPoint.click()
            with patch.object(self.c, 'find_habitat_suitability_point', return_value=None):
                self.c._on_manual_map_point_clicked(QgsPointXY(10.2, 46.05), Qt.MouseButton.LeftButton)
            self.assertFalse(batch.running)
            self.assertEqual(layer.getFeature(1)['gl_dettaglio'], MANUAL_REVIEW_DETAIL)
            self.assertEqual(search.call_count, 1)

            self.dock.btnManualPoint.click()
            self.c._on_manual_map_point_clicked(QgsPointXY(10.2, 46.05), Qt.MouseButton.LeftButton)
            self.assertTrue(batch.running)
            self.assertEqual(batch.held[1], 1)
            self.assertEqual(layer.getFeature(1)['longitude'], NULL)
            self.assertEqual(search.call_count, 1)
            for _ in range(5):
                batch._tick_review()
            self.assertEqual(layer.getFeature(1)['gl_stato'], DONE)
            self.assertIn('area manuale', layer.getFeature(1)['gl_dettaglio'])
            self.assertEqual(search.call_count, 2)
            self.assertEqual(batch.held[1], 2)
            for _ in range(5):
                batch._tick_review()
        self.assertFalse(batch.running)
        self.assertEqual(batch.completed, 2)
        self.assertEqual(layer.getFeature(2)['gl_stato'], DONE)

    def test_batch_stop_keeps_committed_rows_and_can_resume(self):
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog
        from geolichen.services.specimen_table_service import DONE, READY, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': f'GL-0{index}', 'gl_stato': READY, 'localita': 'Test'}
            for index in range(1, 4)
        ], Path(TEMP) / 'batch-stop.gpkg')
        QgsProject.instance().addMapLayer(layer)
        dialog = SpecimenBatchDialog(self.c, layer, self.iface.mainWindow())
        dialog.preview.setChecked(False)
        self.c._batch_dialog = dialog
        handled = []

        def analyse(source, fid):
            name = source.getFeature(fid)['gl_id']
            handled.append(name)
            if handled == ['GL-01', 'GL-02']:
                dialog._stop()
                self.c._batch_checkpoint()
            return {'gl_stato': DONE, 'longitude': 10.2, 'latitude': 46.05}

        with patch.object(self.c, '_run_specimen_batch_record', side_effect=analyse):
            dialog._start()
            for _ in range(10):
                APP.processEvents()
                if not dialog.running:
                    break
            self.assertFalse(dialog.running)
            self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [DONE, READY, READY])
            dialog._start()
            for _ in range(10):
                APP.processEvents()
                if not dialog.running:
                    break
        self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [DONE, DONE, DONE])
        self.assertEqual(handled, ['GL-01', 'GL-02', 'GL-02', 'GL-03'])

    def test_batch_starts_at_selected_row_and_interrupts_stability(self):
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog
        from geolichen.services.solution_stability_service import SolutionStabilityService
        from geolichen.services.specimen_table_service import DONE, READY, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': f'GL-0{index}', 'gl_stato': READY, 'localita': 'Test'}
            for index in range(1, 5)
        ], Path(TEMP) / 'batch-selected-start.gpkg')
        QgsProject.instance().addMapLayer(layer)
        layer.selectByIds([2])
        batch = SpecimenBatchDialog(self.c, layer, self.iface.mainWindow())
        batch.preview.setChecked(False)
        self.c._batch_dialog = batch
        handled = []

        def analyse(source, fid):
            source.selectByIds([fid])
            handled.append(fid)
            if handled == [2, 3]:
                QTimer.singleShot(0, batch.stop.click)
                nodes = [{'point': index * 100} for index in range(4)]
                SolutionStabilityService()._dbscan(
                    nodes, lambda a, b: abs(a - b), 30, checkpoint=self.c._batch_checkpoint)
                self.fail('Il calcolo deve essere interrotto dallo stop.')
            return {'gl_stato': DONE, 'longitude': 10.2, 'latitude': 46.05}

        with patch.object(self.c, '_run_specimen_batch_record', side_effect=analyse):
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertFalse(batch.running)
            self.assertEqual(handled, [2, 3])
            self.assertEqual(batch.total, 3)
            self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [READY, DONE, READY, READY])
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
        self.assertEqual(handled, [2, 3, 3, 4])
        self.assertEqual([feature['gl_stato'] for feature in layer.getFeatures()], [READY, DONE, DONE, DONE])

    def test_empty_batch_explains_retry_and_respects_selected_start(self):
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog
        from geolichen.services.specimen_batch_service import DISCARDED_DETAIL
        from geolichen.services.specimen_table_service import DONE, READY, REVIEW, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': 'GL-01', 'gl_stato': READY, 'localita': 'Test'},
            {'gl_id': 'GL-02', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_dettaglio': 'Cache e archivio senza una corrispondenza.'},
            {'gl_id': 'GL-03', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_dettaglio': 'Cache e archivio senza una corrispondenza.', 'gl_import_note': 'Controlla la quota'},
            {'gl_id': 'GL-04', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_dettaglio': 'Nessun punto compatibile nell’area di ricerca.'},
            {'gl_id': 'GL-05', 'gl_stato': REVIEW, 'localita': 'Test'},
            {'gl_id': 'GL-06', 'gl_stato': DONE, 'localita': 'Test', 'longitude': 10.2, 'latitude': 46.05},
            {'gl_id': 'GL-07', 'gl_stato': REVIEW, 'localita': 'Test', 'gl_dettaglio': DISCARDED_DETAIL},
        ], Path(TEMP) / 'batch-empty-scope.gpkg')
        QgsProject.instance().addMapLayer(layer)
        layer.selectByIds([2])
        batch = SpecimenBatchDialog(self.c, layer, self.iface.mainWindow())
        self.c._batch_dialog = batch
        batch.retry.setChecked(False)
        with patch.object(self.c, '_run_specimen_batch_record',
                          return_value={'gl_stato': REVIEW, 'gl_dettaglio': 'Località da verificare.'}) as analyse:
            batch.start.click()
            self.assertFalse(batch.running)
            self.assertIn('3 campioni da riesaminare', batch.status.text())
            self.assertIn('Attiva «Riprova', batch.status.text())
            self.assertEqual(batch.queue_summary.text(),
                             '6 righe considerate · 0 in coda · 1 con coordinate · 2 da verificare manualmente · 3 da riprovare')
            analyse.assert_not_called()
            batch.retry.setChecked(True)
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertFalse(batch.running)
            self.assertEqual([call.args[1] for call in analyse.call_args_list], [2, 4, 5])
            self.assertEqual(layer.getFeature(6)['longitude'], 10.2)

    def test_batch_keeps_original_selected_rows_after_pause(self):
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog
        from geolichen.services.specimen_table_service import DONE, READY, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': f'GL-0{index}', 'gl_stato': READY, 'localita': 'Test'}
            for index in range(1, 5)
        ], Path(TEMP) / 'batch-pause-selection.gpkg')
        QgsProject.instance().addMapLayer(layer)
        layer.selectByIds([2, 4])
        batch = SpecimenBatchDialog(self.c, layer, self.iface.mainWindow())
        batch.scope.setCurrentIndex(batch.scope.findData('selected_only'))
        batch.preview.setChecked(False)
        self.c._batch_dialog = batch

        def analyse(source, fid):
            source.selectByIds([fid])
            if fid == 2:
                batch.pause.click()
            return {'gl_stato': DONE, 'longitude': 10.2, 'latitude': 46.05}

        with patch.object(self.c, '_run_specimen_batch_record', side_effect=analyse) as run:
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertEqual(batch.status.text(), 'Pausa · 1/2 righe elaborate.')
            batch.start.click()
            for _ in range(10):
                APP.processEvents()
                if not batch.running:
                    break
            self.assertEqual([call.args[1] for call in run.call_args_list], [2, 4])
            self.assertEqual(batch.status.text(), 'Fine · 2/2 righe elaborate.')

    def test_batch_previews_then_commits_or_discards_rank_one(self):
        from geolichen.gui.specimen_batch_dialog import SpecimenBatchDialog
        from geolichen.services.specimen_table_service import DONE, REVIEW, SpecimenTableService

        layer = SpecimenTableService().write([
            {'gl_id': 'GL-01', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_dettaglio': 'Né comune né località hanno prodotto un risultato'},
            {'gl_id': 'GL-02', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_dettaglio': 'Né comune né località hanno prodotto un risultato'},
            {'gl_id': 'GL-03', 'gl_stato': REVIEW, 'localita': 'Test',
             'gl_import_note': 'Coordinate originali presenti'},
        ], Path(TEMP) / 'batch-review-timer.gpkg')
        QgsProject.instance().addMapLayer(layer)
        dialog = SpecimenBatchDialog(self.c, layer, self.iface.mainWindow())
        self.c._batch_dialog = dialog
        result = {'gl_stato': DONE, 'longitude': 10.2, 'latitude': 46.05, 'incertezza_gbif_m': 50}
        with patch.object(self.c, '_run_specimen_batch_record', return_value=result) as run:
            dialog._start()
            APP.processEvents()
            self.assertEqual(dialog.total, 2)
            self.assertEqual(dialog.seconds_left, 5)
            self.assertEqual(layer.getFeature(1)['longitude'], NULL)
            for _ in range(5):
                dialog._tick_review()
            self.assertEqual(layer.getFeature(1)['gl_stato'], DONE)
            self.assertEqual(dialog.seconds_left, 5)
            dialog._discard()
            self.assertFalse(dialog.running)
            self.assertEqual(run.call_count, 2)
        self.assertEqual(layer.getFeature(2)['gl_stato'], REVIEW)
        self.assertEqual(layer.getFeature(2)['longitude'], NULL)
        self.assertIn('scartato', layer.getFeature(2)['gl_dettaglio'])
        self.assertEqual(layer.getFeature(3)['gl_import_note'], 'Coordinate originali presenti')

    def test_batch_requires_geographic_agreement_and_checks_routes(self):
        from geolichen.services.geocoding_service import GeocodingResult
        from geolichen.services.herbarium_transcription_service import search_references
        from geolichen.services.specimen_batch_service import choose_locality, locality_preflight

        self.assertIn('Passo Pordoi', search_references('Italia, Trentino: Dolomiten, Pordoi-Joch'))
        self.assertEqual(search_references('am Steig von der Marga Patascos zum Rifugio Pancugolo'),
                         ['Malga Patascos', 'Rifugio Pancugolo'])
        self.assertEqual(search_references('secus viam inter refugia „Stella alpina" et „Lisone"'),
                         ['Stella alpina', 'Lisone'])
        self.assertTrue(locality_preflight('Trentino'))
        candidate = {'text': 'Passo Rolle', 'center': [11.8, 46.3], 'place_type': ['poi'],
                     'properties': {'county': 'Provincia di Trento', 'state': 'Trentino – Alto Adige'}}
        result = GeocodingResult(ok=True, feature=candidate, candidates=[candidate])
        self.assertIsNotNone(choose_locality(result, 'Passo Rolle, Trentino', '')[0])
        self.assertIsNone(choose_locality(result, 'Passo Rolle, Veneto', '')[0])
        self.assertIsNone(choose_locality(result, 'Pendici di Passo Rolle, Trentino', '')[0])
        accepted, detail = choose_locality(result, 'sentiero tra Passo Rolle e Rifugio Colverde', '')
        self.assertIsNone(accepted)
        self.assertIn('Passo Rolle e Rifugio Colverde', detail)

    def test_south_tyrol_preparation_and_offline_search_preserve_relative_locality(self):
        from geolichen.models.input_mapping_model import InputMappingModel
        from geolichen.services.specimen_batch_service import choose_locality
        from geolichen.services.specimen_table_service import SpecimenTableService, stored_input_fields

        source = QgsVectorLayer('None?field=locality:string&field=verbatimIdentification:string', 'Trascrizioni', 'memory')
        feature = QgsFeature(source.fields())
        original = 'Langtauferer Tal E des Reschenpasses, E von Melag, 1920 m'
        feature.setAttributes([original, 'Testus species'])
        service = SpecimenTableService()
        row = service.prepare_row(feature, InputMappingModel(), None, 1)
        self.assertEqual(row['localita'], 'Vallelunga a est del Passo di Resia, a est di Melago')
        self.assertEqual(row['localita_originale'], original)
        self.assertIn('Langtaufers', row['localita_ricerca'])
        self.assertIn('Melago', row['localita_ricerca'])

        # A table prepared before this release still searches the Italian names.
        layer = service.write([{**row, 'localita': original}], Path(TEMP) / 'alto-adige.gpkg')
        QgsProject.instance().addMapLayer(layer)
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(layer.id()))
        layer.selectByIds([next(layer.getFeatures()).id()])
        self.c.mapping = InputMappingModel(**stored_input_fields(layer))
        self.dock.cmbSearchArea.setCurrentText('Italia')
        self.c.geocoding_service.cache_only = True
        with patch.object(self.c, '_select_geocoding_candidate_if_needed', return_value=None) as picker, \
             patch('geolichen.services.osm_geocoding_service.fetch_text') as network:
            self.c.analyze_selected_record()
        network.assert_not_called()
        result = picker.call_args.args[0]
        self.assertEqual(picker.call_args.kwargs['query_hint'], 'Vallelunga')
        self.assertTrue({'Vallelunga', 'Melago'}.issubset({candidate['text'] for candidate in result.candidates}))
        self.assertTrue(all(candidate['properties']['city'] == 'Curon Venosta' for candidate in result.candidates))
        accepted, _ = choose_locality(result, row['localita'], '', 'Alto Adige', cache_only=True)
        self.assertIsNone(accepted)

    def test_ui_sections_and_existing_bindings(self):
        self.assertFalse(hasattr(self.dock, 'btnConfirmPoint'))
        self.assertTrue(self.dock.configurationSection.content.isHidden())
        self.assertTrue(self.dock.italicSection.content.isHidden())
        self.assertTrue(self.dock.manualGeometrySection.content.isHidden())
        self.assertTrue(self.dock.resultGroup.isHidden())
        self.assertTrue(self.dock.inputSummaryGroup.isHidden())
        self.assertTrue(self.dock.txtSuitabilityGridStep.isHidden())
        self.assertEqual(self.dock.georeferencingGroup.title(), 'Georeferenziazione Località')
        self.dock.configurationSection.header.click()
        self.assertFalse(self.dock.configurationSection.content.isHidden())
        for widget, box in [
            (self.dock.cmbGeologyLayer, self.dock.geologyBox),
            (self.dock.cmbSoilLayer, self.dock.soilBox),
            (self.dock.cmbTreesLayer, self.dock.treesBox),
            (self.dock.cmbFitoclimateLayer, self.dock.fitoclimateBox),
            (self.dock.lstDemLayers, self.dock.demBox),
        ]:
            self.assertTrue(box.isAncestorOf(widget))
        self.dock.manualGeometrySection.header.click()
        self.assertFalse(self.dock.btnManualPoint.isHidden())
        self.dock.set_status('Test message')
        self.assertEqual(self.dock.lblOperationalStatus.text(), 'Test message')

    def test_long_layer_names_do_not_force_horizontal_scrolling(self):
        from qgis.PyQt.QtWidgets import QComboBox

        long_name = 'Carta forestale del territorio — layer ambientale con un nome molto lungo ' * 3
        for combo in self.dock.findChildren(QComboBox):
            combo.addItem(long_name)
            combo.setCurrentIndex(combo.count() - 1)
            self.assertIn(combo.currentText(), combo.toolTip())
        self.dock.lblItalicTaxon.setText('Species with a long scientific name and author ' * 4)
        self.dock.lblItalicUrl.setText('https://example.org/' + 'long_taxon_identifier_' * 12)
        self.dock.set_status('Tabella: ' + long_name + ' • 1 riga selezionata — pronto per l’analisi')
        self.dock.setFloating(True)
        self.dock.show()
        status = self.dock.onlineLayerStatus['trails']
        status.setText('Non riuscito')
        for expanded in (False, True):
            self.dock.configurationSection.setExpanded(expanded)
            self.dock.localInputsSection.setExpanded(expanded)
            self.dock.manualGeometrySection.setExpanded(expanded)
            self.dock.italicSection.setExpanded(expanded)
            for width in (420, 520, 800):
                with self.subTest(expanded=expanded, width=width):
                    self.dock.resize(width, 820)
                    APP.processEvents()
                    APP.processEvents()
                    scroll = self.dock.widget()
                    self.assertEqual(self.dock.width(), width)
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                    self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
                    if expanded:
                        self.assertGreaterEqual(status.width(), status.fontMetrics().horizontalAdvance(status.text()))

    def prepare_map_choice(self):
        from qgis.gui import QgsMapToolPan
        self.automatic_analysis(80)
        previous = QgsMapToolPan(self.iface.canvas)
        self.iface.canvas.setMapTool(previous)
        with patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec',
                   return_value=QDialog.DialogCode.Accepted):
            self.dock.btnHabitatSuitability.click()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNotNone(self.c.confirm_point_tool)
        return previous, self.c.current_suitability_result['selected_candidate']

    def test_ecological_choice_dialog_labels_and_actions(self):
        from geolichen.gui.ecological_point_choice_dialog import EcologicalPointChoiceDialog, CandidateUseDialog
        first = EcologicalPointChoiceDialog(12)
        self.assertEqual(first.windowTitle(), 'Scelta del punto ecologico')
        self.assertEqual(first.next_button.text(), 'Avanti')
        self.assertEqual(first.cancel_button.text(), 'Cancel')
        first.next_button.click()
        self.assertEqual(first.result(), QDialog.DialogCode.Accepted)
        first.cancel_button.click()
        self.assertEqual(first.result(), QDialog.DialogCode.Rejected)
        for button, decision, result in [('use_button', 'use', QDialog.DialogCode.Accepted),
                                          ('retry_button', 'retry', QDialog.DialogCode.Accepted),
                                          ('exit_button', 'exit', QDialog.DialogCode.Rejected)]:
            dialog = CandidateUseDialog(7, 80.5, 1.2)
            self.assertTrue(any('rank 7' in label.text() for label in dialog.findChildren(QLabel)))
            getattr(dialog, button).click()
            self.assertEqual(dialog.decision, decision)
            self.assertEqual(dialog.result(), result)
            dialog.deleteLater()
        first.deleteLater()

    def test_manual_choice_cancel_keeps_grid_without_starting_capture(self):
        self.automatic_analysis(80)
        previous = self.iface.canvas.mapTool()
        with patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec',
                   return_value=QDialog.DialogCode.Rejected):
            self.dock.btnHabitatSuitability.click()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNotNone(self.c.current_suitability_result)
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertIs(self.iface.canvas.mapTool(), previous)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        self.assertTrue(self.dock.btnAutomaticPoint.isEnabled())

    def test_step_by_step_searches_locality_from_the_selected_row(self):
        self.assertIsNone(self.c.search_extent)
        with patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec',
                   return_value=QDialog.DialogCode.Accepted) as choose_point:
            boundary = self.automatic_analysis(80, self.dock.btnHabitatSuitability.click)
        choose_point.assert_called_once()
        self.assertTrue(self.c.search_extent.equals(boundary))
        self.assertIsNotNone(self.c.current_suitability_result)
        self.assertIsNotNone(self.c.confirm_point_tool)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_step_by_step_locality_cancellation_skips_ranking(self):
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', return_value=None), \
             patch.object(self.c, '_select_geocoding_candidate_if_needed', return_value=None) as choose, \
             patch.object(self.c, 'find_habitat_suitability_point') as rank:
            self.dock.btnHabitatSuitability.click()
        choose.assert_called_once()
        rank.assert_not_called()
        self.assertIsNone(self.c.search_extent)
        self.assertIn('Selezione località annullata', self.dock.lblOperationalStatus.text())
        self.assertTrue(self.dock.btnHabitatSuitability.isEnabled())

    def test_step_by_step_keeps_the_current_manual_buffer(self):
        area = metric_buffer(80)
        with patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            self.assertTrue(self.c._analyze_manual_boundary(self.feature, area, 80))
        with patch.object(self.c, 'analyze_selected_record') as search, \
             patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec',
                   return_value=QDialog.DialogCode.Rejected):
            self.dock.btnHabitatSuitability.click()
        search.assert_not_called()
        self.assertTrue(self.c.search_extent.equals(area))
        self.assertIsNotNone(self.c.current_suitability_result)

    def test_manual_choice_next_starts_indexed_capture(self):
        previous, selected = self.prepare_map_choice()
        self.assertIs(self.c.confirm_previous_tool, previous)
        self.assertIs(self.iface.canvas.mapTool(), self.c.confirm_point_tool)
        cache = self.c._candidate_snap_cache
        self.assertIsNotNone(cache)
        self.assertTrue(cache['indexed_rows'])
        count = len((self.c.current_suitability_result['display_features']))
        # QGIS may return more than eight IDs for equidistant neighbors.
        # Verify that only the actual indexed shortlist is measured.
        projected = cache['transform'].transform(QgsPointXY(selected['point']))
        identifiers = cache['index'].nearestNeighbor(projected, 8)
        shortlist = [cache['indexed_rows'][i] for i in identifiers if i in cache['indexed_rows']]
        self.assertTrue(shortlist)
        distance = self.c.habitat_suitability_service.uncertainty_service._distance_m
        with patch.object(self.c.habitat_suitability_service.uncertainty_service, '_distance_m', wraps=distance) as measure:
            nearest, meters, _ = self.c._nearest_confirm_candidate(selected['point'])
        self.assertIs(nearest, selected)
        self.assertLess(meters, 0.01)
        self.assertEqual(measure.call_count, len(shortlist))
        self.assertGreater(count, measure.call_count)
        self.assertIs(self.c._candidate_snap_cache, cache)

    def test_manual_choice_retry_reuses_same_grid_without_recalculation(self):
        _, selected = self.prepare_map_choice()
        tool = self.c.confirm_point_tool
        result = self.c.current_suitability_result
        ranks = [(row['rank'], row['score']) for row in result['display_features']]
        with patch.object(self.c, '_prompt_candidate_use', return_value='retry'), \
             patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking, \
             patch.object(self.c, '_candidate_confirmation_data') as uncertainty, \
             patch('geolichen.controllers.plugin_controller.ConfirmPointDialog') as editor:
            tool.canvasClicked.emit(selected['point'], Qt.MouseButton.LeftButton)
        ranking.assert_not_called()
        uncertainty.assert_not_called()
        editor.assert_not_called()
        self.assertIs(self.c.confirm_point_tool, tool)
        self.assertIs(self.c.current_suitability_result, result)
        self.assertEqual(ranks, [(row['rank'], row['score']) for row in result['display_features']])
        self.assertIsNone(self.c.current_selected_candidate)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_live_preview_uses_selected_coordinates_and_confirmation_model_radius(self):
        self.prepare_map_choice()
        result = self.c.current_suitability_result
        selected = result['display_features'][-1]
        self.c._queue_candidate_preview(selected)
        self.assertIn(f"Lat {selected['point'].y():.6f}", self.dock.lblCandidatePreview.text())
        self.c._finish_candidate_preview()
        _, uncertainty = self.c._candidate_confirmation_data(self.records, selected, result['display_features'], 'test_preview')
        self.assertIn(f"{float(uncertainty['model_radius_m']):.1f} m", self.dock.lblCandidatePreview.text())
        self.assertIn('R55–S65', self.dock.lblCandidatePreview.text())
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_preview_caches_model_without_recalculating_ranking_or_full_uncertainty(self):
        _, selected = self.prepare_map_choice()
        uncertainty = self.c.habitat_suitability_service.uncertainty_service
        with patch.object(uncertainty.model_service, 'estimate', wraps=uncertainty.model_service.estimate) as model, \
             patch.object(uncertainty, 'estimate') as full, \
             patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking:
            self.c._queue_candidate_preview(selected)
            self.assertTrue(self.c._candidate_preview_timer.isActive())
            model.assert_not_called()
            self.c._finish_candidate_preview()
            self.c._queue_candidate_preview(selected)
            self.assertEqual(model.call_count, 1)
            full.assert_not_called(); ranking.assert_not_called()
            self.assertFalse(self.c._candidate_preview_timer.isActive())

    def test_preview_is_cleared_on_cancel_and_record_deselection(self):
        _, selected = self.prepare_map_choice()
        self.c._queue_candidate_preview(selected)
        self.records.removeSelection()
        self.c._finish_candidate_preview()
        self.assertEqual(self.dock.lblCandidatePreview.text(), '')
        self.assertFalse(self.c._candidate_preview_timer.isActive())
        self.records.selectByIds([self.feature.id()])
        self.c._queue_candidate_preview(selected)
        self.c.stop_confirm_point_capture()
        self.assertEqual(self.dock.lblCandidatePreview.text(), '')
        self.assertIsNone(self.c._candidate_preview_pending)

    def test_failed_analysis_clears_previous_candidates_and_explains_compatibility(self):
        self.prepare_map_choice()
        previous = self.c.current_suitability_result
        previous_layer_id = previous['layer'].id()
        with patch('geolichen.services.habitat_suitability_service.HabitatSuitabilityService.find_best_point',
                          side_effect=ValueError('Nessun punto candidato compatibile dopo i pre-filtri. Punti esclusi per quota: 100')):
            result = self.c.find_habitat_suitability_point()
        self.assertTrue(result is None)
        self.assertIsNone(self.c.current_suitability_result)
        self.assertIsNone(self.c.current_selected_candidate)
        self.assertIn('Controlla località e buffer', self.errors[-1])
        self.assertIn('quota: 100', self.errors[-1])
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertIsNone(QgsProject.instance().mapLayer(previous_layer_id))

    def test_empty_service_result_cannot_start_candidate_selection_or_save_old_point(self):
        self.prepare_map_choice()
        with patch('geolichen.services.habitat_suitability_service.HabitatSuitabilityService.find_best_point', return_value={'features': [], 'best_point': None}), \
             patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec') as dialog:
            self.dock.btnHabitatSuitability.click()
        dialog.assert_not_called()
        self.assertIn('nessun punto compatibile', self.errors[-1])
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_manual_choice_exit_restores_previous_map_tool(self):
        previous, selected = self.prepare_map_choice()
        with patch.object(self.c, '_prompt_candidate_use', return_value='exit'), \
             patch('geolichen.controllers.plugin_controller.ConfirmPointDialog') as editor:
            self.c.confirm_point_tool.canvasClicked.emit(selected['point'], Qt.MouseButton.LeftButton)
        editor.assert_not_called()
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertIs(self.iface.canvas.mapTool(), previous)
        self.assertIsNone(self.c.confirm_snap_marker)
        self.assertIsNone(self.c.confirmed_results_layer_id)

    def test_manual_choice_escape_and_right_click_stop_without_writing(self):
        from qgis.PyQt.QtCore import QEvent
        from qgis.PyQt.QtGui import QKeyEvent
        for escape in (True, False):
            previous, selected = self.prepare_map_choice()
            if escape:
                self.c.confirm_point_tool.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            else:
                self.c.confirm_point_tool.canvasClicked.emit(selected['point'], Qt.MouseButton.RightButton)
            self.assertIsNone(self.c.confirm_point_tool)
            self.assertIs(self.iface.canvas.mapTool(), previous)
            self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_changing_map_tool_ends_candidate_capture_without_overriding_new_tool(self):
        from qgis.gui import QgsMapToolPan
        self.prepare_map_choice()
        new_tool = QgsMapToolPan(self.iface.canvas)
        self.iface.canvas.setMapTool(new_tool)
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertIs(self.iface.canvas.mapTool(), new_tool)

    def test_manual_choice_yes_opens_existing_editor_and_cancel_does_not_save(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        previous, selected = self.prepare_map_choice()
        seen = []
        def reject_editor(dialog):
            seen.append(dialog)
            self.assertEqual(dialog.candidate_rank, selected['rank'])
            QTimer.singleShot(0, dialog.reject)
        with patch.object(self.c, '_prompt_candidate_use', return_value='use'), \
             patch.object(ConfirmPointDialog, 'show', reject_editor), \
             patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking:
            self.c.confirm_point_tool.canvasClicked.emit(selected['point'], Qt.MouseButton.LeftButton)
        self.assertFalse(self.errors, self.errors)
        ranking.assert_not_called()
        self.assertEqual(len(seen), 1)
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertIs(self.iface.canvas.mapTool(), previous)
        self.assertIsNone(self.c.current_selected_candidate)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_analysis_restarts_from_an_unconfirmed_candidate_editor(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        original_show = ConfirmPointDialog.show
        for automatic in (False, True):
            with self.subTest(automatic=automatic):
                _, selected = self.prepare_map_choice()
                previous = self.c.current_suitability_result
                button = self.dock.btnAutomaticPoint if automatic else self.dock.btnHabitatSuitability

                def open_editor(dialog):
                    original_show(dialog)

                    def restart():
                        button.click()
                        if dialog.isVisible():
                            dialog.reject()

                    QTimer.singleShot(0, restart)

                with patch.object(ConfirmPointDialog, 'show', open_editor), \
                     patch.object(self.c, '_prompt_candidate_use', return_value='use'), \
                     patch.object(self.c, 'analyze_selected_record', return_value=True), \
                     patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog.exec',
                           return_value=QDialog.DialogCode.Rejected):
                    self.c.confirm_point_tool.canvasClicked.emit(selected['point'], Qt.MouseButton.LeftButton)
                    APP.processEvents()
                self.assertFalse(self.c._candidate_dialog_busy)
                self.assertIsNot(self.c.current_suitability_result, previous)
                self.assertIsNone(self.c._candidate_dialog)
                self.assertTrue(button.isEnabled())
                row = self.records.getFeature(self.feature.id())
                self.assertEqual(row['longitude'] == NULL, not automatic)
        self.assertFalse(self.errors, self.errors)

    def test_manual_choice_record_switch_during_rank_prompt_blocks_editor(self):
        _, selected = self.prepare_map_choice()
        other, row = self.add_other_table()
        def switch(*args):
            other.selectByIds([row.id()])
            return 'use'
        with patch.object(self.c, '_prompt_candidate_use', side_effect=switch), \
             patch('geolichen.controllers.plugin_controller.ConfirmPointDialog') as editor:
            self.c.confirm_point_tool.canvasClicked.emit(selected['point'], Qt.MouseButton.LeftButton)
        editor.assert_not_called()
        self.assertTrue(self.errors)
        self.assertIsNone(self.c.confirm_point_tool)
        self.assertEqual(other.getFeature(row.id())['longitude'], NULL)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_manual_choice_heatmap_mode_also_displays_pickable_points(self):
        self.dock.cmbSuitabilityView.setCurrentText('Suitability Surface')
        self.prepare_map_choice()
        result = self.c.current_suitability_result
        self.assertIsNotNone(result['heatmap_layer'])
        self.assertIsNotNone(result['layer'])
        node = QgsProject.instance().layerTreeRoot().findLayer(result['layer'].id())
        self.assertTrue(node.isVisible())
        self.assertEqual(self.dock.cmbSuitabilityView.currentText(), 'Suitability Surface')

    def test_photon_search_feeds_ecological_grid_without_api_key(self):
        import json
        from urllib.parse import parse_qs, urlsplit
        boundary = metric_buffer(80)
        def response(url, **kwargs):
            query = parse_qs(urlsplit(url).query)['q'][0]
            name = 'Test town' if query.startswith('Test town') else 'Test locality'
            return json.dumps({'features': [{'geometry': {'type': 'Point',
                'coordinates': [10.2, 46.05]}, 'properties': {'name': name,
                'city': 'Test town', 'country': 'Italia', 'osm_key': 'place',
                'osm_value': 'town' if name == 'Test town' else 'locality',
                'osm_type': 'N', 'osm_id': 101 if name == 'Test town' else 102}}]})
        with patch('geolichen.services.osm_geocoding_service.fetch_text', side_effect=response), \
             patch.object(self.c.geocoding_service.client, 'MIN_INTERVAL_S', 0), \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary)}), \
             patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)), \
             patch.object(self.c, '_select_geocoding_candidate_if_needed', side_effect=lambda result: result):
            self.c.analyze_selected_record()
        self.assertFalse(self.errors, self.errors)
        self.assertFalse(hasattr(self.dock, 'txtApiKey'))
        self.assertEqual(self.c.current_geocoding_result.feature['provider'], 'Photon / OpenStreetMap')
        self.assertEqual(self.c.current_geocoding_result.center, [10.2, 46.05])
        self.c.find_habitat_suitability_point()
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(self.c.current_suitability_result['selected_candidate']['rank'], 1)

    def run_locality_choice(self, result, selector):
        from geolichen.gui.candidate_selector_dialog import CandidateSelectorDialog
        boundary = metric_buffer(80)
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', return_value=result), \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary)}) as build, \
             patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
            def choose(dialog):
                build.assert_not_called()
                self.assertIsNone(self.c.search_extent)
                return selector(dialog)
            with patch.object(CandidateSelectorDialog, 'exec', choose):
                self.c.analyze_selected_record()
        self.assertIsNone(self.c.candidate_preview_band)
        self.assertIsNone(self.c.candidate_preview_center_band)
        self.assertFalse(self.errors, self.errors)
        return build

    def test_single_locality_requires_confirmation_before_buffer(self):
        from geolichen.services.geocoding_service import GeocodingResult
        from qgis.PyQt.QtWidgets import QDialogButtonBox
        feature = {'center': [10.2, 46.05], 'text': 'Test locality', 'place_type': ['locality']}
        result = GeocodingResult(ok=True, feature=feature)
        seen = []
        def choose(dialog):
            seen.append(dialog.table.rowCount())
            box = dialog.findChild(QDialogButtonBox)
            self.assertEqual(box.button(QDialogButtonBox.StandardButton.Ok).text(), 'Crea buffer')
            dialog._accept_selection()
            return QDialog.DialogCode.Accepted
        build = self.run_locality_choice(result, choose)
        self.assertEqual(seen, [1])
        build.assert_called_once()
        self.assertIs(build.call_args.args[0], feature)
        self.assertIsNotNone(self.c.search_extent)

    def test_empty_locality_lookup_can_be_refined_before_buffer_creation(self):
        from geolichen.services.geocoding_service import GeocodingResult
        selected = {'text': 'Corrected locality', 'center': [10.201, 46.051],
                    '_geolichen_original_query': 'Corrected locality'}
        def choose(dialog):
            self.assertEqual(dialog.table.rowCount(), 0)
            dialog.query_edit.setText('Corrected locality')
            dialog.search_button.click()
            self.assertEqual(dialog.table.rowCount(), 1)
            dialog._accept_selection()
            return QDialog.DialogCode.Accepted
        with patch.object(self.c.geocoding_service, 'search_more',
                          return_value=GeocodingResult(ok=True, candidates=[selected])):
            build = self.run_locality_choice(GeocodingResult(ok=False, error='No results'), choose)
        self.assertIs(build.call_args.args[0], selected)
        saved = self.c.geocoding_service.archive.lookup('Test locality', 'Test town')
        self.assertEqual(saved[0]['center'], selected['center'])
        self.assertNotIn('GSS', saved[0])

    def test_canceling_locality_choice_does_not_save_anchor(self):
        from geolichen.services.geocoding_service import GeocodingResult
        result = GeocodingResult(ok=True, feature={'text': 'Test locality', 'center': [10.2,46.05]})
        self.run_locality_choice(result, lambda dialog: QDialog.DialogCode.Rejected)
        self.assertEqual(self.c.geocoding_service.archive.entries(), [])

    def test_initial_partial_name_warning_is_shown_before_locality_confirmation(self):
        from geolichen.services.geocoding_service import GeocodingResult
        feature = {'text': 'Foppe', 'center': [10.2,46.05], '_geolichen_partial_name': True}
        result = GeocodingResult(ok=True, feature=feature, warning='Nessuna corrispondenza esatta: verifica in mappa.')
        def cancel(dialog):
            self.assertIn('Nessuna corrispondenza esatta', dialog.search_status.text())
            self.assertEqual(dialog.table.item(0, 0).text(), '')
            return QDialog.DialogCode.Rejected
        build = self.run_locality_choice(result, cancel)
        build.assert_not_called()

    def test_map_lookup_uses_extent_captured_before_candidate_previews(self):
        from geolichen.services.geocoding_service import GeocodingResult
        initial = (10.1,46,10.3,46.1)
        feature = {'text': 'Foppe', 'center': [10.2,46.05]}
        result = GeocodingResult(ok=True, feature=feature)
        def cancel(dialog):
            dialog.area_search_button.click()
            search.assert_called_once_with('Test locality', 'Test town', initial)
            return QDialog.DialogCode.Rejected
        with patch.object(self.c, '_geocoding_map_bbox', return_value=initial), \
             patch.object(self.c.geocoding_service, 'search_in_area', return_value=result) as search:
            build = self.run_locality_choice(result, cancel)
        build.assert_not_called()

    def test_map_extent_failure_does_not_block_normal_locality_selection(self):
        from geolichen.services.geocoding_service import GeocodingResult
        result = GeocodingResult(ok=True, feature={'text': 'Test locality', 'center': [10.2,46.05]})
        def cancel(dialog):
            self.assertIsNone(dialog.area_search_callback)
            return QDialog.DialogCode.Rejected
        with patch.object(self.c, '_geocoding_map_bbox', side_effect=ValueError('invalid canvas CRS')):
            build = self.run_locality_choice(result, cancel)
        build.assert_not_called()

    def test_municipality_controls_use_polygon_layer_identity_and_name_field(self):
        layer = QgsVectorLayer('Polygon?crs=EPSG:4326', 'Municipal fixture', 'memory')
        layer.dataProvider().addAttributes([QgsField('town_name', FieldType.String)])
        layer.updateFields()
        f = QgsFeature(layer.fields()); f['town_name'] = 'Test town'
        f.setGeometry(QgsGeometry.fromWkt('POLYGON((10.1 46,10.3 46,10.3 46.1,10.1 46.1,10.1 46))'))
        layer.dataProvider().addFeatures([f]); QgsProject.instance().addMapLayer(layer)
        combo = self.dock.cmbMunicipalityBoundaryLayer
        self.assertEqual(combo.findData(self.records.id()), -1)
        combo.setCurrentIndex(combo.findData(layer.id()))
        self.dock.cmbMunicipalityBoundaryField.setCurrentText('town_name')
        self.c._configure_geocoding_evidence('Test town')
        self.assertIsNotNone(self.c.geocoding_service.municipality_boundary)
        self.assertEqual(QgsProject.instance().readEntry('GeoLichen', 'municipality_boundary_layer', '')[0], layer.id())
        QgsProject.instance().removeMapLayer(layer.id())
        self.c._configure_geocoding_evidence('Test town')
        self.assertIsNone(self.c.geocoding_service.municipality_boundary)

    def test_multiple_localities_build_buffer_from_selected_nonfirst_candidate(self):
        result, boundary = self._automatic_flow_fixture()
        selected = result.candidates[1]
        def choose(dialog):
            dialog.table.selectRow(1)
            dialog._accept_selection()
            return QDialog.DialogCode.Accepted
        build = self.run_locality_choice(result, choose)
        self.assertIs(build.call_args.args[0], selected)
        self.assertEqual(self.c.current_geocoding_result.center, [10.2, 46.05])

    def test_cancelling_single_locality_creates_no_buffer(self):
        from geolichen.services.geocoding_service import GeocodingResult
        feature = {'center': [10.2, 46.05], 'text': 'Test locality', 'place_type': ['locality']}
        result = GeocodingResult(ok=True, feature=feature)
        build = self.run_locality_choice(result, lambda dialog: QDialog.DialogCode.Rejected)
        build.assert_not_called()
        self.assertIsNone(self.c.current_geocoding_result)
        self.assertIsNone(self.c.search_extent)
        self.assertIsNone(self.c.current_boundary)

    def test_accepted_dialog_without_selected_locality_cannot_build_buffer(self):
        from geolichen.services.geocoding_service import GeocodingResult
        result = GeocodingResult(ok=True, feature={'center': [10.2, 46.05], 'text': 'Test locality'})
        build = self.run_locality_choice(result, lambda dialog: QDialog.DialogCode.Accepted)
        build.assert_not_called()
        self.assertIsNone(self.c.search_extent)

    def test_polygon_area_uses_selected_features_and_keeps_search_separate(self):
        from geolichen.services.search_area_service import SearchAreaService

        project = QgsProject.instance()
        old_area = self.c.area_data_service.area()
        self.addCleanup(project.removeEntry, 'GeoLichen', 'search_polygon_mode')
        self.addCleanup(project.removeEntry, 'GeoLichen', 'search_boundary_layer')
        layer = QgsVectorLayer('Polygon?crs=EPSG:4326', 'Confini del parco', 'memory')
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry.fromWkt('POLYGON ((10 46, 11 46, 10 47, 10 46))'))
        other = QgsFeature(layer.fields())
        other.setGeometry(metric_buffer(200))
        success, added = layer.dataProvider().addFeatures([feature, other])
        self.assertTrue(success)
        QgsProject.instance().addMapLayer(layer)
        layer.selectByIds([added[0].id()])
        self.dock.cmbSearchArea.setCurrentText(SearchAreaService.POLYGON_AREA_NAME)
        self.dock.cmbSearchBoundaryLayer.setCurrentIndex(self.dock.cmbSearchBoundaryLayer.findData(layer.id()))
        self.c._configure_locality_search()
        service = self.c.geocoding_service
        self.assertFalse(service.auto_expand)
        self.assertTrue(service._within_search_polygon({'center': [10.1, 46.1]}))
        self.assertFalse(service._within_search_polygon({'center': [10.8, 46.8]}))
        current_area = self.c.area_data_service.area()
        self.assertEqual(current_area.asWkt() if current_area is not None else None,
                         old_area.asWkt() if old_area is not None else None)
        self.dock.cmbOnlineAreaLayer.setCurrentIndex(self.dock.cmbOnlineAreaLayer.findData(layer.id()))
        self.c._use_online_area_layer()
        self.assertEqual(self.c.area_data_service.area().asWkt(), feature.geometry().asWkt())
        self.assertFalse(hasattr(self.dock, 'accessibilityBox'))

    def test_osm_trail_geometry_is_used_by_actual_accessibility_distance_engine(self):
        from geolichen.services.osm_trail_service import OsmTrailResult
        self.automatic_analysis(80)
        payload = {'elements': [{'type': 'way', 'id': 12345, 'tags': {
            'highway': 'path', 'name': 'Synthetic trail'}, 'geometry': [
                {'lon': 10.199, 'lat': 46.05}, {'lon': 10.201, 'lat': 46.05}]}]}
        layer, count, warning = self.c.osm_trail_service._parse_to_layer(payload)
        self.dock.chkUseOsmTrails.setChecked(True)
        self.c.area_data_service.set_area(metric_buffer(500),QgsCoordinateReferenceSystem('EPSG:4326'))
        self.c.area_data_service.publish('trails',layer)
        engine_type = type(self.c.habitat_suitability_service)
        find = engine_type.find_best_point
        calls = []
        def rank(engine, *args, **kwargs):
            calls.append(kwargs)
            return find(engine, *args, **kwargs)
        with patch.object(self.c.osm_trail_service,'fetch') as fetch, \
             patch.object(engine_type, 'find_best_point', new=rank):
            self.c.performance_service.clear()
            self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertEqual(calls[0]['trail_layers'], [layer])
        self.assertNotIn('trail_layer', calls[0])
        self.assertFalse(self.errors, self.errors)
        timings = {row['operation']: row for row in self.c.performance_service.records}
        self.assertEqual(timings['ecologia_indice_sentieri']['details']['elementi_indicizzati'], 1)
        self.assertIn('ecologia_campionamento_e_punteggi', timings)
        self.assertIn('ecologia_incertezza', timings)
        self.assertLessEqual(timings['ecologia_incertezza']['duration_s'],
                             timings['calcolo_ecologico']['duration_s'])
        self.assertIs(self.c.current_osm_trail_layer, layer)
        engine = self.c.habitat_suitability_service
        contexts = engine._prepare_accessibility_contexts_v293([layer], self.c.search_extent)
        nearest = engine._nearest_accessibility_v293(QgsPointXY(10.2, 46.05), contexts)
        self.assertIsNotNone(nearest)
        self.assertLess(nearest['distance_m'], 1)
        self.assertEqual(nearest['osm_id'], 12345)
        self.assertIn('Nessuna richiesta'.lower(), self.c.current_suitability_result['osm_trails_notice'].lower())
        self.assertIn('pedonali/equestri: 1', self.dock.lblOsmTrailsInfo.text())
        self.dock.set_status('Snap → candidato di prova')
        self.assertIn('pedonali/equestri: 1', self.dock.lblOsmTrailsInfo.text())
        self.c._clear_osm_trails()
        self.assertEqual(self.dock.lblOsmTrailsInfo.text(), '')

    def test_buffer_trails_are_prepared_with_automatic_and_manual_geometry(self):
        from geolichen.services.osm_trail_service import OsmTrailResult

        project = QgsProject.instance()
        self.addCleanup(project.clear)
        self.dock.cmbOsmTrailMode.setCurrentIndex(self.dock.cmbOsmTrailMode.findData('buffer'))
        self.dock.chkUseOsmTrails.setChecked(True)
        self.assertFalse(self.dock.chkAreaTrails.isEnabled())
        self.assertEqual(project.readEntry('GeoLichen', 'osm_trail_mode')[0], 'buffer')
        payload = {'elements': [{'type': 'way', 'id': 64, 'tags': {'highway': 'path'},
                                'geometry': [{'lon': 10.198, 'lat': 46.05}, {'lon': 10.202, 'lat': 46.05}]}]}

        def fetch(geometry, crs, *, feedback):
            layer, count, warning = self.c.osm_trail_service._parse_to_layer(payload, geometry)
            return OsmTrailResult(success=True, layer=layer, feature_count=count, warning=warning)

        with patch.object(self.c.osm_trail_service, 'fetch', side_effect=fetch) as download:
            automatic = self.automatic_analysis(80)
            self.assertEqual(download.call_count, 1)
            self.assertTrue(download.call_args.args[0].equals(automatic))
            layer = self.c.current_osm_trail_layer
            layer_id = layer.id()
            self.assertIn('Buffer coperto', self.dock.lblOsmCoverage.text())
            ranking = self.c.find_habitat_suitability_point()
            self.assertEqual(download.call_count, 1)
            self.assertTrue(any(row['env']['trail_dist_m'] is not None for row in ranking['features']))

            manual = metric_buffer(120)
            with patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
                self.assertTrue(self.c._analyze_manual_boundary(self.feature, manual, 120))
            self.assertEqual(download.call_count, 2)
            self.assertTrue(download.call_args.args[0].equals(manual))
            self.assertIsNone(project.mapLayer(layer_id))
            self.c.find_habitat_suitability_point()
            self.assertEqual(download.call_count, 2)
        self.assertFalse(self.errors, self.errors)

    def test_buffer_trail_error_allows_analysing_and_retrying_without_area(self):
        from geolichen.services.osm_trail_service import OsmTrailResult

        self.addCleanup(QgsProject.instance().clear)
        self.automatic_analysis(80)
        self.dock.cmbOsmTrailMode.setCurrentIndex(self.dock.cmbOsmTrailMode.findData('buffer'))
        with patch.object(self.c.osm_trail_service, 'fetch', return_value=OsmTrailResult(
                success=False, error='HTTP 502 di prova')) as download:
            self.dock.chkUseOsmTrails.setChecked(True)
            self.assertFalse(self.dock.btnRetryBufferTrails.isHidden())
            self.assertIn('HTTP 502 di prova', self.dock.lblOsmTrailsInfo.text())
            ranking = self.c.find_habitat_suitability_point()
            self.assertIn('prosegue senza', ranking['osm_trails_notice'])
            self.assertEqual(download.call_count, 1)
            self.dock.btnRetryBufferTrails.click()
            self.assertEqual(download.call_count, 2)
        self.assertFalse(self.errors, self.errors)

    def test_analysis_click_during_buffer_download_leaves_cancellation_responsive(self):
        from geolichen.services.osm_trail_service import OsmTrailResult

        self.addCleanup(QgsProject.instance().clear)
        self.automatic_analysis(80)
        self.dock.cmbOsmTrailMode.setCurrentIndex(self.dock.cmbOsmTrailMode.findData('buffer'))

        def cancel_during_analysis(geometry, crs, *, feedback):
            self.assertTrue(self.c._preparing_buffer_trails)
            self.assertIsNone(self.c.analyze_selected_record())
            self.assertIsNone(self.c.find_habitat_suitability_point())
            self.assertIn('Attendi la preparazione', self.dock.lblOperationalStatus.text())
            self.assertFalse(self.errors, self.errors)
            feedback.cancel()
            return OsmTrailResult(success=False)

        with patch.object(self.c.osm_trail_service, 'fetch', side_effect=cancel_during_analysis):
            self.dock.chkUseOsmTrails.setChecked(True)

        self.assertFalse(self.c._preparing_buffer_trails)
        self.assertIn('annullato', self.dock.lblOsmTrailsInfo.text())
        self.assertFalse(self.dock.btnRetryBufferTrails.isHidden())
        self.assertTrue(self.c.find_habitat_suitability_point()['features'])

    def test_missing_aoi_does_not_reuse_previous_trails_or_download_implicitly(self):
        self.automatic_analysis(80)
        self.dock.chkUseOsmTrails.setChecked(True)
        old=QgsVectorLayer('LineString?crs=EPSG:4326','Previous OSM trails','memory')
        QgsProject.instance().addMapLayer(old);old_id=old.id()
        self.c.current_osm_trail_layer=old
        QgsProject.instance().removeEntry('GeoLichen','online_area_wkt')
        with patch.object(self.c.osm_trail_service,'fetch') as fetch:
            result = self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNone(self.c.current_osm_trail_layer)
        self.assertIsNone(QgsProject.instance().mapLayer(old_id))
        self.assertTrue(result['features'])
        self.assertTrue(all(row['env']['trail_dist_m'] is None for row in result['features']))
        self.assertIn('area di interesse',self.dock.lblOsmTrailsInfo.text())
        self.assertIn('prosegue senza', result['osm_trails_notice'])

    def test_outside_trail_area_does_not_use_local_lines(self):
        self.automatic_analysis(80)
        self.c.area_data_service.set_area(metric_buffer(20), QgsCoordinateReferenceSystem('EPSG:4326'))
        stale = QgsVectorLayer('LineString?crs=EPSG:4326', 'Sentieri dell’area', 'memory')
        self.c.area_data_service.publish('trails', stale)
        local = QgsVectorLayer('LineString?crs=EPSG:4326', 'Sentieri locali', 'memory')
        feature = QgsFeature(local.fields())
        feature.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(10.199, 46.05), QgsPointXY(10.201, 46.05)]))
        local.dataProvider().addFeatures([feature])
        local.updateExtents()
        QgsProject.instance().addMapLayer(local)
        self.dock.chkUseOsmTrails.setChecked(True)
        with patch.object(self.c.osm_trail_service, 'fetch') as fetch:
            result = self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertIn('Il buffer esce', result['osm_trails_notice'])
        self.assertIn('prosegue senza', result['osm_trails_notice'])
        self.assertTrue(all(row['env']['trail_dist_m'] is None for row in result['features']))
        self.assertIsNone(self.c.current_osm_trail_layer)

    def test_new_buffer_removes_only_temporary_osm_trails(self):
        self.bind_geometry(metric_buffer(80))
        old = QgsVectorLayer('LineString?crs=EPSG:4326', 'Previous OSM trails', 'memory')
        own = QgsVectorLayer('LineString?crs=EPSG:4326', 'User trails', 'memory')
        QgsProject.instance().addMapLayer(old)
        QgsProject.instance().addMapLayer(own)
        old_id, own_id = old.id(), own.id()
        self.c.current_osm_trail_layer = old
        self.c._invalidate_candidate_results()
        self.assertIsNone(self.c.current_osm_trail_layer)
        self.assertIsNone(QgsProject.instance().mapLayer(old_id))
        self.assertIsNotNone(QgsProject.instance().mapLayer(own_id))

    def test_disabling_osm_does_not_reuse_previously_checked_temporary_layer(self):
        self.automatic_analysis(80)
        old = QgsVectorLayer('LineString?crs=EPSG:4326', 'Previous OSM trails', 'memory')
        QgsProject.instance().addMapLayer(old)
        old_id = old.id()
        self.c.current_osm_trail_layer = old
        self.dock.chkUseOsmTrails.setChecked(False)
        with patch.object(self.c.osm_trail_service, 'fetch') as fetch:
            self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNone(self.c.current_osm_trail_layer)
        self.assertIsNone(QgsProject.instance().mapLayer(old_id))

    def test_manual_corridor_uses_prepared_area_trails_without_new_request(self):
        self.automatic_analysis(80)
        line=QgsGeometry.fromPolylineXY([QgsPointXY(10.199,46.05),QgsPointXY(10.201,46.05)])
        corridor=line.buffer(.0001,12)
        self.bind_geometry(corridor,'manual_line',10)
        self.c.area_data_service.set_area(metric_buffer(500),QgsCoordinateReferenceSystem('EPSG:4326'))
        layer=QgsVectorLayer('LineString?crs=EPSG:4326','Prepared empty trails','memory')
        self.c.area_data_service.publish('trails',layer)
        self.dock.chkUseOsmTrails.setChecked(True)
        with patch.object(self.c.osm_trail_service,'fetch') as fetch:
            self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertFalse(self.errors,self.errors)
        self.assertTrue(self.c.search_extent.equals(corridor))
        self.assertIsNotNone(QgsProject.instance().mapLayer(layer.id()))

    def test_automatic_point_never_opens_manual_choice_prompts(self):
        with patch('geolichen.controllers.plugin_controller.EcologicalPointChoiceDialog') as intro, \
             patch('geolichen.controllers.plugin_controller.CandidateUseDialog') as rank_prompt:
            self._run_automatic_flow()
        self.assertFalse(self.errors, self.errors)
        intro.assert_not_called()
        rank_prompt.assert_not_called()
        self.assertNotEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_grid_policy_thresholds_and_hidden_override(self):
        from geolichen.services.grid_resolution_service import grid_step_for_radius
        for radius, step in [(0, 10), (250, 10), (250.5, 30), (251, 30), (1000, 30),
                             (1001, 50), (3000, 50), (3001, 100), (50000, 100)]:
            with self.subTest(radius=radius):
                self.assertEqual(grid_step_for_radius(radius), step)
                self.bind_geometry(metric_buffer(max(radius, 1)), 'manual', radius)
                self.dock.txtSuitabilityGridStep.setText('999')
                self.assertEqual(self.c._get_suitability_grid_step(), step)
        for invalid in [-1, float('nan'), float('inf')]:
            with self.assertRaises(ValueError):
                grid_step_for_radius(invalid)

    def test_automatic_radius_uses_actual_search_extent(self):
        for radius, step in [(250, 10), (250.001, 30), (251, 30), (1000, 30), (1001, 50), (3000, 50), (3001, 100)]:
            self.bind_geometry(metric_buffer(radius))
            self.assertEqual(self.c._get_suitability_grid_step(), step)

    def test_altitude_expansion_never_shrinks_an_extent_driven_mountain_buffer(self):
        from geolichen.services.geocoding_service import GeocodingResult

        selected = {'text': 'Monte di prova', 'center': [10.2, 46.05],
                    'bbox': [10.17, 46.045, 10.23, 46.055]}
        extents = self.c.initial_boundary_service.build_extents(selected, ref_type='mountain_area')
        self.c.current_resolved_locality = extents['resolved_locality']
        self.c.current_geocoding_result = GeocodingResult(ok=True, feature=selected)
        original = extents['search_extent']
        plan = self.c.current_resolved_locality.search_geometry.metadata['adaptive_buffer_plan']
        self.assertGreater(plan['selected_radius_m'], 2400)
        with patch.object(self.c, '_record_altitude_context_for_boundary_expand', return_value={'has_altitude': True}), \
             patch.object(self.c, '_boundary_contains_altitude_band', side_effect=[False, True]) as sample:
            expanded = self.c._maybe_expand_mountain_boundary_for_record_altitude(original, None, 'mountain_area')
        self.assertEqual(sample.call_count, 2)
        self.assertGreater(expanded.area(), original.area())
        self.assertEqual(plan['selected_radius_m'], 2700)

    def test_buffer_summary_tracks_geometry_and_reset(self):
        self.bind_geometry(metric_buffer(200), 'manual', 200)
        summary = self.dock.lblBufferGridInfo.text()
        self.assertIn('12.56 ha', summary)
        self.assertIn('Raggio buffer: 200 m', summary)
        self.assertIn('Passo griglia: 10 m', summary)
        self.bind_geometry(metric_buffer(1100))
        summary = self.dock.lblBufferGridInfo.text()
        self.assertIn('3.80 km²', summary)
        self.assertIn('Raggio di riferimento: 1100 m', summary)
        self.assertIn('Passo griglia: 50 m', summary)
        self.c.search_extent = None
        self.c._get_suitability_grid_step()
        self.assertIn('nessuna area definita', self.dock.lblBufferGridInfo.text())

    def configure_source(self):
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.assertTrue(self.c.configure_fields(self.records))

    def add_other_table(self, name='Other records'):
        layer = QgsVectorLayer('None', name, 'memory')
        layer.dataProvider().addAttributes(list(self.records.fields()))
        layer.updateFields()
        row = QgsFeature(layer.fields())
        row.setAttributes(['OTHER-1', 'Other town', 'Other locality', 'Other species', None, None, None])
        layer.dataProvider().addFeatures([row])
        QgsProject.instance().addMapLayer(layer)
        return layer, next(layer.getFeatures())

    def test_selected_other_table_overrides_cached_unselected_source(self):
        self.configure_source()
        self.records.removeSelection()
        other, row = self.add_other_table()
        other.selectByIds([row.id()])
        self.assertIs(self.iface.activeLayer(), self.records)
        self.assertTrue(self.c._ensure_input_mapping())
        self.automatic_analysis(80)
        self.assertIs(self.c.input_layer, other)
        self.assertEqual(self.c._analysis_record_key, (other.id(), row.id()))
        self.assertEqual(self.dock.cmbRecordLayer.currentData(), other.id())

    def test_detached_table_selection_wins_even_when_old_row_still_selected(self):
        self.configure_source()
        other, row = self.add_other_table()
        other.selectByIds([row.id()])
        self.assertEqual(self.records.selectedFeatureCount(), 1)
        self.assertEqual(self.c._selected_feature()['record_id'], 'OTHER-1')
        self.assertIs(self.c.input_layer, other)
        self.assertIs(self.c._selection_layer, other)
        self.assertIn('Other records', self.dock.lblOperationalStatus.text())

    def test_source_combo_uses_ids_for_duplicate_names(self):
        self.configure_source()
        other, row = self.add_other_table(self.records.name())
        other.selectByIds([row.id()])
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(self.records.id()))
        self.assertIs(self.c._valid_input_or_active_layer(), self.records)
        self.assertEqual(self.c._selected_feature()['record_id'], 'TEST-1')
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(other.id()))
        self.assertIs(self.c._valid_input_or_active_layer(), other)

    def test_new_table_with_different_fields_requests_its_own_mapping(self):
        self.configure_source()
        other = QgsVectorLayer('None?field=taxon:string&field=localita:string', 'Different fields', 'memory')
        row = QgsFeature(other.fields())
        row.setAttributes(['Other species', 'Other locality'])
        other.dataProvider().addFeatures([row])
        QgsProject.instance().addMapLayer(other)
        other.selectByIds([next(other.getFeatures()).id()])
        self.assertIsNone(self.c.mapping)
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.assertTrue(self.c._ensure_input_mapping())
        self.assertEqual(self.c.mapping.scientific_name, 'taxon')
        self.assertEqual(self.c.mapping.locality, 'localita')

    def test_removing_new_source_recovers_remaining_selected_table(self):
        self.configure_source()
        other, row = self.add_other_table()
        other.selectByIds([row.id()])
        self.assertTrue(self.c._ensure_input_mapping())
        QgsProject.instance().removeMapLayer(other.id())
        self.assertIs(self.c._valid_input_or_active_layer(), self.records)
        self.assertEqual(self.c._selected_feature()['record_id'], 'TEST-1')

    def test_stale_analysis_cannot_rank_or_confirm_other_table_with_same_fid(self):
        self.automatic_analysis(80)
        self.c.find_habitat_suitability_point()
        selected = self.c.current_suitability_result['selected_candidate']
        other, row = self.add_other_table()
        self.assertEqual(row.id(), self.feature.id())
        other.selectByIds([row.id()])
        with patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking, \
             patch('geolichen.controllers.plugin_controller.ConfirmPointDialog') as dialog:
            self.c.find_habitat_suitability_point()
            with patch.object(self.c, '_prompt_candidate_use', return_value='use'):
                self.c._on_confirm_point_clicked(selected['point'], Qt.MouseButton.LeftButton)
        ranking.assert_not_called()
        dialog.assert_not_called()
        self.assertTrue(all('selezionata è cambiata' in error for error in self.errors))
        self.assertIsNone(self.c.confirmed_results_layer_id)

    def test_switching_record_cancels_pending_manual_capture(self):
        self.configure_source()
        self.c.start_manual_point_capture()
        self.assertEqual(self.c.active_manual_capture_mode, 'point')
        other, row = self.add_other_table()
        other.selectByIds([row.id()])
        self.assertIsNone(self.c.active_manual_capture_mode)
        self.assertIsNone(self.c.manual_point_tool)
        self.assertIs(self.c._valid_input_or_active_layer(), other)

    def test_preselected_table_added_after_configuration_is_detected(self):
        self.configure_source()
        self.records.removeSelection()
        other = QgsVectorLayer('None?field=taxon:string&field=localita:string', 'Preselected', 'memory')
        row = QgsFeature(other.fields())
        row.setAttributes(['Other species', 'Other locality'])
        other.dataProvider().addFeatures([row])
        other.selectByIds([next(other.getFeatures()).id()])
        QgsProject.instance().addMapLayer(other)
        self.assertIs(self.c._valid_input_or_active_layer(), other)

    def test_explicit_source_choice_with_zero_selection_is_honoured(self):
        self.configure_source()
        other, row = self.add_other_table()
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(other.id()))
        self.assertIsNone(self.c._selected_feature())
        self.assertIs(self.c.input_layer, other)
        self.c._warn_record_selection()
        self.assertIn('Other records', self.errors[-1])
        self.assertIn('0 righe selezionate', self.errors[-1])
        self.assertEqual(self.records.selectedFeatureCount(), 1)

    def test_selection_switch_during_confirmation_does_not_write_any_record(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        self.automatic_analysis(80)
        self.c.find_habitat_suitability_point()
        selected = self.c.current_suitability_result['selected_candidate']
        other, row = self.add_other_table()

        def switch_then_accept(dialog):
            dialog.cmbXField.setCurrentText('longitude')
            dialog.cmbYField.setCurrentText('latitude')
            def finish():
                other.selectByIds([row.id()])
                dialog.accept()
            QTimer.singleShot(0, finish)

        with patch.object(ConfirmPointDialog, 'show', switch_then_accept), \
             patch.object(self.c, '_prompt_candidate_use', return_value='use'):
            self.c._on_confirm_point_clicked(selected['point'], Qt.MouseButton.LeftButton)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertEqual(other.getFeature(row.id())['longitude'], NULL)
        self.assertTrue(any('selezionata è cambiata' in error for error in self.errors))

    def test_project_roundtrip_restores_csv_mapping_and_selection_after_reload(self):
        from qgis.PyQt.QtCore import QUrl
        path = Path(TEMP) / 'roundtrip-records.csv'
        path.write_text('record_id,municipality,locality,scientific_name\n'
                        'CSV-1,Town,Locality,Species\n', encoding='utf-8')
        uri = QUrl.fromLocalFile(str(path))
        uri.setQuery('type=csv&geomType=none&detectTypes=yes')
        source = QgsVectorLayer(uri.toString(), 'CSV records', 'delimitedtext')
        self.assertTrue(source.isValid())
        QgsProject.instance().addMapLayer(source)
        source.selectByIds([next(source.getFeatures()).id()])
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.assertTrue(self.c._ensure_input_mapping())
        source_id = source.id()
        expected = self.c.mapping.to_dict()
        project_path = str(Path(TEMP) / 'roundtrip.qgz')
        QgsProject.instance().removeMapLayer(self.records.id())
        self.assertTrue(QgsProject.instance().write(project_path))
        self.plugin.unload()
        QgsProject.instance().clear()
        self.assertTrue(QgsProject.instance().read(project_path))
        source = QgsProject.instance().mapLayer(source_id)
        source.selectByIds([next(source.getFeatures()).id()])
        self.iface.activeLayer = lambda: None
        self.plugin.run()
        self.c = self.plugin.controller
        self.dock = self.plugin.dock
        self.assertEqual(self.c.mapping.to_dict(), expected)
        self.assertIs(self.c.input_layer, source)
        self.assertEqual(self.c._selected_feature()['record_id'], 'CSV-1')

    def test_cleanup_disconnects_other_table_selection_observers(self):
        self.configure_source()
        other, row = self.add_other_table()
        old_controller = self.c
        old_source_id = old_controller._requested_input_layer_id
        self.plugin.unload()
        self.plugin.run()
        self.c = self.plugin.controller
        self.dock = self.plugin.dock
        other.selectByIds([row.id()])
        self.assertEqual(old_controller._requested_input_layer_id, old_source_id)
        self.assertFalse(old_controller._record_selection_slots)
        self.assertIs(self.c._valid_input_or_active_layer(), other)

    def test_activating_preselected_other_table_cancels_pending_capture(self):
        self.configure_source()
        other, row = self.add_other_table()
        other.selectByIds([row.id()])
        self.dock.cmbRecordLayer.setCurrentIndex(self.dock.cmbRecordLayer.findData(self.records.id()))
        self.c.start_manual_point_capture()
        self.assertEqual(self.c.active_manual_capture_mode, 'point')
        self.iface.activeLayer = lambda: other
        self.iface.currentLayerChanged.emit(other)
        self.assertIsNone(self.c.active_manual_capture_mode)
        self.assertIs(self.c._valid_input_or_active_layer(), other)

    def test_reload_keeps_session_controls_in_memory(self):
        self.configure_source()
        self.dock.txtManualBuffer.setText('1100')
        self.dock.cmbSuitabilityView.setCurrentText('Entrambi')
        self.dock.chkUseOsmTrails.setChecked(False)
        dem = self.add_dem('Selected DEM', 1234)
        self.plugin.unload()
        APP.processEvents()
        import geolichen
        self.plugin = geolichen.classFactory(self.iface)
        self.plugin.initGui()
        self.plugin.run()
        self.c = self.plugin.controller
        self.dock = self.plugin.dock
        self.assertFalse(hasattr(self.dock, 'txtGeocoderUrl'))
        self.assertEqual(self.dock.txtManualBuffer.text(), '1100')
        self.assertEqual(self.dock.cmbSuitabilityView.currentText(), 'Entrambi')
        self.assertFalse(self.dock.chkUseOsmTrails.isChecked())
        self.assertEqual(self.dock.lstDemLayers.item(0).text(), dem.name())
        self.assertEqual(self.dock.lstDemLayers.item(0).checkState(), Qt.CheckState.Checked)
        self.assertIs(self.c.input_layer, self.records)

    def test_upgrade_recovers_controls_from_pending_legacy_dock(self):
        self.dock.txtManualLineOffset.setText('400')
        self.plugin.unload()
        # Emulate a previous release whose unload did not save UI controls.
        del self.iface.window._geolichen_session_state
        import geolichen
        self.plugin = geolichen.classFactory(self.iface)
        self.plugin.initGui()
        self.plugin.run()
        self.c = self.plugin.controller
        self.dock = self.plugin.dock
        self.assertEqual(self.dock.txtManualLineOffset.text(), '400')

    def add_second_record(self):
        row = QgsFeature(self.records.fields())
        row.setAttributes(['TEST-2', 'Other town', 'Other locality', 'Other species', None, None, None])
        self.records.dataProvider().addFeatures([row])
        return next(row for row in self.records.getFeatures() if row['record_id'] == 'TEST-2')

    def test_source_selection_remains_connected_with_result_layer_active(self):
        self.configure_source()
        result = QgsVectorLayer('Point?crs=EPSG:4326', 'Candidate results', 'memory')
        QgsProject.instance().addMapLayer(result)
        self.iface.activeLayer = lambda: result
        self.iface.currentLayerChanged.emit(result)
        second = self.add_second_record()
        self.records.selectByIds([second.id()])
        self.assertEqual(self.c.last_feature.id(), second.id())
        self.assertEqual(self.c._selected_feature()['record_id'], 'TEST-2')
        self.assertIs(self.c._valid_input_or_active_layer(), self.records)
        self.assertIn('1 riga selezionata — pronto', self.dock.lblOperationalStatus.text())
        self.assertIn(self.records.name(), self.dock.lblOperationalStatus.text())

    def test_mapping_restored_after_reload_with_result_active(self):
        self.configure_source()
        expected = self.c.mapping.to_dict()
        result = self.c._confirmed_results_layer()
        self.iface.activeLayer = lambda: result
        self.plugin.unload()
        self.plugin.run()
        self.c = self.plugin.controller
        self.dock = self.plugin.dock
        self.assertIs(self.c.input_layer, self.records)
        self.assertEqual(self.c.mapping.to_dict(), expected)
        self.assertEqual(self.c._selected_feature().id(), self.feature.id())
        self.assertIs(self.c._selection_layer, self.records)

    def test_initial_analysis_recovers_selected_table_behind_result_layer(self):
        self.c.mapping = None
        self.c.input_layer = None
        result = self.c._confirmed_results_layer()
        self.iface.activeLayer = lambda: result
        self.iface.currentLayerChanged.emit(result)
        self.assertIs(self.c._valid_input_or_active_layer(), self.records)
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.automatic_analysis(150)
        self.assertIs(self.c.input_layer, self.records)
        self.assertEqual(self.c._analysis_record_key, (self.records.id(), self.feature.id()))

    def test_deselection_and_multiple_selection_do_not_reuse_old_row(self):
        self.configure_source()
        self.assertIsNotNone(self.c._selected_feature())
        self.records.removeSelection()
        self.assertIsNone(self.c._selected_feature())
        second = self.add_second_record()
        ids = [self.feature.id(), second.id()]
        self.records.selectByIds(ids)
        self.assertIsNone(self.c._selected_feature())
        self.assertEqual(set(self.records.selectedFeatureIds()), set(ids))
        self.assertIn('2 righe selezionate', self.dock.lblOperationalStatus.text())

    def test_cancelled_or_invalid_configuration_keeps_previous_mapping(self):
        self.configure_source()
        previous = self.c.mapping.to_dict()
        from geolichen.gui.field_mapping_dialog import FieldMappingDialog
        from geolichen.models.input_mapping_model import InputMappingModel
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            self.assertFalse(self.c.configure_fields(self.records))
        with patch.object(FieldMappingDialog, 'exec', return_value=QDialog.DialogCode.Accepted), \
             patch.object(FieldMappingDialog, 'get_mapping', return_value=InputMappingModel()):
            self.assertFalse(self.c.configure_fields(self.records))
        self.assertEqual(self.c.mapping.to_dict(), previous)
        self.assertIs(self.c.input_layer, self.records)

    def test_removed_source_does_not_reuse_mapping_on_another_layer(self):
        self.configure_source()
        QgsProject.instance().removeMapLayer(self.records.id())
        self.iface.activeLayer = lambda: None
        self.assertIsNone(self.c._valid_input_or_active_layer())
        self.assertIsNone(self.c.mapping)

    def test_confirmation_inputs_work_with_details_collapsed(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        dialog = ConfirmPointDialog(
            ['x', 'y', 'quota', 'uncertainty_m', 'model_radius_m'], 10.2, 46.05, 1200,
            defaults={'uncertainty': 200}, uncertainty_info={'model_radius_m': 120.1},
            ecological_point_wgs84=QgsPointXY(10.2, 46.05),
        )
        dialog.show()
        APP.processEvents()
        self.assertTrue(dialog.detailsSection.content.isHidden())
        self.assertTrue(dialog.txtX.isVisible())
        self.assertTrue(dialog.cmbModelRadiusField.isVisible())
        self.assertTrue(dialog.txtModelRadius.isVisible())
        self.assertEqual(dialog.txtModelRadius.text(), '120.1 m')
        self.assertTrue(dialog.txtModelRadius.isReadOnly())
        dialog.txtX.setText('10.3')
        before = dialog.values()
        dialog.detailsSection.header.click()
        self.assertTrue(dialog.txtModelRadius.isVisible())
        dialog.detailsSection.header.click()
        self.assertEqual(before, dialog.values())
        self.assertTrue(dialog.txtModelRadius.isVisible())
        dialog._validate_and_accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.values()['x'], '10.3')
        self.assertEqual(dialog.values()['model_radius'], 120.1)
        dialog.show()
        APP.processEvents()
        dialog.grab().save(str(Path(TEMP) / 'previews/confirmation-compact.png'))
        dialog.close()

    def test_automatic_then_manual_point_reanalyzes_geometry(self):
        self.automatic_analysis(150)
        documentary = QgsGeometry(self.c.original_locality_extent)
        old = QgsVectorLayer('Point?crs=EPSG:4326', 'Old candidate result', 'memory')
        QgsProject.instance().addMapLayer(old)
        old_id = old.id()
        self.c.current_suitability_result = {'layer': old, 'grid_step_m': 10}
        self.dock.txtManualBuffer.setText('1100')
        self.c.manual_point_feature = self.feature
        with patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
            self.c._on_manual_map_point_clicked(QgsPointXY(10.205, 46.052), Qt.MouseButton.LeftButton)
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(self.c.search_geometry_mode, 'manual')
        self.assertEqual(self.c._get_suitability_grid_step(), 50)
        self.assertIsNone(self.c.current_suitability_result)
        self.assertIsNone(QgsProject.instance().mapLayer(old_id))
        self.assertTrue(documentary.equals(self.c.original_locality_extent))
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        self.assertGreater(self.c._estimate_current_boundary_radius_m(), 1099)

    def test_manual_line_keeps_capture_and_ecological_workflow(self):
        self.automatic_analysis(150)
        self.c.manual_line_feature = self.feature
        self.c.manual_line_vertices = [QgsPointXY(10.2, 46.05), QgsPointXY(10.205, 46.052)]
        self.dock.txtManualLineOffset.setText('300')
        with patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)), \
             patch.object(self.c, 'find_habitat_suitability_point') as find:
            self.c._finish_manual_line_capture()
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(self.c.search_geometry_mode, 'manual_line')
        self.assertEqual(self.c._get_suitability_grid_step(), 30)
        self.assertIn('Offset linea: ±300 m', self.dock.lblBufferGridInfo.text())
        self.assertIn('Passo griglia: 30 m', self.dock.lblBufferGridInfo.text())
        self.assertGreater(self.c.manual_line_length_m, 300)
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        find.assert_called_once()
        boundary = QgsGeometry(self.c.search_extent)
        self.c.start_manual_point_capture()
        self.assertEqual(self.c.active_manual_capture_mode, 'point')
        self.c.start_manual_point_capture()
        self.assertIsNone(self.c.active_manual_capture_mode)
        self.assertTrue(boundary.equals(self.c.search_extent))

    def manual_dem_fixture(self):
        """Real numeric coverage/cache handling with an offline WCS fixture."""
        import re
        from urllib.parse import parse_qs, urlparse
        from geolichen.services.tinitaly_dem_service import TinitalyDemService
        downloads = []

        def download(url, path, cancelled):
            downloads.append(url)
            subsets = parse_qs(urlparse(url).query)['subset']
            east, north = [list(map(float, re.findall(r'[-\d.]+', value))) for value in subsets]
            width, height = int((east[1] - east[0]) / 10), int((north[1] - north[0]) / 10)
            dataset = gdal.GetDriverByName('GTiff').Create(str(path), width, height, 1, gdal.GDT_Float32)
            dataset.SetGeoTransform((east[0], 10, 0, north[1], 0, -10))
            dataset.SetProjection(QgsCoordinateReferenceSystem('EPSG:32632').toWkt())
            dataset.GetRasterBand(1).SetNoDataValue(-9999)
            dataset.GetRasterBand(1).Fill(1200)
            dataset = None

        service = TinitalyDemService(Path(TEMP) / self._testMethodName / 'dem-cache', download)
        # Controller tests use small numeric rasters. The official ZIP, tile
        # selection and persistent mosaic are exercised in regression_tinitaly.
        service.fetch_official = service.fetch
        self.c.tinitaly_dem_service = service
        return service, downloads

    def test_manual_point_prepares_dem_for_new_geometry_and_reuses_full_coverage(self):
        self.automatic_analysis(150)
        old_boundary = QgsGeometry(self.c.search_extent)
        service, downloads = self.manual_dem_fixture()
        self.dock.txtManualBuffer.setText('300')
        self.c.manual_point_feature = self.feature
        fetches = []

        def fetch(geometry, crs, padding):
            self.assertTrue(geometry.equals(self.c.search_extent))
            self.assertFalse(geometry.equals(old_boundary))
            self.assertEqual(self.c._analysis_record_key, (self.records.id(), self.feature.id()))
            self.assertEqual(padding, 0.1)
            result = service.fetch(geometry, crs, padding)
            fetches.append(result)
            return result

        def profile(*args):
            self.assertIsNotNone(self.c._tinitaly_layer)
            return copy.deepcopy(PROFILE)

        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='automatic'), \
             patch.object(self.c, '_fetch_tinitaly', side_effect=fetch), \
             patch.object(self.c.italic_service, 'fetch_profile', side_effect=profile):
            self.c._on_manual_map_point_clicked(QgsPointXY(10.215, 46.055), Qt.MouseButton.LeftButton)
            self.assertTrue(self.c._ensure_tinitaly_dem(self.c.search_extent))
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(len(downloads), 1)
        self.assertEqual([row['from_cache'] for row in fetches], [False, True])
        self.assertIsNotNone(self.c.current_environment_result)
        node = QgsProject.instance().layerTreeRoot().findLayer(self.c._tinitaly_layer.id())
        self.assertFalse(node.itemVisibilityChecked())
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        for field in ('longitude', 'latitude', 'quota_dem'):
            self.assertEqual(self.records.getFeature(self.feature.id())[field], NULL)

    def test_redefined_buffer_downloads_dem_for_new_center_and_larger_radius(self):
        from qgis.PyQt.QtWidgets import QMessageBox
        service, downloads = self.manual_dem_fixture()
        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='automatic'), \
             patch.object(self.c, '_fetch_tinitaly', side_effect=service.fetch), \
             patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question',
                   return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(self.c._analyze_manual_boundary(self.feature, metric_buffer(100), 100))
            first_path = self.c._tinitaly_layer.source()
            self.c.redefine_buffer_feature = self.feature
            self.c.redefine_buffer_radius_m = 400
            self.c._on_redefine_buffer_clicked(QgsPointXY(10.23, 46.06), Qt.MouseButton.LeftButton)
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(len(downloads), 2)
        self.assertNotEqual(first_path, self.c._tinitaly_layer.source())
        required = service.extent(self.c.search_extent, QgsCoordinateReferenceSystem('EPSG:4326'))
        service.validate(self.c._tinitaly_layer.source(), required)
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        self.assertIn('Buffer ridefinito', self.dock.lblOperationalStatus.text())

    def test_manual_saved_dem_rejects_uncovered_buffer_without_auto_fallback(self):
        service, downloads = self.manual_dem_fixture()
        result = service.fetch(metric_buffer(100), QgsCoordinateReferenceSystem('EPSG:4326'))
        QgsProject.instance().writeEntry('GeoLichen', 'manual_dem_path', result['path'])
        new_boundary = metric_buffer(300, QgsPointXY(10.23, 46.06))
        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='manual'), \
             patch.object(self.c, '_fetch_tinitaly') as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile') as profile, \
             patch.object(self.c.environment_overlay_service, 'apply') as overlay:
            self.assertFalse(self.c._analyze_manual_boundary(self.feature, new_boundary, 300))
        fetch.assert_not_called()
        profile.assert_not_called()
        overlay.assert_not_called()
        self.assertEqual(len(downloads), 1)
        self.assertEqual(len(self.errors), 1)
        self.assertIn('non copre', self.errors[0])
        self.assertTrue(self.c.search_extent.equals(new_boundary))
        self.assertIsNone(self.c.current_environment_result)
        self.assertIsNone(self.c.current_suitability_result)

    def test_manual_corridor_cancelled_dem_keeps_area_and_stops_followup(self):
        self.c.manual_line_feature = self.feature
        self.c.manual_line_vertices = [QgsPointXY(10.2, 46.05), QgsPointXY(10.205, 46.052)]
        self.dock.txtManualLineOffset.setText('100')
        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='automatic'), \
             patch.object(self.c, '_fetch_tinitaly', side_effect=InterruptedError('Download DEM annullato.')) as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile') as profile, \
             patch.object(self.c.environment_overlay_service, 'apply') as overlay, \
             patch.object(self.c, 'find_habitat_suitability_point') as find:
            self.c._finish_manual_line_capture()
        fetch.assert_called_once()
        find.assert_not_called()
        profile.assert_not_called()
        overlay.assert_not_called()
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(self.c.search_geometry_mode, 'manual_line')
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        self.assertIn('Area manuale conservata', self.dock.lblOperationalStatus.text())
        self.assertIsNone(self.c.current_suitability_result)

    def test_redefined_buffer_dem_failure_does_not_report_success(self):
        from qgis.PyQt.QtWidgets import QMessageBox
        self.bind_geometry(metric_buffer(100), mode='manual', radius=100)
        self.c.redefine_buffer_feature = self.feature
        self.c.redefine_buffer_radius_m = 300
        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='automatic'), \
             patch.object(self.c, '_fetch_tinitaly', side_effect=OSError('HTTP 502')) as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile') as profile, \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question',
                   return_value=QMessageBox.StandardButton.Yes):
            self.c._on_redefine_buffer_clicked(QgsPointXY(10.23, 46.06), Qt.MouseButton.LeftButton)
        fetch.assert_called_once()
        profile.assert_not_called()
        self.assertEqual(len(self.errors), 1)
        self.assertIn('Area manuale conservata', self.dock.lblOperationalStatus.text())
        self.assertIsNone(self.c.current_environment_result)

    def test_manual_buffer_local_mode_never_downloads_tinitaly(self):
        with patch.object(self.dock.cmbDemMode, 'currentData', return_value='local'), \
             patch.object(self.c, '_fetch_tinitaly') as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            self.assertTrue(self.c._analyze_manual_boundary(self.feature, metric_buffer(100), 100))
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNotNone(self.c.current_environment_result)

    def test_fitoclimate_information_wraps_without_clipping(self):
        self.dock.configurationSection.setExpanded(True)
        self.dock.setFloating(True)
        self.dock.show()
        for width in (420,520):
            self.dock.resize(width,900)
            APP.processEvents();APP.processEvents()
            label=self.dock.lblFitoclimateInfo
            self.assertGreaterEqual(label.height(),label.heightForWidth(label.width()))
            self.assertEqual(self.dock.widget().horizontalScrollBar().maximum(),0)

    def test_area_sources_are_together_and_local_fields_remain_available(self):
        from qgis.PyQt.QtWidgets import QGroupBox
        self.assertFalse(hasattr(self.dock, 'cmbVegetationBeltField'))
        self.assertTrue(self.dock.fitoclimateBox.isAncestorOf(self.dock.cmbFitoclimateLayer))
        for widget in (self.dock.cmbDemMode, self.dock.chkUseOsmTrails,
                       self.dock.cmbFitoclimateMode, self.dock.btnDownloadFitoclimateArea):
            self.assertTrue(self.dock.onlineAreaBox.isAncestorOf(widget))
        self.assertTrue(self.dock.localInputsSection.content.isHidden())
        self.dock.localInputsSection.header.click()
        self.assertFalse(self.dock.localInputsSection.content.isHidden())
        boxes=[box for box in self.dock.findChildren(QGroupBox) if 'fitoclimatica' in box.title().lower()]
        self.assertEqual(len(boxes),1)
        self.assertEqual(self.dock.cmbFitoclimateMode.itemText(self.dock.cmbFitoclimateMode.findData('off')),
                         'Layer locali già caricati')

    def prepare_online_area_fixture(self, trail_error=None):
        from regression_fitoclimate import collection
        from regression_online_area import download_geolithology_fixture
        from geolichen.services.fitoclimate_service import FitoclimateService
        from geolichen.services.geolithology_service import GeolithologyService
        from urllib.parse import parse_qs,urlparse
        settings=QSettings()
        saved={key:settings.value('geolichen/'+key,None) for key in ('dem_mode','fitoclimate_mode')}
        def restore():
            for key,value in saved.items():
                if value is None:settings.remove('geolichen/'+key)
                else:settings.setValue('geolichen/'+key,value)
        self.addCleanup(QgsProject.instance().clear)
        self.addCleanup(restore)
        self.manual_dem_fixture()
        def download(url,path,cancelled):
            query=parse_qs(urlparse(url).query)
            if query.get('resultType')==['hits']:
                path.write_text('<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" numberOfFeatures="1"/>')
            else:path.write_text(collection(list(map(float,query['bbox'][0].split(',')))))
        self.c.fitoclimate_service=FitoclimateService(Path(TEMP)/self._testMethodName/'climate',download)
        self.c.geolithology_service = GeolithologyService(download_geolithology_fixture,
            cache_dir=Path(TEMP)/self._testMethodName/'geolithology')
        self.c._online_area_crs=QgsCoordinateReferenceSystem('EPSG:4326')
        self.c._online_area_selected(metric_buffer(600))
        payload={'elements':[{'type':'way','id':123,'tags':{'highway':'path'},'geometry':[
            {'lon':10.199,'lat':46.05},{'lon':10.201,'lat':46.05}]}]}
        # Isolate each AOI test's trail cache key without contacting a server.
        self.c.osm_trail_service.endpoint='https://fixture.invalid/'+self._testMethodName
        self.c.osm_trail_service.endpoints=(self.c.osm_trail_service.endpoint,)
        with patch.object(self.c.osm_trail_service,'_download',return_value=(
                None if trail_error else payload,trail_error,self.c.osm_trail_service.endpoint)):
            self.c._download_online_area()

    def test_explicit_area_download_populates_temporary_layers_and_corresponding_fields(self):
        local = QgsVectorLayer('Polygon?crs=EPSG:4326&field=d_macrocli:string&field=d_macrocl1:string'
                               '&field=d_macrocl2:string', 'Carta fitoclimatica locale', 'memory')
        QgsProject.instance().addMapLayer(local)
        self.dock.cmbFitoclimateLayer.setCurrentIndex(self.dock.cmbFitoclimateLayer.findData(local.id()))
        with patch.object(self.c, '_fetch_tinitaly', side_effect=AssertionError('DEM requested during area preparation')):
            self.prepare_online_area_fixture()
        self.assertFalse(self.errors,self.errors)
        service=self.c.area_data_service
        self.assertIsNone(service.layer('dem'))
        self.assertNotIn('dem', self.dock.onlineLayerStatus)
        trails=service.require('trails',metric_buffer(80))
        climate=service.require('fitoclimate',metric_buffer(80))
        lithology = service.require('geology', metric_buffer(80))
        self.assertEqual(trails.providerType(),'memory')
        self.assertEqual(climate.providerType(),'memory')
        self.assertTrue(self.dock.chkUseOsmTrails.isChecked())
        self.assertFalse(hasattr(self.dock, 'lstAccessibilityLayers'))
        self.assertEqual(self.dock.cmbFitoclimateMode.currentData(), 'automatic')
        self.assertIn('d_macrocl1', climate.fields().names())
        self.assertEqual(self.dock.cmbFitoclimateLayer.currentData(), local.id())
        self.bind_geometry(metric_buffer(80))
        self.assertTrue(self.c._ensure_fitoclimate(self.c.search_extent))
        self.assertIs(self.c._fitoclimate_layer, local)
        self.assertEqual(self.dock.onlineLayerStatus['fitoclimate'].text(), 'Pronto')
        self.assertEqual(self.dock.onlineLayerStatus['trails'].text(), 'Pronto')
        self.assertEqual(self.dock.onlineLayerStatus['geology'].text(), 'Pronto')
        self.assertEqual(self.c._environment_input('geology'), (lithology, 'descrizione'))
        env = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), geology_layer=lithology, geology_field='descrizione')
        self.assertEqual(env['rock_type'], 'siliceo')
        self.assertEqual(env['rock_raw'], 'Graniti e granodioriti')
        self.assertEqual(env['geology_source'], lithology.name())
        self.assertEqual(env['geology_field'], 'descrizione')
        self.assertIn('MASE', env['geology_attribution'])
        local_geology = QgsVectorLayer('MultiPolygon?crs=EPSG:4326&field=LITOLOGIA:string',
                                       'Geologia locale', 'memory')
        QgsProject.instance().addMapLayer(local_geology)
        self.dock.cmbGeologyLayer.setCurrentIndex(self.dock.cmbGeologyLayer.findData(local_geology.id()))
        self.assertIs(self.c._environment_input('geology')[0], local_geology)
        self.assertIn('priorità al layer locale', self.dock.onlineLayerStatus['geology'].text())
        self.dock.cmbGeologyLayer.setCurrentIndex(0)
        self.c.search_extent = metric_buffer(900)
        self.assertEqual(self.c._environment_input('geology'), (None, None))
        self.assertIn('Il buffer esce dall’area di interesse', self.c._geology_analysis_notice(None, None, {}))

    def test_area_download_button_reflects_area_and_selection(self):
        QgsProject.instance().removeEntry('GeoLichen', 'online_area_wkt')
        self.addCleanup(QgsProject.instance().removeEntry, 'GeoLichen', 'online_area_wkt')
        self.c._update_online_area_info()
        self.assertFalse(self.dock.btnDownloadOnlineArea.isEnabled())
        self.c.area_data_service.set_area(metric_buffer(600), QgsCoordinateReferenceSystem('EPSG:4326'))
        self.c._update_online_area_info()
        self.assertTrue(self.dock.btnDownloadOnlineArea.isEnabled())
        for checkbox in self.dock.onlineAreaDownloads.values():
            checkbox.setChecked(False)
        self.assertFalse(self.dock.btnDownloadOnlineArea.isEnabled())
        self.dock.chkAreaTrails.setChecked(True)
        self.assertTrue(self.dock.btnDownloadOnlineArea.isEnabled())
        self.assertEqual(self.dock.onlineLayerStatus['trails'].text(), 'Da scaricare')

    def test_accessibility_download_toggle_skips_dresel_and_reuses_ready_trails(self):
        settings = QSettings()
        key = 'geolichen/download_dresel_trails'
        self.addCleanup(settings.setValue, key, settings.value(key, True, type=bool))
        self.assertTrue(self.dock.onlineAreaBox.isAncestorOf(self.dock.chkAreaTrails))
        self.dock.chkAreaTrails.setChecked(False)
        self.assertFalse(self.dock.chkAreaTrails.isChecked())
        self.assertFalse(settings.value(key, type=bool))
        with patch.object(self.c.osm_trail_service, 'fetch') as fetch:
            self.prepare_online_area_fixture()
        fetch.assert_not_called()
        self.assertIsNone(self.c.area_data_service.layer('trails'))
        self.assertIsNone(self.c.area_data_service.layer('dem'))
        self.assertIsNotNone(self.c.area_data_service.layer('fitoclimate'))
        self.assertEqual(self.dock.onlineLayerStatus['trails'].text(), 'Download disattivato')

        self.dock.chkAreaTrails.setChecked(True)
        self.assertTrue(self.dock.chkAreaTrails.isChecked())
        self.prepare_online_area_fixture()
        trails = self.c.area_data_service.layer('trails')
        self.assertIsNotNone(trails)
        self.dock.chkAreaFitoclimate.setChecked(False)
        with patch.object(self.c.osm_trail_service, 'fetch') as fetch:
            self.dock.btnDownloadOnlineArea.click()
        fetch.assert_not_called()
        self.dock.chkAreaTrails.setChecked(False)
        self.assertTrue(self.dock.chkUseOsmTrails.isChecked())
        self.assertIs(self.c._area_trails_for_analysis(metric_buffer(80)).layer, trails)
        self.assertFalse(self.errors, self.errors)

    def test_prepared_area_analysis_never_calls_download_clients_for_new_buffers(self):
        self.prepare_online_area_fixture()
        self.automatic_analysis(80)
        with patch.object(self.c.tinitaly_dem_service,'fetch',side_effect=AssertionError('unexpected DEM download')), \
             patch.object(self.c.fitoclimate_service,'fetch',side_effect=AssertionError('unexpected fitoclimate download')), \
             patch.object(self.c.geolithology_service,'fetch',side_effect=AssertionError('unexpected geology download')), \
             patch.object(self.c.osm_trail_service,'fetch',side_effect=AssertionError('unexpected trail download')):
            result=self.c.find_habitat_suitability_point()
        self.assertFalse(self.errors,self.errors)
        self.assertIsNotNone(result)
        climate = self.c.area_data_service.layer('fitoclimate')
        self.assertIs(self.c._fitoclimate_layer, climate)
        self.assertEqual([layer for layer in QgsProject.instance().mapLayers().values()
                          if layer.customProperty('geolichen/fitoclimate', False)], [climate])
        self.assertIn('fitoclima',result['layer'].fields().names())
        self.assertTrue(any(row['env'].get('fitoclimate_label') == 'Temperato · criorotemperato'
                            for row in result['features']))
        geology = self.c.area_data_service.layer('geology')
        self.assertEqual(result['best_env']['geology_source'], geology.name())
        self.assertEqual(result['best_env']['geology_field'], 'descrizione')
        self.assertIn('campo descrizione', self.dock.lblHabitatSuitability.text())

    def test_prepared_mase_maps_reopen_from_disk_with_network_disabled(self):
        self.prepare_online_area_fixture()
        project = QgsProject.instance()
        for role in ('fitoclimate', 'geology'):
            project.removeMapLayer(self.c.area_data_service.layer(role).id())
        self.dock.chkAreaTrails.setChecked(False)
        self.dock.chkMaseOffline.setChecked(True)
        self.assertTrue(project.readBoolEntry('GeoLichen','mase_offline',False)[0])
        self.c._load_fitoclimate_settings()
        self.assertTrue(self.dock.chkMaseOffline.isChecked())
        with patch.object(self.c.fitoclimate_service, 'downloader',
                          side_effect=AssertionError('Fitoclimate contacted the WFS')), \
             patch.object(self.c.geolithology_service, 'downloader',
                          side_effect=AssertionError('Geolithology contacted the WFS')):
            self.dock.btnDownloadOnlineArea.click()
        self.assertFalse(self.c._online_area_download_errors)
        self.assertTrue(self.c.area_data_service.require('geology', metric_buffer(80))
                        .customProperty('geolichen/from_archive'))
        self.assertIsNotNone(self.c.area_data_service.require('fitoclimate', metric_buffer(80)))

    def test_prepared_area_keeps_archived_trail_warning_visible(self):
        self.c.area_data_service.set_area(metric_buffer(600),QgsCoordinateReferenceSystem('EPSG:4326'))
        layer=QgsVectorLayer('LineString?crs=EPSG:4326','Archived area trails','memory')
        layer.setCustomProperty('geolichen/osm_archive_warning','Archivio non aggiornato: fixture')
        self.c.area_data_service.publish('trails',layer)
        result=self.c._area_trails_for_analysis(metric_buffer(80))
        self.assertIn('Archivio non aggiornato',result.warning)

    def test_environment_archive_activates_and_reuses_all_three_sources(self):
        from qgis.core import QgsVectorFileWriter

        project = QgsProject.instance()
        path = str(Path(TEMP) / 'environment archive.gpkg')
        self.addCleanup(project.clear)
        fields = {
            'fitoclima': ('d_macrocli:string&field=d_macrocl1:string&field=d_macrocl2:string',
                          ['macroclima temperato', 'oromediterraneo', 'orotemperato']),
            'geologia': ('LITOLOGIA:string', ['granito']),
            'suoli': ('PH_1M:double', [4.7]),
        }
        for index, (table, (schema, values)) in enumerate(fields.items()):
            layer = QgsVectorLayer('Polygon?crs=EPSG:4326&field=' + schema, table, 'memory')
            feature = QgsFeature(layer.fields())
            feature.setGeometry(metric_buffer(200))
            feature.setAttributes(values)
            self.assertTrue(layer.dataProvider().addFeatures([feature])[0])
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = 'GPKG'
            options.layerName = table
            if index:
                options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
            result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, project.transformContext(), options)
            self.assertEqual(result[0], QgsVectorFileWriter.WriterError.NoError, result)
        self.bind_geometry(metric_buffer(80))
        with patch.object(self.c.fitoclimate_service, 'fetch') as fetch:
            self.c._open_environment_archive(path)
            archive_layer_id = self.c._fitoclimate_layer.id()
            self.c._load_fitoclimate_settings()
            self.assertTrue(self.c._ensure_fitoclimate(self.c.search_extent))
            self.c._open_environment_archive(path)
        fetch.assert_not_called()
        self.assertEqual(self.c._fitoclimate_layer.id(), archive_layer_id)
        self.assertEqual(self.dock.cmbFitoclimateMode.currentData(), 'archive')
        self.assertFalse(self.dock.chkAreaFitoclimate.isEnabled())
        self.assertEqual(self.dock.onlineLayerStatus['fitoclimate'].text(), 'Archivio locale')
        geology, lithology_field = self.c._environment_input('geology')
        soil, ph_field = self.c._environment_input('soil')
        self.assertEqual(lithology_field, 'LITOLOGIA')
        self.assertEqual(ph_field, 'PH_1M')
        env = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), fitoclimate_layer=self.c._fitoclimate_layer,
            geology_layer=geology, geology_field=lithology_field, soil_layer=soil, soil_field=ph_field)
        self.assertEqual(env['fitoclimate_label'], 'Temperato · orotemperato')
        self.assertEqual(env['rock_type'], 'siliceo')
        self.assertAlmostEqual(env['soil_ph_num'], 4.7)
        local = QgsVectorLayer('Polygon?crs=EPSG:4326&field=LITOLOGIA:string', 'Geologia locale', 'memory')
        project.addMapLayer(local)
        self.dock.cmbGeologyLayer.setCurrentIndex(self.dock.cmbGeologyLayer.findData(local.id()))
        self.c._open_environment_archive(path)
        self.assertIs(self.c._environment_input('geology')[0], local)
        self.assertIs(self.c._environment_input('soil')[0], soil)

    def test_national_archive_button_downloads_and_binds_both_layers_once(self):
        from urllib.parse import parse_qs, urlsplit
        from geolichen.controllers import plugin_controller
        from geolichen.services.national_archive_service import NationalArchiveService

        project = QgsProject.instance()
        self.addCleanup(project.clear)
        area = metric_buffer(120)
        path = Path(TEMP) / 'national test' / 'carte nazionali.gpkg'

        def download(url, output, cancelled, **kwargs):
            query = parse_qs(urlsplit(url).query)
            if 'returnCountOnly' in query:
                result = {'count': 3}
            elif 'returnIdsOnly' in query:
                result = {'objectIds': [7, 7, 9], 'objectIdFieldName': NationalArchiveService.OID}
            else:
                ids = [7, 7] if query['where'][0].endswith('<= 7') else [9]
                result = {'type': 'FeatureCollection', 'features': [{
                    'type': 'Feature', 'geometry': json.loads(area.asJson()),
                    'properties': {NationalArchiveService.OID: identifier, 'litologia': 'calcari'},
                } for identifier in ids]}
            output.write_text(json.dumps(result), encoding='utf-8')

        downloader = unittest.mock.Mock(side_effect=download)
        archive = NationalArchiveService(path, downloader=downloader)
        self.assertFalse(path.exists())
        with patch.object(plugin_controller, 'NationalArchiveService', return_value=archive) as factory, \
             patch.object(NationalArchiveService, 'BATCH', 2):
            factory.ATTRIBUTION = NationalArchiveService.ATTRIBUTION
            self.dock.btnOpenNationalArchive.click()
            self.assertFalse(self.errors, self.errors)
            geology, field = self.c._environment_input('geology')
            self.assertEqual(field, 'descrizione')
            self.assertEqual(next(geology.getFeatures())[field], 'calcari')
            self.assertEqual(geology.featureCount(), 3)
            self.assertEqual(self.c._fitoclimate_layer.featureCount(), 5324)
            self.assertTrue(self.dock.chkMaseOffline.isChecked())
            project.removeEntry('GeoLichen', 'national_environment_archive')
            self.dock.btnOpenNationalArchive.click()
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(downloader.call_count, 4)
        self.assertIs(self.c._environment_input('geology')[0], geology)
        self.assertEqual(project.readEntry('GeoLichen', 'national_environment_archive')[0], str(path.resolve()))

    def test_dem_fetch_does_not_depend_on_the_fitoclimate_area(self):
        QgsProject.instance().removeEntry('GeoLichen','online_area_wkt')
        area=metric_buffer(80);crs=QgsCoordinateReferenceSystem('EPSG:4326')
        self.dock.cmbDemMode.setCurrentIndex(self.dock.cmbDemMode.findData('automatic'))
        with patch.object(self.c.tinitaly_dem_service,'fetch_official', return_value={'from_cache': True}) as dem, \
             patch.object(self.c.fitoclimate_service,'fetch') as climate:
            self.c._fetch_tinitaly(area,crs,.1)
            with self.assertRaisesRegex(ValueError,'Definisci prima'):self.c._fetch_fitoclimate(area,crs,.1)
        dem.assert_called_once()
        climate.assert_not_called()

    def test_failed_area_trail_download_does_not_invent_an_empty_ready_layer(self):
        self.prepare_online_area_fixture(trail_error='Dresel timeout fixture')
        self.assertIsNone(self.c.area_data_service.layer('dem'))
        self.assertIsNotNone(self.c.area_data_service.layer('fitoclimate'))
        self.assertIsNone(self.c.area_data_service.layer('trails'))
        self.assertIn('Dresel timeout fixture',self.dock.lblOperationalStatus.text())
        self.assertEqual(self.dock.onlineLayerStatus['trails'].text(), 'Non riuscito')
        self.assertIn('Dresel timeout fixture', self.dock.onlineLayerStatus['trails'].toolTip())
        self.assertTrue(self.dock.btnPrintDownloadError.isEnabled())
        from qgis.PyQt.QtWidgets import QPlainTextEdit
        def verify_report(dialog):
            report = dialog.findChild(QPlainTextEdit).toPlainText()
            self.assertIn('Sentieri OSM', report)
            self.assertIn('Dresel timeout fixture', report)
        with patch.object(QDialog, 'exec', new=verify_report):
            self.c._print_download_errors()
        self.automatic_analysis(80)
        self.dock.chkUseOsmTrails.setChecked(True)
        with patch.object(self.c.osm_trail_service, 'fetch') as fetch:
            result = self.c.find_habitat_suitability_point()
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertTrue(result['features'])
        self.assertIn('Scarica prima i sentieri OSM', result['osm_trails_notice'])
        self.assertTrue(all(row['env']['trail_dist_m'] is None for row in result['features']))

    def test_automatic_locality_archives_dem_when_buffer_is_created(self):
        QgsProject.instance().removeEntry('GeoLichen', 'online_area_wkt')
        service, downloads = self.manual_dem_fixture()
        self.dock.cmbDemMode.setCurrentIndex(self.dock.cmbDemMode.findData('automatic'))
        boundary = self.automatic_analysis(80)
        self.assertTrue(downloads)
        self.assertIsNone(self.c.area_data_service.layer('dem'))
        raster = self.c._tinitaly_layer
        path = Path(raster.source())
        self.assertEqual(path.parent, service.cache_dir.resolve())
        self.assertTrue(raster.isValid())
        count = len(downloads)
        self.assertTrue(self.c._ensure_tinitaly_dem(boundary))
        self.assertEqual(len(downloads), count)
        self.assertIs(self.c._tinitaly_layer, raster)
        QgsProject.instance().clear()
        self.assertTrue(path.is_file())

    def test_cache_button_cancel_does_not_remove_any_file(self):
        path=Path(TEMP)/'geolichen/photon_cache'/('d'*64+'.json')
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'cached response')
        with patch('geolichen.controllers.plugin_controller.CacheCleanupDialog.exec',return_value=QDialog.DialogCode.Rejected):
            self.dock.btnClearDownloadCache.click()
        self.assertTrue(path.exists())
        self.assertTrue(self.dock.btnClearDownloadCache.isEnabled())

    def test_cache_default_clears_responses_but_keeps_saved_data_and_analysis(self):
        from geolichen.services.cache_cleanup_service import CacheCleanupService
        response=Path(TEMP)/'geolichen/photon_cache'/('e'*64+'.json')
        response.parent.mkdir(parents=True,exist_ok=True);response.write_bytes(b'cached response')
        dem=Path(TEMP)/'geolichen/tinitaly_dem'/('e'*64+'.tif')
        dem.parent.mkdir(parents=True,exist_ok=True);dem.write_bytes(b'not loaded automatic fixture')
        archive=Path(TEMP)/'geolichen/confirmed_localities.json';archive.write_bytes(b'user-confirmed anchors')
        result={'selection':{'selected_rank':1}}
        self.c.current_suitability_result=result
        def accepted(dialog):
            self.assertFalse(dialog.includeDatasets.isChecked())
            return QDialog.DialogCode.Accepted
        with patch('geolichen.controllers.plugin_controller.CacheCleanupDialog.exec',new=accepted), \
             patch.object(self.c.geocoding_service.client,'search') as search:
            self.dock.btnClearDownloadCache.click()
        search.assert_not_called()
        self.assertFalse(response.exists());self.assertTrue(dem.exists());self.assertTrue(archive.exists())
        self.assertIs(self.c.current_suitability_result,result)
        self.assertFalse(self.records.isEditable())
        self.assertIn('Cache svuotata',self.dock.lblOperationalStatus.text())

    def test_cache_optional_datasets_keep_loaded_raster_manual_area_and_backoff(self):
        import shutil
        from geolichen.services import overpass_transport
        original=self.add_dem('cache-protected-source',1234)
        folder=Path(TEMP)/'geolichen/tinitaly_dem';folder.mkdir(parents=True,exist_ok=True)
        loaded=folder/('f'*64+'.tif');shutil.copyfile(original.source(),loaded)
        metadata=folder/('f'*64+'.json');metadata.write_bytes(b'coverage')
        layer=QgsRasterLayer(str(loaded),'Protected downloaded raster')
        self.assertTrue(layer.isValid());QgsProject.instance().addMapLayer(layer)
        manual=folder/('c'*64+'.tif');manual.write_bytes(b'user-saved manual area')
        QgsProject.instance().writeEntry('GeoLichen','manual_dem_path',str(manual))
        unused=folder/('b'*64+'.tif');unused.write_bytes(b'unused automatic data')
        backoff=copy.deepcopy(overpass_transport._busy_backoff)
        def accepted(dialog):
            dialog.includeDatasets.setChecked(True)
            return QDialog.DialogCode.Accepted
        with patch('geolichen.controllers.plugin_controller.CacheCleanupDialog.exec',new=accepted):
            self.dock.btnClearDownloadCache.click()
        self.assertTrue(loaded.exists());self.assertTrue(metadata.exists());self.assertTrue(manual.exists())
        self.assertFalse(unused.exists());self.assertTrue(layer.isValid())
        self.assertEqual(overpass_transport._busy_backoff,backoff)
        self.assertIs(QgsProject.instance().mapLayer(layer.id()),layer)
        self.assertAlmostEqual(self.c._sample_dem_layer_at_point(layer,QgsPointXY(10.2,46.05),QgsCoordinateReferenceSystem('EPSG:4326')),1234)

    def test_cache_protection_includes_vrt_source_raster(self):
        import shutil
        original=self.add_dem('vrt-source',1234)
        folder=Path(TEMP)/'geolichen/tinitaly_dem';folder.mkdir(parents=True,exist_ok=True)
        source=folder/('a'*64+'.tif');shutil.copyfile(original.source(),source)
        vrt=Path(TEMP)/'indirect-protected.vrt'
        dataset=gdal.BuildVRT(str(vrt),[str(source)]);dataset=None
        layer=QgsRasterLayer(str(vrt),'Indirect cached source')
        self.assertTrue(layer.isValid());QgsProject.instance().addMapLayer(layer)
        self.assertIn(str(source.resolve()),self.c._cache_protected_paths())

    def test_cache_cleanup_is_blocked_during_download(self):
        self.c._dem_download_busy=True
        try:
            with patch('geolichen.controllers.plugin_controller.CacheCleanupDialog.exec') as dialog:
                self.dock.btnClearDownloadCache.click()
            dialog.assert_not_called()
            self.assertEqual(len(self.errors),1)
        finally:
            self.c._dem_download_busy=False

    def test_cache_cleanup_cancelled_by_plugin_unload_removes_nothing(self):
        path=Path(TEMP)/'geolichen/photon_cache'/('d'*64+'.json')
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'cached response')
        def closed(dialog):
            self.c.cleanup()
            return QDialog.DialogCode.Accepted
        with patch('geolichen.controllers.plugin_controller.CacheCleanupDialog.exec',new=closed):
            self.c._open_cache_cleanup()
        self.assertTrue(path.exists())

    def test_cache_dataset_opt_in_is_off_by_default(self):
        from geolichen.gui.cache_cleanup_dialog import CacheCleanupDialog
        from geolichen.services.cache_cleanup_service import CacheCleanupService
        path=Path(TEMP)/'cache-dialog-fixture'
        target=path/'geolichen/fitoclimate'/('a'*64+'.geojson')
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b'fixture')
        service=CacheCleanupService(path)
        dialog=CacheCleanupDialog(service.scan())
        self.assertFalse(dialog.includeDatasets.isChecked())
        self.assertEqual(dialog.selected_entries(),[])
        self.assertFalse(dialog.clearButton.isEnabled())
        dialog.includeDatasets.setChecked(True)
        self.assertEqual(len(dialog.selected_entries()),1)
        self.assertTrue(dialog.clearButton.isEnabled())
        dialog.reject();dialog.deleteLater()
        self.assertTrue(target.exists())

    def test_prepared_fitoclimate_covers_manual_buffer_without_downloading_again(self):
        self.prepare_online_area_fixture()
        geometry = metric_buffer(200)
        layer = self.c.area_data_service.layer('fitoclimate')
        with patch.object(self.c, '_fetch_fitoclimate') as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile', return_value=copy.deepcopy(PROFILE)):
            self.assertTrue(self.c._analyze_manual_boundary(self.feature, geometry, 200))
            self.assertTrue(self.c._ensure_fitoclimate(geometry))
        fetch.assert_not_called()
        self.assertFalse(self.errors, self.errors)
        self.assertIs(self.c._fitoclimate_layer, layer)
        self.assertIn('d_macrocl1', layer.fields().names())
        self.assertFalse(QgsProject.instance().layerTreeRoot().findLayer(layer.id()).itemVisibilityChecked())
        self.assertTrue(geometry.equals(self.c.search_extent))
        self.assertFalse(self.records.isEditable())

    def test_missing_prepared_fitoclimate_stops_manual_corridor_without_retry(self):
        self.c.manual_line_feature = self.feature
        self.c.manual_line_vertices = [QgsPointXY(10.2,46.05), QgsPointXY(10.205,46.052)]
        self.dock.txtManualLineOffset.setText('100')
        with patch.object(self.dock.cmbFitoclimateMode, 'currentData', return_value='automatic'), \
             patch.object(self.c.area_data_service, 'require', side_effect=ValueError('Scarica prima la carta fitoclimatica')) as require, \
             patch.object(self.c, '_fetch_fitoclimate') as fetch, \
             patch.object(self.c.italic_service, 'fetch_profile') as profile, \
             patch.object(self.c, 'find_habitat_suitability_point') as find:
            self.c._finish_manual_line_capture()
        require.assert_called_once_with('fitoclimate', self.c.search_extent)
        fetch.assert_not_called();profile.assert_not_called();find.assert_not_called()
        self.assertEqual(len(self.errors),1)
        self.assertIsNone(self.c._fitoclimate_layer)
        self.assertTrue(self.c.search_extent.equals(self.c.manual_search_extent))
        self.assertIn('carta fitoclimatica non pronta',self.dock.lblOperationalStatus.text())

    def test_fitoclimate_changed_record_cannot_use_prepared_layer(self):
        self.bind_geometry(metric_buffer(200))
        climate = QgsVectorLayer('Polygon?crs=EPSG:4326&field=d_macrocl1:string', 'Fitoclima', 'memory')
        def changed(*args):
            self.c._analysis_record_key = ('other-source',99)
            return climate
        with patch.object(self.dock.cmbFitoclimateMode, 'currentData', return_value='automatic'), \
             patch.object(self.c.area_data_service, 'require', side_effect=changed):
            self.assertFalse(self.c._ensure_fitoclimate(self.c.search_extent))
        self.assertIsNone(self.c._fitoclimate_layer)
        self.assertEqual(len(self.errors),1)
        self.assertIn('Record o area cambiati',self.errors[0])

    def test_fitoclimate_manual_missing_file_never_falls_back_to_download(self):
        self.bind_geometry(metric_buffer(200))
        QgsProject.instance().writeEntry('GeoLichen','manual_fitoclimate_path','/private/absent-climate.geojson')
        with patch.object(self.dock.cmbFitoclimateMode,'currentData',return_value='manual'), \
             patch.object(self.c,'_fetch_fitoclimate') as fetch:
            self.assertFalse(self.c._ensure_fitoclimate(self.c.search_extent))
        fetch.assert_not_called()
        self.assertEqual(len(self.errors),1)

    def test_fitoclimate_manual_geopackage_supplies_belt_offline(self):
        from qgis.core import QgsVectorFileWriter
        from qgis.PyQt.QtWidgets import QFileDialog

        project = QgsProject.instance()
        self.addCleanup(project.removeEntry, 'GeoLichen', 'fitoclimate_mode')
        self.addCleanup(project.removeEntry, 'GeoLichen', 'manual_fitoclimate_path')
        path = str(Path(TEMP) / 'fitoclimate-offline.gpkg')
        layer = QgsVectorLayer('Polygon?crs=EPSG:4326&field=d_macrocli:string&field=d_macrocl1:string'
                               '&field=d_macrocl2:string', 'Carta fitoclimatica', 'memory')
        feature = QgsFeature(layer.fields())
        feature.setGeometry(metric_buffer(400))
        feature.setAttributes(['macroclima temperato', 'oromediterraneo', 'orotemperato'])
        self.assertTrue(layer.dataProvider().addFeatures([feature])[0])
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, project.transformContext(), options)
        self.assertEqual(result[0], QgsVectorFileWriter.WriterError.NoError, result)

        self.bind_geometry(metric_buffer(100))
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(path, '')), \
             patch.object(self.dock.cmbFitoclimateMode, 'currentData', return_value='manual'), \
             patch.object(self.c.fitoclimate_service, 'fetch', side_effect=AssertionError('unexpected network')):
            self.c._choose_existing_fitoclimate_area()
            self.assertTrue(self.c._ensure_fitoclimate(self.c.search_extent))
        self.assertFalse(self.errors, self.errors)
        environment = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), fitoclimate_layer=self.c._fitoclimate_layer)
        self.assertEqual(environment['vegetation_belt'], 'orotemperato')
        self.assertEqual(environment['fitoclimate_field'], 'd_macrocl2')

    def test_fitoclimate_area_capture_cancel_does_not_change_search_geometry(self):
        from qgis.gui import QgsMapToolPan
        self.bind_geometry(metric_buffer(200))
        previous = QgsMapToolPan(self.iface.canvas)
        self.iface.canvas.setMapTool(previous)
        geometry = QgsGeometry(self.c.search_extent)
        self.c._start_fitoclimate_area_capture()
        tool = self.c._fitoclimate_area_tool
        self.assertIs(self.iface.canvas.mapTool(),tool)
        tool.cancelled.emit()
        self.assertIsNone(self.c._fitoclimate_area_tool)
        self.assertIs(self.iface.canvas.mapTool(),previous)
        self.assertTrue(geometry.equals(self.c.search_extent))

    def test_fitoclimate_download_action_cancel_keeps_buffer_and_makes_no_request(self):
        from qgis.PyQt.QtWidgets import QMessageBox
        self.bind_geometry(metric_buffer(200))
        self.c._fitoclimate_area_crs=QgsCoordinateReferenceSystem('EPSG:4326')
        geometry=QgsGeometry(self.c.search_extent)
        with patch('geolichen.controllers.plugin_controller.QMessageBox.question',
                   return_value=QMessageBox.StandardButton.No), \
             patch.object(self.c,'_fetch_fitoclimate') as fetch:
            self.c._download_manual_fitoclimate_area(geometry)
        fetch.assert_not_called()
        self.assertTrue(geometry.equals(self.c.search_extent))

    def test_fitoclimate_project_mode_wins_over_global_or_previous_dock_state(self):
        settings=QSettings();key='geolichen/fitoclimate_mode'
        previous=settings.value(key,None)
        project_previous,project_existed=QgsProject.instance().readEntry('GeoLichen','fitoclimate_mode','')
        try:
            settings.setValue(key,'automatic')
            QgsProject.instance().writeEntry('GeoLichen','fitoclimate_mode','manual')
            self.c._load_fitoclimate_settings()
            self.assertEqual(self.dock.cmbFitoclimateMode.currentData(),'manual')
            self.assertFalse(self.dock.btnDownloadFitoclimateArea.isHidden())
            self.dock.restore_session_state({'cmbFitoclimateMode':('combo','Disattivata')})
            self.assertEqual(self.dock.cmbFitoclimateMode.currentData(),'manual')
        finally:
            if previous is None:settings.remove(key)
            else:settings.setValue(key,previous)
            if project_existed:QgsProject.instance().writeEntry('GeoLichen','fitoclimate_mode',project_previous)
            else:QgsProject.instance().removeEntry('GeoLichen','fitoclimate_mode')

    def test_fitoclimate_changed_geometry_cannot_use_prepared_layer(self):
        self.bind_geometry(metric_buffer(200))
        original=QgsGeometry(self.c.search_extent)
        climate = QgsVectorLayer('Polygon?crs=EPSG:4326&field=d_macrocl1:string', 'Fitoclima', 'memory')
        def changed(*args):
            self.c.search_extent=metric_buffer(400)
            return climate
        with patch.object(self.dock.cmbFitoclimateMode,'currentData',return_value='automatic'), \
             patch.object(self.c.area_data_service, 'require', side_effect=changed):
            self.assertFalse(self.c._ensure_fitoclimate(original))
        self.assertIsNone(self.c._fitoclimate_layer)
        self.assertEqual(len(self.errors),1)

    def test_dictionary_italian_english_and_soil_ph(self):
        from geolichen.services.lithology_classifier_service import LithologyClassifierService
        classifier = LithologyClassifierService()
        for text, expected in [('calcare', 'calcareo'), ('limestone', 'calcareo'),
                               ('granite', 'siliceo'), ('micascisto', 'siliceo'),
                               ('marble', 'calcareo'), ('quartzite', 'siliceo'),
                               ('acidic rocks', 'siliceo'), ('substrato basico', 'calcareo'),
                               ('limestone and sandstone', 'misto')]:
            self.assertEqual(classifier.classify(text), expected)
            self.assertEqual(self.c.habitat_suitability_service._normalize_rock_type(text), expected)
        self.assertEqual(self.c.soil_service.normalize_soil_ph('alkaline'), 'basic')
        self.assertEqual(self.c.soil_service.normalize_soil_ph('acidic'), 'acid')
        self.assertEqual(self.c.soil_service.normalize_soil_ph('neutral'), 'neutral')
        self.assertEqual(self.c.soil_service.parse_numeric_ph('pH 5,2'), 5.2)
        feature = QgsFeature()
        layer = QgsVectorLayer('Polygon?crs=EPSG:4326&field=PH_H2O:double', 'Soil fixture', 'memory')
        feature.setFields(layer.fields())
        feature.setAttributes([5.2])
        self.assertEqual(self.c.soil_service.extract_numeric_ph_from_feature(feature)[0], 5.2)

    def test_layer_fields_detected_in_english(self):
        geology = QgsVectorLayer('Polygon?crs=EPSG:4326&field=LITHOLOGY:string', 'Geology fixture', 'memory')
        soil = QgsVectorLayer('Polygon?crs=EPSG:4326&field=PH_H2O:double', 'Soil fixture', 'memory')
        QgsProject.instance().addMapLayers([geology, soil])
        self.dock.cmbGeologyLayer.setCurrentText(geology.name())
        self.dock.cmbSoilLayer.setCurrentText(soil.name())
        self.assertEqual(self.dock.cmbGeologyField.currentText(), 'LITHOLOGY')
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_H2O')
        for layer, value in ((geology, 'limestone'), (soil, 5.2)):
            feature = QgsFeature(layer.fields())
            feature.setAttributes([value])
            feature.setGeometry(metric_buffer(200))
            layer.dataProvider().addFeatures([feature])
            layer.updateExtents()
        environment = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), geology_layer=geology, geology_field='LITHOLOGY',
            soil_layer=soil, soil_field='PH_H2O',
        )
        self.assertEqual(environment['rock_type'], 'calcareo')
        self.assertEqual(environment['soil_ph_num'], 5.2)
        self.assertEqual(environment['soil_ph_class'], 'acid')
        self.c.geology_group_service.ensure_group_field(geology)
        self.assertEqual(next(geology.getFeatures())['GRUPPO_LITO'], 'calcareo')

    def add_environment_layer(self, name, columns, values):
        layer = QgsVectorLayer('Polygon?crs=EPSG:4326', name, 'memory')
        layer.dataProvider().addAttributes([QgsField(n, kind) for n, kind in columns])
        layer.updateFields()
        feature = QgsFeature(layer.fields()); feature.setAttributes(values)
        feature.setGeometry(metric_buffer(200))
        layer.dataProvider().addFeatures([feature]); layer.updateExtents()
        QgsProject.instance().addMapLayer(layer)
        return layer

    def test_ambiguous_ph_requires_confirmation_before_any_geocoding(self):
        layer = self.add_environment_layer('Soil methods', [('PH_H2O', FieldType.Double),
            ('PH_CaCl2', FieldType.Double)], [5.6, 4.8])
        self.dock.cmbSoilLayer.setCurrentText(layer.name())
        self.assertEqual(self.dock.cmbSoilField.currentText(), '')
        self.assertIn('Da confermare', self.dock.environmentFieldInfo['soil'].text())
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality') as lookup:
            self.c.analyze_selected_record()
        lookup.assert_not_called()
        self.assertIn('Suolo', self.errors[-1])
        self.dock.cmbSoilField.setCurrentText('PH_CaCl2')
        self.assertTrue(self.c._require_environment_fields())
        environment = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), soil_layer=layer, soil_field='PH_CaCl2')
        self.assertEqual(environment['soil_ph_num'], 4.8)
        self.assertEqual(environment['soil_ph_field'], 'PH_CaCl2')

    def test_manual_soil_description_does_not_borrow_another_ph_column(self):
        layer = self.add_environment_layer('Soil descriptions', [('SOIL_TYPE', FieldType.String),
            ('PH_H2O', FieldType.Double)], ['Unità 5: sabbia', 5.6])
        self.dock.cmbSoilLayer.setCurrentText(layer.name())
        self.dock.cmbSoilField.setCurrentText('SOIL_TYPE')
        environment = self.c.habitat_suitability_service._build_env_for_point(
            QgsPointXY(10.2, 46.05), soil_layer=layer, soil_field='SOIL_TYPE')
        self.assertIsNone(environment.get('soil_ph_num'))

    def test_forest_polygon_is_reported_as_cover_and_not_as_substrate(self):
        from geolichen.services.explainability_service import ExplainabilityService
        forest = self.add_environment_layer('Bosco', [('TIP_RL', FieldType.String)], ['Lariceto'])
        service = self.c.habitat_suitability_service
        env = service._build_env_for_point(QgsPointXY(10.2, 46.05), trees_layer=forest, trees_field='TIP_RL')
        self.assertIsNone(env['substrate'])
        self.assertIsNone(env['forest_dist_m'])
        self.assertEqual(ExplainabilityService()._diagnostic_items(env)[0], 'Copertura forestale (GIS): Lariceto')

    def test_manual_environment_mapping_survives_real_project_write_and_reload(self):
        layer = self.add_environment_layer('Project soil', [('PH_H2O', FieldType.Double),
            ('PH_CaCl2', FieldType.Double)], [5.6, 4.8])
        self.dock.cmbSoilLayer.setCurrentText(layer.name())
        self.dock.cmbSoilField.setCurrentText('PH_CaCl2')
        target = str(Path(TEMP) / 'environment-fields.qgs')
        self.assertTrue(QgsProject.instance().write(target))
        loaded = QgsProject()
        self.assertTrue(loaded.read(target))
        restored = loaded.mapLayer(layer.id())
        self.assertIsNotNone(restored)
        saved = json.loads(restored.customProperty('geolichen/environment_field/soil'))
        self.assertEqual(saved['field'], 'PH_CaCl2')
        self.assertEqual(saved['origin'], 'manual')
        self.assertEqual(loaded.readEntry('GeoLichen', 'environment_layer/soil', '')[0], layer.id())
        self.plugin.unload(); APP.processEvents()
        import geolichen
        self.plugin = geolichen.classFactory(self.iface); self.plugin.initGui(); self.plugin.run()
        self.c = self.plugin.controller; self.dock = self.plugin.dock
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_CaCl2')

    def test_project_mapping_has_priority_over_old_session_controls(self):
        first = self.add_environment_layer('Saved soil', [('PH_H2O', FieldType.Double)], [5.6])
        other = self.add_environment_layer('Old soil', [('PH', FieldType.Double)], [7.2])
        self.dock.cmbSoilLayer.setCurrentText(first.name())
        state = {'cmbSoilLayer': ('source', other.id()), 'cmbSoilField': ('combo', 'PH')}
        self.dock.restore_session_state(state)
        self.c.restore_environment_session_state(state)
        self.assertIs(self.c._selected_environment_layer('soil'), first)
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_H2O')

    def test_environment_mapping_restored_after_closing_and_reading_project(self):
        layer = self.add_environment_layer('Reopened soil', [('PH_H2O', FieldType.Double),
            ('PH_CaCl2', FieldType.Double)], [5.6, 4.8])
        layer_id = layer.id()
        self.dock.cmbSoilLayer.setCurrentText(layer.name())
        self.dock.cmbSoilField.setCurrentText('PH_CaCl2')
        target = str(Path(TEMP) / 'reopen-environment-fields.qgs')
        self.assertTrue(QgsProject.instance().write(target))
        self.plugin.unload(); APP.processEvents()
        QgsProject.instance().clear()
        self.assertTrue(QgsProject.instance().read(target))
        import geolichen
        self.plugin = geolichen.classFactory(self.iface); self.plugin.initGui(); self.plugin.run()
        self.c = self.plugin.controller; self.dock = self.plugin.dock
        self.assertEqual(self.c._selected_environment_layer('soil').id(), layer_id)
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_CaCl2')

    def test_same_named_environment_layers_and_fields_keep_separate_choices(self):
        first = self.add_environment_layer('Duplicate geology', [('DESCRIPTION', FieldType.String)], ['limestone'])
        second = self.add_environment_layer('Duplicate geology', [('DESCRIPTION', FieldType.String)], ['granite'])
        combo = self.dock.cmbGeologyLayer
        combo.setCurrentIndex(combo.findData(first.id()))
        self.dock.cmbGeologyField.setCurrentText('DESCRIPTION')
        combo.setCurrentIndex(combo.findData(second.id()))
        self.assertIs(self.c._selected_environment_layer('geology'), second)
        self.assertEqual(self.dock.cmbGeologyField.currentText(), '')
        combo.setCurrentIndex(combo.findData(first.id()))
        self.assertEqual(self.dock.cmbGeologyField.currentText(), 'DESCRIPTION')

    def test_deleted_manual_environment_field_is_not_silently_replaced(self):
        layer = self.add_environment_layer('Changed geology', [('LITHOLOGY', FieldType.String),
            ('MY_DESCRIPTION', FieldType.String)], ['granite', 'limestone'])
        self.dock.cmbGeologyLayer.setCurrentText(layer.name())
        self.dock.cmbGeologyField.setCurrentText('MY_DESCRIPTION')
        layer.dataProvider().deleteAttributes([layer.fields().indexOf('MY_DESCRIPTION')]); layer.updateFields()
        self.c._refresh_layers()
        self.assertEqual(self.dock.cmbGeologyField.currentText(), '')
        self.assertIn('Campo salvato assente', self.dock.environmentFieldInfo['geology'].text())
        self.assertFalse(self.c._require_environment_fields())

    def test_new_alternative_invalidates_automatic_but_not_manual_field_selection(self):
        layer = self.add_environment_layer('Evolving soil', [('PH_H2O', FieldType.Double)], [5.6])
        self.dock.cmbSoilLayer.setCurrentText(layer.name())
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_H2O')
        self.c.current_suitability_result = {'top_candidates': [{'rank': 1, 'score': 80}]}
        layer.dataProvider().addAttributes([QgsField('PH_CaCl2', FieldType.Double)]); layer.updateFields()
        self.c._refresh_layers()
        self.assertEqual(self.dock.cmbSoilField.currentText(), '')
        self.assertIsNone(self.c.current_suitability_result)
        self.dock.cmbSoilField.setCurrentText('PH_H2O')
        self.c._refresh_layers()
        self.assertEqual(self.dock.cmbSoilField.currentText(), 'PH_H2O')

    def test_confirmed_geology_field_wins_over_derived_group_and_pending_generation_is_safe(self):
        layer = self.add_environment_layer('Conflicting geology', [('GRUPPO_LITO', FieldType.String),
            ('DESCRIPTION', FieldType.String)], ['siliceo', 'limestone'])
        self.dock.cmbGeologyLayer.setCurrentText(layer.name())
        with patch.object(self.c.geology_group_service, 'ensure_group_field') as generation:
            self.c.create_group_lito()
        generation.assert_not_called()
        self.dock.cmbGeologyField.setCurrentText('DESCRIPTION')
        self.assertEqual(self.c.environment_overlay_service._resolve_geology_field(layer, 'DESCRIPTION'),
                         'DESCRIPTION')

    def candidate_fixture(self, group, profile=None, **layers):
        service = self.c.habitat_suitability_service
        result = service.find_best_point(
            metric_buffer(80), dict(profile or {}, substrate_group=group),
            _candidate_points=[QgsPointXY(10.2, 46.05)],
            _adaptive_refinement=False, create_layer=True, **layers,
        )
        return result, result['features'][0]['env']

    def test_real_scoring_pipeline_preserves_missing_evidence_and_exports_coverage(self):
        result, env = self.candidate_fixture('rock', {'habitat': ['aperto', 'alpino', 'rupicolo']})
        self.assertIsNone(env['ph_score'])
        self.assertIsNone(env['environmental_ph_score'])
        self.assertIsNone(env['environmental_tree_score'])
        self.assertIsNone(env['environmental_habitat_score'])
        self.assertEqual(env['environmental_available_weight'], 0.0)
        self.assertEqual(env['environmental_score'], 50.0)
        feature = next(result['layer'].getFeatures())
        self.assertEqual(feature['env_cov'], 0.0)
        self.assertEqual(feature['env_neut'], 50.0)
        self.assertEqual(feature['env_macro'], env['environmental_score'])
        self.assertAlmostEqual(feature['final_score'], env['final_score'])

    def test_real_numeric_soil_ph_only_scores_ground_records(self):
        soil = QgsVectorLayer('Polygon?crs=EPSG:4326&field=PH_H2O:double', 'Soil evidence', 'memory')
        feature = QgsFeature(soil.fields())
        feature.setAttributes([5.2])
        feature.setGeometry(metric_buffer(200))
        soil.dataProvider().addFeatures([feature])
        soil.updateExtents()
        QgsProject.instance().addMapLayer(soil)
        profile = {'ecology_raw': {'ph_of_the_substrata_min': 1, 'ph_of_the_substrata_max': 2}}
        for group in ('soil', 'rock', 'epiphyte', 'lignicolous'):
            with self.subTest(group=group):
                result, env = self.candidate_fixture(group, profile, soil_layer=soil, soil_field='PH_H2O')
                self.assertEqual(env['soil_ph_num'], 5.2)
                if group == 'soil':
                    self.assertEqual(env['environmental_ph_score'], 85.0)
                    self.assertEqual(env['environmental_sources']['ph'], 'soil_ph_numeric')
                else:
                    self.assertIsNone(env['environmental_ph_score'])

    def test_real_forest_habitat_evidence_reaches_candidate_score(self):
        trees = QgsVectorLayer('Polygon?crs=EPSG:4326&field=forest:string', 'Forest evidence', 'memory')
        feature = QgsFeature(trees.fields())
        feature.setAttributes(['querceto'])
        feature.setGeometry(metric_buffer(200))
        trees.dataProvider().addFeatures([feature])
        trees.updateExtents()
        QgsProject.instance().addMapLayer(trees)
        _, env = self.candidate_fixture('soil', {'habitat': ['bosco']},
                                        trees_layer=trees, trees_field='forest')
        self.assertEqual(env['environmental_habitat_score'], 100.0)
        self.assertGreater(env['environmental_score'], 50.0)
        self.assertEqual(env['constraints']['habitat'], ['bosco'])
        self.assertEqual(env['ecological_evidence']['habitat']['source'], 'candidate_habitat')

    def test_official_scoring_error_cannot_fall_back_to_legacy_ranking(self):
        with patch.object(self.c.habitat_suitability_service.scoring_model, 'apply_to_env',
                          side_effect=ValueError('Synthetic scoring failure')):
            with self.assertRaisesRegex(RuntimeError, 'score ufficiale'):
                self.candidate_fixture('rock')

    def test_real_candidate_pipeline_uses_policy_and_global_heatmap(self):
        self.automatic_analysis(80)
        self.dock.cmbSuitabilityView.setCurrentText('Entrambi')
        self.c.find_habitat_suitability_point()
        self.assertFalse(self.errors, self.errors)
        result = self.c.current_suitability_result
        self.assertIsNotNone(result)
        self.assertEqual(result['initial_grid_step_m'], 10)
        self.assertGreater(result['points_count'], 0)
        self.assertIsInstance(result['heatmap_layer'], QgsRasterLayer)
        self.assertEqual(float(result['heatmap_layer'].customProperty('geolichen/base_grid_step_m')), 10)
        self.assertTrue(self.c.search_extent.equals(result['search_extent']))

    def test_manual_ranking_uses_new_center_not_previous_geocoder(self):
        from geolichen.services.habitat_suitability_service import HabitatSuitabilityService
        self.automatic_analysis(80)
        center = QgsPointXY(10.25, 46.08)
        self.c.manual_search_center_wgs84 = center
        with patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
            self.c._analyze_manual_boundary(self.feature, metric_buffer(120, center), 120)
        original_find = HabitatSuitabilityService.find_best_point
        with patch.object(HabitatSuitabilityService, 'find_best_point', autospec=True, side_effect=original_find) as find, \
             patch.object(self.c.context_engine, 'infer_context', wraps=self.c.context_engine.infer_context) as context:
            self.c.find_habitat_suitability_point()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNone(context.call_args.kwargs['geocoding_result'])
        point = find.call_args_list[0].kwargs['context_point']
        self.assertAlmostEqual(point.x(), center.x())
        self.assertAlmostEqual(point.y(), center.y())
        self.assertEqual(find.call_args_list[0].kwargs['grid_step_m'], 10)

    def test_ecological_candidate_confirmation_still_writes_result(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        self.records.dataProvider().addAttributes([
            QgsField('uncertainty_m', FieldType.Double),
            QgsField('model_radius_m', FieldType.Double),
        ])
        self.records.updateFields()
        self.feature = self.records.getFeature(self.feature.id())
        self.automatic_analysis(80)
        self.c.find_habitat_suitability_point()
        self.assertFalse(self.errors, self.errors)
        selected = self.c.current_suitability_result['selected_candidate']
        shown_radius = []

        def accept_dialog(dialog):
            self.assertIs(dialog.target_layer, self.records)
            dialog.cmbXField.setCurrentText('longitude')
            dialog.cmbYField.setCurrentText('latitude')
            dialog.cmbDemField.setCurrentText('quota_dem')
            dialog.cmbUncertaintyField.setCurrentText('uncertainty_m')
            dialog.cmbModelRadiusField.setCurrentText('model_radius_m')
            shown_radius.append(dialog.values()['model_radius'])
            self.assertEqual(dialog.txtModelRadius.text(), f'{shown_radius[-1]:.1f} m')
            QTimer.singleShot(0, dialog.accept)

        with patch.object(ConfirmPointDialog, 'show', accept_dialog), \
             patch.object(self.c, '_prompt_candidate_use', return_value='use'):
            self.c._on_confirm_point_clicked(selected['point'], Qt.MouseButton.LeftButton)
        self.assertFalse(self.errors, self.errors)
        result = self.c._confirmed_results_layer()
        self.assertEqual(result.featureCount(), 1)
        row = next(result.getFeatures())
        self.assertNotEqual(row['gss'], NULL)
        self.assertGreater(row['rank'], 0)
        saved = next(self.records.getFeatures())
        self.assertAlmostEqual(saved['longitude'], selected['point'].x(), places=5)
        self.assertAlmostEqual(saved['latitude'], selected['point'].y(), places=5)
        self.assertGreater(shown_radius[0], 0)
        self.assertAlmostEqual(saved['model_radius_m'], shown_radius[0])
        self.assertAlmostEqual(row['model_r_m'], shown_radius[0])

    def test_heatmap_spacing_and_clipping_for_all_steps(self):
        service = self.c.habitat_suitability_service
        for step in (10, 30, 50, 100):
            with self.subTest(step=step):
                boundary = metric_buffer(step * 3)
                points = service._generate_grid_points(boundary, step)
                features = [{'point': point, 'score': 40 + i % 50, 'env': {}}
                            for i, point in enumerate(points)]
                raster = service._create_heatmap_layer(features, grid_step_m=step, search_extent=boundary)
                self.assertIsInstance(raster, QgsRasterLayer)
                self.assertEqual(float(raster.customProperty('geolichen/base_grid_step_m')), step)
                self.assertGreaterEqual(float(raster.customProperty('geolichen/support_radius_m')), step * 3)
                dataset = gdal.Open(raster.source())
                array = dataset.ReadAsArray()
                self.assertGreater(np.count_nonzero(array != -9999), 0)
                self.assertGreater(np.count_nonzero(array == -9999), 0)
                geometry = QgsGeometry(boundary)
                geometry.transform(QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'), raster.crs(), QgsProject.instance()))
                transform = dataset.GetGeoTransform()
                for row in range(array.shape[0]):
                    for col in range(array.shape[1]):
                        point = QgsPointXY(transform[0] + (col + 0.5) * transform[1],
                                           transform[3] + (row + 0.5) * transform[5])
                        inside = geometry.contains(QgsGeometry.fromPointXY(point))
                        self.assertEqual(bool(array[row, col] != -9999), inside)
                dataset = None

    def test_heatmap_zoom_only_changes_rendering(self):
        from qgis.PyQt.QtCore import QSize
        from qgis.PyQt.QtGui import QColor
        from qgis.core import QgsMapSettings, QgsMapRendererParallelJob, QgsRectangle
        self.automatic_analysis(80)
        self.dock.cmbSuitabilityView.setCurrentText('Entrambi')
        self.c.find_habitat_suitability_point()
        result = self.c.current_suitability_result
        # Uniform ecological fixtures can render identically with either filter.
        # Use a non-uniform display fixture alongside the real ranking result.
        service = self.c.habitat_suitability_service
        boundary = metric_buffer(120)
        points = service._generate_grid_points(boundary, 30)
        samples = [{'point': point, 'score': 5 + (index % 7) * 15, 'env': {}}
                   for index, point in enumerate(points)]
        with patch('tempfile.gettempdir', return_value=TEMP):
            raster = service._create_heatmap_layer(samples, grid_step_m=30, search_extent=boundary)
        path = Path(raster.source())
        before_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        before_rank = [(row['rank'], row['score'], row['point'].x(), row['point'].y())
                       for row in result['features']]
        def uncertainty_values():
            return {key: value for key, value in result['uncertainty'].items()
                    if isinstance(value, (str, int, float, bool, type(None)))}
        before_uncertainty = uncertainty_values()
        before_step = self.dock.txtSuitabilityGridStep.text()
        pixels = (raster.width(), raster.height(), raster.rasterUnitsPerPixelX())
        resampling = raster.resampleFilter()
        self.assertEqual(resampling.zoomedInResampler().type(), 'bilinear')
        self.assertEqual(resampling.zoomedOutResampler().type(), 'bilinear')

        def render(factor):
            settings = QgsMapSettings()
            settings.setLayers([raster])
            settings.setDestinationCrs(raster.crs())
            extent = QgsRectangle(raster.extent())
            extent.scale(factor)
            settings.setExtent(extent)
            settings.setOutputSize(QSize(320, 320))
            settings.setBackgroundColor(QColor(255, 255, 255, 0))
            job = QgsMapRendererParallelJob(settings)
            job.start()
            job.waitForFinished()
            self.assertFalse(job.errors())
            image = job.renderedImage()
            self.assertFalse(image.isNull())
            return image

        # Compare the exact same close-up with and without display smoothing.
        resampling.setZoomedInResampler(None)
        nearest = render(0.20)
        self.c.habitat_suitability_service.configure_heatmap_display(raster)
        with patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking, \
             patch.object(self.c.ecology_engine, 'compute_score') as scoring, \
             patch.object(self.c.habitat_suitability_service, '_create_heatmap_layer') as rebuilding:
            smooth = render(0.20)
            render(1.0)
            render(20.0)
            for factor in (0.2, 1.0, 20.0):
                extent = QgsRectangle(self.iface.canvas.extent())
                extent.scale(factor)
                self.iface.canvas.setExtent(extent)
                APP.processEvents()
            ranking.assert_not_called()
            scoring.assert_not_called()
            rebuilding.assert_not_called()
        self.assertNotEqual(nearest, smooth)
        self.assertEqual(before_hash, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(pixels, (raster.width(), raster.height(), raster.rasterUnitsPerPixelX()))
        self.assertEqual(before_step, self.dock.txtSuitabilityGridStep.text())
        self.assertEqual(before_rank, [(row['rank'], row['score'], row['point'].x(), row['point'].y())
                                      for row in result['features']])
        self.assertEqual(before_uncertainty, uncertainty_values())
        output = Path(TEMP) / 'previews'
        output.mkdir(exist_ok=True)
        nearest.save(str(output / 'heatmap-zoom-before.png'))
        smooth.save(str(output / 'heatmap-zoom-after.png'))

    def test_existing_heatmap_gets_display_filter_without_changing_dem(self):
        self.automatic_analysis(80)
        self.dock.cmbSuitabilityView.setCurrentText('Entrambi')
        self.c.find_habitat_suitability_point()
        raster = self.c.current_suitability_result['heatmap_layer']
        raster.resampleFilter().setZoomedInResampler(None)
        dem = self.add_dem('Untouched DEM', 1200)
        self.assertIsNone(dem.resampleFilter().zoomedInResampler())
        self.c._refresh_layers()
        self.assertEqual(raster.resampleFilter().zoomedInResampler().type(), 'bilinear')
        self.assertIsNone(dem.resampleFilter().zoomedInResampler())

    def add_dem(self, name, value):
        from geolichen.services._shared_geo_utils import local_metric_crs
        wgs = QgsCoordinateReferenceSystem('EPSG:4326')
        metric = local_metric_crs(QgsPointXY(10.2, 46.05))
        center = QgsGeometry.fromPointXY(QgsPointXY(10.2, 46.05))
        center.transform(QgsCoordinateTransform(wgs, metric, QgsProject.instance()))
        point = center.asPoint()
        path = Path(TEMP) / (name + '.tif')
        dataset = gdal.GetDriverByName('GTiff').Create(str(path), 100, 100, 1, gdal.GDT_Float32)
        dataset.SetGeoTransform((point.x() - 1000, 20, 0, point.y() + 1000, 0, -20))
        dataset.SetProjection(metric.toWkt())
        dataset.GetRasterBand(1).SetNoDataValue(-9999)
        dataset.GetRasterBand(1).Fill(value)
        dataset = None
        raster = QgsRasterLayer(str(path), name)
        self.assertTrue(raster.isValid())
        QgsProject.instance().addMapLayer(raster)
        for i in range(self.dock.lstDemLayers.count()):
            self.dock.lstDemLayers.item(i).setCheckState(Qt.CheckState.Checked)
        return raster

    def test_centroid_finalizes_without_ecology_with_dem_fallback(self):
        self.bind_geometry(metric_buffer(250))
        self.add_dem('DEM_1_NoData', -9999)
        self.add_dem('DEM_2_Valid', 1234)
        with patch('geolichen.gui.centroid_result_dialog.CentroidResultDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch.object(self.c.habitat_suitability_service, 'find_best_point') as ranking, \
             patch.object(self.c.ecology_engine, 'compute_score') as scoring, \
             patch.object(self.c.italic_service, 'fetch_profile') as italic:
            self.c.finish_with_locality_centroid()
        self.assertFalse(self.errors, self.errors)
        ranking.assert_not_called()
        scoring.assert_not_called()
        italic.assert_not_called()
        result = self.c.current_centroid_result
        self.assertAlmostEqual(result['longitude'], 10.2, places=7)
        self.assertAlmostEqual(result['latitude'], 46.05, places=7)
        self.assertEqual(result['altitude_m'], 1234)
        self.assertFalse(result['ecology_used'])
        stored = next(self.records.getFeatures())
        self.assertAlmostEqual(stored['longitude'], result['longitude'])
        self.assertAlmostEqual(stored['latitude'], result['latitude'])
        self.assertEqual(stored['quota_dem'], 1234)
        final = self.c._confirmed_results_layer()
        self.assertEqual(final.featureCount(), 1)
        row = next(final.getFeatures())
        self.assertEqual(row['pipeline'], 'locality_centroid')
        self.assertEqual(row['gss'], NULL)
        self.assertEqual(row['model_r_m'], NULL)
        self.assertEqual(row['uncert_m'], NULL)
        self.assertIn('Analisi conclusa al centroide', self.dock.lblOperationalStatus.text())

    def test_centroid_missing_dem_is_null_and_cancel_is_safe(self):
        self.bind_geometry(metric_buffer(150))
        with patch('geolichen.gui.centroid_result_dialog.CentroidResultDialog.exec', return_value=QDialog.DialogCode.Rejected):
            self.c.finish_with_locality_centroid()
        self.assertIsNone(self.c.current_centroid_result)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        with patch('geolichen.gui.centroid_result_dialog.CentroidResultDialog.exec', return_value=QDialog.DialogCode.Accepted):
            self.c.finish_with_locality_centroid()
        self.assertFalse(self.errors, self.errors)
        self.assertIsNone(self.c.current_centroid_result['altitude_m'])
        final = next(self.c._confirmed_results_layer().getFeatures())
        self.assertEqual(final['altitude_m'], NULL)

    def test_centroid_rejects_area_from_another_record(self):
        self.bind_geometry(metric_buffer(150))
        self.c._analysis_record_key = (self.records.id(), self.feature.id() + 1)
        self.c.finish_with_locality_centroid()
        self.assertTrue(self.errors)
        self.assertIsNone(self.c.current_centroid_result)

    def test_confirmed_centroid_can_be_copied_without_reanalysis(self):
        self.bind_geometry(metric_buffer(150))
        with patch('geolichen.gui.centroid_result_dialog.CentroidResultDialog.exec', return_value=QDialog.DialogCode.Accepted):
            self.c.finish_with_locality_centroid()
        target = QgsFeature(self.records.fields())
        target.setAttributes(['TEST-2', 'Test town', 'Test locality', 'Test species', None, None, None])
        self.records.dataProvider().addFeatures([target])
        features = list(self.records.getFeatures())
        target = next(feature for feature in features if feature['record_id'] == 'TEST-2')
        self.records.selectByIds([target.id()])
        with patch('geolichen.controllers.plugin_controller.ReuseConfirmedPointDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.CopyPointTargetsDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question', return_value=16384), \
             patch.object(self.c.italic_service, 'fetch_profile') as italic:
            self.c.reuse_confirmed_point()
        self.assertFalse(self.errors, self.errors)
        italic.assert_not_called()
        saved = self.records.getFeature(target.id())
        self.assertAlmostEqual(saved['longitude'], 10.2, places=7)
        self.assertAlmostEqual(saved['latitude'], 46.05, places=7)
        self.assertEqual(self.c._confirmed_results_layer().featureCount(), 2)

    def test_confirmation_creates_missing_numeric_columns_and_keeps_old_names(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        from geolichen.services.confirmation_fields_service import ConfirmationFieldsService
        dialog = ConfirmPointDialog(self.records.fields().names(), 10.2, 46.05, 1234,
                                    defaults={'uncertainty': 250},
                                    uncertainty_info={'model_radius_m': 87.5}, target_layer=self.records)
        dialog.show()
        APP.processEvents()
        self.assertTrue(dialog.btnCreateFields.isVisible())
        self.assertEqual(dialog.cmbXField.currentText(), 'longitude')
        self.assertEqual(dialog.cmbYField.currentText(), 'latitude')
        dialog.grab().save(str(Path(TEMP) / 'previews/confirmation-missing-columns-15.6.6.png'))
        dialog.btnCreateFields.click()
        self.assertFalse(dialog.btnCreateFields.isVisible())
        self.assertEqual(dialog.values()['uncertainty_field'], 'inc_loc_m')
        self.assertEqual(dialog.values()['model_radius_field'], 'inc_geo_m')
        self.assertEqual(self.records.fields().count(), 9)
        for name in ('inc_loc_m', 'inc_geo_m'):
            self.assertEqual(self.records.fields().field(name).type(), FieldType.Double)
        self.c._write_confirmed_point_to_feature(self.records, self.feature, dialog.values(), QgsPointXY(10.2, 46.05))
        saved = self.records.getFeature(self.feature.id())
        self.assertEqual(saved['inc_loc_m'], 250)
        self.assertEqual(saved['inc_geo_m'], 87.5)
        self.assertEqual(saved['latitude'], 46.05)
        self.assertEqual(saved['municipality'], 'Test town')
        labels = [label.text() for label in dialog.findChildren(QLabel)]
        self.assertIn('Incertezza località', labels)
        self.assertIn('Incertezza GeoLichen', labels)
        count = self.records.fields().count()
        mapping, created = ConfirmationFieldsService.ensure_fields(self.records, dialog.values())
        self.assertEqual(created, [])
        self.assertEqual(count, self.records.fields().count())
        dialog.grab().save(str(Path(TEMP) / 'previews/confirmation-15.6.6.png'))
        dialog.close()
        legacy = QgsVectorLayer('None', 'Legacy fields', 'memory')
        legacy.dataProvider().addAttributes([QgsField(name, FieldType.Double) for name in
            ('coordinata X', 'coordinata Y', 'Quota', 'incertezza GBIF (m)', 'incertezza R55 S70')])
        legacy.updateFields()
        mapping = ConfirmationFieldsService.resolve(legacy)
        self.assertEqual(mapping['uncertainty_field'], 'incertezza GBIF (m)')
        self.assertEqual(mapping['model_radius_field'], 'incertezza R55 S70')
        _, created = ConfirmationFieldsService.ensure_fields(legacy, mapping)
        self.assertEqual(created, [])

    def test_new_columns_preserve_pending_edits_and_are_undoable(self):
        from geolichen.services.confirmation_fields_service import ConfirmationFieldsService
        self.records.startEditing()
        self.records.changeAttributeValue(self.feature.id(), 0, 'pending-user-edit')
        mapping, created = ConfirmationFieldsService.ensure_fields(
            self.records, ConfirmationFieldsService.resolve(self.records))
        self.assertEqual(len(created), 2)
        self.assertTrue(self.records.isEditable())
        self.assertEqual(self.records.getFeature(self.feature.id())['record_id'], 'pending-user-edit')
        self.records.undoStack().undo()
        self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
        self.assertEqual(self.records.getFeature(self.feature.id())['record_id'], 'pending-user-edit')
        self.records.rollBack()

    def test_readonly_table_field_creation_reports_actionable_error(self):
        from geolichen.services.confirmation_fields_service import ConfirmationFieldsService
        path = Path(TEMP) / 'readonly-records.csv'
        path.write_text('record_id,locality,scientific_name\n1,Here,Test\n')
        layer = QgsVectorLayer(path.as_uri() + '?type=csv&geomType=none', 'CSV', 'delimitedtext')
        self.assertTrue(layer.isValid())
        with self.assertRaisesRegex(ValueError, 'GeoPackage'):
            ConfirmationFieldsService.ensure_fields(layer, {})
        self.assertEqual(layer.fields().count(), 3)

    def _copy_fixture(self):
        from geolichen.services.confirmation_fields_service import ConfirmationFieldsService
        mapping, _ = ConfirmationFieldsService.ensure_fields(
            self.records, ConfirmationFieldsService.resolve(self.records))
        values = dict(mapping, x=10.2, y=46.05, dem=1234.5, uncertainty=250, model_radius=87.5)
        self.c._write_confirmed_point_to_feature(self.records, self.feature, values, QgsPointXY(10.2, 46.05))
        features = []
        for record_id, locality, municipality in (
                ('TARGET-1', 'Test locality', 'Test town'),
                ('TARGET-2', ' TEST   LOCALITY ', 'Test town'),
                ('NOT-CHOSEN', 'Test locality', 'Test town'),
                ('OTHER-LOCALITY', 'Elsewhere', 'Test town'),
                ('OTHER-TOWN', 'Test locality', 'Elsewhere')):
            feature = QgsFeature(self.records.fields())
            feature['record_id'] = record_id
            feature['locality'] = locality
            feature['municipality'] = municipality
            feature['scientific_name'] = 'Test species'
            features.append(feature)
        ok, _ = self.records.dataProvider().addFeatures(features)
        self.assertTrue(ok)
        return mapping, {row['record_id']: row.id() for row in self.records.getFeatures()}

    def test_copy_targets_filter_and_manual_selection_do_not_select_similar_rows(self):
        from geolichen.gui.copy_point_targets_dialog import CopyPointTargetsDialog
        from qgis.PyQt.QtCore import QItemSelectionModel
        mapping, ids = self._copy_fixture()
        source = self.c._confirmed_result_rows()[1][0]
        rows = [self.c._copy_target_row(row) for row in self.records.getFeatures() if row.id() != self.feature.id()]
        dialog = CopyPointTargetsDialog(self.records, rows, source, mapping)
        self.assertEqual(dialog.selected_ids(), [])
        self.assertEqual(sum(not dialog.table.isRowHidden(i) for i in range(len(rows))), 3)
        dialog.table.selectAll()
        self.assertEqual(set(dialog.selected_ids()), {ids['TARGET-1'], ids['TARGET-2'], ids['NOT-CHOSEN']})
        dialog.search.setText('TARGET-1')
        self.assertEqual(dialog.selected_ids(), [ids['TARGET-1']])
        dialog.search.clear()
        self.assertEqual(dialog.selected_ids(), [ids['TARGET-1']])
        dialog.chkSameLocality.setChecked(False)
        index = next(i for i, row in enumerate(rows) if row['fid'] == ids['OTHER-TOWN'])
        dialog.table.selectionModel().select(dialog.table.model().index(index, 0),
                                             QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.assertIn(ids['OTHER-TOWN'], dialog.selected_ids())
        dialog.chkSameLocality.setChecked(True)
        self.assertEqual(dialog.selected_ids(), [ids['TARGET-1']])
        dialog.show()
        APP.processEvents()
        dialog.grab().save(str(Path(TEMP) / 'previews/copy-targets-15.6.6.png'))
        dialog.close()

    def test_copy_multiple_rows_only_writes_explicit_destinations_without_analysis(self):
        mapping, ids = self._copy_fixture()
        self.records.selectByIds([ids['TARGET-1'], ids['TARGET-2']])
        before_selection = set(self.records.selectedFeatureIds())
        before_analysis = self.c.current_suitability_result
        with patch('geolichen.controllers.plugin_controller.ReuseConfirmedPointDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.CopyPointTargetsDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question', return_value=16384) as question, \
             patch.object(self.c.italic_service, 'fetch_profile') as italic, \
             patch.object(self.c.habitat_suitability_service, 'find_best_point') as analysis:
            self.c.reuse_confirmed_point()
        self.assertFalse(self.errors, self.errors)
        italic.assert_not_called()
        analysis.assert_not_called()
        self.assertIn('2 righe', question.call_args.args[2])
        self.assertIs(self.c.current_suitability_result, before_analysis)
        self.assertEqual(set(self.records.selectedFeatureIds()), before_selection)
        for name in ('TARGET-1', 'TARGET-2'):
            row = self.records.getFeature(ids[name])
            self.assertEqual(row[mapping['x_field']], 10.2)
            self.assertEqual(row[mapping['dem_field']], 1234.5)
            self.assertEqual(row[mapping['uncertainty_field']], 250)
            self.assertEqual(row[mapping['model_radius_field']], 87.5)
        for name in ('NOT-CHOSEN', 'OTHER-LOCALITY', 'OTHER-TOWN'):
            self.assertEqual(self.records.getFeature(ids[name])['longitude'], NULL)
        self.assertEqual(self.c._confirmed_results_layer().featureCount(), 3)

    def test_copy_cancel_and_changed_destination_do_not_write(self):
        mapping, ids = self._copy_fixture()
        self.records.selectByIds([ids['TARGET-1'], ids['TARGET-2']])
        source_dialog = 'geolichen.controllers.plugin_controller.ReuseConfirmedPointDialog.exec'
        target_dialog = 'geolichen.controllers.plugin_controller.CopyPointTargetsDialog.exec'
        with patch(source_dialog, return_value=QDialog.DialogCode.Accepted), \
             patch(target_dialog, return_value=QDialog.DialogCode.Rejected):
            self.c.reuse_confirmed_point()
        self.assertEqual(self.records.getFeature(ids['TARGET-1'])['longitude'], NULL)
        def change_destination(*args):
            self.records.dataProvider().changeAttributeValues({ids['TARGET-2']: {
                self.records.fields().indexOf('locality'): 'Changed after preview'}})
            return 16384
        with patch(source_dialog, return_value=QDialog.DialogCode.Accepted), \
             patch(target_dialog, return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question', side_effect=change_destination):
            self.c.reuse_confirmed_point()
        self.assertIn('cambiate', self.errors[-1])
        self.assertEqual(self.records.getFeature(ids['TARGET-1'])['longitude'], NULL)
        self.assertEqual(self.c._confirmed_results_layer().featureCount(), 1)

    def test_copy_batch_write_failure_rolls_back_all_target_rows_only(self):
        mapping, ids = self._copy_fixture()
        self.records.startEditing()
        self.records.changeAttributeValue(self.feature.id(), 0, 'pending-edit')
        original = self.records.changeAttributeValue
        def fail_second(fid, *args, **kwargs):
            return False if fid == ids['TARGET-2'] else original(fid, *args, **kwargs)
        values = dict(mapping, x=10.4, y=46.2, dem=1500, uncertainty=200, model_radius=80)
        with patch.object(self.records, 'changeAttributeValue', side_effect=fail_second):
            with self.assertRaisesRegex(ValueError, 'Impossibile aggiornare'):
                self.c._write_confirmed_points_to_features(self.records,
                    [self.records.getFeature(ids['TARGET-1']), self.records.getFeature(ids['TARGET-2'])], values, QgsPointXY(10.4, 46.2))
        self.assertEqual(self.records.getFeature(ids['TARGET-1'])['longitude'], NULL)
        self.assertEqual(self.records.getFeature(self.feature.id())['record_id'], 'pending-edit')
        self.assertTrue(self.records.isEditable())
        self.assertEqual(self.c._confirmed_results_layer().featureCount(), 1)
        self.records.rollBack()

    def test_field_autodetection_does_not_match_y_inside_municipality(self):
        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        dialog = ConfirmPointDialog(['record_id', 'municipality', 'locality', 'scientific_name'], 10.2, 46.05)
        self.assertEqual(dialog.cmbYField.currentText(), '')
        self.assertEqual(dialog.cmbXField.currentText(), '')
        dialog.close()

    def test_created_columns_persist_in_geopackage_after_reopen(self):
        from qgis.core import QgsVectorFileWriter
        from geolichen.services.confirmation_fields_service import ConfirmationFieldsService
        path = str(Path(TEMP) / 'confirmation-columns.gpkg')
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        options.layerName = 'records'
        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            self.records, path, QgsProject.instance().transformContext(), options)
        self.assertEqual(result[0], QgsVectorFileWriter.WriterError.NoError, result)
        layer = QgsVectorLayer(path + '|layername=records', 'Saved records', 'ogr')
        self.assertTrue(layer.isValid())
        mapping, created = ConfirmationFieldsService.ensure_fields(layer, ConfirmationFieldsService.resolve(layer))
        self.assertEqual(created, ['inc_loc_m', 'inc_geo_m'])
        feature = next(layer.getFeatures())
        values = dict(mapping, x=10.2, y=46.05, dem=1234.5, uncertainty=250, model_radius=87.5)
        self.c._write_confirmed_point_to_feature(layer, feature, values)
        reopened = QgsVectorLayer(path + '|layername=records', 'Reopened', 'ogr')
        row = next(reopened.getFeatures())
        self.assertEqual(row['municipality'], 'Test town')
        self.assertEqual(row['inc_loc_m'], 250)
        self.assertEqual(row['inc_geo_m'], 87.5)
        self.assertFalse(layer.isEditable())

    def test_copy_coordinates_follow_projected_destination_crs(self):
        mapping, ids = self._copy_fixture()
        self.records.setCrs(QgsCoordinateReferenceSystem('EPSG:32632'))
        self.records.selectByIds([ids['TARGET-1']])
        with patch('geolichen.controllers.plugin_controller.ReuseConfirmedPointDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.CopyPointTargetsDialog.exec', return_value=QDialog.DialogCode.Accepted), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question', return_value=16384):
            self.c.reuse_confirmed_point()
        self.assertFalse(self.errors, self.errors)
        transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),
                                            self.records.crs(), QgsProject.instance())
        expected = transform.transform(QgsPointXY(10.2, 46.05))
        saved = self.records.getFeature(ids['TARGET-1'])
        self.assertAlmostEqual(saved['longitude'], expected.x(), places=5)
        self.assertAlmostEqual(saved['latitude'], expected.y(), places=5)
        point, uncertainty = self.c._confirmed_visual_data_from_feature(self.records, saved)
        self.assertAlmostEqual(point.x(), 10.2, places=5)
        self.assertAlmostEqual(point.y(), 46.05, places=5)
        self.assertEqual(uncertainty, 250)
        confirmed = next(row for row in self.c._confirmed_results_layer().getFeatures()
                         if row['source_fid'] == ids['TARGET-1'])
        self.assertAlmostEqual(confirmed['longitude'], 10.2, places=5)
        self.assertAlmostEqual(confirmed['latitude'], 46.05, places=5)

    def _automatic_flow_fixture(self):
        from geolichen.services.geocoding_service import GeocodingResult
        candidates = [
            {'center': [10.21, 46.06], 'text': 'Other locality', 'place_name': 'Other locality', 'place_type': ['locality']},
            {'center': [10.2, 46.05], 'text': 'Test locality', 'place_name': 'Test locality', 'place_type': ['locality']},
        ]
        result = GeocodingResult(ok=True, feature=candidates[0], candidates=candidates, matched_source='locality')
        return result, metric_buffer(80)

    def _run_automatic_flow(self, selector=None):
        from geolichen.gui.candidate_selector_dialog import CandidateSelectorDialog
        result, boundary = self._automatic_flow_fixture()
        def choose(dialog):
            dialog.table.selectRow(1)
            dialog._accept_selection()
            return QDialog.DialogCode.Accepted
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', return_value=result), \
             patch.object(self.c.initial_boundary_service, 'build_extents', return_value={
                 'search_extent': boundary, 'documented_extent': QgsGeometry(boundary)}), \
             patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)), \
             patch.object(CandidateSelectorDialog, 'exec', selector or choose):
            self.dock.btnAutomaticPoint.click()
        return result

    def test_automatic_ranking_recovers_label_pipeline_after_environment_invalidation(self):
        provider = self.records.dataProvider()
        provider.addAttributes([QgsField('Substrato', FieldType.String)])
        self.records.updateFields()
        provider.changeAttributeValues({self.feature.id(): {self.records.fields().indexOf('Substrato'): 'roccia'}})
        self.feature = self.records.getFeature(self.feature.id())
        self.c.mapping.substrate = 'Substrato'
        self.prepare_online_area_fixture()
        geology = self.add_environment_layer('Geologia locale', [('LITHOLOGY', FieldType.String)], ['granito'])
        self.dock.cmbGeologyLayer.setCurrentText(geology.name())
        self.dock.cmbGeologyField.setCurrentText('LITHOLOGY')

        # A conflicting ITALIC preference reproduces the tree pipeline seen
        # when rebuilding from the taxon alone after the layer fields change.
        with patch.dict(PROFILE, substrata=['dead wood'], ecology_traits='lignicolous on dead wood'):
            with patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
                self.dock.cmbDemMode.setCurrentIndex(self.dock.cmbDemMode.findData('local'))
                self.dock.cmbFitoclimateMode.setCurrentIndex(self.dock.cmbFitoclimateMode.findData('off'))
                self.assertTrue(self.c._analyze_manual_boundary(self.feature, metric_buffer(80), 80))
                manual = self.c.find_habitat_suitability_point()['best_env']

            self.dock.cmbDemMode.setCurrentIndex(self.dock.cmbDemMode.findData('automatic'))
            self.dock.cmbFitoclimateMode.setCurrentIndex(self.dock.cmbFitoclimateMode.findData('automatic'))
            ensure_fitoclimate = self.c._ensure_fitoclimate

            def ensure_then_invalidate(area):
                ready = ensure_fitoclimate(area)
                self.assertEqual(self.c.current_environment_result['italic_profile']['substrate_group'], 'rock')
                self.c._environment_inputs_changed()
                self.assertIsNone(self.c.current_environment_result)
                return ready

            with patch.object(self.c, '_ensure_fitoclimate', side_effect=ensure_then_invalidate):
                self._run_automatic_flow()

        self.assertFalse(self.errors, self.errors)
        automatic = self.c.current_suitability_result['selected_candidate']['env']
        expected = {'substrate_group': 'rock', 'substrate_source': 'specimen_label_substrate',
                    'substrate_locked': True, 'primary_pipeline': 'rock', 'rock_type': 'siliceo'}
        for candidate in (manual, automatic):
            self.assertEqual({key: candidate[key] for key in expected}, expected)
            self.assertEqual(candidate['layer_decision']['primary_layer'], 'geology')
            self.assertFalse(candidate['layer_decision']['use_trees'])
        self.assertIsNotNone(automatic['altitude'])
        self.assertEqual(automatic['fitoclimate_label'], 'Temperato · criorotemperato')
        self.assertNotEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)

    def test_italic_supplies_substrate_only_for_an_empty_label(self):
        provider = self.records.dataProvider()
        provider.addAttributes([QgsField('Substrato', FieldType.String), QgsField('Note', FieldType.String)])
        self.records.updateFields()
        field = self.records.fields().indexOf('Substrato')
        notes_field = self.records.fields().indexOf('Note')
        self.c.mapping.substrate = 'Substrato'
        self.c.mapping.notes = 'Note'

        from geolichen.gui.confirm_point_dialog import ConfirmPointDialog
        from geolichen.services.explainability_service import ExplainabilityService
        report_service = ExplainabilityService()
        cases = (
            (None, None, ['lignicolo'], 'lignicolous', 'trees', 'ITALIC', False, None),
            ('n.d.', None, ['lignicolo'], 'lignicolous', 'trees', 'ITALIC', False, None),
            (None, None, ['lignicolo', 'saxicolo'], 'unknown', 'unknown', 'unknown', False, None),
            ('Supporto non identificato', None, ['lignicolo'], 'unknown', 'unknown', 'specimen_label_substrate', True,
             'Supporto non identificato'),
            ('epif.', None, ['lignicolo'], 'epiphyte', 'trees', 'specimen_label_substrate', True, 'epif.'),
            ('terr.', None, ['lignicolo'], 'soil', 'soil', 'specimen_label_substrate', True, 'terr.'),
            ('Suolo', None, ['lignicolo'], 'soil', 'soil', 'specimen_label_substrate', True, 'Suolo'),
            ('cemento', None, ['lignicolo'], 'other', 'generic', 'specimen_label_substrate', True, 'cemento'),
            ('—', 'Raccolto su granito', ['lignicolo'], 'rock', 'geology', 'ecological_notes', True, 'Raccolto su granito'),
        )
        with patch.dict(PROFILE, substrate='lignicolo', ecology_traits='dead wood'):
            for value, notes, substrata, group, layer, source, locked, observation in cases:
                with self.subTest(value=value, notes=notes, substrata=substrata), patch.dict(PROFILE, substrata=substrata):
                    self.assertTrue(provider.changeAttributeValues({self.feature.id(): {field: value, notes_field: notes}}))
                    self.feature = self.records.getFeature(self.feature.id())
                    with patch.object(self.c.italic_service, 'fetch_profile', side_effect=lambda *a: copy.deepcopy(PROFILE)):
                        self.assertTrue(self.c._analyze_manual_boundary(self.feature, metric_buffer(80), 80))
                        manual = self.c.find_habitat_suitability_point()['best_env']
                    self._run_automatic_flow()
                    automatic = self.c.current_suitability_result['selected_candidate']['env']

                    for env in (manual, automatic):
                        self.assertEqual(env['substrate_group'], group)
                        self.assertEqual(env['substrate_source'], source)
                        self.assertEqual(env['substrate_locked'], locked)
                        self.assertEqual(env['layer_decision']['primary_layer'], layer)
                        self.assertEqual(env['constraints']['substrate_group'], group)
                        self.assertEqual(env['record_substrate'], observation)
                        report = report_service.build_report({'rank': 1, 'env': env}, [])
                        substrate = report['substrate_resolution']
                        self.assertEqual(substrate['observed_value'], observation or 'Non disponibile')
                        self.assertEqual(substrate['italic_role'], 'fallback' if source == 'ITALIC' else 'supporto ecologico')
                        if value == 'Suolo':
                            row = next(row for row in report['environment_rows'] if row['key'] == 'substrate')
                            self.assertIsNone(row['score'])
                            self.assertEqual(row['effective_weight'], 0.0)
                            html = ConfirmPointDialog._explainability_html(report)
                            self.assertIn('Substrato del cartellino:</b> Suolo', html)
                            self.assertIn('Substrato del candidato (GIS)', html)
                            self.assertIn('Substrato del punto non rilevato nei layer ambientali', html)
                        if group == 'other':
                            self.assertEqual(env['primary_pipeline'], 'generic')
                            self.assertIsNone(env['environmental_lithology_score'])
                        if notes:
                            self.assertEqual(env['constraints']['rock_type'], 'siliceo')
        self.assertFalse(self.errors, self.errors)

    def test_automatic_button_resolves_locality_and_saves_rank_one_with_dem(self):
        dem = self.add_dem('Automatic DEM', 1350)
        self.dock.populate_dem_layer_list([dem.name()])
        self.dock.lstDemLayers.item(0).setCheckState(Qt.CheckState.Checked)
        with patch('geolichen.controllers.plugin_controller.ConfirmPointDialog') as confirm_dialog, \
             patch('geolichen.controllers.plugin_controller.QMessageBox.question') as question:
            result = self._run_automatic_flow()
        self.assertFalse(self.errors, self.errors)
        confirm_dialog.assert_not_called()
        question.assert_not_called()
        self.assertEqual(result.center, [10.2, 46.05])
        self.assertEqual(self.c.current_selection_metadata['selection_method'], 'automatic_rank_1')
        selected = self.c.current_selected_candidate
        self.assertEqual(selected['rank'], 1)
        saved = self.records.getFeature(self.feature.id())
        self.assertAlmostEqual(saved['longitude'], selected['point'].x(), places=7)
        self.assertAlmostEqual(saved['latitude'], selected['point'].y(), places=7)
        self.assertEqual(saved['quota_dem'], 1350)
        self.assertGreater(saved['inc_loc_m'], 0)
        self.assertGreater(saved['inc_geo_m'], 0)
        confirmed = self.c._confirmed_results_layer()
        row = next(confirmed.getFeatures())
        self.assertEqual(row['rank'], 1)
        self.assertAlmostEqual(row['model_r_m'], saved['inc_geo_m'])
        self.assertEqual(row['altitude_m'], 1350)
        self.assertTrue(QgsProject.instance().layerTreeRoot().findLayer(confirmed.id()).isVisible())
        self.assertTrue(self.c.confirmed_point_marker.isVisible())
        self.assertFalse(self.c._automatic_point_running)
        self.assertTrue(self.dock.btnAutomaticPoint.isEnabled())
        self.assertTrue(self.dock.btnAnalyze.isEnabled())

    def test_automatic_heatmap_only_still_displays_rank_one_and_keeps_missing_dem_null(self):
        self.dock.cmbSuitabilityView.setCurrentText('Suitability Surface')
        self._run_automatic_flow()
        self.assertFalse(self.errors, self.errors)
        result = self.c.current_suitability_result
        self.assertIsNotNone(result['heatmap_layer'])
        saved = self.records.getFeature(self.feature.id())
        self.assertEqual(saved['quota_dem'], NULL)
        self.assertEqual(next(self.c._confirmed_results_layer().getFeatures())['altitude_m'], NULL)
        self.assertTrue(self.c.confirmed_point_marker.isVisible())

    def test_automatic_cancel_locality_never_ranks_or_creates_columns(self):
        with patch('geolichen.controllers.plugin_controller.HabitatSuitabilityService.find_best_point') as ranking:
            self._run_automatic_flow(selector=lambda dialog: QDialog.DialogCode.Rejected)
        ranking.assert_not_called()
        self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        self.assertTrue(self.dock.btnAutomaticPoint.isEnabled())

    def test_automatic_geocoding_failure_does_not_use_previous_analysis(self):
        from geolichen.services.geocoding_service import GeocodingResult
        self.automatic_analysis(80)
        self.c.find_habitat_suitability_point()
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality', return_value=GeocodingResult(ok=False, error='fixture error')), \
             patch('geolichen.controllers.plugin_controller.QMessageBox.warning'), \
             patch('geolichen.gui.candidate_selector_dialog.CandidateSelectorDialog.exec', return_value=QDialog.DialogCode.Rejected), \
             patch('geolichen.controllers.plugin_controller.HabitatSuitabilityService.find_best_point') as ranking:
            self.dock.btnAutomaticPoint.click()
        ranking.assert_not_called()
        self.assertIsNone(self.c.current_suitability_result)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertIsNone(self.c.confirmed_results_layer_id)

    def test_automatic_record_switch_during_locality_choice_blocks_writes(self):
        other, row = self.add_other_table()
        def switch(dialog):
            dialog.table.selectRow(1)
            dialog._accept_selection()
            other.selectByIds([row.id()])
            return QDialog.DialogCode.Accepted
        with patch('geolichen.controllers.plugin_controller.HabitatSuitabilityService.find_best_point') as ranking:
            self._run_automatic_flow(selector=switch)
        ranking.assert_not_called()
        self.assertTrue(self.errors)
        self.assertEqual(other.getFeature(row.id())['longitude'], NULL)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertIsNone(self.c.confirmed_results_layer_id)

    def test_automatic_missing_rank_one_and_scoring_failure_do_not_write(self):
        for failed_result in ({'features': []}, None):
            with self.subTest(result=failed_result), \
                 patch('geolichen.controllers.plugin_controller.HabitatSuitabilityService.find_best_point', return_value=failed_result):
                self._run_automatic_flow()
            self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
            self.assertIsNone(self.c.confirmed_results_layer_id)
            self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
            self.assertTrue(self.dock.btnHabitatSuitability.isEnabled())

    def test_automatic_requires_one_record_and_prevents_reentry(self):
        self.records.removeSelection()
        with patch.object(self.c.geocoding_service, 'geocode_prefer_municipality') as geocoding:
            self.dock.btnAutomaticPoint.click()
        geocoding.assert_not_called()
        self.assertTrue(self.errors)
        self.errors.clear()
        self.records.selectByIds([self.feature.id()])
        def reenter_then_choose(dialog):
            self.assertTrue(self.c._automatic_point_running)
            self.assertFalse(self.dock.btnAutomaticPoint.isEnabled())
            self.c.find_and_save_automatic_point()
            dialog.table.selectRow(1)
            dialog._accept_selection()
            return QDialog.DialogCode.Accepted
        self._run_automatic_flow(selector=reenter_then_choose)
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(self.c._confirmed_results_layer().featureCount(), 1)

    def test_automatic_keeps_pending_edits_and_uses_existing_legacy_columns(self):
        self.records.dataProvider().addAttributes([
            QgsField('incertezza GBIF', FieldType.Double), QgsField('incertezza R55 S70', FieldType.Double)])
        self.records.updateFields()
        self.records.startEditing()
        self.records.changeAttributeValue(self.feature.id(), 0, 'unsaved-user-value')
        self._run_automatic_flow()
        self.assertFalse(self.errors, self.errors)
        self.assertTrue(self.records.isEditable())
        self.assertEqual(self.records.getFeature(self.feature.id())['record_id'], 'unsaved-user-value')
        self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
        self.assertGreater(self.records.getFeature(self.feature.id())['incertezza GBIF'], 0)
        self.assertGreater(self.records.getFeature(self.feature.id())['incertezza R55 S70'], 0)
        self.assertIn('Salva le modifiche', self.dock.lblOperationalStatus.text())
        self.records.undoStack().undo()
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertEqual(self.records.getFeature(self.feature.id())['record_id'], 'unsaved-user-value')
        self.records.rollBack()

    def test_automatic_record_switch_during_ranking_blocks_writes(self):
        from geolichen.services.habitat_suitability_service import HabitatSuitabilityService
        other, row = self.add_other_table()
        original = HabitatSuitabilityService.find_best_point
        def rank_then_switch(service, *args, **kwargs):
            result = original(service, *args, **kwargs)
            other.selectByIds([row.id()])
            return result
        with patch.object(HabitatSuitabilityService, 'find_best_point', autospec=True, side_effect=rank_then_switch):
            self._run_automatic_flow()
        self.assertTrue(self.errors)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertEqual(other.getFeature(row.id())['longitude'], NULL)
        self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
        self.assertIsNone(self.c.confirmed_results_layer_id)

    def test_automatic_readonly_source_reports_error_and_restores_actions(self):
        self.records.setReadOnly(True)
        self._run_automatic_flow()
        self.assertTrue(self.errors)
        self.assertEqual(self.records.getFeature(self.feature.id())['longitude'], NULL)
        self.assertEqual(self.records.fields().indexOf('inc_loc_m'), -1)
        self.assertIsNone(self.c.confirmed_results_layer_id)
        self.assertTrue(self.dock.btnAutomaticPoint.isEnabled())
        self.assertTrue(self.dock.btnHabitatSuitability.isEnabled())

    def test_automatic_projected_table_uses_target_crs_and_restores_result_visibility(self):
        self.records.setCrs(QgsCoordinateReferenceSystem('EPSG:32632'))
        confirmed = self.c._confirmed_results_layer()
        node = QgsProject.instance().layerTreeRoot().findLayer(confirmed.id())
        node.setItemVisibilityChecked(False)
        self._run_automatic_flow()
        self.assertFalse(self.errors, self.errors)
        point = self.c.current_selected_candidate['point']
        expected = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),
                                         self.records.crs(), QgsProject.instance()).transform(point)
        saved = self.records.getFeature(self.feature.id())
        self.assertAlmostEqual(saved['longitude'], expected.x(), places=5)
        self.assertAlmostEqual(saved['latitude'], expected.y(), places=5)
        self.assertTrue(node.isVisible())
        final = next(confirmed.getFeatures())
        self.assertAlmostEqual(final['longitude'], point.x(), places=7)
        self.assertAlmostEqual(final['latitude'], point.y(), places=7)

    def test_preview_interface(self):
        output = Path(TEMP) / 'previews'
        output.mkdir(exist_ok=True)
        self.iface.window.resize(540, 820)
        self.iface.window.show()
        APP.processEvents()
        self.dock.grab().save(str(output / 'interface-collapsed.png'))
        self.dock.configurationSection.setExpanded(True)
        APP.processEvents()
        self.dock.grab().save(str(output / 'interface-configuration.png'))


def main():
    global TEMP, APP, FieldType
    with tempfile.TemporaryDirectory(prefix='geolichen_interface_') as temporary:
        TEMP = temporary
        (Path(TEMP) / "previews").mkdir()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, temporary)
        APP = QgsApplication([], True, temporary)
        APP.initQgis()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, temporary)
        spec = importlib.util.spec_from_file_location('geolichen', ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
        package = importlib.util.module_from_spec(spec)
        sys.modules['geolichen'] = package
        spec.loader.exec_module(package)
        from geolichen.core.qgis_compat import FieldType
        with patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=temporary):
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InterfaceRegression))
        # Clear project-owned workspaces and collect Python/Qt objects while
        # the QGIS runtime and the temporary profile are still available.
        QgsProject.instance().clear()
        gc.collect()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        APP.processEvents()
        if not result.wasSuccessful():
            raise SystemExit(1)


if __name__ == '__main__':
    main()
