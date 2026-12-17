"""Prepare a copy of specimen records for the ecological workflow."""
from collections import Counter
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCsException, QgsFeature, QgsField,
    QgsPointXY, QgsProject, QgsVariantUtils, QgsVectorFileWriter, QgsVectorLayer,
)

from ..core.locality_names import normalize_name
from ..core.south_tyrol_toponyms import localize_south_tyrol
from ..core.qgis_compat import FieldType
from . import herbarium_transcription_service as herbarium
from .field_mapper_service import FieldMapperService
from .specimen_label_service import PLAIN_PLACE, SpecimenLabelService, normalize_elevation
from .record_semantic_interpreter import RecordSemanticInterpreter
from .substrate_resolution_service import SubstrateResolutionService


INPUT_FIELDS = {
    'record_id': 'record_id', 'municipality': 'comune', 'locality': 'localita',
    'scientific_name': 'taxon', 'substrate': 'substrato', 'rock_type': 'roccia',
    'tree_type': 'forofita', 'elevation': 'quota', 'notes': 'note_ecologiche',
}
REVIEW = 'Da verificare'
MANUAL_REVIEW_DETAIL = 'Georeferenziazione manuale richiesta.'
READY = 'In coda'
DONE = 'Calcolato'
FAILED = 'Errore'
TABLE_NAME = 'campioni_geolichen'
RESULT_FIELDS = {
    'longitude': FieldType.Double, 'latitude': FieldType.Double, 'quota_dem': FieldType.Double,
    'incertezza_gbif_m': FieldType.Double, 'incertezza_modello_m': FieldType.Double,
    'gl_gss': FieldType.Double, 'gl_localita_esito': FieldType.String, 'gl_dettaglio': FieldType.String,
}
STRINGS = (*INPUT_FIELDS.values(), 'cartellino_originale', 'dati_origine', 'gl_import_note',
           'gl_stato', 'gl_id')
TRANSCRIPTION_STRINGS = (
    'gl_profilo_import', 'gl_traduzione', 'immagine_cartellino', 'taxon_originale', 'taxon_revisione',
    'localita_originale', 'localita_ricerca', 'substrato_originale', 'habitat_originale', 'habitat_cartellino',
    'quota_originale', 'esposizione_cartellino', 'lat_cartellino_originale',
    'lon_cartellino_originale', 'crs_cartellino', 'data_cartellino', 'raccoglitore', 'determinatore',
    'gl_fonti_lettura', 'substrato_interpretato', 'substrato_categoria_import',
)
TRANSCRIPTION_NUMBERS = ('lat_cartellino_dec', 'lon_cartellino_dec')
AMBIGUOUS_LOCALITY = re.compile(r'\?|\b(?:oppure|forse)\b', re.I)

TEMPLATE_FIELDS = {
    'record_id': 'record_id', 'Taxon': 'taxon', 'Località': 'localita', 'Comune': 'comune',
    'Area cartellino': 'area_cartellino', 'Substrato': 'substrato', 'Roccia': 'roccia',
    'Forofita (epifiti)': 'forofita', 'Quota': 'quota', 'Note': 'note_ecologiche',
    'quota_min_m': 'quota_min_m', 'quota_max_m': 'quota_max_m', 'riga_excel': 'riga_excel',
    'imageName': 'immagine_cartellino', 'specimenID': 'specimenID', 'verbatimIdentification': 'taxon_originale',
    'new_identification': 'taxon_revisione', 'localita_originale': 'localita_originale',
    'verbatim_substratum': 'substrato_originale', 'verbatimElevation': 'quota_originale',
    'habitat_originale': 'habitat_originale', 'verbatimEventDate': 'data_cartellino',
    'occurrenceRemarks': 'occurrenceRemarks', 'longitude': 'longitude', 'latitude': 'latitude',
    'quota_dem': 'quota_dem', 'inc_loc_m': 'incertezza_gbif_m', 'inc_geo_m': 'incertezza_modello_m',
}
TEMPLATE_NAMES = {key: name for name, key in TEMPLATE_FIELDS.items()}
TEMPLATE_INPUT_FIELDS = {role: TEMPLATE_NAMES[key] for role, key in INPUT_FIELDS.items()}
TEMPLATE_TYPES = {
    'quota_min_m': FieldType.Double, 'quota_max_m': FieldType.Double, 'riga_excel': FieldType.Int,
    **RESULT_FIELDS,
}
RECORD_METADATA = ('cartellino_originale', 'dati_origine', 'gl_import_note', 'gl_stato', 'gl_id',
                   'gl_gss', 'gl_localita_esito', 'gl_dettaglio')
