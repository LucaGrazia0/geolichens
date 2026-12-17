from dataclasses import dataclass, asdict
import re
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class SubstrateResolutionResult:
    """Esito unico e propagabile della risoluzione del substrato del record."""

    group: str = "unknown"
    raw: str = ""
    source: str = "unknown"
    locked: bool = False
    confidence: float = 0.0
    reason: str = "Nessuna evidenza sufficiente"
    wood_condition: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["substrate_group"] = data.pop("group")
        data["substrate_raw"] = data.pop("raw")
        data["substrate_source"] = data.pop("source")
        data["substrate_locked"] = data.pop("locked")
        data["substrate_confidence"] = data.pop("confidence")
        data["substrate_resolution_reason"] = data.pop("reason")
        return data


class SubstrateResolutionService:
    """Risoluzione centralizzata del substrato.

    Gerarchia:
    1. campo Substrato esplicito;
    2. campi specialistici (forofita, roccia, suolo);
    3. note ecologiche, solo se univoche;
    4. profilo ITALIC;
    5. unknown.

    Un valore esplicito del cartellino viene bloccato e non può essere
    sovrascritto dal profilo ecologico generale del taxon.
    """

    DEADWOOD = (
        "legno morto", "legno marcescente", "legno decomposto", "legno in decomposizione",
        "tronco morto", "tronchi morti", "ramo morto", "rami morti", "ceppaia", "ceppo", "dead wood", "deadwood",
        "decaying wood", "rotting wood", "fallen trunk", "stump", "legno marcio",
        "ligno putrido", "xilema morto", "tronco marcio", "tronchi marci", "ceppaie",
    )
    LIGNICOLOUS = DEADWOOD + ("lignicol",)
    EPIPHYTE = (
        "scorza", "corteccia", "bark", "epifit", "epiphyt", "tronco vivo",
        "ramo vivo", "rami vivi", "tronchi vivi", "forofita", "phorophyte", "forophyte",
    )
    ROCK = (
        "roccia", "sassicol", "saxicol", "rupicol", "rupestre", "masso", "pietra",
        "parete rocciosa", "rock", "stone", "cliff", "granito", "graniti", "gneiss", "calcari", "calcare",
        "dolomi", "quarzit", "scisto", "scisti", "ardesia", "arenari", "basalt", "serpentinit", "tonalit",
        "porfid", "marmo", "marmi", "sasso", "sassi", "ciottol", "rupe", "rupi", "affioramento roccioso",
        "muro a secco", "granite", "limestone", "sandstone", "micascisto", "micascisti",
    )
    SOIL = (
        "suolo", "terricol", "terreno", "soil", "ground", "humus", "torba",
        "peat", "sabbia", "sabbios", "argilla", "ghiaia", "detrit", "morena", "lettiera", "terriccio",
    )
    MOSS = ("muschio", "muschi", "muscicol", "moss", "bryophyte", "briofit", "sfagn", "sphagnum")
    OTHER = ("cemento", "calcestruzzo", "laterizi", "matton", "tegol", "coppo", "terracotta", "asfalto",
             "metallo", "plastica", "vetro", "fungo", "funghi", "fungicol", "foglia", "foglie", "foliicol",
             "ossa", "osso", "escrement", "letame", "coprofil", "manufatto", "substrato artificiale")
    TREE_NAMES = re.compile(
        r"\b(?:abete|abiet[ei]|larice|larici|faggio|faggi|pino|pini|quercia|querce|betulla|betulle|"
        r"frassino|castagno|salice|ontano|pioppo|acero|abies|picea|larix|fagus|pinus|quercus|betula|"
        r"fraxinus|castanea|salix|alnus|populus|acer|juniperus)\b"
    )
    MISSING = frozenset({"", "-", "–", "—", "?", "nd", "n.d", "n.d.", "n/a", "na", "null", "none", "nan",
                         "ignoto", "sconosciuto", "non indicato", "non disponibile", "non rilevato"})
    NEGATED = re.compile(r"\b(?:non|mai)\s+(?:(?:raccolt\w*|rinvenut\w*|osservat\w*)\s+)?(?:su\w*|on)\b")
    SUPPORT = re.compile(
        r"(?:^|[,;:]\s*|\b(?:raccolt\w*|rinvenut\w*|osservat\w*|trovat\w*|prelevat\w*|cresce|crescente|growing)\s+)"
        r"(?:su(?:l|llo|lla|lle|gli|i)?\s+|sull['’]\s*|on\s+)|\b(?P<label>substrato|supporto)\s*:\s*"
    )
    CONTEXT = re.compile(r"\s+(?:presso|vicino(?: a)?|nei pressi di|sopra|al di sopra di|in prossimità di)\b")
    MOSS_OVER = re.compile(r"^(?P<support>(?:su\s+)?(?:musch\w*|briofit\w*|sfagn\w*|sphagnum))\s+(?:su\w*|sopra)\s+")

    def resolve(
        self,
        substrate: Any = None,
        forophyte: Any = None,
        rock: Any = None,
        soil: Any = None,
        notes: Any = None,
        italic_profile: Optional[Dict[str, Any]] = None,
    ) -> SubstrateResolutionResult:
        raw_substrate = self._observed_text(substrate)
        if raw_substrate:
            return self._from_label(
                str(substrate).strip(), self._positive_support(raw_substrate), "specimen_label_substrate",
                "Campo Substrato esplicito del cartellino", 1.0,
            )

        if self._observed_text(forophyte):
            support = self._positive_support(self._text(forophyte))
            group = self._label_group(support)
            return SubstrateResolutionResult(
                group="unknown" if not support else "lignicolous" if group == "lignicolous" else "epiphyte",
                raw=str(forophyte).strip(), source="specimen_label_forophyte",
                locked=True, confidence=0.98, reason="Forofita esplicita con campo Substrato assente",
                wood_condition=self._wood_condition(group, support),
            )
        if self._observed_text(rock):
            return SubstrateResolutionResult(
                group="rock", raw=str(rock).strip(), source="specimen_label_rock",
                locked=True, confidence=0.95, reason="Roccia esplicita con campo Substrato assente",
            )
        if self._observed_text(soil):
            return SubstrateResolutionResult(
                group="soil", raw=str(soil).strip(), source="specimen_label_soil",
                locked=True, confidence=0.95, reason="Suolo terricolo esplicito con campo Substrato assente",
            )

        note_text = self._text(notes)
        note_support = self._positive_support(note_text, notes=True)
        if note_support or self.NEGATED.search(note_text):
            return self._from_label(
                str(notes).strip(), note_support, "ecological_notes", "Supporto indicato nelle note del cartellino", 0.75,
            )

        italic_group, italic_raw = self._from_italic(italic_profile or {})
        if italic_group:
            return SubstrateResolutionResult(
                group=italic_group, raw=italic_raw, source="ITALIC",
                locked=False, confidence=0.50, reason="Fallback dal profilo ecologico del taxon",
                wood_condition=self._wood_condition(italic_group, italic_raw),
            )
        if italic_raw:
            return SubstrateResolutionResult(reason="Il profilo ITALIC non indica un solo gruppo di substrato riconoscibile")
        return SubstrateResolutionResult(reason="Substrato assente dal cartellino e dal profilo ITALIC")

    def _from_label(self, raw, support, source, reason, confidence):
        group = self._label_group(support)
        if group is None:
            reason += " con supporto ambiguo, negato o non classificabile"
        return SubstrateResolutionResult(group or "unknown", raw, source, True, confidence if group else 0.55,
                                         reason, self._wood_condition(group, support))

    @classmethod
    def _wood_condition(cls, group, text):
        if group == "lignicolous" and any(re.search(r"\b" + re.escape(term), cls._text(text)) for term in cls.DEADWOOD):
            return "deadwood"
        return ""

    def support_text(self, resolution):
        return self._positive_support(self._text(resolution.raw), notes=resolution.source == "ecological_notes")

    def _positive_support(self, text, *, notes=False):
        if self.NEGATED.search(text):
            clauses = re.split(r"[,;]\s*|\s*\b(?:ma|bensì|invece)\b\s*", text)
            text = "; ".join(clause for clause in clauses if not self.NEGATED.search(clause) and self.SUPPORT.search(clause))
        if notes:
            targets = []
            for part in re.split(r"[;\n]|\.\s+", text):
                part = part.strip()
                for match in self.SUPPORT.finditer(part):
                    target = self.CONTEXT.split(part[match.end():], maxsplit=1)[0].strip()
                    moss = self.MOSS_OVER.match(target)
                    if moss:
                        target = moss.group("support")
                    if not self.is_missing(target) and (match.group("label") or self._groups(target) or self._label_group(target)):
                        targets.append(target)
            return " o ".join(targets)
        moss = self.MOSS_OVER.match(text)
        return moss.group("support") if moss else self.CONTEXT.split(text, maxsplit=1)[0]

    def _from_italic(self, profile: Dict[str, Any]):
        candidates = []
        for key in ("substrate", "substrate_raw", "raw_substrata", "ecology_traits", "ecology_source_note"):
            value = profile.get(key)
            if value not in (None, "", [], {}):
                candidates.append(str(value))
        for value in profile.get("substrata") or []:
            candidates.append(str(value))
        text = " | ".join(candidates)
        group = self._classify_unambiguous(self._text(text))
        if group is not None and group not in {"epiphyte", "lignicolous"} and self.italic_has_woody_substrate(profile):
            group = None
        return group, text

    def italic_has_woody_substrate(self, profile):
        """Find woody options in the substrate list, including mixed profiles."""
        values = profile.get("substrata") or []
        if isinstance(values, str):
            values = [values]
        text = " | ".join(map(str, (*values, profile.get("raw_substrata") or "")))
        for value in re.split(r"[,;/|]|\b(?:e|o|and|or)\b", self._text(text)):
            support = self._positive_support(value.strip())
            if (self._groups(support) & {"epiphyte", "lignicolous"}
                    or support in {"bosco", "forest", "woodland"}
                    or re.fullmatch(r"(?:legno|wood|lign)", support)):
                return True
        return False

    def _groups(self, text: str):
        text = re.sub(r"\bterra[\s-]+cotta\b", "terracotta", text)
        groups = {group for group, terms in (
            ("lignicolous", self.LIGNICOLOUS), ("epiphyte", self.EPIPHYTE),
            ("rock", self.ROCK), ("soil", self.SOIL), ("moss", self.MOSS), ("other", self.OTHER),
        ) if any(re.search(r"\b" + re.escape(term), text) for term in terms)}
        if re.search(r"\bterra\b", text):
            groups.add("soil")
        return groups

    def _classify_unambiguous(self, text: str):
        groups = self._groups(text)
        return next(iter(groups)) if len(groups) == 1 else None

    def _label_group(self, text: str):
        groups = self._groups(text)
        if groups == {"epiphyte", "lignicolous"} and not re.search(r"\b(?:e|and|o|oppure|or)\b|/", text):
            # Cortex on explicitly dead wood remains a lignicolous observation.
            groups = {"lignicolous"}
        if groups:
            return next(iter(groups)) if len(groups) == 1 else None
        if re.search(r"\b(?:epif\w*|cort|cortecc\w*)\b", text) or self.TREE_NAMES.search(text):
            return "epiphyte"
        if re.search(r"\b(?:sax\w*|rocc\w*|muro)\b", text):
            return "rock"
        if re.search(r"\bterr\b", text):
            return "soil"
        if re.search(r"\bmusc\b", text):
            return "moss"
        if re.search(r"\b(?:legno|wood|lign)\b", text):
            return "lignicolous"
        return None

    @classmethod
    def is_missing(cls, value):
        return cls._text(value) in cls.MISSING

    def _observed_text(self, value):
        return "" if self.is_missing(value) else self._text(value)

    @staticmethod
    def _text(value: Any) -> str:
        if value in (None, "", [], {}):
            return ""
        return str(value).strip().lower()
