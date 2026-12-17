"""Conservative environmental schema inference on bounded synthetic samples."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from qgis.core import QgsApplication, QgsFeature, QgsFeatureRequest, QgsField, QgsVectorLayer

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('geolichen', ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(spec)
sys.modules['geolichen'] = package
spec.loader.exec_module(package)
from geolichen.core.qgis_compat import FieldType
from geolichen.services.environment_field_mapper_service import EnvironmentFieldMapperService


class EnvironmentalFields(unittest.TestCase):
    def setUp(self):
        self.mapper = EnvironmentFieldMapperService()

    def layer(self, columns, rows=()):
        layer = QgsVectorLayer('None', 'Synthetic schema', 'memory')
        layer.dataProvider().addAttributes([QgsField(name, kind) for name, kind in columns])
        layer.updateFields()
        for values in rows:
            feature = QgsFeature(layer.fields()); feature.setAttributes(list(values))
            layer.dataProvider().addFeatures([feature])
        return layer

    def test_specific_italian_and_english_names_and_values(self):
        for role, name, kind, value in (
                ('geology', 'LITOLOGIA', FieldType.String, 'tonalite'),
                ('geology', 'Rock type', FieldType.String, 'limestone'),
                ('soil', 'Acidità', FieldType.String, 'acida'),
                ('soil', 'pH H2O', FieldType.Double, 5.2),
                ('soil', 'soil_reaction', FieldType.String, 'alkaline'),
                ('trees', 'TIP_RL', FieldType.String, 'Pecceta montana'),
                ('trees', 'forest_type', FieldType.String, 'conifer forest'),
                ('vegetation', 'fascia_vegetazionale', FieldType.String, 'subalpina'),
                ('vegetation', 'vegetation_belt', FieldType.String, 'alpine')):
            with self.subTest(role=role, name=name):
                layer = self.layer([(name, kind)], [(value,)])
                result = self.mapper.suggest(layer, role)
                self.assertEqual(result.status, 'automatic')
                self.assertEqual(result.field, name)

    def test_field_alias_is_semantic_evidence_without_renaming_source(self):
        layer = self.layer([('f_01', FieldType.Double)], [(5.6,)])
        layer.setFieldAlias(0, 'pH_H2O')
        self.assertEqual(self.mapper.suggest(layer, 'soil').field, 'f_01')
        self.assertEqual(layer.fields().names(), ['f_01'])

    def test_different_ph_methods_are_ambiguous(self):
        layer = self.layer([('PH_H2O', FieldType.Double), ('PH_CaCl2', FieldType.Double)], [(5.6, 4.8)])
        result = self.mapper.suggest(layer, 'soil')
        self.assertEqual(result.status, 'ambiguous')
        self.assertEqual({c['name'] for c in result.candidates}, {'PH_H2O', 'PH_CaCl2'})

    def test_generic_description_requires_confirmation(self):
        layer = self.layer([('DESCRIZIONE', FieldType.String)], [('limestone',)])
        self.assertEqual(self.mapper.suggest(layer, 'geology').status, 'ambiguous')

    def test_numeric_ids_are_not_ph_even_when_in_range(self):
        layer = self.layer([('UNIT_ID', FieldType.Int), ('CODICE', FieldType.String)], [(5, '6')])
        result = self.mapper.suggest(layer, 'soil')
        self.assertEqual(result.status, 'unrecognized')
        self.assertFalse(result.candidates)

    def test_numeric_lithology_codes_are_not_text_descriptions(self):
        layer = self.layer([('LITHOLOGY', FieldType.Int)], [(5,)])
        self.assertEqual(self.mapper.suggest(layer, 'geology').status, 'unrecognized')

    def test_invalid_ph_range_is_not_selected(self):
        layer = self.layer([('PH', FieldType.Double)], [(500,), (31,)])
        self.assertEqual(self.mapper.suggest(layer, 'soil').status, 'unrecognized')

    def test_unknown_named_values_are_proposed_without_auto_confirmation(self):
        layer = self.layer([('TIP_RL', FieldType.String)], [('CODE_55',)])
        self.assertEqual(self.mapper.suggest(layer, 'trees').status, 'ambiguous')

    def test_empty_specific_schema_keeps_legacy_name_recognition(self):
        layer = self.layer([('LITHOLOGY', FieldType.String)])
        result = self.mapper.suggest(layer, 'geology')
        self.assertEqual(result.status, 'automatic')
        self.assertIn('non disponibili', result.reason)

    def test_bounded_no_geometry_sample_and_cached_refresh(self):
        layer = self.layer([('PH_H2O', FieldType.Double)], [(5.5,)] * 80)
        class ObservedLayer:
            requests = []
            def id(self): return layer.id()
            def fields(self): return layer.fields()
            def getFeatures(self, request):
                self.requests.append(request)
                return layer.getFeatures(request)
        observed = ObservedLayer()
        first = self.mapper.suggest(observed, 'soil')
        self.assertEqual(first.sampled_rows, 24)
        self.assertIs(self.mapper.suggest(observed, 'soil'), first)
        self.assertEqual(len(observed.requests), 1)
        self.assertTrue(observed.requests[0].flags() & QgsFeatureRequest.Flag.NoGeometry)
        self.assertEqual(observed.requests[0].limit(), 24)

    def test_changed_alias_invalidates_cached_schema(self):
        layer = self.layer([('unit', FieldType.Double)], [(5.5,)])
        self.assertEqual(self.mapper.suggest(layer, 'soil').status, 'unrecognized')
        layer.setFieldAlias(0, 'PH_H2O')
        self.assertEqual(self.mapper.suggest(layer, 'soil').status, 'automatic')

    def test_provider_error_never_automatically_confirms(self):
        layer = self.layer([('LITHOLOGY', FieldType.String)])
        class Unavailable:
            def id(self): return layer.id()
            def fields(self): return layer.fields()
            def getFeatures(self, request): raise OSError('Synthetic provider failure')
        self.assertEqual(self.mapper.suggest(Unavailable(), 'geology').status, 'ambiguous')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='geolichen_environment_fields_') as profile:
        app = QgsApplication([], False, profile); app.initQgis()
        unittest.main(verbosity=2)
