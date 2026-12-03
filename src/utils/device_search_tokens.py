import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

from src.utils.normalizer import normalize_text

DESC_NORM_VERSION = "desc_norm_v2"
TOKEN_RE = re.compile(r"[a-z0-9]+")

ANVISA_SAUDE_PORTAL_URL = "https://consultas.anvisa.gov.br/#/saude/"

PRODUCT_NOISE_WORDS = {
    "de",
    "da",
    "do",
    "das",
    "dos",
    "para",
    "com",
    "sem",
    "em",
    "e",
    "ou",
    "a",
    "o",
    "as",
    "os",
    "um",
    "uma",
    "uso",
    "tipo",
    "tamanho",
    "tam",
    "un",
    "und",
    "unidade",
    "unidades",
    "caixa",
    "cx",
    "pct",
    "pacote",
    "rolo",
    "frasco",
    "esteril",
    "estereis",
    "nao",
    "medio",
    "media",
    "pequeno",
    "pequena",
    "grande",
    "p",
    "m",
    "g",
    "gg",
    "aco",
    "inox",
    "inoxidavel",
    "silicone",
    "plastico",
    "bico",
    "luer",
    "slip",
    "lock",
    "agulha",
    "fios",
    "dispositivo",
    "seguranca",
    "balao",
    "azul",
    "branco",
    "branca",
    "material",
    "materiais",
    "produto",
    "produtos",
    "hospitalar",
    "hospitalares",
    "medico",
    "medicos",
    "cirurgico",
    "cirurgicos",
    "descartaveis",
    "ref",
    "mod",
    "cod",
    "nr",
    "lote",
}

COMPANY_NOISE_WORDS = {
    "ltda",
    "sa",
    "epp",
    "me",
    "eireli",
    "industria",
    "comercio",
    "importacao",
    "exportacao",
    "produtos",
    "medicos",
    "hospitalares",
}

UNIT_PATTERN = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ml|l|mg|g|kg|cm|mm|m|fr|ch|gauge|un|unid|unidades|fios)\b"
)
DIMENSION_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?\s*x\s*\d+(?:[.,]\d+)?\b")
SPEC_PATTERN = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ml|l|mg|g|kg|cm|mm|m|fr|ch|gauge|x\s*\d+(?:[.,]\d+)?)\b"
)


