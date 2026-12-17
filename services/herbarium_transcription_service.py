"""Conservative, offline interpretation of multilingual herbarium fields."""
import re

PROFILE = 'trascrizioni_erbario'
CARDINALS = {
    'N': 'nord', 'NE': 'nord-est', 'E': 'est', 'SE': 'sud-est', 'S': 'sud',
    'SW': 'sud-ovest', 'W': 'ovest', 'NW': 'nord-ovest', 'O': 'est',
    'NO': 'nord-est', 'SO': 'sud-est',
}
DIRECTION = r'(?P<direction>NE|NW|SE|SW|NO|SO|N|S|E|W|O)\b'

# Longer expressions before individual words. These are ecological glosses,
# not a translation of names, scientific identifications, or whole labels.
ECOLOGY = {
    'Flysch-Sandsteinmauern': 'muri di arenaria del flysch',
    'Flysch-Sandstein': 'arenaria del flysch',
    'morschen Strünken': 'ceppaie marcescenti',
    'truncos putridos Laricis': 'tronchi marci di Larix',
    'alten bemoosten Baumstümpfen': 'vecchie ceppaie coperte di muschi',
    'Felszacken': 'punte rocciose',
    'Silikatblöcken': 'blocchi di roccia silicea',
    'niedere Silikatblöcke': 'bassi blocchi di roccia silicea',
    'Kalkfelsen': 'rocce calcaree',
    'Porphyrfelsen': 'rocce di porfido',
    'Gneishöcker': 'dossi di gneiss',
    'Erdblößen': 'suolo nudo',
    'morschen Strunk': 'ceppaia marcescente',
    'morsches Holz': 'legno marcio',
    'faules Holz': 'legno marcio',
    'zersetztem Holz': 'legno in decomposizione',
    'abgestorbenen Zweigen': 'rami morti',
    'abgestorbene Zweige': 'rami morti',
    'dead twigs': 'rametti morti',
    'dead branches': 'rami morti',
    'dead wood': 'legno morto',
    'decaying wood': 'legno in decomposizione',
    'lignum putridum': 'legno marcio',
    'ligno putrido': 'legno marcio',
    'moosigen Spalten': 'fessure con muschi',
    'niederen Silikatschrofen': 'bassi affioramenti di roccia silicea',
    'Kalk und Mergelkalk': 'calcare e calcare marnoso',
    'Mergelkalk und Kalk': 'calcare marnoso e calcare',
    'Fe-haltige Blöcke': 'blocchi rocciosi ricchi di ferro',
    'Moosen und Pflanzenresten': 'muschi e resti vegetali',
    'bryophytes and plant remnants': 'briofite e resti vegetali',
    'bryophytes and plant debris': 'briofite e resti vegetali',
    'Buchen-Tannen-Fichtenwald': 'bosco di faggio, abete bianco e abete rosso',
    'Fichten-Tannen-Buchenwald': 'bosco di abete rosso, abete bianco e faggio',
    'Lärchen-Tannen-Fichten-Wald': 'bosco di larice, abete bianco e abete rosso',
    'Lärchen-Fichten-Wald': 'bosco di larice e abete rosso',
    'Erlen-Weidenwald': 'bosco di ontano e salice',
    'lockerer Lärchenwald': 'bosco rado di larice',
    'mixed coniferous forest': 'bosco misto di conifere',
    'glacier forefield': 'area proglaciale',
    'beech forest on gentle slope with big boulders': 'faggeta su pendio dolce con grandi blocchi rocciosi',
    'on gentle slope': 'su pendio dolce',
    'beech forest': 'faggeta',
    'chestnut forest': 'castagneto',
    'tree-line ecotone': 'ecotono del limite del bosco',
    'low outcrops': 'bassi affioramenti rocciosi',
    'palaeozoic micaschists': 'micascisti paleozoici',
    'small boulders of sandstone': 'piccoli blocchi di arenaria',
    'boulders of sandstone': 'blocchi di arenaria',
    'steep rock faces': 'pareti rocciose ripide',
    'inclined rock faces': 'pareti rocciose inclinate',
    'rock faces': 'pareti rocciose',
    'boulders': 'blocchi rocciosi',
    'outcrops': 'affioramenti rocciosi',
    'micaschists': 'micascisti',
    'micaschist': 'micascisto',
    'Glimmerschiefer': 'micascisto',
    'dolomite': 'dolomia',
    'Dolomitschrofen': 'affioramenti di dolomia',
    'Dolomitfelsen': 'rocce di dolomia',
    'Kalkstein': 'calcare',
    'Kalkgestein': 'roccia calcarea',
    'Kalkblöcken': 'blocchi di calcare',
    'Kalkblöcke': 'blocchi di calcare',
    'Mergelkalk': 'calcare marnoso',
    'Kalk': 'calcare',
    'limestone': 'calcare',
    'calcareous rocks': 'rocce calcaree',
    'siliceous rocks': 'rocce silicee',
    'Silikatgestein': 'roccia silicea',
    'Silikatschrofen': 'affioramenti di roccia silicea',
    'Schieferschrofen': 'affioramenti di scisto',
    'Schiefer': 'scisto',
    'schist': 'scisto',
    'Porphyrblöcken': 'blocchi di porfido',
    'Porphyr': 'porfido',
    'Gneisfelsen': 'rocce di gneiss',
    'Gipsfelsen': 'rocce di gesso',
    'sandstone': 'arenaria',
    'Sandstein': 'arenaria',
    'granite': 'granito',
    'Granit': 'granito',
    'Felsen': 'roccia',
    'rocks': 'rocce',
    'Schrofen': 'affioramenti rocciosi',
    'Stammborke von': 'corteccia del tronco di',
    'Borke von': 'corteccia di',
    'bark of': 'corteccia di',
    'corticem': 'corteccia',
    'cortex': 'corteccia',
    'Rinde': 'corteccia',
    'Borke': 'corteccia',
    'bark': 'corteccia',
    'pine': 'pino',
    'spruce': 'abete rosso',
    'larch': 'larice',
    'beech': 'faggio',
    'Fichtenwald': 'bosco di abete rosso',
    'Lärchenwald': 'bosco di larice',
    'Buchenwald': 'faggeta',
    'Föhrenwald': 'pineta',
    'Wald': 'bosco',
    'forest': 'bosco',
    'Moosen': 'muschi',
    'mosses': 'muschi',
    'moss': 'muschio',
    'bryophytes': 'briofite',
    'plant remnants': 'resti vegetali',
    'plant debris': 'resti vegetali',
    'Pflanzenresten': 'resti vegetali',
    'soil': 'suolo',
    'Erde': 'suolo',
    'ad terram': 'su suolo',
    'alpine Matten': 'praterie alpine',
    'subalpine pastures': 'pascoli subalpini',
    'alpine vegetation': 'vegetazione alpina',
    'Trockenhänge': 'pendii aridi',
    'Trockenrasen': 'prateria arida',
    'Felshänge': 'pendii rocciosi',
    'Hänge': 'pendii',
    'südl. Abhänge': 'pendii esposti a sud',
    'nördl. Abhänge': 'pendii esposti a nord',
    'Abhänge': 'pendii',
    'Abbrüche': 'scarpate',
    'Steilflächen': 'superfici ripide',
    'slope': 'pendio',
    'in the shade': "all'ombra",
    'in the sun': 'al sole',
}

