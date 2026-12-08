import hashlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Optional

from src.core.models.operational_memory import (
    OPERATIONAL_NORMALIZATION_VERSION,
    ProductDomain,
    ProductIdentification,
    TechnicalProfile,
)
from src.repositories.commercial_knowledge_repository import normalize_commercial_text
from src.services.pharmaceutical_conversion_service import (
    PharmaceuticalConversionService,
)
from src.utils.device_search_tokens import (
    ADMIN_PHRASES_RE,
    extract_product_tokens_v2,
    extract_technical_traits,
)
from src.utils.normalizer import normalize_text

MATERIAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("aco_inox", re.compile(r"\b(?:aco\s*inox(?:idavel)?|inox(?:idavel)?)\b")),
    ("silicone", re.compile(r"\bsilicone\b")),
    ("latex", re.compile(r"\blatex\b")),
    ("vinil", re.compile(r"\bvinil\b")),
    ("nitrilo", re.compile(r"\bnitril[aoica]*\b")),
    ("pvc", re.compile(r"\bpvc\b")),
    ("polipropileno", re.compile(r"\bpolipropileno\b")),
    ("polietileno", re.compile(r"\bpolietileno\b")),
    ("poliamida", re.compile(r"\b(?:poliamida|nylon|nailon)\b")),
    ("algodao", re.compile(r"\balgodao\b")),
    ("viscose", re.compile(r"\bviscose\b")),
    ("poliisopreno", re.compile(r"\bpoliisopreno\b")),
    ("policloropreno", re.compile(r"\bpolicloropreno\b")),
    ("vidro", re.compile(r"\bvidro\b")),
    ("aluminio", re.compile(r"\baluminio\b")),
    ("titanio", re.compile(r"\btitanio\b")),
    ("tnt", re.compile(r"\b(?:tnt|nao\s+tecido)\b")),
)

DOSAGE_FORM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("comprimido", re.compile(r"\bcomprimid[oa]s?\b|\bcomp\.?\b")),
    ("capsula", re.compile(r"\bcapsul[ao]s?\b")),
    ("ampola", re.compile(r"\bampol[ao]s?\b")),
    ("frasco_ampola", re.compile(r"\bfrasco[-\s]*ampola\b")),
    ("solucao_injetavel", re.compile(r"\bsolucao\s+injetavel\b|\binjetavel\b")),
    ("solucao_oral", re.compile(r"\bsolucao\s+oral\b")),
    ("xarope", re.compile(r"\bxarope\b")),
    ("suspensao", re.compile(r"\bsuspensao\b")),
    ("pomada", re.compile(r"\bpomada\b")),
    ("creme", re.compile(r"\bcreme\b")),
    ("gel", re.compile(r"\bgel\b")),
    ("colirio", re.compile(r"\bcolirio\b")),
    ("gotas", re.compile(r"\bgotas\b")),
    ("po_liofilizado", re.compile(r"\bpo\s+liofilizado\b")),
)

CONCENTRATION_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:%|(?:mg/ml|g/ml|mcg/ml|ui/ml|mg/g|mg/5ml)\b)"
)
SPEC_WITH_UNIT_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*(ml|mcg|ug|mg|kg|cm|mm|fr|ch|gauge|ui|iu|unid|unidades|un|fios|l|m|g)\b"
)
DIM_SPEC_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*x\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m|ml)?\b"
)
LATEX_FREE_EXEMPT_RE = re.compile(
    r"\b(?:sem\s+latex|isent[ao]\s+de\s+latex|livre\s+de\s+latex|latex\s*-?\s*free)\b"
)

DEVICE_HEAD_HINTS = {
    "seringa",
    "agulha",
    "luva",
    "luvas",
    "cateter",
    "sonda",
    "equipo",
    "atadura",
    "gaze",
    "compressa",
    "esparadrapo",
    "fita",
    "especulo",
    "pinca",
    "tesoura",
    "bisturi",
    "curativo",
    "mascara",
    "touca",
    "avental",
    "coletor",
    "termometro",
    "oximetro",
    "estetoscopio",
    "esfigmomanometro",
    "eletrodo",
    "tubo",
    "canula",
    "fio",
    "algodao",
    "lanceta",
    "tira",
    "bolsa",
    "fralda",
}


