"""Explicit Dresel extract selection; no inferred global coverage."""
DRESEL_REGIONS = (
    ('Europa', 'https://ovp.dresel.systems/api/interpreter'),
    ('Nordamerica', 'https://ovp.dresel.systems/api-na/interpreter'),
    ('America centrale', 'https://ovp.dresel.systems/api-ca/interpreter'),
    ('Sudamerica', 'https://ovp.dresel.systems/api-sa/interpreter'),
    ('Asia', 'https://ovp.dresel.systems/api-as/interpreter'),
    ('Africa', 'https://ovp.dresel.systems/api-af/interpreter'),
    ('Oceania', 'https://ovp.dresel.systems/api-oc/interpreter'),
)
DEFAULT_ENDPOINT = DRESEL_REGIONS[0][1]
LEGACY_GLOBAL_ENDPOINTS = (
    'https://overpass-api.de/api/interpreter',
    'https://overpass.private.coffee/api/interpreter',
)
LEGACY_UNKNOWN_ENDPOINT = 'legacy:overpass-global-unknown'
OSM_COPYRIGHT_URL = 'https://www.openstreetmap.org/copyright'
OSM_LICENSE_URL = 'https://opendatacommons.org/licenses/odbl/1-0/'


def region_name(endpoint):
    return dict((url, label) for label, url in DRESEL_REGIONS).get(endpoint, '')
