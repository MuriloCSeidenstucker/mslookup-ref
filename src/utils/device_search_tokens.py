import re
from typing import Optional

from src.utils.normalizer import normalize_text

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
