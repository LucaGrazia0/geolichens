"""Compact the Province of Bolzano's cartographic place names for offline use."""
import argparse
import json
from pathlib import Path

from osgeo import ogr, osr


SOURCE = 'https://natura-territorio.provincia.bz.it/it/dataset-toponomastico-cartografico-provinciale'


def build(source, destination):
    dataset = ogr.Open(str(source))
    if dataset is None:
        raise ValueError('Impossibile aprire lo shapefile toponomastico.')
    layer = dataset.GetLayer()
    projected = osr.SpatialReference()
    projected.ImportFromEPSG(25832)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    for crs in (projected, wgs84):
        crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(projected, wgs84)
    entries = []
    outside = 0
    for feature in layer:
        fields = {name: feature.GetFieldAsString(name).strip() for name in (
            'ORT_NAME_I', 'ORT_NAME_D', 'BEZEICH_DE', 'BEZEICH_IT', 'IGM',
        )}
        italian = fields['ORT_NAME_I'] or fields['IGM'] or fields['BEZEICH_IT']
        geom = feature.GetGeometryRef()
        if not italian or geom is None or geom.IsEmpty():
            continue
        aliases = list(dict.fromkeys(filter(None, (fields['ORT_NAME_D'], fields['BEZEICH_DE'],
                                                   fields['BEZEICH_IT'], fields['IGM']))))
        lon, lat, _ = transform.TransformPoint(geom.GetX(), geom.GetY())
        if not (10.4 < lon < 12.6 and 46.0 < lat < 47.2):
            outside += 1
            continue
        entries.append([italian, [name for name in aliases if name != italian], round(lon, 6), round(lat, 6),
                        feature.GetFieldAsInteger('GEM'), feature.GetFieldAsInteger('UNKAT_ID')])
    if not entries:
        raise ValueError('Il catalogo non contiene toponimi italiani.')
    payload = {'source': SOURCE, 'rows': sorted(entries)}
    destination.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'{len(entries)} toponimi, {outside} fuori estensione: {destination}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    options = parser.parse_args()
    build(options.source, options.destination)