def normalize_digits(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    return digits or None


def stem_pt_token(token: str) -> str:
    if len(token) >= 5 and token.endswith("vel"):
        return token[:-3] + "ve"
    if len(token) >= 6 and token.endswith("veis"):
        return token[:-4] + "ve"
    if len(token) >= 5 and token.endswith(("oes", "aes")):
        return token[:-3]
    if len(token) >= 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def extract_product_tokens(text: Optional[str]) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    cleaned = DIMENSION_PATTERN.sub(" ", norm)
    cleaned = UNIT_PATTERN.sub(" ", cleaned)
    raw_tokens = re.findall(r"[a-z0-9]+", cleaned)
    result: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        if len(tok) < 2 or tok in PRODUCT_NOISE_WORDS or tok.isdigit():
            continue
        if tok not in seen:
            seen.add(tok)
            result.append(tok)
    return result


def extract_spec_tokens(text: Optional[str]) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    matches = SPEC_PATTERN.findall(norm)
    return [re.sub(r"\s+", "", m) for m in matches]


def extract_brand_tokens(brand: Optional[str]) -> list[str]:
    norm = normalize_text(brand)
    if not norm:
        return []
    raw_tokens = re.findall(r"[a-z0-9]+", norm)
    return [
        tok for tok in raw_tokens if len(tok) >= 2 and tok not in COMPANY_NOISE_WORDS
    ]


def extract_general_tokens(text: Optional[str]) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    return [tok for tok in re.findall(r"[a-z0-9]+", norm) if len(tok) >= 2]


def build_official_urls(
    process_number: Optional[str],
    registration_number: Optional[str],
) -> tuple[str, Optional[str], bool]:
    proc = normalize_digits(process_number)
    reg = normalize_digits(registration_number)
    if proc and reg:
        detail_url = (
            f"https://consultas.anvisa.gov.br/#/saude/{proc}/?numeroRegistro={reg}"
        )
        return ANVISA_SAUDE_PORTAL_URL, detail_url, False
    return ANVISA_SAUDE_PORTAL_URL, None, False


ADMIN_PHRASES_RE = [
    re.compile(r"\(\s*exclusivo\s+me(?:\s*/?\s*epp)?\s*\)\s*[-:]?", re.IGNORECASE),
    re.compile(
        r"\bexclusivo\s+(?:para\s+)?me(?:\s*/?\s*epp)?\b\s*[-:]?", re.IGNORECASE
    ),
    re.compile(r"\bexclusivo\s+epp\b\s*[-:]?", re.IGNORECASE),
    re.compile(r"\bcota\s+(?:reservada|principal)\b\s*[-:]?", re.IGNORECASE),
    re.compile(r"\bampla\s+concorrencia\b\s*[-:]?", re.IGNORECASE),
    re.compile(r"\bitem\s+exclusivo\b\s*[-:]?", re.IGNORECASE),
    re.compile(
        r"(?:na\s+embalagem\s+)?devera\s+constar(?:\s+o)?\s+(?:numero|nro|n\.?|dados)?.*$",
        re.IGNORECASE,
    ),
    re.compile(r"\bregistro\s+(?:na|no)\s+anvisa\s*:?.*$", re.IGNORECASE),
    re.compile(r"\bnumero\s+(?:do|de)\s+lotes?\b.*$", re.IGNORECASE),
    re.compile(r"\bdata\s+de\s+fabricacao\b.*$", re.IGNORECASE),
    re.compile(r"\bprazo\s+de\s+validade\b.*$", re.IGNORECASE),
    re.compile(r"\bespecificacoes\s+tecnicas\s*:?", re.IGNORECASE),
    re.compile(r"\bgms\s*:\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bcatmat\s*:\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bdesc\s*:", re.IGNORECASE),
]

NOISE_WORDS_V2 = {
    "de",
    "da",
    "do",
    "das",
    "dos",
    "para",
    "com",
    "sem",
    "em",
    "e",
    "ou",
    "a",
    "o",
    "as",
    "os",
    "um",
    "uma",
    "ao",
    "aos",
    "pelo",
    "pela",
    "uso",
    "tipo",
    "formato",
    "modelo",
    "tamanho",
    "tam",
    "aplicacao",
    "un",
    "und",
    "unid",
    "unidade",
    "unidades",
    "caixa",
    "cx",
    "pct",
    "pacote",
    "rolo",
    "frasco",
    "galao",
    "embalagem",
    "par",
    "material",
    "materiais",
    "produto",
    "produtos",
    "hospitalar",
    "hospitalares",
    "medico",
    "medicos",
    "medica",
    "medicas",
    "equipamento",
    "artigo",
    "artigos",
    "ref",
    "mod",
    "cod",
    "nr",
    "nro",
    "lote",
    "lotes",
    "desc",
    "exclusivo",
    "me",
    "epp",
    "cota",
    "reservada",
    "principal",
    "ampla",
    "concorrencia",
    "devera",
    "constar",
    "numero",
    "data",
    "fabricacao",
    "prazo",
    "validade",
    "registro",
    "anvisa",
    "especificacoes",
    "tecnicas",
    "conforme",
    "norma",
    "confeccionado",
    "confeccionada",
    "composto",
    "composta",
    "possui",
    "possuindo",
    "confere",
    "evitando",
    "contendo",
    "alta",
    "alto",
    "baixo",
    "baixa",
    "minima",
    "maxima",
    "qualidade",
    "resistente",
    "resistencia",
    "individual",
    "unico",
    "unica",
    "usuarios",
    "parausuarios",
    "base",
    "branco",
    "branca",
    "azul",
    "preto",
    "preta",
    "verde",
    "transparente",
    "incolor",
    "cor",
    "cores",
    "p",
    "m",
    "g",
    "gg",
    "pp",
    "rn",
}

TRAIT_WORDS_SOFT = {
    "esteril",
    "estereis",
    "nao",
    "cirurgico",
    "cirurgica",
    "cirurgicos",
    "cirurgicas",
    "descartavel",
    "descartaveis",
    "reutilizavel",
    "autoclavavel",
    "latex",
    "vinil",
    "nitrilica",
    "nitrilico",
    "nitrilo",
    "poliisopreno",
    "policloropreno",
    "talco",
    "po",
    "powder",
    "free",
    "bioabsorvivel",
    "isento",
    "isenta",
    "livre",
    "adulto",
    "infantil",
    "pediatrico",
    "pediatrica",
    "neonatal",
    "obeso",
    "aco",
    "inox",
    "inoxidavel",
    "silicone",
    "plastico",
    "polipropileno",
    "poliestireno",
    "poliestileno",
    "algodao",
    "pvc",
    "polietileno",
    "poliuretano",
    "ambidestra",
    "ambidestro",
    "lisa",
    "liso",
    "hipoalergenico",
    "hipoalergenica",
    "lubrificada",
    "est",
}

GENERIC_CONTAINER_HEADS = {"kit", "conjunto", "sistema", "familia", "linha"}

DIM_UNIT_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ml|l|mg|g|kg|cm|mm|m|fr|ch|gauge|un|unid|unidades|fios|x\s*\d+(?:[.,]\d+)?)\b"
)
GLUED_UNIT_RE = re.compile(r"(\d+(?:[.,]\d+)?(?:ml|cm|mm|mg|kg|fr|ch|m|g))([a-z/])")

