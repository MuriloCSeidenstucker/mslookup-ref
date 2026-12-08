import re
from decimal import Decimal, InvalidOperation

from src.core.models.pharmaceutical import (
    ConcentrationComponent,
    ConcentrationDimension,
    ExtractedEvidence,
    PharmaceuticalProfile,
    ProfileCompleteness,
    ReleaseType,
)
from src.services.pharmaceutical_conversion_service import (
    PharmaceuticalConversionService,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)
from src.utils.normalizer import normalize_text

_ANVISA_STATUS_SUFFIX_RE = re.compile(
    r"\s+\b(ativo|inativo|cancelada|caduca)\s*$", re.IGNORECASE
)
_DOUBLE_SLASH_RE = re.compile(r"/{2,}")
_UI_COMMA_ML_RE = re.compile(r"\bui\s*,\s*ml\b", re.IGNORECASE)
_NUMBER_TOKEN = r"\d+(?:[.,]\d+)?"

_GROUPED_CONC_RE = re.compile(
    rf"(?:\(\s*({_NUMBER_TOKEN}(?:\s*\+\s*{_NUMBER_TOKEN})+)\s*\)"
    rf"|({_NUMBER_TOKEN}(?:\s*\+\s*{_NUMBER_TOKEN})+))\s*"
    rf"(mcg/ml|mcg/dose|ui/ml|mg/ml|mg/g|g/ml|g/l|mg|mcg|g|ui)\b",
    re.IGNORECASE,
)

_SINGLE_RATIO_RE = re.compile(
    rf"(?<![a-z0-9.])({_NUMBER_TOKEN})\s*(mcg|mg|g|kg|ui|u)\s*/\s*(?:({_NUMBER_TOKEN})\s*)?(jato\s+dose|ml|l|g|dose|jato)\b",
    re.IGNORECASE,
)

_UNSUPPORTED_UNIT_RE = re.compile(
    rf"(?<![a-z0-9.])({_NUMBER_TOKEN})\s*(meq/ml|mmol/ml|meq|mmol|ppm|kcal|ui/mg)\b",
    re.IGNORECASE,
)

_PERCENT_RE = re.compile(
    rf"(?<![a-z0-9.])({_NUMBER_TOKEN})\s*%(?:\s*(p/v|m/v|w/v|p/p|m/m|w/w))?",
    re.IGNORECASE,
)

_SINGLE_UNIT_RE = re.compile(
    rf"(?<![a-z0-9./])({_NUMBER_TOKEN})\s*(mcg|mg|g|kg|ui|ml|l)\b(?!\s*/)",
    re.IGNORECASE,
)

_PACKAGE_COUNT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:cx|ct)\s+(\d+)\s+(?:amp|ampola|fa|fr|bols|bolsa|ser|seringa|tb|bisnaga|bg|env|flac)\b"
    ),
    re.compile(
        r"\b(?:bl|blister|env|strip|tb|fr|caixa|cx|ct)\b[^+;\n]*?\bx\s*(\d+)\s*(?:doses|acion)?\b(?!\s*(?:ml|l|g|mg|mcg|kg)\b)"
    ),
    re.compile(
        r"\b(\d+)\s*(?:doses|jatos|acion|acionamentos|unidades|comprimidos|capsulas|ampolas|frascos)\b"
    ),
)

_VOLUME_CONTEXT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\bx\s*({_NUMBER_TOKEN})\s*(ml|l)\b"),
    re.compile(
        rf"\b(?:ampola|amp|frasco-ampola|frasco\s*-\s*ampola|frasco|fa|seringa\s+preenchida|ser|bolsa|bols|flaconete)\b[^+;\n]{{0,35}}?(?:de|com|x)?\s*(?<![/\d.])({_NUMBER_TOKEN})\s*(ml|l)\b"
    ),
    re.compile(
        rf"(?:solucao|suspensao|xarope|gotas|emulsao|sus|sol)\b[^+;\n]{{0,50}}?(?<![/\d.])\b({_NUMBER_TOKEN})\s*(ml|l)\b"
    ),
)

_NET_WEIGHT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"\b(?:bg|bisnaga|tubo|tb|pote|pomada|creme|gel)\b[^+;\n]{{0,35}}?(?:de|com|x)?\s*({_NUMBER_TOKEN})\s*(g|kg)\b"
    ),
    re.compile(rf"\bx\s*({_NUMBER_TOKEN})\s*(g|kg)\b"),
)

_NON_MEDICATION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\bglicosimetro(?:s)?\b|\bmedidor\s+de\s+glicose\b"),
        "Equipamento medidor de glicose",
    ),
    (
        re.compile(
            r"\bfita(?:s)?\s+(?:para\s+)?teste(?:s)?\s+de\s+glicemia\b|\btira(?:s)?\s+reagente(?:s)?\b"
        ),
        "Insumo diagnóstico (fita/tira de glicemia)",
    ),
    (
        re.compile(
            r"\b(sensor|sonda|cateter|luva|scalp|equipo|lanceta|agulha|atadura|gaze|esparadrapo|algodao)\b"
        ),
        "Correlato/dispositivo médico",
    ),
    (
        re.compile(r"\bseringa\b(?!\s+preenchida)"),
        "Seringa sem indicação de preenchimento medicamentoso",
    ),
)