def normalize_product_description(description: str) -> str:
    if not description or not description.strip():
        return ""
    s = unicodedata.normalize("NFKD", description)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\bDESC\.(?=\s|\d|$)", " descartavel ", s, flags=re.IGNORECASE)
    for pat in ADMIN_PHRASES_RE:
        s = pat.sub(" ", s)
    s = s.lower()
    s = re.sub(r"[^a-z0-9.,/%+\-\s]", " ", s)
    s = re.sub(
        r"\b(\d+(?:[.,]\d+)?)\s+(ml|mcg|mg|kg|cm|mm|fr|ch|gauge|ui|iu|un|fios|l|m|g)\b",
        r"\1\2",
        s,
    )
    s = re.sub(r"\b(\d+(?:[.,]\d+)?)\s+%", r"\1%", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^[\s\-:;,./]+|[\s\-:;,]+$", "", s).strip()


def normalize_brand_label(brand: Optional[str]) -> Optional[str]:
    norm = normalize_commercial_text(brand)
    return norm or None


def canonicalize_decimal_str(raw: str) -> str:
    cleaned = raw.replace(",", ".").strip()
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return cleaned
    text = format(dec.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _canon_num(raw: str) -> str:
    return canonicalize_decimal_str(raw)


_UNIT_FOLLOWUP_RE = re.compile(
    r"^\s*(?:ml|mcg|ug|mg|kg|cm|mm|fr|ch|gauge|ui|iu|unid|unidades|un|pares|par|cx|caixa|pct|fios|l|m|g|%|x\s*\d)",
    re.IGNORECASE,
)
_EXPLICIT_SIZE_RE = re.compile(
    r"(?<!\d)\b(?:tam(?:anho)?|n[oº°.]?|nro\.?|num(?:ero)?)\s*[:.]?\s*(?:(\d+(?:[.,]\d{1,2})?)|(pp|gg|xg|eg|p|m|g))\b",
    re.IGNORECASE,
)
_GLOVE_WORD_RE = re.compile(r"\bluva(?:s)?\b", re.IGNORECASE)
_GLOVE_NUMERIC_RE = re.compile(r"(?:\(\s*|\b)(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:\)|\b)")
_NON_SIZE_BEFORE_RE = re.compile(
    r"(?:lote|reg(?:istro)?|proc(?:esso)?|catmat|gms|cod(?:igo)?|ref|cx|caixa|emb(?:alagem)?|qtd|quantidade)\s*[:.\-/]*\s*$",
    re.IGNORECASE,
)
_CONC_PARSE_RE = re.compile(
    r"^(\d+(?:\.\d+)?)(mcg/ml|ug/ml|mg/ml|g/ml|ui/ml|mg/g|mg/5ml|%)$",
    re.IGNORECASE,
)

CONTROLLED_MEMORY_ABBREV_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\bac\.(?=\s|$)", re.IGNORECASE), " acido ", "ABBREV_ACIDO"),
    (
        re.compile(r"\bcompr?\.?(?=\s|$|\d)", re.IGNORECASE),
        " comprimido ",
        "ABBREV_COMPRIMIDO",
    ),
    (re.compile(r"\bcaps\.?(?=\s|$|\d)", re.IGNORECASE), " capsula ", "ABBREV_CAPSULA"),
    (
        re.compile(r"\bsol\.?\s*inj\.?(?=\s|$)", re.IGNORECASE),
        " solucao injetavel ",
        "ABBREV_SOL_INJ",
    ),
    (
        re.compile(r"\bsol\.?\s*or\.?(?=\s|$)", re.IGNORECASE),
        " solucao oral ",
        "ABBREV_SOL_ORAL",
    ),
    (
        re.compile(r"\bcirurg?\.?(?=\s|$)", re.IGNORECASE),
        " cirurgica ",
        "ABBREV_CIRURGICA",
    ),
)

CONTROLLED_PHARMA_ALIASES: dict[str, tuple[str, ...]] = {
    "aas": ("acido acetilsalicilico",),
    "hctz": ("hidroclorotiazida",),
    "dip": ("dipirona",),
}

_MEMORY_SINGULAR_MAP: dict[str, str] = {
    "luvas": "luva",
    "cirurgicas": "cirurgica",
    "cirurgicos": "cirurgico",
    "descartaveis": "descartavel",
    "estereis": "esteril",
    "seringas": "seringa",
    "agulhas": "agulha",
    "ataduras": "atadura",
    "compressas": "compressa",
    "comprimidos": "comprimido",
    "capsulas": "capsula",
    "ampolas": "ampola",
    "frascos": "frasco",
    "sondas": "sonda",
    "cateteres": "cateter",
    "equipos": "equipo",
    "pincas": "pinca",
    "especulos": "especulo",
}


def expand_controlled_memory_abbreviations(text: str) -> tuple[str, list[str]]:
    if not text:
        return "", []
    s = unicodedata.normalize("NFKD", text)
    s = "".join(c for c in s if not unicodedata.combining(c))
    applied: list[str] = []
    for pat, repl, code in CONTROLLED_MEMORY_ABBREV_RULES:
        if pat.search(s):
            s = pat.sub(repl, s)
            if code not in applied:
                applied.append(code)
    s = re.sub(r"\s+", " ", s).strip()
    return s, applied


def extract_memory_retrieval_tokens(
    description: str,
) -> tuple[Optional[str], list[str], list[str]]:
    expanded, abbrevs = expand_controlled_memory_abbreviations(description or "")
    head_raw, all_raw = extract_product_tokens_v2(expanded)
    tokens = [_MEMORY_SINGULAR_MAP.get(tok, tok) for tok in all_raw]
    head_first = head_raw[0] if head_raw else None
    head = _MEMORY_SINGULAR_MAP.get(head_first, head_first) if head_first else None
    deduped = list(dict.fromkeys(tokens))
    return head, deduped, abbrevs


def extract_nominal_sizes(norm_text: str) -> list[str]:
    if not norm_text:
        return []
    sizes: list[str] = []
    for match in _EXPLICIT_SIZE_RE.finditer(norm_text):
        prefix = norm_text[max(0, match.start() - 25) : match.start()]
        if _NON_SIZE_BEFORE_RE.search(prefix):
            continue
        trailing = norm_text[match.end() :]
        if match.group(1):
            if _UNIT_FOLLOWUP_RE.match(trailing):
                continue
            sizes.append(canonicalize_decimal_str(match.group(1)))
        elif match.group(2):
            if _UNIT_FOLLOWUP_RE.match(trailing):
                continue
            sizes.append(match.group(2).upper())

    if _GLOVE_WORD_RE.search(norm_text):
        for match in _GLOVE_NUMERIC_RE.finditer(norm_text):
            raw_num = match.group(1)
            prefix = norm_text[max(0, match.start() - 25) : match.start()]
            if _NON_SIZE_BEFORE_RE.search(prefix):
                continue
            trailing = norm_text[match.end() :]
            if _UNIT_FOLLOWUP_RE.match(trailing):
                continue
            canon = canonicalize_decimal_str(raw_num)
            try:
                val = Decimal(canon)
            except InvalidOperation:
                continue
            has_paren = match.group(0).lstrip().startswith("(")
            if Decimal("4") <= val <= Decimal("12") and (
                "." in canon
                or has_paren
                or val
                in {
                    Decimal("6"),
                    Decimal("7"),
                    Decimal("8"),
                    Decimal("9"),
                    Decimal("10"),
                }
            ):
                sizes.append(canon)
    return sorted(set(sizes))


def _normalize_concentration_str(raw: str) -> str:
    compact = re.sub(r"\s+", "", raw.lower())
    m = re.match(r"^(\d+(?:[.,]\d+)?)(.*)$", compact)
    if not m:
        return compact
    return f"{canonicalize_decimal_str(m.group(1))}{m.group(2)}"


def _concentration_family_and_value(conc: str) -> tuple[str, str]:
    m = _CONC_PARSE_RE.match(conc)
    if not m:
        return f"raw:{conc}", conc
    val = Decimal(m.group(1))
    unit = m.group(2).lower()
    if unit in {"mcg/ml", "ug/ml", "mg/ml", "g/ml"}:
        num_unit = unit.split("/")[0]
        src_u = "mcg" if num_unit == "ug" else num_unit
        conv = PharmaceuticalConversionService.convert_mass(val, src_u, "mg")
        if conv.converted and conv.target_value is not None:
            return (
                "mass_per_ml",
                f"{canonicalize_decimal_str(str(conv.target_value))}mg/ml",
            )
    return f"unit:{unit}", f"{canonicalize_decimal_str(m.group(1))}{unit}"


def extract_detailed_technical_profile(description: Optional[str]) -> TechnicalProfile:
    norm = normalize_product_description(description or "")
    traits = extract_technical_traits(description)
    profile = TechnicalProfile(
        sterility=traits.sterility,
        latex=traits.latex,
        powder=traits.powder,
        surgical_scope=traits.surgical_scope,
        patient_group=traits.patient_group,
        reusability=traits.reusability,
    )
    if not norm:
        return profile

    norm_without_latex_free = LATEX_FREE_EXEMPT_RE.sub(" ", norm)
    materials: list[str] = []
    for label, pattern in MATERIAL_PATTERNS:
        target = norm_without_latex_free if label == "latex" else norm
        if pattern.search(target):
            materials.append(label)
    profile.materials = sorted(set(materials))

    concentrations = [
        _normalize_concentration_str(match.group(0))
        for match in CONCENTRATION_RE.finditer(norm)
    ]
    profile.concentrations = sorted(set(concentrations))

    dosage_forms = [
        label for label, pattern in DOSAGE_FORM_PATTERNS if pattern.search(norm)
    ]
    profile.dosage_forms = sorted(set(dosage_forms))

    specs: list[str] = []
    for match in SPEC_WITH_UNIT_RE.finditer(norm):
        num = _canon_num(match.group(1))
        unit = match.group(2)
        if unit in {"unid", "unidades"}:
            unit = "un"
        elif unit == "ug":
            unit = "mcg"
        specs.append(f"{num}{unit}")
    for match in DIM_SPEC_RE.finditer(norm):
        a = _canon_num(match.group(1))
        b = _canon_num(match.group(2))
        unit = match.group(3) or ""
        specs.append(f"{a}x{b}{unit}")
    profile.specs = sorted(set(specs))

    extra_traits: list[str] = []
    if re.search(r"\bcom\s+agulha\b", norm):
        extra_traits.append("with_needle")
    elif re.search(r"\bsem\s+agulha\b", norm):
        extra_traits.append("without_needle")
    if re.search(r"\bluer\s*lock\b", norm):
        extra_traits.append("luer_lock")
    elif re.search(r"\bluer\s*slip\b|\bbico\s+simples\b", norm):
        extra_traits.append("luer_slip")
    profile.extra_traits = sorted(set(extra_traits))
    return profile


_GAUGE_CONTEXT_RE = re.compile(
    r"\b(?:cateter|agulha|scalp|jelco|canula|trocar|abocath|puncao|introdutor|calibre|gauge)\b",
    re.IGNORECASE,
)
_COMPACT_UPPER_GAUGE_RE = re.compile(r"(?<![.,\d])\b(1[2-9]|2[0-9]|3[0-2])G\b")


def _rewrite_gauge_before_lower(text: str) -> str:
    if not text:
        return ""
    if _GAUGE_CONTEXT_RE.search(text):
        return re.sub(
            r"(?<![.,\d])\b(1[0-9]|2[0-9]|3[0-4])\s*g\b",
            r"\1gauge",
            text,
            flags=re.IGNORECASE,
        )
    return _COMPACT_UPPER_GAUGE_RE.sub(r"\1gauge", text)


def extract_comparison_technical_profile(
    description: Optional[str],
) -> TechnicalProfile:
    raw = description or ""
    expanded, _ = expand_controlled_memory_abbreviations(raw)
    gauge_aware = _rewrite_gauge_before_lower(expanded)
    profile = extract_detailed_technical_profile(gauge_aware)
    norm_cmp = normalize_product_description(gauge_aware)
    profile.nominal_sizes = extract_nominal_sizes(norm_cmp)
    return profile


def infer_product_domain(
    description: Optional[str],
    *,
    explicit_domain: Optional[str] = None,
    official_base: Optional[str] = None,
) -> str:
    if explicit_domain in {
        ProductDomain.DRUG,
        ProductDomain.MEDICAL_DEVICE,
        ProductDomain.UNDETERMINED,
    }:
        return str(explicit_domain)

    profile = extract_detailed_technical_profile(description)
    head_tokens, all_tokens = extract_product_tokens_v2(description)
    if any(tok in DEVICE_HEAD_HINTS for tok in (head_tokens + all_tokens)):
        return ProductDomain.MEDICAL_DEVICE
    if profile.dosage_forms or profile.concentrations:
        return ProductDomain.DRUG
    _ = official_base
    return ProductDomain.UNDETERMINED


def identify_product(
    *,
    description: str,
    brand: Optional[str] = None,
    domain: Optional[str] = None,
    official_base: Optional[str] = None,
    commercial_identity_id: Optional[str] = None,
    normalization_version: str = OPERATIONAL_NORMALIZATION_VERSION,
) -> ProductIdentification:
    _ = commercial_identity_id
    resolved_domain = infer_product_domain(
        description, explicit_domain=domain, official_base=official_base
    )
    normalized_description = normalize_product_description(description)
    normalized_brand = normalize_brand_label(brand)
    profile = extract_detailed_technical_profile(description)
    fingerprint = profile.fingerprint()
    _, all_tokens = extract_product_tokens_v2(description)

    canonical_key = "|".join(
        [
            normalization_version,
            normalized_description,
            normalized_brand or "",
            fingerprint,
        ]
    )
    identity_key = hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()
    return ProductIdentification(
        domain=resolved_domain,
        original_description=description.strip(),
        normalized_description=normalized_description,
        offered_brand=brand.strip() if brand and brand.strip() else None,
        normalized_brand=normalized_brand,
        core_tokens=all_tokens,
        technical_profile=profile,
        technical_fingerprint=fingerprint,
        comparison_fingerprint=fingerprint,
        normalization_version=normalization_version,
        identity_key=identity_key,
    )


def _split_spec_unit(spec: str) -> Optional[tuple[str, str, str, str]]:
    match = re.match(r"^(\d+(?:\.\d+)?(?:x\d+(?:\.\d+)?)?)([a-z%]*)$", spec)
    if not match:
        return None
    val_raw, unit_raw = match.group(1), (match.group(2) or "_dim").lower()
    if "x" in val_raw:
        parts = [canonicalize_decimal_str(p) for p in val_raw.split("x", 1)]
        norm_val = f"{parts[0]}x{parts[1]}"
        return norm_val, unit_raw, unit_raw, norm_val
    canon_val = canonicalize_decimal_str(val_raw)
    if unit_raw in {"mcg", "ug", "mg", "g", "kg"}:
        src_u = "mcg" if unit_raw == "ug" else unit_raw
        conv = PharmaceuticalConversionService.convert_mass(
            Decimal(canon_val), src_u, "mg"
        )
        if conv.converted and conv.target_value is not None:
            return (
                canonicalize_decimal_str(str(conv.target_value)),
                "_mass",
                src_u,
                canon_val,
            )
    if unit_raw in {"ml", "l"}:
        conv = PharmaceuticalConversionService.convert_volume(
            Decimal(canon_val), unit_raw, "ml"
        )
        if conv.converted and conv.target_value is not None:
            return (
                canonicalize_decimal_str(str(conv.target_value)),
                "_volume",
                unit_raw,
                canon_val,
            )
    return canon_val, unit_raw, unit_raw, canon_val


def _group_specs_by_family(
    specs: list[str],
) -> dict[str, tuple[set[str], set[str], set[str]]]:
    grouped: dict[str, tuple[set[str], set[str], set[str]]] = {}
    for spec in specs:
        parsed = _split_spec_unit(spec)
        if parsed:
            canon_fam_val, fam, raw_u, raw_v = parsed
            fam_vals, raw_units, raw_vals = grouped.setdefault(
                fam, (set(), set(), set())
            )
            fam_vals.add(canon_fam_val)
            raw_units.add(raw_u)
            raw_vals.add(raw_v)
    return grouped


def _group_concentrations_by_family(concs: list[str]) -> dict[str, set[str]]:
    grouped: dict[str, set[str]] = {}
    for c in concs:
        fam, val = _concentration_family_and_value(c)
        grouped.setdefault(fam, set()).add(val)
    return grouped


def compare_technical_profiles(
    req: TechnicalProfile, cand: TechnicalProfile
) -> tuple[list[str], list[str]]:
    matches: list[str] = []
    conflicts: list[str] = []

    for label, rv, cv in (
        ("sterility", req.sterility, cand.sterility),
        ("latex", req.latex, cand.latex),
        ("powder", req.powder, cand.powder),
        ("surgical_scope", req.surgical_scope, cand.surgical_scope),
        ("patient_group", req.patient_group, cand.patient_group),
        ("reusability", req.reusability, cand.reusability),
    ):
        if rv and cv:
            if rv == cv:
                matches.append(f"{label}:{rv}")
            else:
                conflicts.append(f"{label}:{rv}!={cv}")

    if req.materials and cand.materials:
        overlap = set(req.materials) & set(cand.materials)
        if overlap:
            matches.append(f"material:{','.join(sorted(overlap))}")
        else:
            conflicts.append(
                f"material:{','.join(req.materials)}!={','.join(cand.materials)}"
            )

    req_concs = _group_concentrations_by_family(req.concentrations)
    cand_concs = _group_concentrations_by_family(cand.concentrations)
    for fam, r_vals in req_concs.items():
        if fam in cand_concs:
            c_vals = cand_concs[fam]
            if r_vals == c_vals:
                matches.append(f"concentration:{','.join(sorted(r_vals))}")
            else:
                conflicts.append(
                    f"concentration:{','.join(sorted(r_vals))}!={','.join(sorted(c_vals))}"
                )

    if req.dosage_forms and cand.dosage_forms:
        if set(req.dosage_forms) == set(cand.dosage_forms):
            matches.append(f"dosage_form:{','.join(req.dosage_forms)}")
        else:
            conflicts.append(
                f"dosage_form:{','.join(req.dosage_forms)}!={','.join(cand.dosage_forms)}"
            )

    if req.nominal_sizes and cand.nominal_sizes:
        if set(req.nominal_sizes) == set(cand.nominal_sizes):
            matches.append(f"nominal_size:{','.join(sorted(req.nominal_sizes))}")
        else:
            conflicts.append(
                f"nominal_size:{','.join(sorted(req.nominal_sizes))}!={','.join(sorted(cand.nominal_sizes))}"
            )

    if req.extra_traits and cand.extra_traits:
        req_set = set(req.extra_traits)
        cand_set = set(cand.extra_traits)
        for a, b, label in (
            ("with_needle", "without_needle", "needle"),
            ("luer_lock", "luer_slip", "connector"),
        ):
            r_side = a if a in req_set else (b if b in req_set else None)
            c_side = a if a in cand_set else (b if b in cand_set else None)
            if r_side and c_side:
                if r_side == c_side:
                    matches.append(f"{label}:{r_side}")
                else:
                    conflicts.append(f"{label}:{r_side}!={c_side}")

    req_by_fam = _group_specs_by_family(req.specs)
    cand_by_fam = _group_specs_by_family(cand.specs)
    for fam, (req_vals, req_units, req_raw_vals) in req_by_fam.items():
        if fam in cand_by_fam:
            cand_vals, cand_units, cand_raw_vals = cand_by_fam[fam]
            same_literal_unit = len(req_units) == 1 and req_units == cand_units
            if same_literal_unit:
                u_label = next(iter(req_units))
                if req_vals == cand_vals:
                    matches.append(f"spec[{u_label}]:{','.join(sorted(req_raw_vals))}")
                else:
                    conflicts.append(
                        f"spec[{u_label}]:{','.join(sorted(req_raw_vals))}!={','.join(sorted(cand_raw_vals))}"
                    )
            else:
                fam_label = (
                    "mass_mg"
                    if fam == "_mass"
                    else ("volume_ml" if fam == "_volume" else fam)
                )
                if req_vals == cand_vals:
                    matches.append(f"spec[{fam_label}]:{','.join(sorted(req_vals))}")
                else:
                    conflicts.append(
                        f"spec[{fam_label}]:{','.join(sorted(req_vals))}!={','.join(sorted(cand_vals))}"
                    )

    return matches, conflicts


def find_missing_critical_attributes(
    req: TechnicalProfile, cand: TechnicalProfile
) -> list[str]:
    missing: list[str] = []
    if req.materials and not cand.materials:
        missing.append("materials")
    if req.dosage_forms and not cand.dosage_forms:
        missing.append("dosage_forms")
    if req.nominal_sizes and not cand.nominal_sizes:
        missing.append("nominal_sizes")

    req_concs = _group_concentrations_by_family(req.concentrations)
    cand_concs = _group_concentrations_by_family(cand.concentrations)
    if req_concs and not any(fam in cand_concs for fam in req_concs):
        missing.append("concentrations")

    req_specs = _group_specs_by_family(req.specs)
    cand_specs = _group_specs_by_family(cand.specs)
    for fam in req_specs:
        if fam not in cand_specs:
            label = "volume_or_dose" if fam in {"_mass", "_volume"} else f"spec[{fam}]"
            if label not in missing:
                missing.append(label)

    for key in (
        "sterility",
        "latex",
        "powder",
        "surgical_scope",
        "patient_group",
        "reusability",
    ):
        if getattr(req, key) and not getattr(cand, key):
            missing.append(key)

    if req.extra_traits:
        cand_set = set(cand.extra_traits)
        for a, b, label in (
            ("with_needle", "without_needle", "needle"),
            ("luer_lock", "luer_slip", "connector"),
        ):
            if (a in req.extra_traits or b in req.extra_traits) and not (
                a in cand_set or b in cand_set
            ):
                missing.append(label)

    return missing


def find_unrequested_historical_attributes(
    req: TechnicalProfile, cand: TechnicalProfile
) -> list[str]:
    extras: list[str] = []
    if cand.materials and not req.materials:
        extras.append(f"material:{','.join(cand.materials)}")
    if cand.nominal_sizes and not req.nominal_sizes:
        extras.append(f"nominal_size:{','.join(cand.nominal_sizes)}")
    for key in (
        "sterility",
        "latex",
        "powder",
        "surgical_scope",
        "patient_group",
        "reusability",
    ):
        val = getattr(cand, key)
        if val and not getattr(req, key):
            extras.append(f"{key}:{val}")
    return extras


def deserialize_technical_profile(data: dict) -> TechnicalProfile:
    return TechnicalProfile(
        materials=list(data.get("materials") or []),
        concentrations=list(data.get("concentrations") or []),
        dosage_forms=list(data.get("dosage_forms") or []),
        specs=list(data.get("specs") or []),
        nominal_sizes=list(data.get("nominal_sizes") or []),
        sterility=data.get("sterility"),
        latex=data.get("latex"),
        powder=data.get("powder"),
        surgical_scope=data.get("surgical_scope"),
        patient_group=data.get("patient_group"),
        reusability=data.get("reusability"),
        extra_traits=list(data.get("extra_traits") or []),
    )