ECOLOGY_RE = re.compile(
    r'(?<!\w)(?:' + '|'.join(re.escape(term) for term in sorted(ECOLOGY, key=len, reverse=True)) + r')(?!\w)',
    re.I,
)
ECOLOGY = {term.casefold(): value for term, value in ECOLOGY.items()}
ASPECT_PART = r'(?P<aspect>nord-est|nord-ovest|sud-est|sud-ovest|nord|sud|est|ovest|NE|NW|SE|SW|NO|SO|N|S|E|W|O)\b'
EXPOSURE = re.compile(r'\b(?:espost[oaie]|esposizione|exposed|facing)\s+(?:a\s+|al\s+|to\s+|the\s+)*' + ASPECT_PART, re.I)
GERMAN_EXPOSURE = re.compile(
    r'\b(?P<aspect>Südwest|Südost|Nordwest|Nordost|Süd|Nord|Ost|West|NE|NW|SE|SW|NO|SO|N|S|E|W|O)'
    r'\s*[-–]?\s*(?:exponiert(?:e[nrsm]?)?|exp\.)', re.I,
)
FOREIGN_ECOLOGY = re.compile(
    r'\b(?:of|and|with|on|in the|in alpine|in subalpine|above the|bark|wood|low|inclined|steep|the|von|und|mit|auf|über|'
    r'unter dem|einer|schrift|südl\.|nördl\.)\b|[äöüß]', re.I,
)
LATIN_HOSTS = re.compile(r'\b(?:Abies|Acer|Alnus|Betula|Fagus|Fraxinus|Juglans|Juniperus|Larix|'
                         r'Picea|Pinus|Populus|Quercus|Salix)(?:\s+[a-z][a-z-]+)?\b')
