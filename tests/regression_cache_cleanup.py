"""Disposable cache fixtures: scope, protected files, links and concurrent changes."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from qgis.core import QgsApplication

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('geolichen', ROOT/'__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(spec); sys.modules['geolichen'] = package; spec.loader.exec_module(package)
from geolichen.services.cache_cleanup_service import CacheCleanupService, CacheEntry


class CacheCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.service = CacheCleanupService(self.root)

    def file(self, name, data=b'fixture'):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);return path

    def cache(self, folder, extension='json', letter='a'):
        return self.file(folder+'/'+letter*64+'.'+extension)

    def test_only_known_cache_files_are_previewed_and_deleted(self):
        expected=[]
        for _,folder,_,dataset in self.service.RULES:
            if folder=='geolichen':path=self.file(folder+'/italic_cache.json')
            elif 'tinitaly' in folder:path=self.cache(folder,'tif')
            elif 'fitoclimate' in folder:path=self.cache(folder,'geojson')
            else:path=self.cache(folder)
            expected.append(path)
        outsiders=[self.file(n) for n in ('geolichen/confirmed_localities.json','geolichen/italic_snapshots.json',
            'geolichen/italic_taxon_index.sqlite','geolichen/manual_dem.tif','data/records.csv',
            'geolichen/photon_cache/readme.json','geolichen/tinitaly_dem/manual.tif')]
        plan=self.service.scan();self.assertEqual({x.path for x in plan['entries']},set(expected))
        result=self.service.clear(plan['entries']);self.assertEqual(result['removed'],len(expected))
        self.assertTrue(all(p.exists() for p in outsiders))
        self.assertTrue((self.root/'geolichen/tinitaly_dem').is_dir())

    def test_loaded_raster_and_its_metadata_and_overview_are_protected(self):
        folder='geolichen/tinitaly_dem'
        raster=self.cache(folder,'tif');meta=self.cache(folder);overview=self.cache(folder,'tif.ovr')
        other=self.cache(folder,'tif',letter='b')
        plan=self.service.scan([raster])
        self.assertEqual({x.path for x in plan['protected']},{raster,meta,overview})
        self.assertEqual([x.path for x in plan['entries']],[other])
        self.service.clear(plan['entries'],[raster])
        self.assertTrue(all(p.exists() for p in (raster,meta,overview)));self.assertFalse(other.exists())

    def test_manual_dataset_path_is_protected_even_without_project_layer(self):
        path=self.cache('geolichen/fitoclimate','geojson');meta=self.cache('geolichen/fitoclimate')
        plan=self.service.scan([path]);self.assertEqual(len(plan['entries']),0)
        self.assertEqual({x.path for x in plan['protected']},{path,meta})

    def test_entire_folder_can_be_retained_when_indirect_sources_are_uncertain(self):
        folder=self.root/'geolichen/tinitaly_dem'
        path=self.cache('geolichen/tinitaly_dem','tif')
        self.assertEqual(len(self.service.scan([folder])['entries']),0)
        self.assertTrue(path.exists())

    def test_response_only_selection_keeps_numeric_and_vector_datasets(self):
        response=self.cache('geolichen/photon_cache')
        dem=self.cache('geolichen/tinitaly_dem','tif')
        climate=self.cache('geolichen/fitoclimate','geojson')
        plan=self.service.scan();entries=[x for x in plan['entries'] if not x.dataset]
        self.service.clear(entries)
        self.assertFalse(response.exists());self.assertTrue(dem.exists());self.assertTrue(climate.exists())

    def test_new_and_changed_files_after_preview_are_not_deleted(self):
        first=self.cache('geolichen/photon_cache');plan=self.service.scan()
        first.write_bytes(b'changed after preview')
        second=self.cache('geolichen/photon_cache',letter='b')
        result=self.service.clear(plan['entries'])
        self.assertEqual(result['removed'],0);self.assertEqual(result['skipped'],1)
        self.assertTrue(first.exists());self.assertTrue(second.exists())

    def test_new_project_protection_after_preview_wins(self):
        path=self.cache('geolichen/fitoclimate','geojson');plan=self.service.scan()
        result=self.service.clear(plan['entries'],[path])
        self.assertEqual(result['removed'],0);self.assertEqual(result['skipped'],1)
        self.assertTrue(path.exists())

    def test_symlink_file_and_folder_are_not_followed(self):
        outside=self.file('private/data.json')
        folder=self.root/'geolichen/photon_cache';folder.mkdir(parents=True)
        (folder/('a'*64+'.json')).symlink_to(outside)
        trails=self.root/'geolichen_cache/osm_trails';trails.parent.mkdir(parents=True)
        trails.symlink_to(outside.parent,target_is_directory=True)
        self.assertEqual(self.service.scan()['entries'],[])
        self.assertTrue(outside.exists())

    def test_symlink_replacement_after_preview_is_not_deleted(self):
        path=self.cache('geolichen/photon_cache');plan=self.service.scan()
        outside=self.file('private/source.json');path.unlink();path.symlink_to(outside)
        result=self.service.clear(plan['entries'])
        self.assertEqual(result['removed'],0);self.assertTrue(outside.exists());self.assertTrue(path.is_symlink())

    def test_injected_arbitrary_preview_entry_is_rejected(self):
        path=self.file('private/source.json')
        fake=CacheEntry(path,'Photon',False,path.stat().st_size,self.service._identity(path))
        result=self.service.clear([fake]);self.assertEqual(result['removed'],0);self.assertTrue(path.exists())

    def test_access_error_is_reported_without_claiming_deletion(self):
        path=self.cache('geolichen/photon_cache');plan=self.service.scan()
        with patch.object(Path,'unlink',side_effect=PermissionError('fixture')):
            result=self.service.clear(plan['entries'])
        self.assertEqual(result['removed'],0);self.assertTrue(result['errors']);self.assertTrue(path.exists())

    def test_cache_coverage_sidecar_is_removed_with_osm_response(self):
        response=self.cache('geolichen_cache/osm_trails');meta=self.file(str(response.relative_to(self.root))+'.coverage.json')
        result=self.service.clear(self.service.scan()['entries'])
        self.assertEqual(result['removed'],2);self.assertFalse(meta.exists())


if __name__ == '__main__':
    app=QgsApplication([],False)
    unittest.main()