AREA_WORDS = {
    'Carso triestino': r'Carso triestino|Triester Karst',
    'Alpi Carniche': r'Alpi Carniche|Carnic Alps|Karnische Alpen',
    'Alpi Giulie': r'Alpi Giulie|Julian Alps|Julische Alpen',
    'Alpi Bresciane': r'Alpi Brescia[ni][ei]|Brescian Alps',
    'Alpi Bergamasche': r'Alpi Bergamasche|Bergamasque Alps|Bergamasker Alpen',
    'Alpi Venoste': r'Alpi Venoste|Ötztal(?:er)? Alpen',
    'Prealpi Giulie': r'Prealpi Giulie',
    'Dolomiti': r'Dolomiten|Dolomites|Dolomiti',
    'Alto Adige': r'Bolzano(?:[ -]Alto Adige)?|Südtirol|South Tyrol|Alto Adige',
    'Val Venosta': r'Val Venosta|Vinschgau',
    'Val di Fassa': r'Val di Fassa|Fassatal',
    'Adamello': r'(?:Gruppo dell[’\x27])?Adamello',
    'Trentino': r'Trentino',
}
NAMED_AREA = re.compile(r'(?<![\w-])(?:' + '|'.join(
    f'(?P<area_{i}>{name})' for i, name in enumerate(AREA_WORDS.values())) + r')(?![\w-])', re.I)
TRIESTE_KARST = re.compile(r'\b(?:Trieste\b.+\b(?:Karst|Carso)\b|(?:Karst|Carso)\b.+\bTrieste)\b', re.I)
AREA_BOUNDARY = re.compile(r'\s*[,;:]\s*|(?<!(?i:Prov))\.\s+(?=[A-ZÀ-Ö])')
SUBSTRATE_LABELS = {'rock': 'Roccia', 'soil': 'Suolo', 'moss': 'Muschio'}


def stored_input_fields(layer):
    return TEMPLATE_INPUT_FIELDS if 'Località' in layer.fields().names() else INPUT_FIELDS


def template_values(row, substrates):
    """Project the parsed record into the workbook's public field order."""
    resolution = substrates.resolve(substrate=row.get('substrato'))
    category = SUBSTRATE_LABELS.get(resolution.group, row.get('substrato'))
    if resolution.group == 'lignicolous':
        category = 'Legno morto' if resolution.wood_condition == 'deadwood' else 'Legno'
    elif resolution.group == 'epiphyte':
        category = 'Scorza' if re.search(r'\b(?:corteccia|scorza)\b', category, re.I) else 'Epifita'
    return {name: category if name == 'Substrato' else row.get(key) for name, key in TEMPLATE_FIELDS.items()}


def locality_without_area(locality, area):
    """Keep local references and relative positions while removing broad headings."""
    parts = AREA_BOUNDARY.split(locality)
    remaining = [part for part in parts if part and normalize_name(part) != normalize_name(area)
                 and not NAMED_AREA.fullmatch(part)
                 and not (area == 'Carso triestino' and part.casefold() in ('karst', 'carso'))
                 and not re.fullmatch(r'Italia|(?:Prov\.?|Provincia)\s+\S+|Friuli', part, re.I)]
    specific = ', '.join(remaining)
    return specific if herbarium.search_references(specific) else locality


def quota_numbers(text):
    return [float(token.replace(',', '.')) for token in re.findall(r'(?<!\d)-?\d+(?:[.,]\d+)?', text)]


def as_text(value):
    return '' if QgsVariantUtils.isNull(value) else str(value).strip()