UNCERTAIN_TAXON = re.compile(r'\?|[/;]|\b(?:cf|aff|spp?|vel|indet)\b', re.I)
BINOMIAL = re.compile(r'^[A-Z][a-z-]+\s+[a-z][a-z-]+\b')
DMS = re.compile(r'(?P<deg>\d{1,3})\s*°\s*(?P<min>\d{1,2}(?:[.,]\d+)?)\s*\x27'
                 r'(?:\s*(?P<sec>\d{1,2}(?:[.,]\s*\d+)?)\s*")?')
SPACED_DMS = re.compile(r'(?P<deg>\d{1,3})\s+(?P<min>\d{1,2})\s+(?P<sec>\d{1,2}(?:[.,]\d+)?)')
UTM = re.compile(r'UTM\s*:?\s*WGS\s*84\s*,?\s*(?P<zone>\d{1,2})(?P<band>[C-HJ-NP-X])'
                 r'\s+(?P<easting>\d{6})\s+(?P<northing>\d{6,7})', re.I)
COORD_CHARS = str.maketrans({'º': '°', '′': "'", '’': "'", '″': '"', '“': '"',
                            '”': '"', 'Е': 'E', 'Ε': 'E', '−': '-'})

ELEVATION = re.compile(
    r'\s*(?:alt\.?\s*)?(?P<approx>ca\.?|c\.?|с\.?|cca\.?|circa|um|about|gut|±|\+/-)?\s*'
    r'(?P<level>-?\d{1,4}(?:\.\d{3}|[.,]\d+)?)'
    r'(?:\s*[-–—]+\s*(?P<high>-?\d{1,4}(?:\.\d{3}|[.,]\d+)?))?'
    r'\s*(?:mtr|mt\.?|metri|met\.?|m\.?)?\s*(?:s\.?\s*l?\.?\s*m\.?|ü\.?\s*m\.?|alt\.?)?\s*',
    re.I,
)


def is_transcription(fields):
    names = {name.casefold() for name in fields}
    return 'locality' in names and 'verbatimidentification' in names and bool(
        names & {'specimenid', 'verbatim_substratum', 'verbatimelevation', 'verbatimlatitude'})


def translate_ecology(text):
    text = GERMAN_EXPOSURE.sub(lambda m: 'esposto a ' + CARDINALS[_aspect_code(m['aspect'], german=True)], text)
    text = EXPOSURE.sub(lambda m: 'esposto a ' + CARDINALS[_aspect_code(m['aspect'])], text)
    return ECOLOGY_RE.sub(lambda m: ECOLOGY[m.group().casefold()], text)


def partial_ecology(text):
    return bool(FOREIGN_ECOLOGY.search(text))


def translate_locality(text):
    # Keep names such as Langtauferer Tal and Monte Fleons (Raudenspitz).
    text = re.sub(r'(^|[,;:]\s*)(?:Italien|Italy)(?=\s|[,;:.]|$)', r'\1Italia', text, flags=re.I)
    text = re.sub(r'\b(?:Gemeinde)\s+', 'Comune di ', text, flags=re.I)
    phrases = (
        (r'am\s+' + DIRECTION + r'\s+Stadtrand\s+von\b', 'al margine {direction} di'),
        (r'\bslopes\s+' + DIRECTION + r'\s+above\b', 'pendii a {direction} sopra'),
        (r'\b' + DIRECTION + r'\s+(?:of|von|des|der)\b', 'a {direction} di'),
        (r'\b' + DIRECTION + r'\s+above\b', 'a {direction} sopra'),
    )
    for pattern, replacement in phrases:
        # Keep single-letter abbreviations case-sensitive: English “of” and
        # Italian “e/o” in ordinary words are never direction tokens.
        text = re.sub(pattern, lambda m: replacement.format(direction=CARDINALS[m['direction']]), text)
    return text