SYNONYM_MAP = {
    "esfigmomanometro": ["aparelho", "pressao"],
    "canula": ["tubo"],
    "tubo": ["canula", "sonda"],
    "sonda": ["cateter"],
    "cateter": ["sonda"],
    "pinca": ["instrumental"],
    "tesoura": ["instrumental"],
    "bisturi": ["instrumental"],
    "compressa": ["gaze"],
    "gaze": ["compressa"],
    "atadura": ["bandagem"],
    "seringa": ["seringas"],
    "luva": ["luvas"],
    "luvas": ["luva"],
    "cloroexidina": ["clorexidina"],
    "clorexidina": ["cloroexidina"],
    "sultura": ["sutura"],
    "antssepsia": ["antissepsia"],
}

BIGRAM_SYNONYMS = {
    ("aparelho", "pressao"): ["esfigmomanometro"],
}


@dataclass
class TechnicalTraits:
    sterility: Optional[str] = None
    surgical_scope: Optional[str] = None
    latex: Optional[str] = None
    powder: Optional[str] = None
    patient_group: Optional[str] = None
    reusability: Optional[str] = None
    specs: list[str] = field(default_factory=list)


def normalize_tender_description(text: Optional[str]) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", text)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\bDESC\.(?=\s|\d|$)", " descartavel ", s, flags=re.IGNORECASE)
    for pat in ADMIN_PHRASES_RE:
        s = pat.sub(" ", s)
    s = s.lower()
    s = GLUED_UNIT_RE.sub(r"\1 \2", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_technical_traits(text: Optional[str]) -> TechnicalTraits:
    norm = normalize_text(text) or ""
    traits = TechnicalTraits()
    if not norm:
        return traits

    if re.search(r"\b(?:nao\s+ester(?:il|eis)|n[./\s]*esteril)\b", norm):
        traits.sterility = "non_sterile"
    elif re.search(r"\bester(?:il|eis)\b", norm):
        traits.sterility = "sterile"

    if re.search(r"\bnao\s+cirurgic[ao]s?\b", norm):
        traits.surgical_scope = "non_surgical"
    elif re.search(r"\bcirurgic[ao]s?\b", norm):
        traits.surgical_scope = "surgical"

    if re.search(
        r"\b(?:sem\s+latex|isent[ao]\s+de\s+latex|livre\s+de\s+latex|latex\s*-?\s*free|"
        r"alergic[ao]s\s+ao\s+latex|vinil|nitril[aoica]+|poliisopreno|policloropreno)\b",
        norm,
    ):
        traits.latex = "latex_free"
    elif re.search(r"\blatex\b", norm):
        traits.latex = "latex"

    if re.search(
        r"\b(?:sem\s+po|livre\s+de\s+(?:po|talco)|isent[ao]\s+de\s+(?:po|talco)|powder\s*-?\s*free)\b",
        norm,
    ):
        traits.powder = "powder_free"
    elif re.search(r"\b(?:com\s+po|talqueada|lubrificada\s+com\s+po)\b", norm):
        traits.powder = "powdered"

    if re.search(r"\b(?:infantil|pediatric[ao]s?|neonatal|recem\s+nascido|rn)\b", norm):
        traits.patient_group = "pediatric"
    elif re.search(r"\b(?:adulto|obeso)\b", norm):
        traits.patient_group = "adult"

    if re.search(r"\b(?:descartave[il]s?|uso\s+unico)\b", norm):
        traits.reusability = "disposable"
    elif re.search(r"\b(?:reutilizave[il]s?|autoclavave[il]s?)\b", norm):
        traits.reusability = "reusable"

    specs = re.findall(
        r"\b\d+(?:[.,]\d+)?\s*(?:ml|cm|mm|mg|kg|fr|ch|gauge|g)\b|\b\d+(?:[.,]\d+)?\s*x\s*\d+(?:[.,]\d+)?\b",
        norm,
    )
    traits.specs = [re.sub(r"\s+", "", sp) for sp in specs]
    return traits


def trait_compatibility(
    req: TechnicalTraits, cand: TechnicalTraits
) -> tuple[int, int, list[str]]:
    matches = 0
    contradictions = 0
    evidences: list[str] = []
    for label, rv, cv in (
        ("esterilidade", req.sterility, cand.sterility),
        ("finalidade", req.surgical_scope, cand.surgical_scope),
        ("latex", req.latex, cand.latex),
        ("po", req.powder, cand.powder),
        ("faixa", req.patient_group, cand.patient_group),
        ("reuso", req.reusability, cand.reusability),
    ):
        if rv and cv:
            if rv == cv:
                matches += 1
                evidences.append(f"traco_compativel:{label}={rv}")
            else:
                contradictions += 1
                evidences.append(f"contradicao:{label}={rv}!={cv}")
    if req.specs and cand.specs:
        overlap = set(req.specs) & set(cand.specs)
        if overlap:
            matches += len(overlap)
            evidences.append(f"especificacao_compativel:{','.join(sorted(overlap))}")
    return matches, contradictions, evidences


def extract_product_tokens_v2(text: Optional[str]) -> tuple[list[str], list[str]]:
    cleaned_norm = normalize_tender_description(text)
    if not cleaned_norm:
        return [], []
    cleaned = DIMENSION_PATTERN.sub(" ", cleaned_norm)
    cleaned = DIM_UNIT_RE.sub(" ", cleaned)
    raw = TOKEN_RE.findall(cleaned)

    all_tokens: list[str] = []
    head_tokens: list[str] = []
    seen_all: set[str] = set()
    seen_head: set[str] = set()

    for tok in raw:
        if len(tok) < 2 or tok.isdigit() or tok in NOISE_WORDS_V2:
            continue
        if tok not in seen_all:
            seen_all.add(tok)
            all_tokens.append(tok)
        if tok not in TRAIT_WORDS_SOFT and tok not in GENERIC_CONTAINER_HEADS:
            if tok not in seen_head:
                seen_head.add(tok)
                head_tokens.append(tok)

    if not head_tokens:
        head_tokens = [t for t in all_tokens if t not in TRAIT_WORDS_SOFT] or list(
            all_tokens
        )
    return head_tokens, all_tokens


def expand_head_synonyms(head_tokens: list[str]) -> tuple[list[str], list[str]]:
    primary_syns: list[str] = []
    if head_tokens:
        primary_syns.append(head_tokens[0])
        for syn in SYNONYM_MAP.get(head_tokens[0], []):
            if syn not in primary_syns:
                primary_syns.append(syn)
        if len(head_tokens) >= 2:
            for bs in BIGRAM_SYNONYMS.get((head_tokens[0], head_tokens[1]), []):
                if bs not in primary_syns:
                    primary_syns.append(bs)

    syn_all = list(primary_syns)
    for tok in head_tokens[:4]:
        if tok not in syn_all:
            syn_all.append(tok)
        for syn in SYNONYM_MAP.get(tok, []):
            if syn not in syn_all:
                syn_all.append(syn)
    return primary_syns, syn_all


def phonetic_key(token: str) -> str:
    s = re.sub(r"[^a-z0-9]", "", token.lower())
    if not s:
        return ""
    s = s.replace("ph", "f").replace("y", "i").replace("w", "v").replace("h", "")
    dedup = [s[0]]
    for ch in s[1:]:
        if ch != dedup[-1]:
            dedup.append(ch)
    return "".join(dedup)


def tokens_match_stem(tokens: tuple[str, ...], stem: str) -> bool:
    if len(stem) <= 2:
        return any(tok == stem for tok in tokens)
    return any(tok.startswith(stem) for tok in tokens)
