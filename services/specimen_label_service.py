"""Read explicit specimen evidence from free text, regardless of its column."""
import re

from . import herbarium_transcription_service as herbarium


NUMBER = r'-?\d{1,4}(?:[.,]\d+)?'
ALTITUDE = re.compile(
    r'(?<![\w.,])(?:\b(?:quota|alt(?:itudine|itude)?\.?)\s*[:=]?\s*)?'
    r'(?P<value>(?:(?:circa|ca\.?|cca\.?|about|um|c\.)\s*|(?:±|\+/-)\s*)?'
    + NUMBER + r'(?:\s*[-–—]+\s*' + NUMBER + r')?'
    r'\s*(?:metri|meters?|metres?|mtr|mt\.?|met\.?|m\.?)'
    r'(?:\s*(?:s\.?\s*l\.?\s*m\.?|ü\.?\s*m\.?|(?:above sea level)|a\.?s\.?l\.?))?)(?!\w)',
    re.I,
)
RELATIVE_HEIGHT = re.compile(
    r'^\s*(?:(?:a|al|alla|verso|to(?:\s+the)?)\s+)?(?:NE|NW|SE|SW|N|S|E|W|NO|SO|'
    r'nord(?:[- ](?:est|ovest))?|sud(?:[- ](?:est|ovest))?|est|ovest|north(?:east|west)?|'
    r'south(?:east|west)?|east|west)\b'
    r'|^\s*(?:sopra|sotto|lungo|dal|dalla?|from|above|below|über|unter|unterhalb|oberhalb|'
    r'nördlich|östlich|südlich|westlich|über dem boden|vom boden|hoch)\b',
    re.I,
)
RELATIVE_PREFIX = re.compile(r'\b(?:distanza|a distanza di|distance|Entfernung)\s*[:=]?\s*$', re.I)
PLAIN_OR_MARKED_QUOTA = re.compile(r'^(?:quota|alt\.?|altitud(?:ine|e))\s*[:=]?\s*', re.I)
CELL_PARTS = re.compile(r'(?<!\d),|,(?!\d)|[;\n|]+')
LOCALITY_START = re.compile(
    r'\b(?:localit[àa]|locality|Fundort|lieu)\s*[:=]\s*', re.I,
)
LOCALITY_CUE = re.compile(
    r'\b(?:Italia|Italien|Italy|provincia|Prov\.|presso|vicino a|nei pressi di|'
    r'am\s+(?:NE|NW|SE|SW|N|S|E|W)\s+Stadtrand|a\s+(?:nord|sud|est|ovest)\s+di)\b',
    re.I,
)
MUNICIPALITY = re.compile(
    r'\b(?:nel comune di|comune di|comune\s*[:=]|Gemeinde\s*:?|municipality\s*[:=])\s*([^,;.\n|]+)',
    re.I,
)
LABEL_MARKER = re.compile(
    r'\b(?P<role>taxon|specie|species|area cartellino|comprensorio|substrato|substrate|substratum|supporto|Untergrund|'
    r'habitat|data|date|Datum|raccoglitore|recorded\s*by|collected\s*by|legit|leg\.|'
    r'determinatore|determiner|identified\s*by|determinavit|det\.|'
    r'(?:id\s*(?:campione|reperto)|specimen\s*id)|'
    r'lat(?:itudine|itude)?\.?|lon(?:gitudine|gitude|g)?\.?)\s*[:=]\s*',
    re.I,
)
ROLE_NAMES = {
    'taxon': 'taxon', 'specie': 'taxon', 'species': 'taxon',
    'area cartellino': 'area_cartellino', 'comprensorio': 'area_cartellino',
    'substrato': 'substrato', 'substrate': 'substrato', 'substratum': 'substrato',
    'supporto': 'substrato', 'untergrund': 'substrato',
    'habitat': 'habitat_cartellino', 'data': 'data_cartellino', 'date': 'data_cartellino',
    'datum': 'data_cartellino', 'raccoglitore': 'raccoglitore', 'recorded by': 'raccoglitore',
    'collected by': 'raccoglitore', 'legit': 'raccoglitore', 'leg': 'raccoglitore',
    'determinatore': 'determinatore', 'determiner': 'determinatore', 'identified by': 'determinatore',
    'determinavit': 'determinatore', 'det': 'determinatore',
}
STANDALONE_SUBSTRATE = re.compile(
    r'(?:suolo|soil|roccia|rock|granito|calcare|arenaria|micascisto|legno morto|legno marcio|'
    r'corteccia(?: di [\w -]+)?|muschio)', re.I,
)
SUPPORT_PREFIX = re.compile(
    r'\b(?:su(?:l|llo|lla|lle|gli|i)?|on|auf)\s+(?:(?:einem?|einer|dem|der)\s+)?|\bsull[’\x27]\s*',
    re.I,
)
SUPPORT_CONTEXT = re.compile(r'\s+(?:presso|vicino a|near|bei|al margine|a\s+ca\.)\b', re.I)
NEGATED = re.compile(r'\b(?:non|mai|not|never|nicht|kein\w*)\s*(?:si trova\s+|raccolt\w*\s+)?$', re.I)
INDIRECT = re.compile(r'^\s*(?:pendi\w*|versant\w*|bosco|foresta|prateri\w*|pascol\w*|slope|Wald)\b', re.I)
HABITAT = re.compile(
    r'\b(?:bosco|faggeta|castagneto|pineta|prateria|praterie|pascol\w*|torbiera|'
    r'area proglaciale|pendi\w*|muri|scarpate|ecotono)\b', re.I,
)
DMS_ANGLE = r'\d{1,3}\s*[°º]\s*\d{1,2}(?:[.,]\d+)?\s*[′’\x27](?:\s*\d{1,2}(?:[.,]\d+)?\s*[″"])?'
DMS_PAIR = re.compile(
    r'(?P<lat>(?:[NS]\s*)?' + DMS_ANGLE + r'\s*[NS]?)\s*[,;/ ]+'
    r'(?P<lon>(?:[EW]\s*)?' + DMS_ANGLE + r'\s*[EW]?)',
    re.I,
)
UTM_PAIR = re.compile(r'\bUTM\s*:?\s*WGS\s*84\s*,?\s*\d{1,2}[C-HJ-NP-X]\s+\d{6}\s+\d{6,7}\b', re.I)
COORDINATE_CUE = re.compile(r'\d\s*[°º]|\bUTM\b', re.I)
PLAIN_PLACE = re.compile(r"^[A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÿ'’.-]+(?:\s+(?:di|del|della|d['’]|[A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÿ'’.-]+)){0,4}$")


