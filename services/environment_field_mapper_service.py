"""Conservative, bounded environmental field suggestions; no dataset writes."""
from dataclasses import dataclass
import math
import re
import unicodedata

from qgis.core import QgsFeatureRequest

from ..core.qgis_compat import FieldType
from ..core.enum_utils import enum_value
from .lithology_classifier_service import LithologyClassifierService


@dataclass
class EnvironmentFieldSuggestion:
    field: str = ''
    candidates: tuple = ()
    status: str = 'unrecognized'
    reason: str = ''
    sampled_rows: int = 0


class EnvironmentFieldMapperService:
    VERSION = 1
    SAMPLE_LIMIT = 24
    GENERIC_FIELD_LIMIT = 32
    # A generic description needs value evidence and confirmation. Different
    # pH methods remain distinct candidates, regardless of their alias order.
    DICTIONARY = {
        'geology': {
            'strong': ('gruppo_lito', 'litologia', 'lithology', 'rock_type', 'tipo_roccia',
                       'descr_lito', 'descr_lit', 'lithology_description', 'formazione', 'formation'),
            'generic': ('geologia', 'geology', 'descrizione', 'descrizion', 'description',
                        'descr', 'unita', 'unit', 'nome', 'name', 'sigla'),
        },
        'soil': {
            'strong': ('ph', 'ph_h2o', 'ph_water', 'ph_cacl2', 'ph_kcl', 'soil_ph', 'ph_suolo',
                       'reazione', 'reaction', 'soil_reaction', 'acidita', 'acidity',
                       'soil_acidity', 'ph_class', 'classe_ph'),
            'generic': ('tipo_suolo', 'soil_type', 'suolo', 'soil', 'descrizione',
                        'description', 'descr', 'nome', 'name'),
        },
        'trees': {
            'strong': ('tip_rl', 'tipo_forestale', 'forest_type', 'tipo_bosco', 'tree_type',
                       'tipo_albero', 'tree_species', 'specie_dominante', 'dominant_species',
                       'specie', 'albero', 'forofita', 'phorophyte', 'host_tree', 'forest_category'),
            'generic': ('tipo', 'type', 'nome', 'name', 'descrizione', 'description',
                        'descr', 'categoria', 'category'),
        },
        'vegetation': {
            'strong': ('fascia', 'fascia_veg', 'fascia_vegetazionale', 'fasce_vegetazionali',
                       'vegetation_belt', 'vegetation_zone', 'altitudinal_belt',
                       'altitudinal_zone', 'piano_vegetazionale', 'zona_vegetazionale', 'belt'),
            'generic': ('tipo', 'type', 'nome', 'name', 'descrizione', 'description',
                        'descr', 'zona', 'zone'),
        },
    }
    FOREST_TERMS = (
        'abiet', 'peccet', 'laric', 'pinet', 'fagget', 'querc', 'castagnet', 'ontanet',
        'salic', 'piopp', 'picea', 'abies', 'pinus', 'fagus', 'betula', 'fraxinus',
        'acer', 'alnus', 'conifer', 'latifogl', 'broadleaf', 'woodland', 'bosco',
        'forest', 'oak', 'beech', 'spruce', 'larch', 'birch', 'pine', 'ripari',
    )

    def __init__(self):
        self._cache = {}
        self._lithology = LithologyClassifierService()

    @staticmethod
    def normalize(name):
        text = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode().lower()
        return re.sub('[^a-z0-9]', '', text)

    @staticmethod
    def schema(layer):
        return [[f.name(), f.alias(), enum_value(f.type())] for f in layer.fields()]

    @staticmethod
    def _text(value):
        if value is None:
            return ''
        text = str(value).strip()
        return '' if text.upper() in ('', 'NULL', 'NONE', 'NAN') else text[:500]

    def _known_value(self, role, value):
        text = self._text(value).lower()
        if not text:
            return False
        if role == 'geology':
            return self._lithology.classify(text) in ('calcareo', 'siliceo', 'misto')
        if role == 'soil':
            # A bare number is evidence only after a semantic pH field-name match.
            if re.fullmatch(r'(?:ph\s*[:=]?\s*)?\d{1,2}(?:[.,]\d+)?', text):
                number = float(re.sub(r'^ph\s*[:=]?\s*', '', text).replace(',', '.'))
                return math.isfinite(number) and 0 <= number <= 14
            return any(word in text for word in ('acid', 'acido', 'acida', 'neutr', 'basic',
                                                  'basico', 'basica', 'alcalin', 'alkalin', 'calcare'))
        if role == 'trees':
            return any(word in text for word in self.FOREST_TERMS)
        return any(word in text for word in ('planiz', 'basal', 'collin', 'montan',
                                             'subalpin', 'alpin', 'nival'))

    def suggest(self, layer, role):
        if role not in self.DICTIONARY:
            raise ValueError('Unknown environmental role')
        schema = self.schema(layer)
        key = (layer.id(), role, repr(schema))
        if key in self._cache:
            return self._cache[key]
        names = self.DICTIONARY[role]
        strong = {self.normalize(n) for n in names['strong']}
        generic = {self.normalize(n) for n in names['generic']}
        fields = []
        generic_count = 0
        for index, field in enumerate(layer.fields()):
            normalized = {self.normalize(field.name()), self.normalize(field.alias())}
            primary = bool(normalized & strong)
            named = primary or bool(normalized & generic)
            numeric = field.isNumeric()
            textual = field.type() == FieldType.String
            if not textual and not (role == 'soil' and numeric and primary):
                continue
            if not named:
                # Do not guess pH from numeric IDs or arbitrary numeric attributes.
                if numeric or generic_count >= self.GENERIC_FIELD_LIMIT:
                    continue
                generic_count += 1
            fields.append((index, field.name(), primary, named, numeric))
        samples = {name: [] for _, name, _, _, _ in fields}
        rows = 0
        error = False
        if fields:
            request = QgsFeatureRequest().setFlags(QgsFeatureRequest.Flag.NoGeometry)
            request.setSubsetOfAttributes([index for index, *_ in fields])
            request.setLimit(self.SAMPLE_LIMIT)
            iterator = None
            try:
                iterator = layer.getFeatures(request)
                for feature in iterator:
                    rows += 1
                    for _, name, *_ in fields:
                        value = self._text(feature[name])
                        if value:
                            samples[name].append(value)
                    # Also enforce the limit for providers ignoring setLimit.
                    if rows >= self.SAMPLE_LIMIT:
                        break
            except Exception:
                error = True
            finally:
                if iterator is not None:
                    iterator.close()
        candidates = []
        for _, name, primary, named, numeric in fields:
            values = samples[name]
            matches = sum(self._known_value(role, value) for value in values)
            ratio = matches / len(values) if values else 0
            if numeric and values and ratio < 0.8:
                continue
            # Generic bare numbers cannot establish acidity, even in text fields.
            if role == 'soil' and not primary:
                meaningful = [v for v in values if not re.fullmatch(r'\d+(?:[.,]\d+)?', v)]
                matches = sum(self._known_value(role, v) for v in meaningful)
                ratio = matches / len(values) if values else 0
            if not primary and not (matches and ratio >= 0.6):
                continue
            clear = primary and not error and (not values or ratio >= 0.8)
            reason = ('nome e valori compatibili' if values and clear else
                      'nome specifico; valori non disponibili' if clear else
                      'valori da verificare' if primary else 'descrizione generica; conferma necessaria')
            candidates.append({'name': name, 'score': (80 if primary else 30) + round(ratio * 20),
                               'clear': clear, 'reason': reason})
        candidates.sort(key=lambda c: (-c['score'], c['name'].casefold()))
        if len(candidates) == 1 and candidates[0]['clear']:
            result = EnvironmentFieldSuggestion(candidates[0]['name'], tuple(candidates),
                                                'automatic', candidates[0]['reason'], rows)
        elif candidates:
            result = EnvironmentFieldSuggestion(candidates[0]['name'], tuple(candidates),
                                                'ambiguous', 'Scegli un campo per confermare la proposta.', rows)
        else:
            result = EnvironmentFieldSuggestion(reason='Nessun campo sicuro: scegli il campo manualmente.',
                                                sampled_rows=rows)
        if len(self._cache) >= 64:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = result
        return result
