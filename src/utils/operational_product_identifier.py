import hashlib
import re
import unicodedata
from typing import Optional

from src.core.models.operational_memory import (
    OPERATIONAL_NORMALIZATION_VERSION,
    ProductDomain,
    ProductIdentification,
    TechnicalProfile,
)
from src.repositories.commercial_knowledge_repository import normalize_commercial_text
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


def _canon_num(raw: str) -> str:
    return raw.replace(",", ".").strip()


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
        _canon_num(re.sub(r"\s+", "", match.group(0)))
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


def _split_spec_unit(spec: str) -> Optional[tuple[str, str]]:
    match = re.match(r"^(\d+(?:\.\d+)?(?:x\d+(?:\.\d+)?)?)([a-z%]*)$", spec)
    if not match:
        return None
    return match.group(1), match.group(2) or "_dim"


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

    if req.concentrations and cand.concentrations:
        if set(req.concentrations) == set(cand.concentrations):
            matches.append(f"concentration:{','.join(req.concentrations)}")
        else:
            conflicts.append(
                f"concentration:{','.join(req.concentrations)}!={','.join(cand.concentrations)}"
            )

    if req.dosage_forms and cand.dosage_forms:
        if set(req.dosage_forms) == set(cand.dosage_forms):
            matches.append(f"dosage_form:{','.join(req.dosage_forms)}")
        else:
            conflicts.append(
                f"dosage_form:{','.join(req.dosage_forms)}!={','.join(cand.dosage_forms)}"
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

    req_by_unit: dict[str, set[str]] = {}
    cand_by_unit: dict[str, set[str]] = {}
    for spec in req.specs:
        parsed = _split_spec_unit(spec)
        if parsed:
            req_by_unit.setdefault(parsed[1], set()).add(parsed[0])
    for spec in cand.specs:
        parsed = _split_spec_unit(spec)
        if parsed:
            cand_by_unit.setdefault(parsed[1], set()).add(parsed[0])
    for unit, req_vals in req_by_unit.items():
        if unit in cand_by_unit:
            cand_vals = cand_by_unit[unit]
            if req_vals == cand_vals:
                matches.append(f"spec[{unit}]:{','.join(sorted(req_vals))}")
            else:
                conflicts.append(
                    f"spec[{unit}]:{','.join(sorted(req_vals))}!={','.join(sorted(cand_vals))}"
                )

    return matches, conflicts


def deserialize_technical_profile(data: dict) -> TechnicalProfile:
    return TechnicalProfile(
        materials=list(data.get("materials") or []),
        concentrations=list(data.get("concentrations") or []),
        dosage_forms=list(data.get("dosage_forms") or []),
        specs=list(data.get("specs") or []),
        sterility=data.get("sterility"),
        latex=data.get("latex"),
        powder=data.get("powder"),
        surgical_scope=data.get("surgical_scope"),
        patient_group=data.get("patient_group"),
        reusability=data.get("reusability"),
        extra_traits=list(data.get("extra_traits") or []),
    )