def normalize_elevation(text):
    text = PLAIN_OR_MARKED_QUOTA.sub('', text.strip())
    text = re.sub(r'\bmeters?\b|\bmetres?\b', 'm', text, flags=re.I)
    text = re.sub(r'\s+(?:above sea level|a\.?s\.?l\.?)$', '', text, flags=re.I)
    return herbarium.normalize_transcribed_elevation(text)


def elevation_matches(text):
    for match in ALTITUDE.finditer(text):
        if RELATIVE_HEIGHT.match(text[match.end():]) or RELATIVE_PREFIX.search(text[:match.start()]):
            continue
        value = normalize_elevation(match['value'])
        if value:
            yield match, value


def _role(marker):
    name = ' '.join(marker.casefold().rstrip('.').split())
    name = {'recordedby': 'recorded by', 'collectedby': 'collected by', 'identifiedby': 'identified by'}.get(name, name)
    if name.startswith('lat'):
        return 'lat_cartellino_originale'
    if name.startswith('lon'):
        return 'lon_cartellino_originale'
    return ROLE_NAMES.get(name, 'record_id')


class SpecimenLabelService:
    def __init__(self, substrates):
        self.substrates = substrates

    def read(self, text, *, standalone_support=True):
        """Return interpreted values with the geographic portion of this cell."""
        evidence = {}
        removed = []

        def collect(role, value):
            if value and value not in evidence.setdefault(role, []):
                evidence[role].append(value)

        locality = LOCALITY_START.search(text)
        if locality:
            removed.append(locality.span())
        for marker in LABEL_MARKER.finditer(text):
            start = marker.end()
            end = self._part_end(text, start)
            # Do not swallow a second marker written on the same line.
            next_marker = LABEL_MARKER.search(text, start, end)
            next_locality = LOCALITY_START.search(text, start, end)
            end = min(end, *(m.start() for m in (next_marker, next_locality) if m)) if next_marker or next_locality else end
            value = text[start:end].strip(' ,;|')
            role = _role(marker['role'])
            collect(role, herbarium.translate_ecology(value) if role in ('substrato', 'habitat_cartellino') else value)
            if role in ('substrato', 'habitat_cartellino'):
                collect(role.replace('cartellino', 'originale') if role == 'habitat_cartellino' else 'substrato_originale', value)
            removed.append((marker.start(), end))
        for match in MUNICIPALITY.finditer(text):
            collect('comune', match[1].strip())
            removed.append(match.span())
        for match, value in elevation_matches(text):
            if not any(start <= match.start() < end for start, end in removed):
                collect('quota', value)
                collect('quota_originale', match['value'].strip())
                removed.append(match.span())

        for match in DMS_PAIR.finditer(text):
            if herbarium.parse_angle(match['lat'].strip(), 'latitude') is not None and herbarium.parse_angle(
                    match['lon'].strip(), 'longitude') is not None:
                collect('coordinate', (match['lat'].strip(), match['lon'].strip()))
                removed.append(match.span())
        for match in UTM_PAIR.finditer(text):
            collect('coordinate', (match[0], ''))
            removed.append(match.span())
        if COORDINATE_CUE.search(text) and not evidence.get('coordinate') and not removed:
            for axis, directions, role in (('latitude', 'NS', 'lat_cartellino_originale'),
                                           ('longitude', 'EW', 'lon_cartellino_originale')):
                if (text[0].upper() in directions or text[-1].upper() in directions) and (
                        herbarium.parse_angle(text, axis) is not None):
                    collect(role, text)
                    removed.append((0, len(text)))
                    break
        if COORDINATE_CUE.search(text) and not evidence.get('coordinate') and not (
                evidence.get('lat_cartellino_originale') and evidence.get('lon_cartellino_originale')):
            collect('coordinate_incerte', text)

        for match in SUPPORT_PREFIX.finditer(text):
            if any(start <= match.start() < end for start, end in removed) or NEGATED.search(text[:match.start()]):
                continue
            end = self._part_end(text, match.end())
            end = min((begin for begin, _ in removed if match.end() < begin <= end), default=end)
            target = text[match.end():end]
            context = SUPPORT_CONTEXT.search(target)
            if context:
                end = match.end() + context.start()
                target = target[:context.start()]
            translated = herbarium.translate_ecology(target.strip(' .,:;'))
            if INDIRECT.match(translated):
                collect('habitat_cartellino', translated)
                continue
            result = self.substrates.resolve(substrate=translated)
            if result.group != 'unknown':
                collect('substrato', translated)
                collect('substrato_originale', target.strip(' .,:;'))
                removed.append((match.start(), end))
        if (standalone_support and not removed and (STANDALONE_SUBSTRATE.fullmatch(text)
                or herbarium.ECOLOGY_RE.fullmatch(text))):
            translated = herbarium.translate_ecology(text)
            if not HABITAT.search(translated) and self.substrates.resolve(substrate=translated).group != 'unknown':
                collect('substrato', translated)
                collect('substrato_originale', text)
                removed.append((0, len(text)))
        for match in herbarium.ECOLOGY_RE.finditer(text):
            translation = herbarium.ECOLOGY[match[0].casefold()]
            if HABITAT.search(translation):
                collect('habitat_cartellino', translation)
                collect('habitat_originale', match[0])
                if translation.startswith('muri di ') and not any(start <= match.start() < end for start, end in removed):
                    removed.append(match.span())

        chars = list(text)
        for start, end in removed:
            chars[start:end] = ' ' * (end - start)
        cleaned = herbarium.translate_locality(''.join(chars))
        geographic = ', '.join(part for value in CELL_PARTS.split(cleaned)
                               if (part := re.sub(r'(?:^|\s)(?:a|bei|at|um)$', '',
                                                   ' '.join(value.strip(' ,.:;').split()), flags=re.I)))
        names = herbarium.search_references(geographic)
        return evidence, geographic, bool(geographic and (locality or names or LOCALITY_CUE.search(text)))

    @staticmethod
    def _part_end(text, position):
        delimiter = CELL_PARTS.search(text, position)
        return delimiter.start() if delimiter else len(text)