_PHARMACEUTICAL_FORM_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\bpo\s+liof(?:ilizado)?\s*(?:para\s*)?(?:sol(?:ucao)?\s*)?inj(?:etavel)?\b"
        ),
        "PO_LIOFILIZADO_PARA_SOLUCAO_INJETAVEL",
    ),
    (
        re.compile(r"\bpo\s*(?:para\s*)?(?:sol(?:ucao)?\s*)?inj(?:etavel)?\b"),
        "PO_PARA_SOLUCAO_INJETAVEL",
    ),
    (
        re.compile(r"\bpo\s*(?:para\s*)?sus(?:pensao)?\s*or(?:al)?\b"),
        "PO_PARA_SUSPENSAO_ORAL",
    ),
    (re.compile(r"\bemu(?:lsao)?\s*inj(?:etavel)?\b"), "EMULSAO_INJETAVEL"),
    (re.compile(r"\bsol(?:ucao)?\s*infus(?:ao)?\b"), "SOLUCAO_PARA_INFUSAO"),
    (re.compile(r"\bsol(?:ucao)?\s*inj(?:etavel)?\b"), "SOLUCAO_INJETAVEL"),
    (re.compile(r"\bsus(?:pensao)?\s*inj(?:etavel)?\b"), "SUSPENSAO_INJETAVEL"),
    (
        re.compile(
            r"\bsus(?:pensao)?\s*aer(?:ossol)?(?:\s*inal(?:\s*or)?)?\b|\baerossol\s*oral\b|\bsol(?:ucao)?\s*aer(?:ossol)?\b"
        ),
        "AEROSSOL_ORAL",
    ),
    (re.compile(r"\bsus(?:pensao)?\s*oft(?:almica)?\b"), "SUSPENSAO_OFTALMICA"),
    (re.compile(r"\bsol(?:ucao)?\s*oft(?:almica)?\b"), "SOLUCAO_OFTALMICA"),
    (
        re.compile(
            r"\bsol(?:ucao)?\s*or(?:al)?\s*(?:em\s*)?gotas\b|\bsol\s+or/gts\b|\bgotas\b"
        ),
        "SOLUCAO_ORAL_GOTAS",
    ),
    (re.compile(r"\bsus(?:pensao)?\s*or(?:al)?\b"), "SUSPENSAO_ORAL"),
    (re.compile(r"\bsol(?:ucao)?\s*or(?:al)?\b"), "SOLUCAO_ORAL"),
    (
        re.compile(
            r"\b(?:comprimido|comprimidos|comp|compr)\b\s+rev(?:estido|estidos)?\b|\bcom\s+rev\b"
        ),
        "COMPRIMIDO_REVESTIDO",
    ),
    (
        re.compile(
            r"\b(?:comprimido|comprimidos|comp|compr)\b|(?:(?<= mg )|(?<= mcg )|(?<= g )|(?<= ui ))(?:com|cm)\b|\b(?:com|cm)\s+(?:ct|bl|fr|env|mast|sl|oro|eferv|disp)\b"
        ),
        "COMPRIMIDO",
    ),
    (re.compile(r"\bcap(?:s|sula|sulas)?\s*mole(?:s)?\b"), "CAPSULA_MOLE"),
    (re.compile(r"\bcap(?:s|sula|sulas)?\b"), "CAPSULA"),
    (re.compile(r"\bgran(?:ulado)?\b"), "GRANULADO"),
    (re.compile(r"\bpom(?:ada)?\b"), "POMADA"),
    (re.compile(r"\bcrem(?:e)?\b"), "CREME"),
    (re.compile(r"\bgel\b"), "GEL"),
    (re.compile(r"\bxarope\b|\bxpe\b"), "XAROPE"),
    (re.compile(r"\bsupositorio(?:s)?\b"), "SUPOSITORIO"),
    (re.compile(r"\binjetavel\b"), "INJETAVEL"),
    (re.compile(r"\bsolucao\b"), "SOLUCAO"),
    (re.compile(r"\bsuspensao\b"), "SUSPENSAO"),
)

_CONTAINER_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bfrasco\s*-\s*ampola\b|\bfa\b"), "FRASCO_AMPOLA"),
    (re.compile(r"\bseringa\s+preenchida\b|\bser\b"), "SERINGA_PREENCHIDA"),
    (re.compile(r"\bbols(?:a)?\b"), "BOLSA"),
    (re.compile(r"\bampola(?:s)?\b|\bamp\b"), "AMPOLA"),
    (re.compile(r"\bfrasco(?:s)?\b|\bfr\b"), "FRASCO"),
    (re.compile(r"\bbisnaga(?:s)?\b|\bbg\b"), "BISNAGA"),
    (re.compile(r"\btb\s+al\b|\btubo(?:s)?\b"), "TUBO"),
    (re.compile(r"\bblister\b|\bbl\b"), "BLISTER"),
    (re.compile(r"\best(?:\s+plas)?\b"), "ESTOJO"),
)

