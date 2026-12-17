"""Use the provincial bilingual place-name data as documentary references."""
from functools import lru_cache
import json
from pathlib import Path
import re

from .locality_names import locality_kind, normalize_name


SOURCE = 'Provincia autonoma di Bolzano — Dataset toponomastico cartografico provinciale'
DATA = Path(__file__).resolve().parents[1] / 'resources/toponimi_alto_adige.json'
REGION = re.compile(r'\b(?:Südtirol(?:er)?|Suedtirol(?:er)?|Alto Adige|altoatesin[eoia]|'
                    r'Val Venosta|Vintschgau|Vinschgau|Obervinschgau|'
                    r'Langtauferer(?:\s+Tal|tal)|Vallelunga|Melago|Curon Venosta|'
                    r'Reschenpa(?:ß|ss)(?:es)?|Passo (?:di )?Resia|Rojental)\b', re.I)
WORD = re.compile(r"[^\W_]+")
JOINERS = re.compile(r"^[\s.'’\-–]*$")
CURATED = {
    'Langtauferer Tal': ('Vallelunga', 'Langtaufers'),
    'Langtauferertal': ('Vallelunga', 'Langtaufers'),
    'Reschenpass': ('Passo di Resia', 'Reschenpass'),
    'Reschenpasses': ('Passo di Resia', 'Reschenpass'),
    'Passo Resia': ('Passo di Resia', 'Reschenpass'),
    'Passo di Resia': ('Passo di Resia', 'Reschenpass'),
    'Melag': ('Melago', 'Melag'),
    'Melago': ('Melago', 'Melag'),
    'Rojental': ('Valle Roia', 'Rojental'),
    'Reschensee': ('Lago di Resia', 'Reschensee'),
    'Vintschgau': ('Val Venosta', 'Vinschgau'),
    'Obervinschgau': ('Alta Val Venosta', 'Obervinschgau'),
}
SHORT_WORDS = {'alto', 'adige', 'italia', 'italien', 'sudtirol', 'suedtirol', 'tal', 'see', 'berg', 'mte'}
LOCAL_DIRECTIONS = {'N': 'nord', 'NE': 'nord-est', 'E': 'est', 'SE': 'sud-est',
                    'S': 'sud', 'SW': 'sud-ovest', 'W': 'ovest', 'NW': 'nord-ovest'}
GERMAN_DIRECTION = re.compile(r'\b(NE|NW|SE|SW|N|S|E|W)\s+vom\b')
LOCATION_PHRASES = {
    'nördlich': 'a nord di', 'östlich': 'a est di', 'südlich': 'a sud di', 'westlich': 'a ovest di',
    'hinter': 'oltre', 'bei': 'presso', 'Felshänge': 'pendii rocciosi', 'Nordhänge': 'pendii settentrionali',
}
LOCATION_WORDS = re.compile(r'\b(?:' + '|'.join(LOCATION_PHRASES) + r')\b', re.I)
LOCATION_PHRASES = {word.casefold(): italian for word, italian in LOCATION_PHRASES.items()}


def _key(value):
    return tuple(WORD.findall(normalize_name(value)))


@lru_cache(maxsize=1)
def _catalog():
    rows = json.loads(DATA.read_text(encoding='utf-8'))['rows']
    index = {}
    for row_id, (italian, alternatives, *_coordinates) in enumerate(rows):
        for name in (italian, *alternatives):
            key = _key(name)
            if not key or (len(key) == 1 and (len(key[0]) < 4 or key[0] in SHORT_WORDS)):
                continue
            index.setdefault(key, set()).add(row_id)
    curated = {_key(name): match for name, match in CURATED.items()}
    return rows, index, curated, max(map(len, {*index, *curated}))


def localize_south_tyrol(text, regional_context=''):
    """Return display text, search names and exactly matched catalogue rows."""
    if not text or not REGION.search(f'{text}, {regional_context}'):
        return text, (), ()
    text = re.sub(r'\bSüdtiroler Dolomiten\b', 'Dolomiti altoatesine', text, flags=re.I)
    text = re.sub(r'\b(?:Südtirol|Suedtirol)\b', 'Alto Adige', text, flags=re.I)
    text = GERMAN_DIRECTION.sub(lambda match: f'a {LOCAL_DIRECTIONS[match[1]]} di', text)
    rows, index, overrides, longest = _catalog()
    words = list(WORD.finditer(text))
    tokens = [normalize_name(word[0]) for word in words]
    matches = []
    primary = []
    alternatives = []
    catalogue_ids = []
    start = 0
    while start < len(words):
        for end in range(min(start + longest, len(words)), start, -1):
            key = tuple(tokens[start:end])
            override, ids = overrides.get(key), index.get(key, ())
            if not (override or ids):
                continue
            if any(not JOINERS.fullmatch(text[words[i - 1].end():words[i].start()])
                   for i in range(start + 1, end)):
                continue
            # An ambiguous name stays in the transcription. A reviewed
            # spelling variant can point to its exact Italian catalogue entry.
            if override:
                italian, alias = override
                ids = {i for i in index.get(_key(italian), ()) if _key(rows[i][0]) == _key(italian)}
                alternatives.append(alias)
            else:
                names = {rows[i][0] for i in ids}
                if len(names) != 1:
                    continue
                italian = next(iter(names))
            primary.append(italian)
            for row_id in sorted(ids):
                alternatives.extend(rows[row_id][1])
            catalogue_ids.extend(sorted(ids))
            matches.append((words[start].start(), words[end - 1].end(), italian))
            start = end
            break
        else:
            start += 1
    for begin, end, italian in reversed(matches):
        text = text[:begin] + italian + text[end:]
    text = LOCATION_WORDS.sub(lambda match: LOCATION_PHRASES[match[0].casefold()], text)
    text = re.sub(r'\bdi (Passo di Resia)\b', r'del \1', text, flags=re.I)
    hints = tuple(dict.fromkeys(primary + alternatives))[:12]
    return text, hints, tuple((i, rows[i]) for i in dict.fromkeys(catalogue_ids))


def provincial_candidates(matches):
    candidates = []
    for row_id, (italian, aliases, lon, lat, town, category) in matches:
        properties = {'county': 'Provincia autonoma di Bolzano', 'state': 'Alto Adige', 'country': 'Italia'}
        municipality = 'Curon Venosta' if town == 21027 else ''
        if municipality:
            properties['city'] = municipality
        kind = 'valley' if italian == 'Vallelunga' else locality_kind(italian)
        place_type = 'municipality' if 401 <= category <= 404 else 'locality' if 405 <= category <= 410 else 'poi'
        if kind == 'valley':
            properties.update(osm_key='natural', osm_value='valley')
        candidates.append({
            'id': f'bolzano:gazetteer:{row_id}', 'center': [lon, lat],
            'text': italian, 'place_name': ', '.join(filter(None, (italian, municipality, 'Alto Adige'))),
            'place_type': [place_type], 'properties': properties, 'provider': SOURCE,
            '_geolichen_reference_only': 301 <= category <= 305,
            '_geolichen_ref_type': kind, '_geolichen_query': italian,
            '_geolichen_score_reason': 'Riferimento cartografico provinciale',
            '_geolichen_catalogue_aliases': aliases,
        })
    return candidates