def _aspect_code(value, *, german=False):
    aliases = {'südwest': 'SW', 'südost': 'SE', 'nordwest': 'NW', 'nordost': 'NE',
               'süd': 'S', 'sud': 'S', 'nord': 'N', 'ost': 'E', 'est': 'E', 'west': 'W',
               'ovest': 'W', 'nord-est': 'NE', 'nord-ovest': 'NW',
               'sud-est': 'SE', 'sud-ovest': 'SW'}
    key = value.casefold()
    abbreviations = {'O': 'E', 'NO': 'NE', 'SO': 'SE'} if german else {'O': 'W', 'NO': 'NW', 'SO': 'SW'}
    return aliases.get(key, abbreviations.get(key.upper(), key.upper()))


def explicit_exposures(*values):
    exposures = set()
    for value in values:
        exposures.update(_aspect_code(match['aspect']) for match in EXPOSURE.finditer(value))
        exposures.update(_aspect_code(match['aspect'], german=True) for match in GERMAN_EXPOSURE.finditer(value))
        # German adjectival directions explicitly attached to a slope.
        for match in re.finditer(r'\b(südl\.|nördl\.|östl\.|westl\.)\s+(?:Abhänge|Hänge)\b', value, re.I):
            exposures.add({'südl.': 'S', 'nördl.': 'N', 'östl.': 'E', 'westl.': 'W'}[match[1].casefold()])
    return exposures


def revised_taxon(value):
    return bool(BINOMIAL.match(value) and not UNCERTAIN_TAXON.search(value))


def normalize_transcribed_elevation(value):
    match = ELEVATION.fullmatch(value)
    if not match:
        return ''
    levels = [part for part in (match['level'], match['high']) if part]
    levels = [re.sub(r'^(-?[1-9])\.(\d{3})$', r'\1\2', level).replace(',', '.') for level in levels]
    values = [float(level) for level in levels]
    if any(not -500 <= level <= 9000 for level in values):
        return ''
    return ('ca. ' if match['approx'] else '') + ' - '.join(levels) + ' m'


def parse_angle(value, axis):
    value = value.strip().upper().translate(COORD_CHARS).replace("''", '"')
    allowed = 'NS' if axis == 'latitude' else 'EW'
    front = re.match(r'^([NSEW])\s*', value)
    back = re.search(r'\s*([NSEW])$', value)
    direction = front[1] if front else back[1] if back else ''
    if (direction and direction not in allowed) or (front and back):
        return None
    if front:
        value = value[front.end():]
    if back:
        value = value[:back.start()]
    dms = DMS.fullmatch(value.strip()) or (SPACED_DMS.fullmatch(value.strip()) if direction else None)
    if dms:
        degree, minute, seconds = (float((dms[key] or '0').replace(',', '.').replace(' ', ''))
                                    for key in ('deg', 'min', 'sec'))
        if minute >= 60 or seconds >= 60 or (dms['sec'] is not None and '.' in dms['min'].replace(',', '.')):
            return None
        angle = degree + minute / 60 + seconds / 3600
    elif re.fullmatch(r'[+-]?\d{1,3}(?:[.,]\d+)?', value):
        angle = float(value.replace(',', '.'))
    else:
        return None
    if abs(angle) > (90 if axis == 'latitude' else 180) or angle < 0 and direction in ('N', 'E'):
        return None
    return -abs(angle) if direction in ('S', 'W') else angle

