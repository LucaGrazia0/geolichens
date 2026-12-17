"""QGIS tests for OSM locality normalization, caching, limits and request failures."""
import copy
from email.utils import formatdate
import importlib.util
import json
import os
import time
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('geolichen', ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(spec)
sys.modules['geolichen'] = package
spec.loader.exec_module(package)
from geolichen.services.osm_geocoding_service import PhotonGeocoder
from geolichen.services.geocoding_service import GeocodingService
from geolichen.services.osm_trail_service import OsmTrailService
from geolichen.services.osm_search_geometry_service import OsmSearchGeometryService
from geolichen.services.initial_boundary_service import InitialBoundaryService
from geolichen.services._shared_geo_utils import local_metric_crs
from geolichen.core.locality_parser import SemanticLocalityParser
from geolichen.services import overpass_transport
from qgis.core import (QgsApplication, QgsGeometry, QgsRectangle, QgsPointXY,
                       QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject)
from unittest.mock import MagicMock
from qgis.PyQt.QtNetwork import QNetworkReply

PAYLOAD = {'features': [{'type': 'Feature', 'geometry': {
    'type': 'Point', 'coordinates': [10.2, 46.05]}, 'properties': {
    'name': 'Passo di prova', 'city': 'Comune di prova', 'state': 'Lombardia',
    'country': 'Italia', 'countrycode': 'IT', 'osm_key': 'mountain_pass',
    'osm_value': 'yes', 'osm_type': 'N', 'osm_id': 123,
    'extent': [10.19, 46.06, 10.21, 46.04]}}]}
FETCH = 'geolichen.services.osm_geocoding_service.fetch_text'


class OsmGeocodingRegression(unittest.TestCase):
    def setUp(self):
        overpass_transport._busy_backoff.clear()
        overpass_transport._cooldown_until.clear()
        self.addCleanup(overpass_transport._busy_backoff.clear)
        self.addCleanup(overpass_transport._cooldown_until.clear)
        OsmTrailService._recent_failures.clear()
        self.addCleanup(OsmTrailService._recent_failures.clear)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        profile = patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=self.temp.name)
        profile.start()
        self.addCleanup(profile.stop)
        self.service = GeocodingService(cache_dir=self.temp.name)
        self.service.client.MIN_INTERVAL_S = 0

    def test_normalize_coordinates_extent_identity_and_source(self):
        f = PhotonGeocoder.normalize(PAYLOAD)['features'][0]
        self.assertEqual(f['center'], [10.2, 46.05])
        self.assertEqual(f['bbox'], [10.19, 46.04, 10.21, 46.06])
        self.assertEqual(f['id'], 'osm:N:123')
        self.assertEqual(f['provider'], 'Photon / OpenStreetMap')
        self.assertIn('Comune di prova', f['place_name'])
        self.assertIn('OpenStreetMap', f['attribution'])

    def test_no_key_and_strict_bbox_sent_to_photon(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as fetch:
            result = self.service.geocode_ranked('Passo di prova')
        self.assertTrue(result.ok)
        params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
        self.assertNotIn('key', params)
        self.assertEqual(params['bbox'], ['8.45,44.7,11.45,46.7'])
        self.assertNotIn('lang', params)  # Public Photon rejects lang=it.

    def test_cache_persists_and_returned_candidates_cannot_mutate_it(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as fetch:
            first = self.service.geocode_ranked('Passo di prova')
            first.feature['center'][0] = 99
            other = GeocodingService(cache_dir=self.temp.name)
            again = other.geocode_ranked('Passo di prova')
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(again.center, [10.2, 46.05])
        self.assertTrue(other.client.last_from_cache)

    def test_cache_key_includes_endpoint_and_search_area(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as fetch:
            self.service._call('Passo di prova')
            self.service.set_bbox((9, 45, 11, 47))
            self.service._call('Passo di prova')
            self.service.set_endpoint('http://localhost:2322/api/')
            self.service._call('Passo di prova')
        self.assertEqual(fetch.call_count, 3)

    def test_disable_area_and_reject_invalid_coordinates(self):
        self.service.set_bbox(None)
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as fetch:
            self.assertTrue(self.service.geocode_ranked('Passo di prova').ok)
        self.assertNotIn('bbox', parse_qs(urlsplit(fetch.call_args.args[0]).query))
        bad = copy.deepcopy(PAYLOAD)
        bad['features'][0]['geometry']['coordinates'] = [float('nan'), 46]
        self.assertEqual(PhotonGeocoder.normalize(bad)['features'], [])
        self.assertEqual(PhotonGeocoder.normalize(PAYLOAD, (0, 0, 1, 1))['features'], [])

    def test_optional_area_expansion_only_after_empty_local_response(self):
        self.service.auto_expand = True
        with patch(FETCH, side_effect=['{"features":[]}', json.dumps(PAYLOAD)]) as fetch:
            result = self.service.geocode_ranked('Passo di prova')
        self.assertTrue(result.ok)
        self.assertEqual(fetch.call_count, 2)
        self.assertIn('bbox', parse_qs(urlsplit(fetch.call_args_list[0].args[0]).query))
        self.assertNotIn('bbox', parse_qs(urlsplit(fetch.call_args_list[1].args[0]).query))
        self.assertTrue(result.feature['_geolichen_area_expanded'])

    def test_corrupt_and_empty_responses(self):
        for response in ('{not json', '{"error":"server error"}'):
            with patch(FETCH, return_value=response):
                self.assertFalse(self.service.geocode_ranked('Bad response').ok)
        with patch(FETCH, return_value='{"features":[]}'):
            self.assertFalse(self.service.geocode_ranked('Unknown name').ok)

    def test_network_error_stops_variant_storm_and_preserves_manual_fallback(self):
        with patch(FETCH, side_effect=TimeoutError('Network request timed out.')) as fetch:
            result = self.service.geocode_prefer_municipality('Comune di prova', 'Passo di prova')
        self.assertFalse(result.ok)
        self.assertIn('timed out', result.error)
        self.assertEqual(fetch.call_count, 1)

    def test_rate_limit_and_request_budget(self):
        self.service.client.MIN_INTERVAL_S = 1.1
        with patch(FETCH, return_value='{"features":[]}'), \
             patch('geolichen.services.osm_geocoding_service.time.monotonic', return_value=100), \
             patch('geolichen.services.osm_geocoding_service.time.sleep') as sleep:
            PhotonGeocoder._last_request = 100
            self.service._call('First query')
            sleep.assert_called_once()
        self.service.client.MIN_INTERVAL_S = 0
        self.service.client.network_requests = 0
        self.service.client.max_requests = 2
        with patch(FETCH, return_value='{"features":[]}') as fetch:
            result = self.service.geocode_prefer_municipality('Missing town', 'Missing locality')
        self.assertFalse(result.ok)
        self.assertEqual(fetch.call_count, 2)
        self.assertIn('Limite', result.error)

    def test_slow_photon_has_larger_request_wait_but_shared_action_deadline(self):
        self.assertEqual(self.service.timeout, 35)
        self.service.client.begin_search()
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as fetch:
            self.assertTrue(self.service.geocode_ranked('Passo di prova').ok)
        self.assertGreater(fetch.call_args.kwargs['timeout'], 12)
        self.assertLessEqual(fetch.call_args.kwargs['timeout'], 35)
        self.service.client._deadline = 99
        with patch(FETCH) as fetch, patch('geolichen.services.osm_geocoding_service.time.monotonic', return_value=100):
            with self.assertRaises(TimeoutError):self.service.client.search('Uncached query')
        fetch.assert_not_called()

    def test_failed_town_request_does_not_hide_cached_locality(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)):
            self.service.client.search('Passo di prova', self.service.bbox)
        with patch(FETCH, side_effect=TimeoutError('timed out')) as fetch:
            result = self.service.geocode_prefer_municipality('Missing town', 'Passo di prova')
        self.assertTrue(result.ok)
        self.assertEqual(result.feature['text'], 'Passo di prova')
        self.assertIn('cache locale', result.feature['_geolichen_score_reason'])
        self.assertIn('online Photon non disponibile', result.error)
        self.assertEqual(fetch.call_count, 1)

    def test_deeper_search_can_use_cached_variants_after_network_error(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)):
            self.service.client.search('Passo prova', self.service.bbox)
        with patch(FETCH, side_effect=TimeoutError('timed out')) as fetch:
            result = self.service.search_more('Passo di prova', 'Missing town')
        self.assertTrue(result.ok)
        self.assertEqual(fetch.call_count, 1)
        self.assertTrue(result.feature['_geolichen_cached_response'])

    def test_cache_only_recovery_keeps_endpoint_bbox_and_ttl_isolation(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)) as initial:
            self.service.client.search('Passo di prova', self.service.bbox)
        cached_path = self.service.client._cache_path(initial.call_args.args[0])
        self.service._lookup_error = 'offline'
        self.service.set_bbox((9,45,11,47))
        with patch(FETCH) as fetch:
            self.assertFalse(self.service.geocode_ranked('Passo di prova').ok)
        fetch.assert_not_called()

        self.service.set_bbox(self.service.DEFAULT_BBOX)
        self.service.set_endpoint('http://localhost:2322/api/')
        with patch(FETCH) as fetch:
            self.assertFalse(self.service.geocode_ranked('Passo di prova').ok)
        fetch.assert_not_called()
        self.service.set_endpoint(PhotonGeocoder.DEFAULT_ENDPOINT)
        cached = json.loads(cached_path.read_text())
        cached['created'] = 0
        cached_path.write_text(json.dumps(cached))
        with patch(FETCH) as fetch:
            self.assertFalse(self.service.geocode_ranked('Passo di prova').ok)
        fetch.assert_not_called()

    def test_expired_search_budget_still_allows_fresh_cached_response(self):
        with patch(FETCH, return_value=json.dumps(PAYLOAD)):
            self.service.client.search('Passo di prova', self.service.bbox)
        self.service.client._deadline = 0
        with patch(FETCH) as fetch:
            result = self.service.client.search('Passo di prova', self.service.bbox)
        self.assertEqual(len(result['features']), 1)
        fetch.assert_not_called()

    def test_configurable_photon_only_endpoint(self):
        for endpoint in ('', 'ftp://example.org/api/', 'https://nominatim.openstreetmap.org/search',
                         'https://api.maptiler.com/geocoding', 'https://example.org/api/?key=secret'):
            with self.assertRaises(ValueError):
                PhotonGeocoder.validate_endpoint(endpoint)
        self.service.set_endpoint('http://localhost:2322/api/')
        self.assertEqual(self.service.client.endpoint, 'http://localhost:2322/api/')

    def test_trails_remain_actual_osm_ways_not_basemap_tiles(self):
        query = OsmTrailService().build_query((45.9, 10.3, 46.0, 10.5))
        self.assertIn('way["highway"="path"]', query)
        self.assertIn('out tags geom;', query)
        self.assertNotIn('maptiler', query.lower())

    def test_pass_search_does_not_choose_a_road_named_after_the_pass(self):
        payload = copy.deepcopy(PAYLOAD)
        road = copy.deepcopy(payload['features'][0])
        road['properties'].update(osm_key='highway', osm_value='primary', osm_id=456)
        payload['features'].insert(0, road)
        with patch(FETCH, return_value=json.dumps(payload)):
            result = self.service.geocode_ranked('Passo di prova')
        self.assertEqual(result.feature['osm_id'], 123)
        self.assertEqual(len(result.candidates), 1)

    @staticmethod
    def blocking_reply(status=200, payload=None):
        blocking = MagicMock()
        blocking.post.return_value = 0
        blocking.reply.return_value.attribute.return_value = status
        blocking.reply.return_value.error.return_value = QNetworkReply.NetworkError.NoError
        blocking.reply.return_value.content.return_value = json.dumps(
            payload if payload is not None else {'elements': []}).encode()
        return blocking

    def test_overpass_post_identification_and_json_contract(self):
        blocking = self.blocking_reply()
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking):
            payload, error, endpoint = OsmTrailService()._download('[out:json];out;')
        self.assertIsNone(error)
        self.assertEqual(payload, {'elements': []})
        request, body = blocking.post.call_args.args
        self.assertIn(b'GeoLichen', bytes(request.rawHeader(b'User-Agent')))
        self.assertIn(b'data=', bytes(body))
        self.assertEqual(endpoint, OsmTrailService.DEFAULT_ENDPOINT)

    def test_network_operation_canceled_is_explained_and_backed_off(self):
        blocking=self.blocking_reply()
        blocking.reply.return_value.error.return_value=QNetworkReply.NetworkError.OperationCanceledError
        with patch.object(overpass_transport,'QgsBlockingNetworkRequest',return_value=blocking):
            payload,error,endpoint=OsmTrailService()._download('query')
        self.assertIsNone(payload)
        self.assertIn('interrotta da rete/QGIS',error)
        self.assertIn('timeout QGIS',error)
        self.assertIn('non significa assenza',error)
        self.assertIn(endpoint,overpass_transport._busy_backoff)

    def test_user_feedback_cancellation_is_distinct_from_timeout_and_has_no_backoff(self):
        from qgis.core import QgsFeedback
        feedback=QgsFeedback();blocking=self.blocking_reply()
        blocking.post.side_effect=lambda *a,**kw:feedback.cancel()
        before=dict(overpass_transport._busy_backoff)
        with patch.object(overpass_transport,'QgsBlockingNetworkRequest',return_value=blocking):
            payload,error,_=OsmTrailService()._download('query',feedback=feedback)
        self.assertIsNone(payload)
        self.assertIn('annullato dall’utente',error)
        self.assertEqual(overpass_transport._busy_backoff,before)

    def test_dresel_selected_region_is_the_only_network_destination(self):
        from geolichen.services.overpass_provider import DRESEL_REGIONS
        for label, endpoint in DRESEL_REGIONS:
            with self.subTest(region=label):
                service = OsmTrailService(endpoint=endpoint)
                self.assertEqual(service.endpoints, (endpoint,))
                blocking = self.blocking_reply(status=429)
                with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking) as factory:
                    payload, error, _ = service._download('query')
                self.assertIsNone(payload)
                self.assertEqual(factory.call_count, 1)
                self.assertIn('429', error)
                overpass_transport._cooldown_until.clear()

    def test_regions_do_not_reuse_each_others_empty_caches(self):
        from geolichen.services.overpass_provider import DRESEL_REGIONS
        europe = OsmTrailService(query_margin_m=0)
        asia = OsmTrailService(endpoint=dict(DRESEL_REGIONS)['Asia'], query_margin_m=0)
        bbox = (46.04, 10.19, 46.06, 10.21)
        path = self.store_covered_archive(europe, bbox, {'elements': []})
        self.assertNotEqual(str(path), asia._cache_path(bbox, asia.build_query(bbox)))
        self.assertIsNone(asia._covering_cache(asia._cache_path(bbox, asia.build_query(bbox)), bbox))
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        with patch.object(asia, '_download', return_value=({'elements': []}, None, asia.endpoint)):
            result = asia.fetch(geometry)
        self.assertFalse(result.from_cache)
        self.assertIn('regione Dresel', result.warning)
        self.assertIn('Asia', result.warning)

    def test_legacy_global_exact_archive_keeps_age_and_unknown_endpoint(self):
        import hashlib
        from geolichen.services.overpass_provider import LEGACY_UNKNOWN_ENDPOINT
        service = OsmTrailService(query_margin_m=0)
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        bbox = (46.049, 10.199, 46.052, 10.202)
        query = service.build_query(bbox)
        current = Path(service._cache_path(bbox, query))
        oldkey = hashlib.sha256((service.CACHE_VERSION + repr(tuple(round(v, 5) for v in bbox)) + query).encode()).hexdigest()
        legacy = current.parent / (oldkey + '.json')
        service._write_cache(str(legacy), self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]]))
        oldtime = time.time() - 48 * 3600
        os.utime(legacy, (oldtime, oldtime))
        with patch.object(service, '_download', return_value=(None, 'HTTP 502', service.endpoint)):
            result = service.fetch(geometry)
        self.assertTrue(result.success, result.error)
        self.assertTrue(result.from_cache)
        self.assertEqual(result.endpoint, LEGACY_UNKNOWN_ENDPOINT)
        self.assertEqual(legacy.stat().st_mtime, oldtime)
        self.assertFalse(current.exists())

    def test_overpass_serializes_clients_and_releases_lock_after_exception(self):
        from threading import Lock
        lock = Lock()
        blocking = self.blocking_reply()
        with patch.object(overpass_transport, '_request_lock', lock):
            lock.acquire()
            with patch.object(overpass_transport, 'QgsBlockingNetworkRequest') as factory:
                payload, error, _ = OsmTrailService()._download('query')
            self.assertIsNone(payload)
            self.assertIn('già in corso', error)
            factory.assert_not_called()
            lock.release()
            with patch.object(overpass_transport, '_download_overpass', side_effect=RuntimeError('test')):
                with self.assertRaises(RuntimeError):
                    OsmTrailService()._download('query')
            self.assertFalse(lock.locked())
            with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking):
                self.assertIsNone(OsmTrailService()._download('query')[1])

    def test_downloaded_trail_metadata_retains_attribution_and_osm_date(self):
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])
        payload['osm3s'] = {'timestamp_osm_base': '2026-11-30T21:26:17Z'}
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        with patch.object(service, '_download', return_value=(payload, None, service.endpoint)):
            result = service.fetch(geometry)
        self.assertTrue(result.success, result.error)
        self.assertIn('OpenStreetMap', result.layer.metadata().rights()[0])
        self.assertIn('ODbL', result.layer.metadata().licenses()[0])
        self.assertEqual(result.layer.customProperty('geolichen/osm_data_timestamp'), payload['osm3s']['timestamp_osm_base'])
        self.assertEqual(result.layer.customProperty('geolichen/osm_endpoint'), service.endpoint)

    def test_trail_network_wait_allows_queue_without_raising_server_query_budget(self):
        service = OsmTrailService()
        query = service.build_query((46.198, 10.473, 46.202, 10.476))
        self.assertIn('[timeout:25]', query)
        blocking = self.blocking_reply()
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport, 'Timer') as timer:
            payload, error, _ = service._download(query)
        self.assertIsNone(error)
        self.assertEqual(payload, {'elements': []})
        self.assertEqual(timer.call_args.args[0], 60)
        request = blocking.post.call_args.args[0]
        self.assertEqual(request.transferTimeout(), 61_000)
        # Short locality lookups retain the earlier bounded budget.
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport, 'Timer') as timer:
            OsmSearchGeometryService()._download('query')
        self.assertEqual(timer.call_args.args[0], 7)

    def test_explicit_network_wait_is_reported_on_cancellation(self):
        blocking = self.blocking_reply()
        blocking.post.side_effect = lambda *a, **kw: kw['feedback'].cancel()
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport, 'Timer') as timer:
            payload, error, _ = overpass_transport.download_overpass(
                'query', ('http://localhost/slow',), 25, wait_timeout_s=60)
        self.assertIsNone(payload)
        self.assertIn('(60 s)', error)
        timer.return_value.cancel.assert_called_once()

    def test_laghetto_and_laghetti_are_lakes(self):
        parser = SemanticLocalityParser()
        for name in ("Laghetto d’Avio", "Laghetto d'Avio", 'Laghetti di prova', 'Lago di prova'):
            with self.subTest(name=name):
                self.assertEqual(parser.parse(name).feature_type, 'lake')

    def test_lake_search_is_circle_on_selected_point_even_with_bbox_or_osm_polygon(self):
        service = InitialBoundaryService()
        feature = {'text': "Laghetto d'Avio", 'center': [10.474471, 46.1997007],
                   'bbox': [10.473444, 46.1980992, 10.4756785, 46.201472]}
        original = copy.deepcopy(feature)
        with patch.object(service.osm_search_geometry_service, 'resolve') as lookup:
            extents = service.build_extents(feature, ref_type='hydro')
        lookup.assert_not_called()
        self.assertEqual(feature, original)
        resolved = extents['resolved_locality']
        # Preserve the independently resolved documentary rectangle.
        self.assertTrue(extents['documented_extent'].equals(service._bbox_geometry(feature)))
        search = QgsGeometry(extents['search_extent'])
        center = QgsGeometry.fromPointXY(QgsPointXY(*feature['center']))
        wgs = QgsCoordinateReferenceSystem('EPSG:4326')
        metric = local_metric_crs(center.asPoint())
        transform = QgsCoordinateTransform(wgs, metric, QgsProject.instance())
        search.transform(transform)
        center.transform(transform)
        self.assertLess(search.centroid().distance(center), 0.001)
        for vertex in search.vertices():
            self.assertAlmostEqual(QgsGeometry.fromPointXY(QgsPointXY(vertex)).distance(center), 1500, places=3)
        self.assertFalse(resolved.provenance['osm_search_geometry_used'])
        self.assertEqual(resolved.search_geometry.metadata['resolution_order'], 'circular_locality_policy')

    def test_lake_without_bbox_uses_same_circle_policy(self):
        service = InitialBoundaryService()
        feature = {'text': 'Lago di prova', 'center': [10.474471, 46.1997007]}
        with patch.object(service.osm_search_geometry_service, 'resolve') as lookup:
            extents = service.build_extents(feature, ref_type='hydro')
        lookup.assert_not_called()
        self.assertEqual('semantic_lake_point_buffer_1500m', extents['search_extent_strategy'])
        self.assertTrue(extents['search_extent'].isGeosValid())

    def test_sauris_circle_contains_lake_envelope_and_margin(self):
        from geolichen.services.provenance_reporting_service import ProvenanceReportingService

        service = InitialBoundaryService()
        # Photon evidence for the selected OSM reservoir, from the profile cache.
        feature = {'text': 'Lago di Sauris', 'center': [12.7150917, 46.4491864],
                   'bbox': [12.6960461, 46.442283, 12.7366798, 46.4560712]}
        extents = service.build_extents(feature, ref_type='hydro')
        metadata = extents['resolved_locality'].search_geometry.metadata
        radius = metadata['adaptive_buffer_plan']['selected_radius_m']
        self.assertIn('expanded_to_source_extent', metadata['adaptive_buffer_plan']['reasons'])
        self.assertEqual(radius, metadata['adaptive_search_geometry_result']['point_radius_m'])
        self.assertGreater(radius, 2300)
        self.assertLess(radius, 2500)
        center = QgsPointXY(*feature['center'])
        metric = local_metric_crs(center)
        transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'), metric, QgsProject.instance())
        extent = QgsGeometry.fromRect(QgsRectangle(*feature['bbox']))
        extent.transform(transform)
        center_m = QgsGeometry.fromPointXY(transform.transform(center))
        farthest = max(center_m.distance(QgsGeometry.fromPointXY(QgsPointXY(vertex))) for vertex in extent.vertices())
        self.assertAlmostEqual(radius - farthest, 500, places=3)
        self.assertTrue(extents['search_extent'].contains(extents['documented_extent']))
        context = SimpleNamespace(resolved_locality=extents['resolved_locality'])
        report = ProvenanceReportingService().build_provenance({}, [], locality_context=context)
        self.assertEqual(report['locality']['automatic_radius_plan']['selected_radius_m'], radius)
        self.assertEqual(report['locality']['automatic_radius_policy_version'], '15.6.79')

    def test_areal_extent_respects_cap_and_ignores_envelopes_away_from_anchor(self):
        service = InitialBoundaryService()
        feature = {'text': 'Lago di prova', 'center': [10.474471, 46.1997007],
                   'bbox': [10.30, 46.18, 10.60, 46.22]}
        extents = service.build_extents(feature, ref_type='hydro')
        plan = extents['resolved_locality'].search_geometry.metadata['adaptive_buffer_plan']
        self.assertEqual(plan['selected_radius_m'], 5000)
        self.assertIn('point_radius_capped', plan['reasons'])
        feature.update(bbox=[10.50, 46.19, 10.55, 46.23], accuracy_m=1600)
        extents = service.build_extents(feature, ref_type='hydro')
        plan = extents['resolved_locality'].search_geometry.metadata['adaptive_buffer_plan']
        self.assertEqual(plan['selected_radius_m'], 1600)
        self.assertNotIn('expanded_to_source_extent', plan['reasons'])

    def test_all_locality_types_use_semantic_circles_and_preserve_documentary_extent(self):
        service = InitialBoundaryService()
        for name, ref_type, radius in (
                ('Bosco di prova', 'forest_area', 1000), ('Valle di prova', 'valley', 1500),
                ('P.so Rolle', 'pass', 1000), ('Cima di prova', 'summit_peak', 500),
                ('Monte di prova', 'mountain_area', 1000), ('Torrente di prova', 'hydro', 750),
                ('Comune di prova', 'municipality', 2000), ('Rifugio di prova', 'refuge_malga', 500),
                ('Sentiero di prova', 'trail', 750), ('Luogo di prova', 'locality', 1000),
                ('Poggio di prova', 'hill', 1000), ('Massiccio di prova', 'mountain_group', 2500),
                ('Alpeggio di prova', 'meadow', 750), ('Ghiacciaio di prova', 'glacier', 1000),
                ('Strada di prova', 'road', 750), ('Cappella di prova', 'church', 300),
                ('Cresta di prova', 'ridge', 750)):
            with self.subTest(name=name):
                feature = {'text': name, 'center': [10.475, 46.195],
                           'bbox': [10.473, 46.193, 10.477, 46.197]}
                with patch.object(service.osm_search_geometry_service, 'resolve') as lookup:
                    extents = service.build_extents(feature, ref_type=ref_type)
                lookup.assert_not_called()
                search = QgsGeometry(extents['search_extent'])
                center = QgsGeometry.fromPointXY(QgsPointXY(*feature['center']))
                transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),
                                                   local_metric_crs(center.asPoint()), QgsProject.instance())
                search.transform(transform); center.transform(transform)
                self.assertLess(search.centroid().distance(center), .001)
                for vertex in search.vertices():
                    self.assertAlmostEqual(QgsGeometry.fromPointXY(QgsPointXY(vertex)).distance(center), radius, places=3)
                self.assertEqual(extents['resolved_locality'].search_geometry.metadata['resolution_order'],
                                 'circular_locality_policy')
                if ref_type == 'municipality':
                    self.assertTrue(extents['documented_extent'].equals(service._bbox_geometry(feature)))
                    diagnostic = extents['resolved_locality'].provenance['administrative_geometry_diagnostics']
                    self.assertFalse(diagnostic['osm_lookup_attempted'])

    def test_underlying_reply_timeout_cannot_be_mistaken_for_empty_success(self):
        blocking = self.blocking_reply()
        blocking.reply.return_value.error.return_value = QNetworkReply.NetworkError.TimeoutError
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking):
            payload, error, _ = overpass_transport.download_overpass('query', ('http://localhost/slow',), 25,
                                                                     wait_timeout_s=60)
        self.assertIsNone(payload)
        self.assertIn('Tempo limite', error)

    def test_overpass_refusal_stops_fallback_and_shares_cooldown(self):
        overpass_transport._cooldown_until.clear()
        self.addCleanup(overpass_transport._cooldown_until.clear)
        blocking = self.blocking_reply(status=429)
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking):
            first = OsmTrailService()._download('query')
            second = OsmSearchGeometryService()._download('query')
        self.assertIsNone(first[0])
        self.assertIn('429', first[1])
        self.assertIn('sospeso', second[1])
        self.assertEqual(blocking.post.call_count, 1)

    def test_overpass_partial_timeout_response_is_not_a_success(self):
        blocking = self.blocking_reply(payload={'elements': [], 'remark': 'runtime error: Query timed out'})
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking):
            payload, error, endpoint = OsmTrailService()._download('query')
        self.assertIsNone(payload)
        self.assertIn('Query timed out', error)

    def test_selected_dresel_busy_response_does_not_rotate_to_other_hosts(self):
        busy = self.blocking_reply(status=502)
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=busy) as factory:
            payload, error, endpoint = OsmTrailService()._download('query')
        self.assertIsNone(payload)
        self.assertEqual(factory.call_count, 1)
        self.assertEqual(endpoint, OsmTrailService.DEFAULT_ENDPOINT)
        self.assertIn('502', error)
        self.assertIn('server occupato', error)

    def test_busy_backoff_is_shared_across_queries_clients_and_does_not_wait(self):
        blocking = self.blocking_reply(status=502)
        endpoints = ('http://localhost/busy',)
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport.time, 'monotonic', return_value=100):
            first = overpass_transport.download_overpass('one area', endpoints, 5)
            second = overpass_transport.download_overpass('another area', endpoints, 5)
        self.assertIn('sospeso per 60 s', first[1])
        self.assertIn('Pausa progressiva', second[1])
        self.assertEqual(blocking.post.call_count, 1)
        self.assertEqual(overpass_transport._busy_backoff[endpoints[0]][0], 1)
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport.time, 'monotonic', return_value=161):
            third = overpass_transport.download_overpass('third area', endpoints, 5)
        self.assertIn('sospeso per 120 s', third[1])
        self.assertEqual(blocking.post.call_count, 2)

    def test_busy_backoff_caps_at_fifteen_minutes_and_success_resets_it(self):
        endpoint = 'http://localhost/busy'
        busy, good = self.blocking_reply(status=502), self.blocking_reply()
        now = 100
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=busy):
            for delay in (60, 120, 240, 480, 900, 900):
                with patch.object(overpass_transport.time, 'monotonic', return_value=now):
                    _, error, _ = overpass_transport.download_overpass('query', (endpoint,), 5)
                self.assertIn(f'sospeso per {delay} s', error)
                now += delay + 1
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=good), \
             patch.object(overpass_transport.time, 'monotonic', return_value=now):
            self.assertIsNone(overpass_transport.download_overpass('query', (endpoint,), 5)[1])
        self.assertNotIn(endpoint, overpass_transport._busy_backoff)

    def test_retry_after_and_active_primary_backoff_respect_existing_alternative(self):
        busy, good = self.blocking_reply(status=503), self.blocking_reply()
        busy.reply.return_value.rawHeader.return_value = b'1800'
        endpoints = ('http://localhost/primary', 'http://localhost/alternative')
        with patch.object(overpass_transport.time, 'monotonic', return_value=100), \
             patch.object(overpass_transport, 'QgsBlockingNetworkRequest', side_effect=[busy, good, good]) as factory:
            self.assertIsNone(overpass_transport.download_overpass('query', endpoints, 5)[1])
            self.assertIsNone(overpass_transport.download_overpass('another area', endpoints, 5)[1])
        self.assertEqual(factory.call_count, 3)
        self.assertEqual(overpass_transport._busy_backoff[endpoints[0]][1], 1900)
        good.reply.return_value.rawHeader.return_value = formatdate(1900, usegmt=True).encode()
        with patch.object(overpass_transport.time, 'time', return_value=100):
            self.assertEqual(overpass_transport._retry_after(good.reply()), 1800)
        for value in (b'', b'garbage', b'-1'):
            good.reply.return_value.rawHeader.return_value = value
            self.assertEqual(overpass_transport._retry_after(good.reply()), 0)

    def test_rate_limit_retry_after_stops_all_fallback(self):
        limited = self.blocking_reply(status=429)
        limited.reply.return_value.rawHeader.return_value = b'3600'
        with patch.object(overpass_transport.time, 'monotonic', return_value=100), \
             patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=limited):
            overpass_transport.download_overpass('query', ('http://localhost/one', 'http://localhost/two'), 5)
        self.assertEqual(limited.post.call_count, 1)
        self.assertEqual(overpass_transport._cooldown_until['http://localhost/one'], 3700)

    def test_overpass_deadline_cancellation_is_reported_and_timer_is_cleaned(self):
        blocking = self.blocking_reply()
        def canceled(*args, **kwargs):
            kwargs['feedback'].cancel()
            return 0
        blocking.post.side_effect = canceled
        with patch.object(overpass_transport, 'QgsBlockingNetworkRequest', return_value=blocking), \
             patch.object(overpass_transport, 'Timer') as timer:
            payload, error, _ = overpass_transport.download_overpass('query', ('http://localhost/slow',), 5)
        self.assertIsNone(payload)
        self.assertIn('Tempo limite', error)
        timer.return_value.start.assert_called_once()
        timer.return_value.cancel.assert_called_once()

    def test_valid_trails_cache_kept_but_partial_cache_ignored(self):
        service = OsmTrailService()
        path = Path(self.temp.name) / 'response.json'
        for value in ({'elements': [], 'remark': 'runtime error'}, {'error': 'bad response'}, []):
            path.write_text(json.dumps(value))
            self.assertIsNone(service._read_cache(str(path)))
        path.write_text('{"elements":[]}')
        self.assertEqual(service._read_cache(str(path)), {'elements': []})

    def test_trail_legend_and_summary_distinguish_paths_tracks_and_roads(self):
        payload = self.trail_payload([
            [(10.199, 46.05), (10.201, 46.05)],
            [(10.199, 46.0501), (10.201, 46.0501)],
            [(10.199, 46.0502), (10.201, 46.0502)]])
        payload['elements'][1]['tags']['highway'] = 'track'
        payload['elements'][2]['tags']['highway'] = 'service'
        layer, count, _ = OsmTrailService()._parse_to_layer(payload)
        self.assertEqual(count, 3)
        renderer = layer.renderer()
        self.assertEqual(renderer.type(), 'categorizedSymbol')
        self.assertEqual(renderer.classAttribute(), 'highway')
        self.assertEqual({cat.value() for cat in renderer.categories()}, {'path', 'track', 'service'})
        self.assertEqual(len({cat.symbol().color().name() for cat in renderer.categories()}), 3)
        summary = OsmTrailService.layer_summary(layer)
        self.assertIn('pedonali/equestri: 1', summary)
        self.assertIn('piste: 1', summary)
        self.assertIn('strade di accesso: 1', summary)

    def test_access_roads_alone_do_not_claim_pedestrian_paths(self):
        payload = self.trail_payload([[(10.199, 46.05), (10.201, 46.05)]])
        payload['elements'][0]['tags']['highway'] = 'service'
        layer, _, _ = OsmTrailService()._parse_to_layer(payload)
        summary = OsmTrailService.layer_summary(layer)
        self.assertIn('pedonali/equestri: 0', summary)
        self.assertIn('Nessun sentiero pedonale', summary)

    def test_expired_identical_trail_cache_recovers_after_502_without_refreshing_age(self):
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.203, 46.05)]])
        path = Path(self.temp.name) / 'archive.json'
        path.write_text(json.dumps(payload))
        old_time = time.time() - 2 * 86400
        os.utime(path, (old_time, old_time))
        original = path.read_bytes()
        with patch.object(service, '_cache_path', return_value=str(path)), \
             patch.object(service, '_download', return_value=(None, 'Overpass HTTP 502: server occupato', service.endpoint)) as download:
            first = service.fetch(geometry)
            second = service.fetch(geometry)
        self.assertTrue(first.success, first.error)
        self.assertTrue(first.from_cache)
        self.assertIn('2.0 giorni', first.warning)
        self.assertIn('502', first.warning)
        self.assertTrue(second.success)
        self.assertEqual(download.call_count, 1)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mtime, old_time)
        self.assertTrue(Path(str(path) + '.coverage.json').is_file())
        self.assertTrue(first.layer.customProperty('geolichen/osm_archive_fallback'))
        feature = next(first.layer.getFeatures())
        self.assertLessEqual(feature.geometry().difference(geometry).length(), 1e-10)

    def test_partial_too_old_and_disabled_archives_are_not_recovered(self):
        service = OsmTrailService()
        path = Path(self.temp.name) / 'old.json'
        cases = [({'elements': [], 'remark': 'partial'}, 2), ({'elements': []}, 31)]
        for payload, days in cases:
            path.write_text(json.dumps(payload))
            stamp = time.time() - days * 86400
            os.utime(path, (stamp, stamp))
            self.assertIsNone(service._read_cache(str(path), allow_expired=True))
        path.write_text('{"elements":[]}')
        service.cache_ttl_hours = 0
        self.assertIsNone(service._read_cache(str(path), allow_expired=True))

    def test_failed_query_cooldown_expires_and_does_not_block_other_areas(self):
        service = OsmTrailService(query_margin_m=0)
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        other = QgsGeometry.fromRect(QgsRectangle(10.299, 46.049, 10.302, 46.052))
        with patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=self.temp.name), \
             patch.object(service, '_download', return_value=(None, 'Overpass HTTP 502', service.endpoint)) as download:
            with patch('geolichen.services.osm_trail_service.time.monotonic', return_value=100):
                self.assertFalse(service.fetch(geometry).success)
                repeated = service.fetch(geometry)
                self.assertIn('tra 60 s', repeated.error)
                self.assertEqual(download.call_count, 1)
                self.assertFalse(service.fetch(other).success)
                self.assertEqual(download.call_count, 2)
            with patch('geolichen.services.osm_trail_service.time.monotonic', return_value=161):
                self.assertFalse(service.fetch(geometry).success)
                self.assertEqual(download.call_count, 3)

    def test_fresh_cache_wins_over_previous_failure_cooldown(self):
        service = OsmTrailService(query_margin_m=0)
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        path = Path(self.temp.name) / 'new.json'
        payload = self.trail_payload([[(10.2, 46.05), (10.201, 46.05)]])
        with patch.object(service, '_cache_path', return_value=str(path)), \
             patch.object(service, '_download', return_value=(None, 'HTTP 502', service.endpoint)) as download:
            self.assertFalse(service.fetch(geometry).success)
            path.write_text(json.dumps(payload))
            result = service.fetch(geometry)
        self.assertTrue(result.success)
        self.assertTrue(result.from_cache)
        self.assertNotIn('non aggiornato', result.warning or '')
        self.assertEqual(download.call_count, 1)

    def store_covered_archive(self, service, bbox, payload, days=0):
        query = service.build_query(bbox)
        path = Path(service._cache_path(bbox, query))
        self.assertTrue(service._write_cache(str(path), payload))
        timestamp = time.time() - days * 86400
        os.utime(path, (timestamp, timestamp))
        service._write_coverage(str(path), bbox, query, service.endpoint)
        return path

    def test_fresh_covering_archive_reuses_without_network_and_reclips_after_restart(self):
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])
        path = self.store_covered_archive(service, (46.04, 10.19, 46.06, 10.21), payload)
        original, timestamp = path.read_bytes(), path.stat().st_mtime
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        # A new instance can recover metadata stored by a prior QGIS session.
        other = OsmTrailService(query_margin_m=0)
        with patch.object(other, '_download') as download:
            result = other.fetch(geometry)
        download.assert_not_called()
        self.assertTrue(result.success, result.error)
        self.assertTrue(result.from_cache)
        self.assertIn('copertura completa', result.warning)
        self.assertTrue(result.layer.customProperty('geolichen/osm_cache_covering_area'))
        feature = next(result.layer.getFeatures())
        self.assertLessEqual(feature.geometry().difference(geometry).length(), 1e-10)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mtime, timestamp)
        self.assertEqual(len(list(path.parent.glob('*.json'))), 2)

    def test_expired_covering_archive_recovers_after_failure_without_refreshing_it(self):
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])
        path = self.store_covered_archive(service, (46.04, 10.19, 46.06, 10.21), payload, days=2)
        timestamp = path.stat().st_mtime
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        with patch.object(service, '_download', return_value=(None, 'Overpass HTTP 502', service.endpoint)) as download:
            first = service.fetch(geometry)
            second = service.fetch(geometry)
        self.assertTrue(first.success, first.error)
        self.assertTrue(second.success, second.error)
        self.assertIn('2.0 giorni', first.warning)
        self.assertIn('non aggiornato', first.warning)
        self.assertTrue(first.layer.customProperty('geolichen/osm_archive_fallback'))
        self.assertEqual(path.stat().st_mtime, timestamp)
        self.assertEqual(download.call_count, 1)

    def test_incomplete_area_or_missing_provenance_cannot_prove_coverage(self):
        service = OsmTrailService(query_margin_m=0)
        # Long ways can cross a second area without proving all ways were queried there.
        payload = self.trail_payload([[(10.18, 46.05), (10.22, 46.05)]])
        path = self.store_covered_archive(service, (46.04, 10.19, 46.06, 10.20), payload)
        requested = (46.049, 10.199, 46.052, 10.202)
        self.assertIsNone(service._covering_cache(str(path.parent / 'other.json'), requested))
        Path(str(path) + '.coverage.json').unlink()
        self.assertIsNone(service._covering_cache(str(path.parent / 'other.json'), (46.049, 10.195, 46.052, 10.199)))

    def test_covering_archive_rejects_partial_response_bad_hash_and_false_metadata(self):
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])
        bbox = (46.04, 10.19, 46.06, 10.21)
        path = self.store_covered_archive(service, bbox, payload)
        requested = (46.049, 10.199, 46.052, 10.202)
        other = str(path.parent / 'other.json')
        metadata_path = Path(str(path) + '.coverage.json')
        original_metadata = json.loads(metadata_path.read_text())
        for field, value in (
                ('highways', ['service']), ('version', 'old'), ('endpoint', 'https://unrelated.invalid/api'),
                ('query_sha256', 'bad'), ('payload_sha256', 'bad'), ('payload_sha256', None), ('acquired_at', float('nan')),
                ('acquired_at', time.time() + 86400), ('bbox', [46.03, 10.18, 46.07, 10.22])):
            metadata = dict(original_metadata, **{field: value})
            metadata_path.write_text(json.dumps(metadata))
            with self.subTest(field=field, value=value):
                self.assertIsNone(service._covering_cache(other, requested))
        metadata_path.write_text(json.dumps(original_metadata))
        path.write_text(json.dumps(dict(payload, remark='partial runtime error')))
        service._write_coverage(str(path), bbox, service.build_query(bbox), service.endpoint)
        self.assertIsNone(service._covering_cache(other, requested))

    def test_covering_cache_rejects_old_or_disabled_data_and_prefers_recent_data(self):
        service = OsmTrailService(query_margin_m=0)
        payload = self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])
        old = self.store_covered_archive(service, (46.04, 10.19, 46.06, 10.21), payload, days=31)
        requested = (46.049, 10.199, 46.052, 10.202)
        other = str(old.parent / 'other.json')
        self.assertIsNone(service._covering_cache(other, requested, allow_expired=True))
        fresh = self.store_covered_archive(service, (46.03, 10.18, 46.07, 10.22), payload)
        self.assertEqual(service._covering_cache(other, requested)[1], str(fresh))
        service.cache_ttl_hours = 0
        self.assertIsNone(service._covering_cache(other, requested, allow_expired=True))

    def test_legacy_exact_cache_gains_coverage_without_rewriting_payload(self):
        service = OsmTrailService(query_margin_m=0)
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        bbox = (46.049, 10.199, 46.052, 10.202)
        path = Path(service._cache_path(bbox, service.build_query(bbox)))
        path.write_text(json.dumps(self.trail_payload([[(10.198, 46.05), (10.205, 46.05)]])))
        original, timestamp = path.read_bytes(), path.stat().st_mtime
        with patch.object(service, '_download') as download:
            result = service.fetch(geometry)
        self.assertTrue(result.success, result.error)
        download.assert_not_called()
        self.assertTrue(Path(str(path) + '.coverage.json').exists())
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mtime, timestamp)

    def test_trails_fetch_builds_real_line_attributes_and_reuses_cache(self):
        payload = {'elements': [{'type': 'way', 'id': 12345, 'tags': {
            'highway': 'path', 'name': 'Synthetic test trail', 'sac_scale': 'hiking'},
            'geometry': [{'lon': 10.2, 'lat': 46.05}, {'lon': 10.201, 'lat': 46.051}]}]}
        geometry = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.202, 46.052))
        service = OsmTrailService(query_margin_m=0)
        with patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=self.temp.name), \
             patch.object(service, '_download', return_value=(payload, None, service.endpoint)) as download:
            result = service.fetch(geometry)
            cached = service.fetch(geometry)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.feature_count, 1)
        feature = next(result.layer.getFeatures())
        self.assertEqual(feature['osm_id'], 12345)
        self.assertEqual(feature['sac_scale'], 'hiking')
        self.assertGreater(feature.geometry().length(), 0)
        self.assertTrue(cached.from_cache)
        self.assertEqual(download.call_count, 1)

    def test_large_dresel_area_merges_four_requests_and_caches_complete_result(self):
        service = OsmTrailService()
        # A synthetic provider reply keeps the live server out of this test.
        geometry = QgsGeometry.fromRect(QgsRectangle(9.7, 45.7, 10.7, 46.5))
        payload = self.trail_payload([[(10.2, 46.05), (10.3, 46.06)]])
        with patch.object(service, '_download', return_value=(payload, None, service.endpoint)) as download:
            result = service.fetch(geometry)
            cached = service.fetch(geometry)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.feature_count, 1)
        self.assertTrue(cached.from_cache)
        self.assertEqual(download.call_count, 4)
        self.assertEqual(len({call.args[0] for call in download.call_args_list}), 4)

    def test_failed_dresel_quadrant_does_not_publish_partial_data(self):
        service = OsmTrailService()
        geometry = QgsGeometry.fromRect(QgsRectangle(9.7, 45.7, 10.7, 46.5))
        payload = self.trail_payload([[(10.2, 46.05), (10.3, 46.06)]])
        responses = [(payload, None, service.endpoint), (None, 'HTTP 504', service.endpoint)]
        with patch.object(service, '_download', side_effect=responses) as download:
            result = service.fetch(geometry)
        self.assertFalse(result.success)
        self.assertIn('Sottoarea 2/4', result.error)
        self.assertIsNone(result.layer)
        self.assertEqual(download.call_count, 2)

    def test_locality_resolver_preserves_osm_polygon_geometry_and_cache(self):
        payload = {'elements': [{'type': 'way', 'id': 6789, 'tags': {
            'natural': 'water', 'name': 'Lago di prova'}, 'geometry': [
                {'lon': 10.199, 'lat': 46.049}, {'lon': 10.201, 'lat': 46.049},
                {'lon': 10.201, 'lat': 46.051}, {'lon': 10.199, 'lat': 46.051},
                {'lon': 10.199, 'lat': 46.049}]}]}
        anchor = QgsGeometry.fromPointXY(QgsPointXY(10.2, 46.05))
        service = OsmSearchGeometryService()
        with patch.object(QgsApplication, 'qgisSettingsDirPath', return_value=self.temp.name), \
             patch.object(service, '_download', return_value=(payload, None, service.endpoint)) as download:
            result = service.resolve('Lago di prova', 'lake', anchor)
            cached = service.resolve('Lago di prova', 'lake', anchor)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.osm_id, 6789)
        self.assertEqual(result.geometry_type.upper(), 'POLYGON')
        self.assertTrue(result.geometry.contains(anchor))
        self.assertTrue(cached.from_cache)
        self.assertEqual(download.call_count, 1)

    @staticmethod
    def trail_payload(lines):
        return {'elements': [{'type': 'way', 'id': index + 1,
                'tags': {'highway': 'path', 'name': f'Test trail {index}'},
                'geometry': [{'lon': x, 'lat': y} for x, y in coords]}
                for index, coords in enumerate(lines)]}

    def test_trails_are_clipped_to_circle_not_its_bounding_rectangle(self):
        buffer = QgsGeometry.fromPointXY(QgsPointXY(10.2, 46.05)).buffer(.001, 48)
        payload = self.trail_payload([
            [(10.198, 46.05), (10.202, 46.05)],
            [(10.2009, 46.0509), (10.20095, 46.05095)],
            [(10.21, 46.06), (10.22, 46.07)]])
        layer, count, warning = OsmTrailService()._parse_to_layer(payload, buffer)
        self.assertEqual(count, 1)
        trail = next(layer.getFeatures())
        self.assertEqual(trail['osm_id'], 1)
        self.assertAlmostEqual(trail.geometry().length(), .002, places=7)
        self.assertTrue(trail.geometry().difference(buffer).isEmpty())

    def test_clip_respects_holes_and_keeps_osm_identity_on_split_segments(self):
        buffer = QgsGeometry.fromWkt('POLYGON ((10.199 46.049,10.201 46.049,10.201 46.051,10.199 46.051,10.199 46.049),'
            '(10.1995 46.0495,10.2005 46.0495,10.2005 46.0505,10.1995 46.0505,10.1995 46.0495))')
        payload = self.trail_payload([[(10.198, 46.05), (10.202, 46.05)]])
        layer, count, warning = OsmTrailService()._parse_to_layer(payload, buffer)
        self.assertEqual(count, 2)
        self.assertEqual({f['osm_id'] for f in layer.getFeatures()}, {1})
        self.assertAlmostEqual(sum(f.geometry().length() for f in layer.getFeatures()), .001, places=7)

    def test_cached_response_is_reclipped_for_different_buffer_shape(self):
        polygon = QgsGeometry.fromRect(QgsRectangle(10.199, 46.049, 10.201, 46.051))
        circle = QgsGeometry.fromPointXY(QgsPointXY(10.2, 46.05)).buffer(.001, 48)
        payload = self.trail_payload([[(10.2009, 46.0509), (10.20095, 46.05095)]])
        service = OsmTrailService(query_margin_m=0)
        with patch.object(service, '_cache_path', return_value=str(Path(self.temp.name) / 'shared.json')), \
             patch.object(service, '_download', return_value=(payload, None, service.endpoint)) as download:
            first = service.fetch(polygon)
            second = service.fetch(circle)
        self.assertTrue(first.success, first.error)
        self.assertEqual(first.feature_count, 1)
        self.assertTrue(second.from_cache)
        self.assertEqual(second.feature_count, 0)
        self.assertEqual(download.call_count, 1)

    def test_corrupt_way_is_not_joined_across_missing_or_nonfinite_coordinates(self):
        payload = self.trail_payload([[(10.199, 46.05), (float('nan'), 46.05), (10.201, 46.05)]])
        layer, count, warning = OsmTrailService()._parse_to_layer(payload)
        self.assertEqual(count, 0)
        self.assertIn('1 way', warning)


if __name__ == '__main__':
    app = QgsApplication([], False)
    app.initQgis()
    unittest.main(verbosity=2)