class SpecimenTableService:
    def __init__(self):
        self.substrates = SubstrateResolutionService()
        self.semantics = RecordSemanticInterpreter()
        self.reader = SpecimenLabelService(self.substrates)

    def _mapped_values(self, cells, mapping, label_field):
        suggested = FieldMapperService().suggest_mapping(cells).to_dict()
        requested = mapping.to_dict()
        assignments = Counter(name for name in requested.values() if name)
        known_roles = {name: role for role, name in suggested.items() if name}
        fields = {}
        for role, target in INPUT_FIELDS.items():
            field = requested[role]
            if ((field in known_roles and known_roles[field] != role)
                    or (role != 'locality' and (field == label_field or assignments[field] > 1))):
                field = None
            if not field or self.substrates.is_missing(cells.get(field)):
                field = suggested[role]
            fields[target] = field
        return {key: cells.get(field, '') for key, field in fields.items()}, fields

    @staticmethod
    def _pick_locality(values, fields, texts, parsed, label_field):
        source_field = fields['localita']
        if values['localita'] and source_field in parsed:
            return source_field, parsed[source_field][1]
        names = {}
        for name, (_, geographic, strong) in parsed.items():
            if geographic and strong:
                names.setdefault(normalize_name(geographic), name)
        named = list(names.values())
        if label_field in named:
            return label_field, parsed[label_field][1]
        if len(named) == 1:
            return named[0], parsed[named[0]][1]
        if label_field in parsed and parsed[label_field][1]:
            return label_field, parsed[label_field][1]
        plain = [name for name, (evidence, geographic, _) in parsed.items()
                 if name not in fields.values() and PLAIN_PLACE.fullmatch(geographic)
                 and (not evidence or not PLAIN_PLACE.fullmatch(texts[name]))]
        if len(plain) == 1:
            return plain[0], parsed[plain[0]][1]
        return None, ''

    def _prepare_coordinates(self, cells, values, evidence, conflicts, sources):
        latitude = cells.get('verbatimlatitude', '') or cells.get('lat_cartellino_originale', '')
        longitude = cells.get('verbatimlongitude', '') or cells.get('lon_cartellino_originale', '')
        candidates = [pair for pair, _ in evidence.get('coordinate', ())]
        if not (latitude or longitude):
            lat = evidence.get('lat_cartellino_originale', [])
            lon = evidence.get('lon_cartellino_originale', [])
            if len(lat) == 1 and len(lon) == 1:
                latitude, longitude = lat[0][0], lon[0][0]
                sources['coordinate_cartellino'] = [lat[0][1], lon[0][1]]
            elif len(candidates) == 1:
                latitude, longitude = candidates[0]
                sources['coordinate_cartellino'] = evidence['coordinate'][0][1]
        values.update(lat_cartellino_originale=latitude, lon_cartellino_originale=longitude)
        if latitude or longitude:
            coordinates = self._transcription_coordinates(latitude, longitude)
            if coordinates is None:
                conflicts.append('Coordinate del cartellino con formato o riferimento da verificare')
            else:
                values['lat_cartellino_dec'], values['lon_cartellino_dec'], values['crs_cartellino'] = coordinates
                conflicts.append('Coordinate originali presenti. Verifica prima di produrre una nuova stima')
        elif candidates or evidence.get('coordinate_incerte'):
            conflicts.append('Coordinate nel testo da verificare')

    @staticmethod
    def _transcription_coordinates(latitude, longitude):
        utm = herbarium.UTM.fullmatch(f'{latitude} {longitude}'.strip())
        if utm:
            zone, easting, northing = (int(utm[key]) for key in ('zone', 'easting', 'northing'))
            if not (1 <= zone <= 60 and 100000 <= easting < 900000 and 0 <= northing <= 10000000):
                return None
            epsg = (32600 if utm['band'].upper() >= 'N' else 32700) + zone
            try:
                transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem(f'EPSG:{epsg}'),
                                                   QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance())
                point = transform.transform(QgsPointXY(easting, northing))
                latitude = point.y()
                south = -80 + 8 * 'CDEFGHJKLMNPQRSTUVWX'.index(utm['band'].upper())
                north = 84 if utm['band'].upper() == 'X' else south + 8
                if south <= latitude <= north and -180 <= point.x() <= 180:
                    return latitude, point.x(), f'EPSG:{epsg} convertito in EPSG:4326'
            except (QgsCsException, ValueError):
                return None
            return None
        lat = herbarium.parse_angle(latitude, 'latitude')
        lon = herbarium.parse_angle(longitude, 'longitude')
        if lat is not None and lon is not None:
            return lat, lon, 'Datum del cartellino da verificare'
        return None

    def prepare_row(self, feature, mapping, label_field, row_number):
        source = {field.name(): feature[field.name()] for field in feature.fields()}
        originals = {name: None if QgsVariantUtils.isNull(value) else value for name, value in source.items()}
        cells = {name: as_text(value) for name, value in source.items()}
        cells = {name: value for name, value in cells.items() if value and name.casefold() != 'fid'}
        if not cells:
            return None
        values, fields = self._mapped_values(cells, mapping, label_field)
        by_name = {name.casefold(): value for name, value in cells.items()}
        sources = {key: name for key, name in fields.items() if values[key]}
        conflicts = []
        # Headers supply trustworthy standalone values. All text is also read
        # for evidence with its own semantic markers, including locality.
        parsed = {name: self.reader.read(text, standalone_support=name.casefold() not in ('habitat', 'habitat_cartellino'))
                  for name, text in cells.items()}
        for role in ('record_id', 'taxon', 'comune', 'substrato', 'roccia', 'forofita'):
            found, _, strong = parsed.get(fields[role], ({}, '', False))
            if strong and found:
                values[role] = ''
                sources.pop(role, None)
        evidence = {}
        for name, (found, _, _) in parsed.items():
            for key, observations in found.items():
                target = evidence.setdefault(key, [])
                for observation in observations:
                    if not any(item[0] == observation for item in target):
                        target.append((observation, name))

        original_habitat = by_name.get('habitat', '') or by_name.get('habitat_cartellino', '')
        original_substrate = values['substrato']
        original_quota = values['quota']
        original_taxon = by_name.get('verbatimidentification', '') or values['taxon']
        revision = by_name.get('new_identification', '')
        if revision and values['taxon'] in ('', original_taxon, revision):
            if herbarium.revised_taxon(revision):
                values['taxon'] = revision
                sources['taxon'] = 'new_identification'
            else:
                values['taxon'] = original_taxon
                conflicts.append('Revisione del taxon da verificare')

        locality_field, locality = self._pick_locality(values, fields, cells, parsed, label_field)
        original_locality = cells.get(locality_field, '') or values['localita']
        values['localita'] = locality or herbarium.translate_locality(values['localita'])
        if locality_field:
            sources['localita'] = locality_field
        elif sum(strong for _, _, strong in parsed.values()) > 1:
            conflicts.append('Più descrizioni geografiche nel cartellino')
        if self.substrates.is_missing(values['localita']) or AMBIGUOUS_LOCALITY.search(values['localita']):
            conflicts.append('Località assente o ambigua')
        if re.match(r"^\[FUORI DALL['’]AREA DI INTERESSE", original_locality, re.I):
            conflicts.append('Il foglio segnala una località fuori dall’area di interesse')

        for role in ('record_id', 'taxon', 'comune'):
            observations = evidence.get(role, [])
            unique = {normalize_name(value) for value, _ in observations}
            if len(unique) > 1 or (role == 'comune' and observations and values[role]
                                  and normalize_name(values[role]) not in unique):
                conflicts.append(f'Indicazioni di {role.replace("_", " ")} discordanti nel cartellino')
            if not values[role] and len(unique) == 1:
                values[role], sources[role] = observations[0]

        values['quota'] = normalize_elevation(original_quota) if original_quota else ''
        elevations = evidence.get('quota', [])
        levels = {tuple(quota_numbers(value)) for value, _ in elevations}
        if len(levels) > 1 or (values['quota'] and levels and tuple(quota_numbers(values['quota'])) not in levels):
            conflicts.append('Quote discordanti nel cartellino')
        if not values['quota'] and len(levels) == 1:
            values['quota'], sources['quota'] = elevations[0]
        if (original_quota and not normalize_elevation(original_quota)
                and (not values['quota'] or fields['quota'] != sources.get('quota'))):
            conflicts.append('Quota originale con unità o formato da verificare')

        values['substrato'] = herbarium.translate_ecology(original_substrate)
        supports = [(value, name, self.substrates.resolve(substrate=value))
                    for value, name in evidence.get('substrato', [])]
        groups = {item.group for _, _, item in supports if item.group != 'unknown'}
        typed = self.substrates.resolve(substrate=values['substrato'])
        if len(groups) > 1 or (typed.group != 'unknown' and groups and typed.group not in groups):
            conflicts.append('Substrati discordanti nel cartellino')
        if self.substrates.is_missing(values['substrato']) and len(groups) == 1:
            values['substrato'], sources['substrato'], typed = next(item for item in supports if item[2].group in groups)
        elif not values['substrato'] and len(supports) == 1:
            values['substrato'], sources['substrato'], typed = supports[0]
        if typed.group == 'unknown' and not self.substrates.is_missing(values['substrato']):
            conflicts.append('Supporto della trascrizione da verificare')
        support = self.substrates.support_text(typed)
        if typed.group == 'rock' and not values['roccia'] and self.semantics.rock_from_text(support):
            values['roccia'] = support
        if typed.group in ('lignicolous', 'epiphyte') and not values['forofita']:
            host = herbarium.LATIN_HOSTS.search(values['substrato'])
            if host:
                values['forofita'] = host.group()
            elif self.semantics.tree_from_text(support).get('tree_type'):
                values['forofita'] = support

        habitat = herbarium.translate_ecology(original_habitat)
        if not habitat and (matches := evidence.get('habitat_cartellino')):
            habitat = ' · '.join(value for value, _ in matches)
            sources['habitat_cartellino'] = list(dict.fromkeys(name for _, name in matches))
        area = by_name.get('area cartellino', '') or by_name.get('comprensorio', '')
        if not area:
            explicit = evidence.get('area_cartellino', ())
            if len(explicit) == 1:
                area, sources['area_cartellino'] = explicit[0]
            elif area_match := NAMED_AREA.search(original_locality):
                area = tuple(AREA_WORDS)[int(area_match.lastgroup.removeprefix('area_'))]
                sources['area_cartellino'] = locality_field
            elif TRIESTE_KARST.search(original_locality):
                area, sources['area_cartellino'] = 'Carso triestino', locality_field
        if area:
            values['localita'] = locality_without_area(values['localita'], area)
        values['localita'], bilingual_names, _ = localize_south_tyrol(
            values['localita'], f'{area}, {original_locality}')
        values['comune'], _, _ = localize_south_tyrol(values['comune'], f'{area}, {original_locality}')
        notes = values['note_ecologiche']
        if (fields['note_ecologiche'] or '').casefold() == 'occurrenceremarks':
            notes = ''
        detail = values['substrato']
        if typed.group != 'unknown' and detail.casefold() not in ('roccia', 'suolo', 'legno', 'legno morto',
                                                                  'muschio', 'scorza', 'corteccia', 'epifita'):
            detail = f'Substrato · {detail}'
        else:
            detail = ''
        values['note_ecologiche'] = ' · '.join(dict.fromkeys(filter(None, (notes, habitat, detail))))
        exposures = herbarium.explicit_exposures(original_habitat, original_substrate, original_locality,
                                                  *(cells[name] for name in parsed if name != locality_field))
        if len(exposures) > 1:
            conflicts.append('Esposizioni dichiarate non univoche')
        self._prepare_coordinates(by_name, values, evidence, conflicts, sources)
        if by_name.get('responsesuccess', '').casefold() in {'false', 'no', '0'} or by_name.get('errormessage'):
            conflicts.append('Trascrizione da controllare')

        translation = ''
        if any(herbarium.partial_ecology(value) for value in (values['substrato'], habitat)):
            translation = 'Terminologia ecologica tradotta in parte'
        elif bilingual_names:
            translation = 'Toponimi confrontati con la cartografia provinciale dell’Alto Adige'
        elif (original_substrate, original_habitat, original_locality) != (values['substrato'], habitat, values['localita']):
            translation = 'Terminologia riconosciuta e normalizzata'
        def verbatim(key, original):
            return original or next((value for value, _ in evidence.get(key, ())), '')

        date = by_name.get('verbatimeventdate', '') or next((value for value, _ in evidence.get('data_cartellino', [])
                                                          if re.search(r'\b\d{4}\b', value)), '')
        primary_label = cells.get(label_field, '') or original_locality
        levels = quota_numbers(values['quota'])
        record_line = by_name.get('riga_excel', '')
        values.update(gl_profilo_import=herbarium.PROFILE, gl_traduzione=translation,
                      area_cartellino=area, riga_excel=int(record_line) if record_line.isdigit() else row_number + 1,
                      quota_min_m=min(levels) if len(levels) == 2 else None,
                      quota_max_m=max(levels) if len(levels) == 2 else None,
                      specimenID=by_name.get('specimenid', ''),
                      occurrenceRemarks=by_name.get('occurrenceremarks', ''),
                      immagine_cartellino=by_name.get('imagename', ''), taxon_originale=verbatim('taxon', original_taxon),
                      taxon_revisione=revision, localita_originale=original_locality,
                      localita_ricerca=' | '.join(dict.fromkeys((*bilingual_names,
                                                               *herbarium.search_references(values['localita'])))),
                      substrato_originale=verbatim('substrato_originale', original_substrate),
                      habitat_originale=verbatim('habitat_originale', original_habitat),
                      habitat_cartellino=habitat, quota_originale=verbatim('quota_originale', original_quota),
                      esposizione_cartellino=next(iter(exposures)) if len(exposures) == 1 else '',
                      data_cartellino=date, raccoglitore=verbatim('raccoglitore', by_name.get('recordedby', '')),
                      determinatore=verbatim('determinatore', by_name.get('identifiedby', '')),
                      cartellino_originale=primary_label, gl_fonti_lettura=json.dumps(sources, ensure_ascii=False),
                      dati_origine=json.dumps(originals, ensure_ascii=False, default=str),
                      gl_id=f'GL-{row_number:07d}', gl_import_note=' · '.join(dict.fromkeys(conflicts)),
                      gl_stato=REVIEW if conflicts else READY)
        if self.substrates.is_missing(values['record_id']):
            values['record_id'] = values['gl_id']
        values['substrato_interpretato'] = values['substrato']
        return values

    def write(self, rows, path):
        target = Path(path)
        memory = QgsVectorLayer('None', TABLE_NAME, 'memory')
        provider = memory.dataProvider()
        rich = any(row.get('gl_profilo_import') == herbarium.PROFILE for row in rows)
        fields = [QgsField(name, TEMPLATE_TYPES.get(key, FieldType.String)) for name, key in TEMPLATE_FIELDS.items()]
        fields += [QgsField(name, RESULT_FIELDS.get(name, FieldType.String)) for name in RECORD_METADATA]
        if rich:
            fields += [QgsField(name, FieldType.String) for name in TRANSCRIPTION_STRINGS if name not in TEMPLATE_FIELDS]
            fields += [QgsField(name, FieldType.Double) for name in TRANSCRIPTION_NUMBERS]
        provider.addAttributes(fields)
        memory.updateFields()
        features = []
        for row in rows:
            feature = QgsFeature(memory.fields())
            public = template_values(row, self.substrates)
            values = {**row, **public, 'substrato_categoria_import': public['Substrato']}
            feature.setAttributes([values.get(name) for name in memory.fields().names()])
            features.append(feature)
        if not provider.addFeatures(features)[0]:
            raise ValueError('Impossibile preparare tutte le righe.')
        with TemporaryDirectory(prefix='.geolichen-', dir=target.parent) as temp:
            temporary = Path(temp) / 'campioni.gpkg'
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = 'GPKG'
            options.layerName = TABLE_NAME
            result = QgsVectorFileWriter.writeAsVectorFormatV3(
                memory, str(temporary), QgsProject.instance().transformContext(), options)
            if result[0] != QgsVectorFileWriter.NoError:
                raise ValueError(str(result[1]))
            with temporary.open('rb') as source, target.open('xb') as output:
                try:
                    shutil.copyfileobj(source, output)
                except OSError:
                    output.close()
                    target.unlink()
                    raise
        layer = QgsVectorLayer(f'{target}|layername={TABLE_NAME}', 'Campioni GeoLichen', 'ogr')
        if not layer.isValid() or layer.featureCount() != len(features):
            raise ValueError('Controllo del GeoPackage non riuscito.')
        return layer