# These are query fragments. The full locality remains the basis for interpreting
# the relationship between the specimen and each named feature.
NAME_WORD = r"[A-ZÀ-ÖØ-Ý][a-zà-öø-ÿ]+(?:[-’'][A-Za-zÀ-ÿ]+)*"
FEATURE_NAME = re.compile(
    r"\b(?:(?i:Monte|Mte[.,]?|Mt[.,]?|Passo|Giogo|Lago|Laghetto|Malga|Marga|Rifugio|"
    r"Cima|Pizzo|Corno|Colle|Forcella|Casera|Val|Valle))\s+"
    r"(?:(?:di|del|della|dei|delle|d['’])\s*)?"
    + NAME_WORD + r"(?:\s+" + NAME_WORD + r"){0,2}",
)
BUILT_UP_NAME = re.compile(
    r"\b(" + NAME_WORD + r")\s+al margine\s+(?:nord-est|nord-ovest|sud-est|sud-ovest|nord|sud|est|ovest)\s+di\b"
)
GERMAN_PASS = re.compile(r"\b(" + NAME_WORD + r")[-– ](?:Pa(?:ss|ß)|Joch)\b")
LOCAL_NAME_ALIAS = re.compile(r"\s*\((" + NAME_WORD + r"(?:\s+" + NAME_WORD + r"){0,3})\)")
ADMIN_REGION = {
    'Friuli-Venezia Giulia': r'Friuli(?:\s*[-–]\s*Venezia Giulia)?|Friaul',
    'Alto Adige': r'Alto Adige|Südtirol(?:er)?|South Tyrol|altoatesin[aeio]',
    'Trentino': r'Trentino(?!\s*[-–]\s*Alto Adige)',
    'Veneto': r'Veneto',
    'Lombardia': r'Lombardia|Lombardy',
    'Emilia-Romagna': r'Emilia[-– ]Romagna',
}
PROVINCE = re.compile(r'\bprov(?:incia)?\.?\s+(?:di\s+)?(' + NAME_WORD + r')\b', re.I)
ROUTE_BETWEEN = re.compile(
    r'\b(?:sentiero|mulattiera|traccia|percorso)\s+(?:tra|fra)\s+(?P<it>.+?)\s+e\s+(?P<it_end>[^,;:\n]+)'
    r'|\b(?:am\s+)?(?:Steig|Weg)\s+von\s+(?:der\s+|dem\s+)?(?P<de>.+?)\s+'
    r'(?:zum|zur|nach|bis\s+zu(?:m|r)?)\s+(?P<de_end>[^,;:\n]+)'
    r'|\bsecus\s+viam\s+inter\s+(?:refugia\s+)?(?P<la>.+?)\s+et\s+(?P<la_end>[^,;:\n]+)',
    re.I,
)
ROUTE_END = re.compile(r'\s+(?:(?:ca\.?|circa)\s+\d|(?:sopra|presso|entlang|bei)\b).*$',
                       re.I)
REGION_BOUNDARIES = {
    name: re.compile(r'(?<!\w)(?:' + pattern + r')(?!\w)', re.I)
    for name, pattern in ADMIN_REGION.items()
}


def _normalize_reference(name):
    name = re.sub(r'^(?:mte|mt)\s*[.,]?\s+', 'Monte ', name, flags=re.I)
    return re.sub(r'^marga\b', 'Malga', name, flags=re.I)


def route_references(locality):
    route = ROUTE_BETWEEN.search(locality)
    if route is None:
        return ()
    start, end = next((route[first], route[last]) for first, last in (
        ('it', 'it_end'), ('de', 'de_end'), ('la', 'la_end')) if route[first])
    return tuple(_normalize_reference(ROUTE_END.sub('', value).strip(' \t"“”„«».'))
                 for value in (start, end))


def administrative_context(locality, area=''):
    province = PROVINCE.search(locality)
    regions = [name for name, pattern in REGION_BOUNDARIES.items() if pattern.search(f'{locality}, {area}')]
    return (province[1].title() if province else '', regions[0] if len(regions) == 1 else '')


def matches_administration(properties, province, region):
    county = re.sub(r'^(?:provincia|province)(?:\s+(?:autonoma|autonomous))?(?:\s+(?:di|of))?\s+',
                    '', str(properties.get('county') or ''), flags=re.I)
    if province and county.casefold() != province.casefold():
        return False
    if region == 'Trentino':
        return county.casefold() == 'trento'
    if region == 'Alto Adige':
        return bool(re.match(r'^(?:bolzano|bozen)\b', county, re.I))
    if region and not REGION_BOUNDARIES[region].search(str(properties.get('state') or '')):
        return False
    return bool(province or region)


def locality_without_administration(locality):
    parts = [part.strip(' .') for part in re.split(r'[,;:]', locality)]
    return ', '.join(part for part in parts if part and part.casefold() not in ('italia', 'italien', 'italy')
                     and not PROVINCE.fullmatch(part)
                     and not any(pattern.fullmatch(part) for pattern in REGION_BOUNDARIES.values()))


def search_references(locality):
    route = route_references(locality)
    if route:
        return list(dict.fromkeys(filter(None, route)))
    names = [(match.start(), match[1]) for match in BUILT_UP_NAME.finditer(locality)]
    names.extend((match.start(), f'Passo {match[1]}') for match in GERMAN_PASS.finditer(locality))
    aliases = []
    for match in FEATURE_NAME.finditer(locality):
        names.append((match.start(), _normalize_reference(match[0])))
        if alias := LOCAL_NAME_ALIAS.match(locality, match.end()):
            aliases.append(alias[1])
    return list(dict.fromkeys([name for _, name in sorted(names)] + aliases))[:6]
