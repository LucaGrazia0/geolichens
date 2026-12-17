"""Conservative locality selection and per-record commits for a prepared table."""
from pathlib import Path
import re

from qgis.core import QgsVectorLayer, QgsVariantUtils

from ..core.locality_names import distinctive_tokens, name_variants, normalize_name
from .herbarium_transcription_service import (
    administrative_context, locality_without_administration, matches_administration, route_references,
)
from .specimen_table_service import (
    FAILED, READY, RECORD_METADATA, RESULT_FIELDS, REVIEW, STRINGS, TEMPLATE_FIELDS, TEMPLATE_NAMES,
)


RELATIVE = re.compile(r'\b(?:presso|lungo|tra|fra|vicino|sopra|sotto|verso|dintorni|margine|pendici|'
                      r'versante|sentiero|mulattiera|secus|zwischen|ober|unter|sud|nord|est|ovest|'
                      r'westlich|östlich|nördlich|südlich|exponierte|exposed|near|above|below)\b|\d|[;,?()]', re.I)
GENERIC = re.compile(r'^(?:s\.?l\.?|n\.?d\.?|null|nessuna località|località ignota|località non indicata|'
                     r'area sconosciuta|estero|italia|italy|italien|alpi|montagna|bosco|sentiero)$', re.I)


def locality_preflight(locality, municipality='', area=''):
    locality = str(locality or '').strip(' .?')
    name = locality_without_administration(locality)
    if (not name or GENERIC.fullmatch(locality) or
            normalize_name(locality) in {normalize_name(municipality), normalize_name(area)}):
        return 'Il cartellino richiede un nome di località più preciso.'
    return ''


def choose_locality(result, locality, municipality, area='', *, cache_only=False):
    candidates = getattr(result, 'candidates', ()) or []
    if not candidates and result is not None and result.feature:
        candidates = [result.feature]
    archive = [candidate for candidate in candidates if candidate.get('_geolichen_confirmed_locality')]
    if len(archive) == 1 and archive[0].get('_geolichen_municipality_match') != 'outside':
        accepted = archive[0]
    else:
        places = [str(candidate.get('place_name') or candidate.get('text') or '') for candidate in candidates[:4]]
        detail = ' · '.join(dict.fromkeys(value for value in places if value))
        if candidates:
            detail = f'Località da verificare. Proposte: {detail}'
        else:
            detail = ('Cache e archivio senza una corrispondenza. Cerca e conferma la località della riga.'
                      if cache_only else str(getattr(result, 'error', None) or 'Nessuna località corrispondente.'))
        if route := route_references(locality or ''):
            return None, f'Percorso tra {route[0]} e {route[1]} da verificare sulla mappa. {detail}'
        town = normalize_name(municipality)
        province, region = administrative_context(locality or '', area)
        name = locality_without_administration(locality or '')
        variants = {normalize_name(value) for value in name_variants(name)}
        if (archive or not (town or province or region) or not distinctive_tokens(name, municipality)
                or RELATIVE.search(name) or getattr(result, 'error', None)):
            return None, detail
        exact = [candidate for candidate in candidates
                 if normalize_name(candidate.get('text')) in variants
                 and not candidate.get('_geolichen_area_expanded')
                 and _matches_context(candidate, town, province, region)]
        if len(exact) != 1:
            return None, detail
        accepted = exact[0]
    result.feature = accepted
    result.ok = True
    result.matched_source = accepted.get('_geolichen_ref_type') or result.matched_source
    return result, ''


def _matches_context(candidate, town, province, region):
    props = candidate.get('properties') or {}
    match = candidate.get('_geolichen_municipality_match')
    if (match == 'outside' or set(candidate.get('place_type') or ()) & {'municipality', 'region', 'street'}
            or props.get('osm_key') in ('office', 'highway', 'railway', 'boundary')
            or props.get('osm_value') == 'townhall'):
        return False
    if town:
        return match == 'inside' or town == normalize_name(props.get('city'))
    return matches_administration(props, province, region)


def is_work_table(layer):
    if not (isinstance(layer, QgsVectorLayer) and layer.isValid() and layer.providerType() == 'ogr'
            and Path(layer.source().split('|', 1)[0]).suffix.casefold() == '.gpkg'):
        return False
    names = set(layer.fields().names())
    return names.issuperset((*TEMPLATE_FIELDS, *RECORD_METADATA)) or names.issuperset((*STRINGS, *RESULT_FIELDS))


def save_result(layer, feature_id, values):
    if not is_work_table(layer) or layer.isEditable() or not layer.startEditing():
        raise ValueError('Chiudi la modalità modifica della tabella di lavoro prima di riprendere.')
    try:
        for field, value in values.items():
            index = layer.fields().indexOf(field)
            if index < 0 and field in TEMPLATE_NAMES:
                index = layer.fields().indexOf(TEMPLATE_NAMES[field])
            if index < 0 or not layer.changeAttributeValue(feature_id, index, value):
                raise ValueError(f'Impossibile scrivere il campo {field}.')
        if not layer.commitChanges():
            raise ValueError(' · '.join(layer.commitErrors()))
    except Exception:
        layer.rollBack()
        raise


def needs_processing(feature, retry_localities=False):
    state = feature['gl_stato']
    x, y = feature['longitude'], feature['latitude']
    if not (QgsVariantUtils.isNull(x) and QgsVariantUtils.isNull(y)):
        return False
    if state in (READY, FAILED):
        return True
    if not retry_localities or state != REVIEW:
        return False
    note, detail = feature['gl_import_note'], feature['gl_dettaglio']
    if not QgsVariantUtils.isNull(note) and str(note).strip():
        return False
    return not QgsVariantUtils.isNull(detail) and str(detail).startswith((
        'Né comune', 'Nessuna località', 'Comune trovato', 'Località da verificare.',
        'Cache e archivio', 'Ricerca online Photon', 'Percorso tra ',
    ))