_ROUTE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(im/iv/sc|iv/im|im/iv|iv/sc|sc/iv)\b"), "MULTIPLA"),
    (re.compile(r"\b(iv|ev|intravenosa|endovenosa)\b"), "INTRAVENOSA"),
    (re.compile(r"\b(im|intramuscular)\b"), "INTRAMUSCULAR"),
    (re.compile(r"\b(sc|subcut|subcutanea|subcutaneo)\b"), "SUBCUTANEA"),
    (re.compile(r"\b(inal\s*or|inalatoria|aerossol\s*oral)\b"), "INALATORIA_ORAL"),
    (re.compile(r"\b(oft|oftalmica|oftalmico)\b"), "OFTALMICA"),
    (re.compile(r"\b(derm|dermatologica|topica|topico)\b"), "TOPICA"),
    (re.compile(r"\b(nasal)\b"), "NASAL"),
    (re.compile(r"\b(retal)\b"), "RETAL"),
    (re.compile(r"\b(vaginal)\b"), "VAGINAL"),
    (re.compile(r"\b(oral|or)\b"), "ORAL"),
)

_RELEASE_RULES: tuple[tuple[re.Pattern[str], ReleaseType], ...] = (
    (
        re.compile(
            r"\bliberacao\s+prolongada\b|\bretard\b|\bxr\b|\bsr\b|\bxl\b|\ber\b|\blp\b"
        ),
        ReleaseType.EXTENDED,
    ),
    (
        re.compile(
            r"\bliberacao\s+retardada\b|\bgastrorresistente\b|\benterico\b|\benterica\b"
        ),
        ReleaseType.DELAYED,
    ),
    (re.compile(r"\bliberacao\s+controlada\b|\bcr\b"), ReleaseType.CONTROLLED),
    (re.compile(r"\bliberacao\s+modificada\b|\bmr\b"), ReleaseType.MODIFIED),
    (re.compile(r"\bliberacao\s+imediata\b"), ReleaseType.IMMEDIATE),
)

_ADDITIONAL_CHAR_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsist(?:\s+)?fech\b|\bsistema\s+fechado\b"), "SISTEMA_FECHADO"),
    (re.compile(r"\bemb\s+hosp\b|\bembalagem\s+hospitalar\b"), "EMBALAGEM_HOSPITALAR"),
    (
        re.compile(
            r"\bc/\s*vaso\b|\bcom\s+vaso(?:\s*constritor(?:a)?|\s*constrito)?\b"
        ),
        "COM_VASOCONSTRITOR",
    ),
    (
        re.compile(r"\bs/\s*vaso\b|\bsem\s+vaso(?:\s*constritor)?\b"),
        "SEM_VASOCONSTRITOR",
    ),
    (re.compile(r"\bvd\s+amb\b|\bvidro\s+ambar\b"), "VIDRO_AMBAR"),
    (re.compile(r"\bvd\s+trans\b|\bvidro\s+transparente\b"), "VIDRO_TRANSPARENTE"),
    (re.compile(r"\bvd\s+inc\b|\bvidro\s+incolor\b"), "VIDRO_INCOLOR"),
    (re.compile(r"\bplas\s+trans\b"), "PLASTICO_TRANSPARENTE"),
    (re.compile(r"\bplas\s+opc\b"), "PLASTICO_OPACO"),
)

_ACCESSORY_SPLIT_RE = re.compile(
    r"\+\s*(?:(\d+\s+)?(?:dil\b|ser\s*dos|seringa\b|ser\b|bomb\b|adapt\b|espac\b|dispositivo\b|aplicador\b|haste\b|agulha(?:s)?\b|caneta(?:s)?\b|lanceta(?:s)?\b|equipo(?:s)?\b|sist(?:ema)?\s*aplic(?:ador)?\b).*?)(?=\s+x\s+\d+\s*(?:doses|jatos|acion)|$)",
    re.IGNORECASE,
)


def parse_pharmaceutical_decimal_with_ambiguity(
    raw_number: str,
    *,
    unit_hint: str = "",
) -> tuple[Decimal, bool]:
    cleaned = raw_number.strip()
    is_ambiguous = False
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", cleaned):
        suffix_all_zeros = cleaned.endswith(".000")
        if unit_hint.lower().startswith("ui") or suffix_all_zeros:
            cleaned = cleaned.replace(".", "")
        else:
            is_ambiguous = True
    try:
        return Decimal(cleaned), is_ambiguous
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric token '{raw_number}'") from exc


def parse_pharmaceutical_decimal(raw_number: str, *, unit_hint: str = "") -> Decimal:
    value, _ = parse_pharmaceutical_decimal_with_ambiguity(
        raw_number,
        unit_hint=unit_hint,
    )
    return value


def _split_top_level_unit_dimension(
    unit: str,
) -> tuple[ConcentrationDimension, str, str | None]:
    lower = unit.strip().lower()
    if "/" not in lower:
        if lower == "ui":
            return ConcentrationDimension.ACTIVITY, "ui", None
        if lower in {"ml", "l"}:
            return ConcentrationDimension.VOLUME, lower, None
        return ConcentrationDimension.MASS, lower, None

    num, den = lower.split("/", 1)
    if num in {"ui", "u"} and den in {"ml", "l", "g"}:
        return ConcentrationDimension.ACTIVITY_CONCENTRATION, num, den
    if den in {"jato dose", "jato"}:
        return ConcentrationDimension.MASS_PER_DOSE, num, "jato"
    if den == "dose":
        return ConcentrationDimension.MASS_PER_DOSE, num, "dose"
    return ConcentrationDimension.MASS_CONCENTRATION, num, den


def _strip_span_from_text(text: str, span_start: int, span_end: int) -> str:
    return f"{text[:span_start]}{' ' * (span_end - span_start)}{text[span_end:]}"


class PharmaceuticalInterpreterService:
    def __init__(self, vocabulary_service: PharmaceuticalVocabularyService):
        self.__vocab = vocabulary_service

    def interpret(
        self,
        description: str,
        *,
        source_kind_hint: str | None = None,
    ) -> PharmaceuticalProfile:
        original = description or ""
        norm_raw = normalize_text(original) or ""
        evidences: list[ExtractedEvidence] = []
        ambiguities: list[str] = []

        working, regulatory_suffix = self._preprocess_text(norm_raw, evidences)
        working_primary, accessories = self._extract_accessories(working, evidences)

        source_kind = source_kind_hint or self._infer_source_kind(
            norm_raw, regulatory_suffix
        )

        non_med_indicators = self._detect_non_medication_indicators(working_primary)
        active_ingredients, hypotheses, commercial_name = self.__vocab.match_text(
            working_primary,
            is_medication_likely=not bool(non_med_indicators),
        )
        if non_med_indicators and re.search(
            r"\b(?:medidor|teste|testes|aparelho)\s+de\b", working_primary
        ):
            active_ingredients = []
        is_medication_likely = not (non_med_indicators and not active_ingredients)

        if non_med_indicators and active_ingredients:
            ambiguities.append(
                f"Termos conflitantes de medicamento e correlato: {', '.join(non_med_indicators)}"
            )

        for hyp in hypotheses:
            ambiguities.append(
                f"Hipótese de correspondência para '{hyp.matched_text}': {hyp.canonical_name} ({hyp.evidence})"
            )

        if not is_medication_likely:
            return PharmaceuticalProfile(
                original_description=original,
                normalized_description=norm_raw,
                source_kind=source_kind,
                is_medication_likely=False,
                completeness=ProfileCompleteness.NON_MEDICATION,
                non_medication_indicators=non_med_indicators,
                evidences=evidences,
                unknown_attributes=[
                    "principio_ativo",
                    "concentracao",
                    "forma_farmaceutica",
                ],
                ambiguities=ambiguities,
            )

        form, form_raw, matched_forms = self._extract_pharmaceutical_form(
            working_primary, evidences
        )
        if len(matched_forms) > 1:
            ambiguities.append(
                f"Formas farmacêuticas conflitantes identificadas: {', '.join(matched_forms)}"
            )

        route, route_raw = self._extract_route(
            working_primary, form, evidences, ambiguities
        )
        container, container_raw = self._extract_container(working_primary, evidences)
        release_type = self._extract_release_type(working_primary, evidences)
        additional_chars, pack_hierarchy = self._extract_characteristics_and_hierarchy(
            working_primary, evidences
        )

        volume_val, volume_unit, occupied_spans = self._extract_volume(
            working_primary, evidences
        )
        net_val, net_unit, net_spans = self._extract_net_weight(
            working_primary, evidences
        )
        occupied_spans.extend(net_spans)

        units_per_package, pkg_spans = self._extract_units_per_package(
            working_primary, evidences
        )
        occupied_spans.extend(pkg_spans)

        masked_for_conc = working_primary
        for start, end in sorted(occupied_spans, key=lambda x: x[0], reverse=True):
            masked_for_conc = _strip_span_from_text(masked_for_conc, start, end)

        concentrations, unit_quantities, unsupported = self._extract_quantities(
            masked_for_conc,
            active_count=len(active_ingredients) + len(hypotheses),
            evidences=evidences,
            ambiguities=ambiguities,
        )

        concentrations = self._deduplicate_equivalent_concentrations(
            concentrations,
            source_text=masked_for_conc,
            evidences=evidences,
        )

        mapping_status = self._evaluate_substance_concentration_mapping(
            exact_count=len(active_ingredients),
            hyp_count=len(hypotheses),
            dose_count=len(concentrations) + len(unit_quantities),
            concentrations=concentrations,
        )

        unknown_attributes = self._collect_unknown_attributes(
            active_ingredients=active_ingredients,
            hypotheses=hypotheses,
            concentrations=concentrations,
            unit_quantities=unit_quantities,
            form=form,
            route=route,
            container=container,
            volume_val=volume_val,
            units_per_package=units_per_package,
        )

        completeness = self._evaluate_completeness(
            active_ingredients=active_ingredients,
            hypotheses=hypotheses,
            concentrations=concentrations,
            unit_quantities=unit_quantities,
            form=form,
        )

        return PharmaceuticalProfile(
            original_description=original,
            normalized_description=norm_raw,
            source_kind=source_kind,
            is_medication_likely=True,
            completeness=completeness,
            non_medication_indicators=non_med_indicators,
            active_ingredients=active_ingredients,
            ingredient_hypotheses=hypotheses,
            commercial_name_informed=commercial_name,
            concentrations=concentrations,
            unit_quantities=unit_quantities,
            unsupported_expressions=unsupported,
            pharmaceutical_form=form,
            pharmaceutical_form_raw=form_raw,
            administration_route=route,
            administration_route_raw=route_raw,
            container_type=container,
            container_type_raw=container_raw,
            volume_per_container=volume_val,
            volume_unit=volume_unit,
            net_weight_per_container=net_val,
            net_weight_unit=net_unit,
            units_per_package=units_per_package,
            package_hierarchy=pack_hierarchy,
            release_type=release_type,
            additional_characteristics=additional_chars,
            accessories=accessories,
            regulatory_status_suffix=regulatory_suffix,
            evidences=evidences,
            unknown_attributes=unknown_attributes,
            ambiguities=ambiguities,
            has_ambiguities=bool(ambiguities),
            concentration_substance_mapping_status=mapping_status,
        )

    @staticmethod
    def _preprocess_text(
        norm_raw: str, evidences: list[ExtractedEvidence]
    ) -> tuple[str, str | None]:
        working = norm_raw
        regulatory_suffix = None
        suffix_match = _ANVISA_STATUS_SUFFIX_RE.search(working)
        if suffix_match:
            regulatory_suffix = suffix_match.group(1).capitalize()
            evidences.append(
                ExtractedEvidence(
                    field_name="regulatory_status_suffix",
                    raw_span=suffix_match.group(1),
                    rule_name="anvisa_status_suffix",
                    detail="Sufixo regulatório do texto de apresentação preservado separadamente.",
                )
            )
            working = _ANVISA_STATUS_SUFFIX_RE.sub("", working).strip()

        if "//" in working:
            working = _DOUBLE_SLASH_RE.sub("/", working)
            evidences.append(
                ExtractedEvidence(
                    field_name="normalized_text",
                    raw_span="//",
                    rule_name="normalize_double_slash",
                    detail="Barra duplicada normalizada para '/'.",
                )
            )

        if _UI_COMMA_ML_RE.search(working):
            working = _UI_COMMA_ML_RE.sub("ui/ml", working)
            evidences.append(
                ExtractedEvidence(
                    field_name="normalized_text",
                    raw_span="ui,ml",
                    rule_name="normalize_ui_comma_ml",
                    detail="Notação 'ui,ml' normalizada para 'ui/ml'.",
                )
            )

        return working, regulatory_suffix

    @staticmethod
    def _extract_accessories(
        working: str, evidences: list[ExtractedEvidence]
    ) -> tuple[str, list[str]]:
        accessories: list[str] = []
        updated = working
        while True:
            match = _ACCESSORY_SPLIT_RE.search(updated)
            if not match:
                break
            clause = match.group(0).lstrip("+").strip()
            accessories.insert(0, clause)
            evidences.append(
                ExtractedEvidence(
                    field_name="accessories",
                    raw_span=match.group(0),
                    rule_name="extract_accessory_or_diluent",
                    detail="Acessório ou diluente separado da apresentação principal para evitar mistura de volumes.",
                )
            )
            updated = f"{updated[: match.start()]} {updated[match.end() :]}".strip()
        return updated, accessories

    @staticmethod
    def _infer_source_kind(norm_raw: str, regulatory_suffix: str | None) -> str:
        has_anvisa_markers = bool(
            regulatory_suffix
            or re.search(
                r"\b(cx|ct)\s+\d+\b|\bvd\s+(trans|amb|inc)\b|\bsist\s+fech\b|\bemb\s+hosp\b",
                norm_raw,
            )
        )
        has_bid_markers = bool(
            re.search(
                r"\b(dosagem|concentracao|indicacao|apresentacao|forma\s+farmaceutica)\s*:",
                norm_raw,
            )
        )
        if has_anvisa_markers and not has_bid_markers:
            return "ANVISA_PRESENTATION"
        if has_bid_markers:
            return "BID_DESCRIPTION"
        return "BID_DESCRIPTION"

    @staticmethod
    def _detect_non_medication_indicators(working: str) -> list[str]:
        indicators: list[str] = []
        for pattern, label in _NON_MEDICATION_PATTERNS:
            if pattern.search(working):
                indicators.append(label)
        return indicators

    @staticmethod
    def _extract_pharmaceutical_form(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[str | None, str | None, list[str]]:
        matched_forms: list[str] = []
        first_raw: str | None = None
        masked = working
        for pattern, canonical_form in _PHARMACEUTICAL_FORM_RULES:
            match = pattern.search(masked)
            if not match:
                continue
            if canonical_form not in matched_forms:
                matched_forms.append(canonical_form)
            if first_raw is None:
                first_raw = match.group(0)
            evidences.append(
                ExtractedEvidence(
                    field_name="pharmaceutical_form",
                    raw_span=match.group(0),
                    rule_name=canonical_form,
                    detail="Forma farmacêutica extraída do texto.",
                )
            )
            masked = _strip_span_from_text(masked, match.start(), match.end())
        distinct_broad = {
            (
                "COMPRIMIDO"
                if f.startswith("COMPRIMIDO")
                else "CAPSULA" if f.startswith("CAPSULA") else f
            )
            for f in matched_forms
        }
        return (
            (matched_forms[0] if matched_forms else None),
            first_raw,
            sorted(distinct_broad),
        )

    @staticmethod
    def _extract_route(
        working: str,
        form: str | None,
        evidences: list[ExtractedEvidence],
        ambiguities: list[str],
    ) -> tuple[str | None, str | None]:
        for pattern, route_name in _ROUTE_RULES:
            match = pattern.search(working)
            if not match:
                continue
            raw_span = match.group(0)
            if route_name == "MULTIPLA":
                ambiguities.append(
                    f"Múltiplas vias de administração declaradas: '{raw_span.upper()}'."
                )
                evidences.append(
                    ExtractedEvidence(
                        field_name="administration_route",
                        raw_span=raw_span,
                        rule_name="MULTIPLA",
                        detail="Múltiplas vias declaradas sem exclusividade.",
                    )
                )
                return raw_span.upper(), raw_span
            evidences.append(
                ExtractedEvidence(
                    field_name="administration_route",
                    raw_span=raw_span,
                    rule_name=route_name,
                    detail="Via de administração explícita.",
                )
            )
            return route_name, raw_span

        if form and form.endswith("_ORAL"):
            return "ORAL", None
        if form and form.endswith("_OFTALMICA"):
            return "OFTALMICA", None
        return None, None

    @staticmethod
    def _extract_container(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[str | None, str | None]:
        for pattern, container_name in _CONTAINER_RULES:
            match = pattern.search(working)
            if match:
                evidences.append(
                    ExtractedEvidence(
                        field_name="container_type",
                        raw_span=match.group(0),
                        rule_name=container_name,
                        detail="Recipiente ou embalagem primária identificado.",
                    )
                )
                return container_name, match.group(0)
        return None, None

    @staticmethod
    def _extract_release_type(
        working: str, evidences: list[ExtractedEvidence]
    ) -> ReleaseType | None:
        for pattern, release_type in _RELEASE_RULES:
            match = pattern.search(working)
            if match:
                evidences.append(
                    ExtractedEvidence(
                        field_name="release_type",
                        raw_span=match.group(0),
                        rule_name=release_type.value,
                        detail="Tipo de liberação identificado.",
                    )
                )
                return release_type
        return None

    @staticmethod
    def _extract_characteristics_and_hierarchy(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[list[str], list[str]]:
        chars: list[str] = []
        for pattern, label in _ADDITIONAL_CHAR_RULES:
            match = pattern.search(working)
            if match:
                chars.append(label)
                evidences.append(
                    ExtractedEvidence(
                        field_name="additional_characteristics",
                        raw_span=match.group(0),
                        rule_name=label,
                        detail="Característica adicional identificada.",
                    )
                )
        hierarchy = [
            match.group(1).upper()
            for match in re.finditer(
                r"\b(cx|ct|bl|est|fa|amp|fr|bg|tb|ser|bols)\b", working
            )
        ]
        return chars, hierarchy

    @staticmethod
    def _extract_volume(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[Decimal | None, str | None, list[tuple[int, int]]]:
        occupied: list[tuple[int, int]] = []
        selected: tuple[Decimal, str] | None = None
        for pattern in _VOLUME_CONTEXT_PATTERNS:
            for match in pattern.finditer(working):
                raw_num = match.group(1)
                unit = match.group(2).lower()
                immediate_prefix = working[
                    max(0, match.start(1) - 2) : match.start(1)
                ].strip()
                if immediate_prefix.endswith("/"):
                    continue
                val = parse_pharmaceutical_decimal(raw_num, unit_hint=unit)
                occupied.append((match.start(1), match.end(2)))
                if selected is None:
                    selected = (val, unit)
                    evidences.append(
                        ExtractedEvidence(
                            field_name="volume_per_container",
                            raw_span=match.group(0),
                            rule_name="volume_extraction",
                            detail=f"Volume por recipiente identificado ({val} {unit}) distinto de concentração.",
                        )
                    )
        if selected is not None:
            return selected[0], selected[1], occupied
        return None, None, occupied

    @staticmethod
    def _extract_net_weight(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[Decimal | None, str | None, list[tuple[int, int]]]:
        occupied: list[tuple[int, int]] = []
        for pattern in _NET_WEIGHT_PATTERNS:
            match = pattern.search(working)
            if match:
                raw_num = match.group(1)
                unit = match.group(2).lower()
                val = parse_pharmaceutical_decimal(raw_num, unit_hint=unit)
                occupied.append((match.start(1), match.end(2)))
                evidences.append(
                    ExtractedEvidence(
                        field_name="net_weight_per_container",
                        raw_span=match.group(0),
                        rule_name="net_weight_extraction",
                        detail=f"Peso líquido de recipiente/bisnaga identificado ({val} {unit}), separado de massa de princípio ativo.",
                    )
                )
                return val, unit, occupied
        return None, None, occupied

    @staticmethod
    def _extract_units_per_package(
        working: str,
        evidences: list[ExtractedEvidence],
    ) -> tuple[int | None, list[tuple[int, int]]]:
        occupied: list[tuple[int, int]] = []
        for pattern in _PACKAGE_COUNT_PATTERNS:
            match = pattern.search(working)
            if match:
                count = int(match.group(1))
                occupied.append((match.start(1), match.end(1)))
                evidences.append(
                    ExtractedEvidence(
                        field_name="units_per_package",
                        raw_span=match.group(0),
                        rule_name="package_units_extraction",
                        detail=f"Quantidade por embalagem identificada ({count}).",
                    )
                )
                return count, occupied
        return None, occupied

    @staticmethod
    def _extract_quantities(
        masked: str,
        *,
        active_count: int,
        evidences: list[ExtractedEvidence],
        ambiguities: list[str],
    ) -> tuple[list[ConcentrationComponent], list[ConcentrationComponent], list[str]]:
        concentrations: list[ConcentrationComponent] = []
        unit_quantities: list[ConcentrationComponent] = []
        unsupported: list[str] = []
        working = masked

        for match in list(_GROUPED_CONC_RE.finditer(working)):
            numbers_blob = match.group(1) or match.group(2)
            unit_raw = match.group(3)
            dimension, num_unit, den_unit = _split_top_level_unit_dimension(unit_raw)
            num_tokens = [part.strip() for part in numbers_blob.split("+")]
            note = None
            if active_count <= 1 or len(num_tokens) != active_count:
                note = "Múltiplas quantidades agrupadas sem mapeamento posicional inequívoco por substância."
                ambiguities.append(f"Concentração agrupada '{match.group(0)}': {note}")
            for tok in num_tokens:
                val = parse_pharmaceutical_decimal(tok, unit_hint=num_unit)
                comp = ConcentrationComponent(
                    raw_text=f"{tok} {unit_raw}",
                    numerator_value=val,
                    numerator_unit=num_unit,
                    denominator_value=Decimal("1") if den_unit else None,
                    denominator_unit=den_unit,
                    dimension=dimension,
                    ambiguity_note=note,
                )
                if den_unit:
                    concentrations.append(comp)
                else:
                    unit_quantities.append(comp)
            evidences.append(
                ExtractedEvidence(
                    field_name="concentrations",
                    raw_span=match.group(0),
                    rule_name="grouped_association_concentration",
                    detail="Expressão agrupada de múltiplos componentes extraída.",
                )
            )
            working = _strip_span_from_text(working, match.start(), match.end())

        for match in list(_SINGLE_RATIO_RE.finditer(working)):
            val, is_num_amb = parse_pharmaceutical_decimal_with_ambiguity(
                match.group(1), unit_hint=match.group(2)
            )
            if is_num_amb:
                ambiguities.append(
                    f"Separador decimal/milhar potencialmente ambíguo em '{match.group(1)}' ({match.group(0)})."
                )
            num_unit = match.group(2).lower()
            if match.group(3):
                den_val, den_amb = parse_pharmaceutical_decimal_with_ambiguity(
                    match.group(3)
                )
                if den_amb:
                    ambiguities.append(
                        f"Separador decimal/milhar potencialmente ambíguo em '{match.group(3)}' ({match.group(0)})."
                    )
            else:
                den_val = Decimal("1")
            raw_den = match.group(4).lower()
            den_unit = "jato" if raw_den == "jato dose" else raw_den
            dimension, _, _ = _split_top_level_unit_dimension(f"{num_unit}/{den_unit}")
            comp = ConcentrationComponent(
                raw_text=match.group(0),
                numerator_value=val,
                numerator_unit=num_unit,
                denominator_value=den_val,
                denominator_unit=den_unit,
                dimension=dimension,
            )
            concentrations.append(comp)
            evidences.append(
                ExtractedEvidence(
                    field_name="concentrations",
                    raw_span=match.group(0),
                    rule_name="ratio_concentration",
                    detail="Concentração razão extraída preservando numerador e denominador.",
                )
            )
            working = _strip_span_from_text(working, match.start(), match.end())

        for match in list(_UNSUPPORTED_UNIT_RE.finditer(working)):
            val = parse_pharmaceutical_decimal(match.group(1), unit_hint=match.group(2))
            unit_raw = match.group(2).lower()
            unsupported.append(match.group(0))
            concentrations.append(
                ConcentrationComponent(
                    raw_text=match.group(0),
                    numerator_value=val,
                    numerator_unit=unit_raw,
                    denominator_value=None,
                    denominator_unit=None,
                    dimension=ConcentrationDimension.UNSUPPORTED,
                    is_supported=False,
                    ambiguity_note=f"Unidade '{unit_raw}' não suportada para conversão automática.",
                )
            )
            evidences.append(
                ExtractedEvidence(
                    field_name="unsupported_expressions",
                    raw_span=match.group(0),
                    rule_name="unsupported_unit_preserved",
                    detail="Unidade não suportada preservada sem conversão silenciosa.",
                )
            )
            working = _strip_span_from_text(working, match.start(), match.end())

        for match in list(_PERCENT_RE.finditer(working)):
            val = parse_pharmaceutical_decimal(match.group(1), unit_hint="%")
            base_raw = (match.group(2) or "").upper()
            base = (
                "W_V"
                if base_raw in {"P/V", "M/V", "W/V"}
                else "W_W" if base_raw in {"P/P", "M/M", "W/W"} else "UNKNOWN"
            )
            note = None
            if base == "UNKNOWN":
                note = "Concentração percentual sem base explícita (p/v vs p/p); conversão automática bloqueada."
                ambiguities.append(note)
            concentrations.append(
                ConcentrationComponent(
                    raw_text=match.group(0),
                    numerator_value=val,
                    numerator_unit="%",
                    denominator_value=None,
                    denominator_unit=None,
                    dimension=ConcentrationDimension.PERCENTAGE,
                    percentage_base=base,
                    ambiguity_note=note,
                )
            )
            evidences.append(
                ExtractedEvidence(
                    field_name="concentrations",
                    raw_span=match.group(0),
                    rule_name="percentage_concentration",
                    detail=f"Concentração percentual extraída (base={base}).",
                )
            )
            working = _strip_span_from_text(working, match.start(), match.end())

        for match in list(_SINGLE_UNIT_RE.finditer(working)):
            val, is_num_amb = parse_pharmaceutical_decimal_with_ambiguity(
                match.group(1), unit_hint=match.group(2)
            )
            if is_num_amb:
                ambiguities.append(
                    f"Separador decimal/milhar potencialmente ambíguo em '{match.group(1)}' ({match.group(0)})."
                )
            unit_raw = match.group(2).lower()
            dimension, num_unit, _ = _split_top_level_unit_dimension(unit_raw)
            comp = ConcentrationComponent(
                raw_text=match.group(0),
                numerator_value=val,
                numerator_unit=num_unit,
                denominator_value=None,
                denominator_unit=None,
                dimension=dimension,
            )
            if dimension == ConcentrationDimension.VOLUME:
                evidences.append(
                    ExtractedEvidence(
                        field_name="unit_quantities",
                        raw_span=match.group(0),
                        rule_name="residual_volume_quantity",
                        detail="Volume residual extraído sem confusão com massa ativa.",
                    )
                )
                unit_quantities.append(comp)
            else:
                unit_quantities.append(comp)
                evidences.append(
                    ExtractedEvidence(
                        field_name="unit_quantities",
                        raw_span=match.group(0),
                        rule_name="unit_quantity",
                        detail="Quantidade por unidade farmacêutica extraída.",
                    )
                )
            working = _strip_span_from_text(working, match.start(), match.end())

        all_dims = {comp.dimension for comp in [*concentrations, *unit_quantities]}
        if len(all_dims) > 1 and (
            ConcentrationDimension.MASS in all_dims
            and ConcentrationDimension.MASS_CONCENTRATION in all_dims
        ):
            ambiguities.append(
                "Dimensões heterogêneas misturadas na mesma descrição (massa isolada + concentração massa/volume) sem mapeamento explícito por substância."
            )

        return concentrations, unit_quantities, unsupported

    @staticmethod
    def _deduplicate_equivalent_concentrations(
        concentrations: list[ConcentrationComponent],
        *,
        source_text: str,
        evidences: list[ExtractedEvidence],
    ) -> list[ConcentrationComponent]:
        if len(concentrations) <= 1:
            return concentrations
        converter = PharmaceuticalConversionService()
        kept: list[ConcentrationComponent] = []
        seen_canonicals: dict[tuple[str, Decimal], ConcentrationComponent] = {}
        for comp in concentrations:
            conv = converter.normalize_concentration_to_canonical(comp)
            if (
                conv.converted
                and conv.target_value is not None
                and conv.target_unit is not None
            ):
                key = (conv.target_unit, conv.target_value)
                prev = seen_canonicals.get(key)
                if prev is not None and not re.search(
                    rf"{re.escape(prev.raw_text)}\s*\+\s*\(?\s*{re.escape(comp.raw_text)}",
                    source_text,
                ):
                    evidences.append(
                        ExtractedEvidence(
                            field_name="concentrations",
                            raw_span=comp.raw_text,
                            rule_name="equivalent_restatement_deduplicated",
                            detail=f"Repetição dimensionalmente equivalente a '{prev.raw_text}' ({conv.target_value} {conv.target_unit}).",
                        )
                    )
                    continue
                seen_canonicals.setdefault(key, comp)
            kept.append(comp)
        return kept

    @staticmethod
    def _evaluate_substance_concentration_mapping(
        *,
        exact_count: int,
        hyp_count: int,
        dose_count: int,
        concentrations: list[ConcentrationComponent],
    ) -> str:
        total_ings = exact_count + hyp_count
        if total_ings == 0 or dose_count == 0:
            return "NOT_APPLICABLE"
        if exact_count == 1 and hyp_count == 0 and dose_count == 1:
            if not any(c.ambiguity_note for c in concentrations):
                return "MAPPED_SINGLE"
        if total_ings > 1 or dose_count > 1:
            return "AMBIGUOUS_MULTI_COMPONENT"
        return "UNRESOLVED_MAPPING"

    @staticmethod
    def _collect_unknown_attributes(
        *,
        active_ingredients,
        hypotheses,
        concentrations,
        unit_quantities,
        form,
        route,
        container,
        volume_val,
        units_per_package,
    ) -> list[str]:
        unknown: list[str] = []
        if not active_ingredients and not hypotheses:
            unknown.append("principio_ativo")
        if not concentrations and not unit_quantities:
            unknown.append("concentracao_ou_quantidade")
        if not form:
            unknown.append("forma_farmaceutica")
        if not route:
            unknown.append("via_administracao")
        if not container:
            unknown.append("recipiente")
        if volume_val is None:
            unknown.append("volume_por_recipiente")
        if units_per_package is None:
            unknown.append("unidades_por_embalagem")
        return unknown

    @staticmethod
    def _evaluate_completeness(
        *,
        active_ingredients,
        hypotheses,
        concentrations,
        unit_quantities,
        form,
    ) -> ProfileCompleteness:
        has_active = bool(active_ingredients)
        has_dose = bool(concentrations or unit_quantities)
        has_form = bool(form)
        if has_active and has_dose and has_form:
            return ProfileCompleteness.COMPLETE
        if has_active or hypotheses or has_dose or has_form:
            return ProfileCompleteness.PARTIAL
        return ProfileCompleteness.MINIMAL
