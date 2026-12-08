import hashlib
import io
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from src.core.errors.domain_errors import InvalidExcelProposalError

PROPOSAL_FIELDS = (
    "description",
    "item_number",
    "brand",
    "manufacturer",
    "quantity",
    "unit",
    "price",
    "model",
    "commercial_code",
)

FIELD_LABELS_PT = {
    "description": "Descrição do produto",
    "item_number": "Número do item",
    "brand": "Marca ou laboratório",
    "manufacturer": "Fabricante",
    "quantity": "Quantidade",
    "unit": "Unidade",
    "price": "Valor unitário",
    "model": "Modelo",
    "commercial_code": "Código comercial",
}

SEARCH_SELECTION_MODES = ("ALL_ITEMS", "QUOTED_ONLY", "MANUAL")
NUMBER_CONVENTIONS = ("AUTO", "BR", "US")

_MAX_SCAN_COLS = 60
_MAX_HEADER_SCAN_ROWS = 35
_TRAILING_EMPTY_STOP = 100

_ABBR_MAP = {
    "qtd": "quantidade",
    "qtde": "quantidade",
    "qde": "quantidade",
    "quant": "quantidade",
    "un": "unidade",
    "und": "unidade",
    "unid": "unidade",
    "desc": "descricao",
    "descr": "descricao",
    "espec": "especificacao",
    "especif": "especificacao",
    "vlr": "valor",
    "vl": "valor",
    "unit": "unitario",
    "cod": "codigo",
    "ref": "referencia",
    "fab": "fabricante",
    "fabr": "fabricante",
    "mod": "modelo",
    "nro": "numero",
    "num": "numero",
    "nr": "numero",
    "no": "numero",
    "n": "numero",
    "lab": "laboratorio",
    "prod": "produto",
    "obj": "objeto",
}

_EXACT_ALIASES: dict[str, set[str]] = {
    "description": {
        "descricao",
        "descricao do objeto",
        "descricao do item",
        "descricao do produto",
        "descricao produto",
        "descricao item",
        "descricao completa",
        "descricao detalhada",
        "descricao tecnica",
        "especificacao",
        "especificacao tecnica",
        "especificacao do item",
        "especificacao do objeto",
        "especificacao do produto",
        "objeto",
        "produto",
        "produtos",
        "material",
        "medicamento",
        "descritivo",
        "denominacao",
        "item descricao",
    },
    "item_number": {
        "item",
        "numero item",
        "numero do item",
        "item numero",
        "ordem",
        "sequencia",
        "seq",
        "lote item",
        "item lote",
        "item licitatorio",
        "nr item",
        "n item",
    },
    "brand": {
        "marca",
        "marca ofertada",
        "marca proposta",
        "marca comercial",
        "marca do produto",
        "marca produto",
        "laboratorio",
        "laboratorio ofertado",
        "laboratorio detentor",
    },
    "manufacturer": {
        "fabricante",
        "nome fabricante",
        "nome do fabricante",
        "industria fabricante",
        "empresa fabricante",
        "produtor",
    },
    "quantity": {
        "quantidade",
        "quantidade solicitada",
        "quantidade estimada",
        "quantidade total",
        "quantidade cotada",
        "quantidade licitada",
    },
    "unit": {
        "unidade",
        "unidade de medida",
        "unidade medida",
        "unidade de fornecimento",
        "unidade fornecimento",
        "medida",
        "u m",
        "um",
    },
    "price": {
        "valor unitario",
        "preco unitario",
        "valor unitario estimado",
        "preco unitario estimado",
        "valor unitario proposto",
        "preco unitario proposto",
        "valor",
        "preco",
        "unitario",
        "p unitario",
    },
    "model": {
        "modelo",
        "modelo ofertado",
        "modelo comercial",
        "modelo do produto",
        "modelo produto",
    },
    "commercial_code": {
        "codigo comercial",
        "codigo do produto",
        "codigo produto",
        "codigo do item",
        "codigo item",
        "codigo",
        "referencia",
        "codigo de referencia",
        "codigo referencia",
        "catmat",
        "codigo catmat",
        "sku",
        "ean",
        "codigo ean",
        "codigo de barras",
        "codigo interno",
    },
}

_SUMMARY_SHEET_HINTS = {
    "resumo",
    "capa",
    "instrucoes",
    "instrucao",
    "orientacoes",
    "observacoes",
    "notas",
    "legenda",
}
_PROPOSAL_SHEET_HINTS = {
    "proposta",
    "itens",
    "item",
    "cotacao",
    "sicp",
    "digitagrp",
    "produtos",
    "planilha",
    "licitacao",
    "pregao",
}

_LOT_SEPARATOR_RE = re.compile(
    r"^\s*(lote|grupo|bloco|secao|categoria|capitulo)\b",
    re.IGNORECASE,
)
_SUBTOTAL_RE = re.compile(
    r"^\s*(sub\s*-?\s*total|total(\s+(geral|do\s+lote|do\s+grupo|da\s+proposta|dos\s+itens|estimado))?|valor\s+total)\b",
    re.IGNORECASE,
)
_NOTE_RE = re.compile(
    r"^\s*(obs\.?|observac[ao]es?|nota|notas|validade\s+da\s+proposta|prazo\s+de\s+entrega|declaramos|atenciosamente|cnpj|banco|agencia|conta\s+corrente|responsavel)\b",
    re.IGNORECASE,
)
_CURRENCY_PREFIX_RE = re.compile(r"^(r\$|us\$|\$)\s*", re.IGNORECASE)


@dataclass
class NumericParseResult:
    decimal_value: Optional[Decimal]
    raw_text: Optional[str]
    formatted_value: Optional[str]
    is_ambiguous: bool
    is_invalid: bool
    is_positive_ambiguous: bool
    warning: Optional[str]


@dataclass
class AnalyzedProposalItem:
    row_order: int
    excel_row: int
    source_sheet_name: str
    item_number: str
    item_number_generated: bool
    is_duplicate_item_number: bool
    description: str
    unit: Optional[str]
    quantity: Optional[str]
    offered_brand: Optional[str]
    unit_price: Optional[str]
    extra_manufacturer: Optional[str]
    extra_model: Optional[str]
    extra_commercial_code: Optional[str]
    is_quoted: bool
    selected_for_search: bool
    has_incomplete_data: bool
    warnings: list[str] = field(default_factory=list)


@dataclass
class SheetCandidate:
    name: str
    index: int
    is_active: bool
    row_count: int
    col_count: int
    detected_header_row: Optional[int]
    score: int
    is_recommended: bool
    source_system_hint: str
    reason: str


@dataclass
class DetectedColumn:
    col_index: int
    column_letter: str
    raw_header: str
    normalized_header: str
    mapped_field: Optional[str]
    confidence: str
    ambiguous_candidates: list[str] = field(default_factory=list)


@dataclass
class IgnoredRowInfo:
    excel_row: int
    reason_code: str
    reason: str
    raw_preview: str


@dataclass
class DoubtfulRowInfo:
    excel_row: int
    reason: str
    raw_preview: str
    description_candidate: Optional[str]
    included: bool


@dataclass
class ImportIssueInfo:
    code: str
    severity: str
    message: str
    excel_row: Optional[int] = None
    field: Optional[str] = None
    details: Optional[dict[str, Any]] = None


@dataclass
class DuplicateItemNumberInfo:
    item_number: str
    excel_rows: list[int]
    count: int


@dataclass
class AnalyzedProposalWorkbook:
    file_sha256: str
    preview_token: str
    filename: str
    source_system: str
    can_confirm: bool
    requires_manual_intervention: bool
    effective_config: dict[str, Any]
    sheets: list[SheetCandidate]
    header_candidates: list[int]
    columns: list[DetectedColumn]
    items: list[AnalyzedProposalItem]
    total_items: int
    selected_for_search_items: int
    quoted_items: int
    unquoted_items: int
    incomplete_items: int
    ignored_rows: list[IgnoredRowInfo]
    doubtful_rows: list[DoubtfulRowInfo]
    ambiguities: list[ImportIssueInfo]
    duplicate_item_numbers: list[DuplicateItemNumberInfo]
    generated_item_numbers_count: int
    missing_item_numbers_count: int
    ambiguous_numbers_count: int


def _strip_accents(text: str) -> str:
    return "".join(
        ch
        for ch in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(ch)
    )


def normalize_header_text(raw: Any) -> tuple[str, str, str]:
    if raw is None:
        return "", "", ""
    text = _strip_accents(str(raw).strip()).lower()
    if not text:
        return "", "", ""
    no_parens = re.sub(r"[\(\[][^)\]]*[\)\]]", " ", text)
    full_clean = re.sub(r"[^a-z0-9]+", " ", text).strip()
    base_clean = re.sub(r"[^a-z0-9]+", " ", no_parens).strip()
    if not base_clean:
        base_clean = full_clean
    expanded_tokens = [_ABBR_MAP.get(tok, tok) for tok in base_clean.split()]
    expanded = " ".join(expanded_tokens)
    return full_clean, base_clean, expanded


def _score_header_for_field(raw: Any, field_name: str) -> tuple[int, str]:
    full_clean, base_clean, expanded = normalize_header_text(raw)
    if not full_clean:
        return 0, "empty"

    tokens = set(expanded.split()) | set(full_clean.split())

    if field_name == "item_number":
        blocked = {
            "descricao",
            "especificacao",
            "objeto",
            "produto",
            "produtos",
            "material",
            "medicamento",
            "codigo",
            "referencia",
            "catmat",
            "ean",
            "sku",
            "valor",
            "preco",
            "total",
            "subtotal",
        }
        if tokens & blocked:
            return 0, "blocked"
    elif field_name == "price":
        if tokens & {"total", "subtotal", "global", "lote"}:
            return 0, "blocked_total"
    elif field_name == "brand":
        if "fabricante" in tokens and "marca" not in tokens:
            return 0, "blocked_manufacturer"
    elif field_name == "manufacturer":
        if "marca" in tokens and "fabricante" not in tokens:
            return 0, "blocked_brand"

    aliases = _EXACT_ALIASES[field_name]
    if full_clean in aliases:
        return 100, "exact"
    if base_clean in aliases:
        return 92, "exact_base"
    if expanded in aliases:
        return 85, "alias"

    if field_name == "description":
        if any(tok.startswith(("descri", "especif", "descritiv")) for tok in tokens):
            return 68, "partial"
        if (
            tokens & {"produto", "objeto", "material", "medicamento"}
            and len(tokens) <= 3
        ):
            return 55, "partial"
    elif field_name == "item_number":
        if "item" in tokens and len(tokens) <= 3:
            return 72, "partial"
    elif field_name == "brand":
        if "marca" in tokens or "laboratorio" in tokens:
            return 70, "partial"
    elif field_name == "manufacturer":
        if any(tok.startswith("fabric") for tok in tokens):
            return 72, "partial"
    elif field_name == "quantity":
        if any(tok.startswith("quant") for tok in tokens) or "quantidade" in tokens:
            return 72, "partial"
    elif field_name == "unit":
        if "unidade" in tokens:
            return 72, "partial"
    elif field_name == "price":
        if ("valor" in tokens or "preco" in tokens) and "unitario" in tokens:
            return 78, "partial"
        if "valor" in tokens or "preco" in tokens:
            return 52, "partial"
    elif field_name == "model":
        if "modelo" in tokens:
            return 70, "partial"
    elif field_name == "commercial_code":
        if tokens & {"codigo", "referencia", "catmat", "ean", "sku"}:
            return 70, "partial"

    return 0, "none"


def map_columns_smart(
    raw_headers: list[Any],
    manual_mapping: Optional[dict[str, Optional[int]]] = None,
) -> tuple[dict[str, Optional[int]], list[DetectedColumn], list[ImportIssueInfo]]:
    n_cols = len(raw_headers)
    issues: list[ImportIssueInfo] = []
    field_scores: dict[int, dict[str, tuple[int, str]]] = {}
    for idx, raw in enumerate(raw_headers):
        per_field: dict[str, tuple[int, str]] = {}
        for f in PROPOSAL_FIELDS:
            score, kind = _score_header_for_field(raw, f)
            if score > 0:
                per_field[f] = (score, kind)
        field_scores[idx] = per_field

    auto_map: dict[str, Optional[int]] = {f: None for f in PROPOSAL_FIELDS}
    field_priority = {f: i for i, f in enumerate(PROPOSAL_FIELDS)}
    candidates: list[tuple[int, int, int, str, int]] = []
    for col_idx, per_field in field_scores.items():
        for f, (score, _kind) in per_field.items():
            candidates.append((score, -field_priority[f], -col_idx, f, col_idx))
    candidates.sort(reverse=True)

    used_cols: set[int] = set()
    for score, _prio, _neg_col, f, col_idx in candidates:
        if auto_map[f] is not None or col_idx in used_cols:
            continue
        auto_map[f] = col_idx
        used_cols.add(col_idx)

    effective_map = dict(auto_map)
    if manual_mapping:
        explicit_cols: dict[int, str] = {}
        for f, col_idx in manual_mapping.items():
            if f not in PROPOSAL_FIELDS:
                raise InvalidExcelProposalError(
                    f"Campo de mapeamento desconhecido: {f}."
                )
            if col_idx is not None:
                if not isinstance(col_idx, int) or col_idx < 0 or col_idx >= n_cols:
                    raise InvalidExcelProposalError(
                        f"Índice de coluna inválido para {FIELD_LABELS_PT[f]}."
                    )
                if col_idx in explicit_cols:
                    other = explicit_cols[col_idx]
                    raise InvalidExcelProposalError(
                        f"A mesma coluna ({get_column_letter(col_idx + 1)}) não pode ser atribuída simultaneamente a '{FIELD_LABELS_PT[other]}' e '{FIELD_LABELS_PT[f]}'."
                    )
                explicit_cols[col_idx] = f
                for auto_f, auto_col in list(effective_map.items()):
                    if auto_f not in manual_mapping and auto_col == col_idx:
                        effective_map[auto_f] = None
            effective_map[f] = col_idx

        seen_cols: dict[int, str] = {}
        for f, col_idx in effective_map.items():
            if col_idx is None:
                continue
            if col_idx in seen_cols:
                other = seen_cols[col_idx]
                raise InvalidExcelProposalError(
                    f"A mesma coluna ({get_column_letter(col_idx + 1)}) não pode ser atribuída simultaneamente a '{FIELD_LABELS_PT[other]}' e '{FIELD_LABELS_PT[f]}'."
                )
            seen_cols[col_idx] = f

    col_to_field = {
        col_idx: f for f, col_idx in effective_map.items() if col_idx is not None
    }

    if manual_mapping is None:
        for idx, raw in enumerate(raw_headers):
            full_clean, _b, expanded = normalize_header_text(raw)
            tokens = set(expanded.split()) | set(full_clean.split())
            if "marca" in tokens and "fabricante" in tokens:
                issues.append(
                    ImportIssueInfo(
                        code="AMBIGUOUS_BRAND_MANUFACTURER_COLUMN",
                        severity="warning",
                        field="brand",
                        message=(
                            f"Coluna {get_column_letter(idx + 1)} ('{str(raw).strip()}') combina Marca e Fabricante. Confirme o mapeamento antes de importar."
                        ),
                    )
                )
            if "marca" in tokens and "modelo" in tokens:
                issues.append(
                    ImportIssueInfo(
                        code="AMBIGUOUS_BRAND_MODEL_COLUMN",
                        severity="warning",
                        field="brand",
                        message=(
                            f"Coluna {get_column_letter(idx + 1)} ('{str(raw).strip()}') combina Marca e Modelo. Confirme o mapeamento antes de importar."
                        ),
                    )
                )
            if (
                tokens & {"total", "subtotal"}
                and tokens & {"valor", "preco"}
                and effective_map.get("price") is None
            ):
                issues.append(
                    ImportIssueInfo(
                        code="TOTAL_PRICE_NOT_USED_AS_UNIT",
                        severity="info",
                        field="price",
                        message=(
                            f"Coluna '{str(raw).strip()}' foi identificada como valor total e não assumida como Valor Unitário."
                        ),
                    )
                )

        for f in PROPOSAL_FIELDS:
            competing = [
                (col_idx, per_f[f][0])
                for col_idx, per_f in field_scores.items()
                if f in per_f and per_f[f][0] >= 55
            ]
            if len(competing) > 1:
                col_names = ", ".join(
                    f"{get_column_letter(ci + 1)} ('{str(raw_headers[ci]).strip()}')"
                    for ci, _sc in competing
                )
                issues.append(
                    ImportIssueInfo(
                        code="MULTIPLE_COLUMN_CANDIDATES",
                        severity="warning",
                        field=f,
                        message=(
                            f"Múltiplas colunas compatíveis para '{FIELD_LABELS_PT[f]}': {col_names}."
                        ),
                        details={"columns": [ci for ci, _sc in competing]},
                    )
                )

    detected_columns: list[DetectedColumn] = []
    for idx, raw in enumerate(raw_headers):
        raw_text = str(raw).strip() if raw is not None else ""
        full_clean, _b, _e = normalize_header_text(raw)
        mapped = col_to_field.get(idx)
        sc = field_scores[idx].get(mapped, (0, "none")) if mapped else (0, "none")
        confidence = (
            "manual"
            if manual_mapping and mapped and manual_mapping.get(mapped) == idx
            else (
                "high"
                if sc[0] >= 85
                else ("medium" if sc[0] >= 50 else ("none" if not mapped else "low"))
            )
        )
        amb_fields = [
            f
            for f, (score, _kind) in sorted(
                field_scores[idx].items(), key=lambda x: x[1][0], reverse=True
            )
            if score >= 50
        ]
        detected_columns.append(
            DetectedColumn(
                col_index=idx,
                column_letter=get_column_letter(idx + 1),
                raw_header=raw_text,
                normalized_header=full_clean,
                mapped_field=mapped,
                confidence=confidence,
                ambiguous_candidates=amb_fields if len(amb_fields) > 1 else [],
            )
        )

    return effective_map, detected_columns, issues


def parse_numeric_cell(
    raw_val: Any, number_convention: str = "AUTO"
) -> NumericParseResult:
    if raw_val is None:
        return NumericParseResult(None, None, None, False, False, False, None)
    if isinstance(raw_val, bool):
        return NumericParseResult(
            None,
            str(raw_val),
            None,
            False,
            True,
            False,
            f"Valor inválido: '{raw_val}'.",
        )
    if isinstance(raw_val, Decimal):
        return NumericParseResult(
            raw_val, str(raw_val), str(raw_val), False, False, False, None
        )
    if isinstance(raw_val, int):
        dec = Decimal(raw_val)
        return NumericParseResult(
            dec, str(raw_val), str(raw_val), False, False, False, None
        )
    if isinstance(raw_val, float):
        if math.isnan(raw_val) or math.isinf(raw_val):
            return NumericParseResult(
                None, str(raw_val), None, False, True, False, "Número inválido."
            )
        dec = Decimal(str(raw_val))
        fmt = str(int(raw_val)) if raw_val.is_integer() else str(dec)
        return NumericParseResult(dec, str(raw_val), fmt, False, False, False, None)

    raw_str = str(raw_val).strip()
    if not raw_str:
        return NumericParseResult(None, None, None, False, False, False, None)

    cleaned = _CURRENCY_PREFIX_RE.sub("", raw_str).replace("\xa0", "").replace(" ", "")
    if not cleaned:
        return NumericParseResult(None, raw_str, None, False, False, False, None)

    conv = (number_convention or "AUTO").upper()

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
        try:
            dec = Decimal(normalized)
            return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
        except InvalidOperation:
            return NumericParseResult(
                None,
                raw_str,
                None,
                False,
                True,
                False,
                f"Valor numérico inválido: '{raw_str}'.",
            )

    if "." in cleaned:
        if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}", cleaned):
            dec = Decimal(cleaned.replace(".", ""))
            return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
        if re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", cleaned):
            if conv == "BR":
                dec = Decimal(cleaned.replace(".", ""))
                return NumericParseResult(
                    dec, raw_str, str(dec), False, False, False, None
                )
            if conv == "US":
                dec = Decimal(cleaned)
                return NumericParseResult(
                    dec, raw_str, str(dec), False, False, False, None
                )
            return NumericParseResult(
                None,
                raw_str,
                cleaned,
                True,
                False,
                True,
                f"Valor '{raw_str}' é ambíguo entre milhar e decimal com 3 casas.",
            )
        try:
            dec = Decimal(cleaned)
            return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
        except InvalidOperation:
            return NumericParseResult(
                None,
                raw_str,
                None,
                False,
                True,
                False,
                f"Valor numérico inválido: '{raw_str}'.",
            )

    if "," in cleaned:
        if re.fullmatch(r"\d{1,3}(,\d{3}){2,}", cleaned):
            dec = Decimal(cleaned.replace(",", ""))
            return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
        if re.fullmatch(r"[1-9]\d{0,2},\d{3}", cleaned):
            if conv == "BR":
                dec = Decimal(cleaned.replace(",", "."))
                return NumericParseResult(
                    dec, raw_str, str(dec), False, False, False, None
                )
            if conv == "US":
                dec = Decimal(cleaned.replace(",", ""))
                return NumericParseResult(
                    dec, raw_str, str(dec), False, False, False, None
                )
            return NumericParseResult(
                None,
                raw_str,
                cleaned,
                True,
                False,
                True,
                f"Valor '{raw_str}' é ambíguo entre milhar e decimal com 3 casas.",
            )
        try:
            dec = Decimal(cleaned.replace(",", "."))
            return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
        except InvalidOperation:
            return NumericParseResult(
                None,
                raw_str,
                None,
                False,
                True,
                False,
                f"Valor numérico inválido: '{raw_str}'.",
            )

    try:
        dec = Decimal(cleaned)
        return NumericParseResult(dec, raw_str, str(dec), False, False, False, None)
    except InvalidOperation:
        return NumericParseResult(
            None,
            raw_str,
            None,
            False,
            True,
            False,
            f"Valor numérico inválido: '{raw_str}'.",
        )


def format_item_number_cell(raw_val: Any) -> Optional[str]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, int):
        return str(raw_val)
    if isinstance(raw_val, float):
        if math.isnan(raw_val) or math.isinf(raw_val):
            return None
        return str(int(raw_val)) if raw_val.is_integer() else str(raw_val)
    text = str(raw_val).strip()
    if not text:
        return None
    return text.split(".", maxsplit=1)[0] if re.fullmatch(r"\d+\.0+", text) else text


def _optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _detect_source_system(sheet_title: str, raw_headers: list[Any]) -> str:
    title_low = sheet_title.strip().lower()
    joined = " ".join(str(h).strip().lower() for h in raw_headers if h is not None)
    if "digitagrp" in title_low or "cp1252" in joined:
        return "digitagrp"
    if "sicp" in title_low:
        return "sicp"
    return "generic"


def _build_merged_map(
    ws,
) -> tuple[dict[tuple[int, int], tuple[int, int, int, int, Any]], dict[int, int]]:
    cell_to_range: dict[tuple[int, int], tuple[int, int, int, int, Any]] = {}
    row_max_hspan: dict[int, int] = {}
    for rng in ws.merged_cells.ranges:
        anchor_val = ws.cell(rng.min_row, rng.min_col).value
        hspan = rng.max_col - rng.min_col + 1
        row_max_hspan[rng.min_row] = max(row_max_hspan.get(rng.min_row, 1), hspan)
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                cell_to_range[(r, c)] = (
                    rng.min_row,
                    rng.min_col,
                    rng.max_row,
                    rng.max_col,
                    anchor_val,
                )
    return cell_to_range, row_max_hspan


def _extract_sheet_grid(
    ws, max_rows: Optional[int] = None
) -> tuple[list[tuple[int, list[Any], int]], int]:
    scan_cols = min(ws.max_column or 0, _MAX_SCAN_COLS)
    if scan_cols == 0 or (ws.max_row or 0) == 0:
        return [], 0

    cell_to_range, row_max_hspan = _build_merged_map(ws)
    limit_row = min(ws.max_row, max_rows) if max_rows else ws.max_row

    rows_data: list[tuple[int, list[Any], int]] = []
    consecutive_empty = 0
    last_non_empty_idx = -1

    for r_idx in range(1, limit_row + 1):
        vals: list[Any] = []
        has_any = False
        for c_idx in range(1, scan_cols + 1):
            merged = cell_to_range.get((r_idx, c_idx))
            if merged:
                min_r, min_c, _max_r, _max_c, anchor_val = merged
                if c_idx == min_c:
                    val = anchor_val
                else:
                    val = None
            else:
                val = ws.cell(r_idx, c_idx).value
            if val is not None and str(val).strip() != "":
                has_any = True
            vals.append(val)

        if has_any:
            consecutive_empty = 0
            last_non_empty_idx = len(rows_data)
        else:
            consecutive_empty += 1
            if last_non_empty_idx >= 0 and consecutive_empty >= _TRAILING_EMPTY_STOP:
                break

        rows_data.append((r_idx, vals, row_max_hspan.get(r_idx, 1)))

    if last_non_empty_idx < 0:
        return [], 0

    trimmed = rows_data[: last_non_empty_idx + 1]
    effective_cols = 0
    for _r, vals, _hspan in trimmed:
        for c_idx in range(len(vals) - 1, -1, -1):
            if vals[c_idx] is not None and str(vals[c_idx]).strip() != "":
                effective_cols = max(effective_cols, c_idx + 1)
                break

    if effective_cols == 0:
        return [], 0

    trimmed = [(r, vals[:effective_cols], hspan) for r, vals, hspan in trimmed]
    return trimmed, effective_cols


def _score_header_row(
    vals: list[Any], hspan: int
) -> tuple[int, dict[str, Optional[int]]]:
    non_empty = [v for v in vals if v is not None and str(v).strip() != ""]
    if not non_empty:
        return 0, {}
    if hspan >= 3 and len(non_empty) == 1:
        return 0, {}

    col_map, _cols, _issues = map_columns_smart(vals)
    if col_map.get("description") is None and len(non_empty) == 1:
        return 0, col_map

    score = 0
    if col_map.get("description") is not None:
        score += 40
    if col_map.get("item_number") is not None:
        score += 20
    if col_map.get("brand") is not None:
        score += 15
    if col_map.get("price") is not None:
        score += 15
    if col_map.get("unit") is not None:
        score += 10
    if col_map.get("quantity") is not None:
        score += 10
    if col_map.get("manufacturer") is not None:
        score += 8
    if col_map.get("model") is not None:
        score += 8
    if col_map.get("commercial_code") is not None:
        score += 8

    if len(non_empty) >= 2:
        score += 5

    long_cells = sum(1 for v in non_empty if len(str(v).strip()) > 90)
    numeric_cells = sum(
        1 for v in non_empty if isinstance(v, (int, float)) and not isinstance(v, bool)
    )
    if long_cells > 0:
        score -= long_cells * 25
    if numeric_cells >= max(2, len(non_empty) // 2):
        score -= numeric_cells * 15

    return max(0, score), col_map


def _detect_header_candidates(
    grid: list[tuple[int, list[Any], int]],
) -> tuple[Optional[int], list[int]]:
    scored: list[tuple[int, int]] = []
    for r_idx, vals, hspan in grid[:_MAX_HEADER_SCAN_ROWS]:
        sc, col_map = _score_header_row(vals, hspan)
        if sc > 0 and (
            col_map.get("description") is not None
            or sum(1 for v in col_map.values() if v is not None) >= 2
        ):
            scored.append((sc, -r_idx))

    if not scored:
        for r_idx, vals, hspan in grid[:_MAX_HEADER_SCAN_ROWS]:
            if any(v is not None and str(v).strip() != "" for v in vals) and not (
                hspan >= 3
                and sum(1 for v in vals if v is not None and str(v).strip() != "") == 1
            ):
                return r_idx, [r_idx]
        return None, []

    scored.sort(reverse=True)
    candidates = [-neg_r for _sc, neg_r in scored[:6]]
    return candidates[0], candidates


def _row_preview_text(vals: list[Any]) -> str:
    parts = [str(v).strip() for v in vals if v is not None and str(v).strip()]
    joined = " | ".join(parts)
    return joined[:180] + ("..." if len(joined) > 180 else "")


def _is_repeated_header_row(vals: list[Any], header_vals: list[Any]) -> bool:
    norm_row = [normalize_header_text(v)[0] for v in vals]
    norm_hdr = [normalize_header_text(v)[0] for v in header_vals]
    matches = sum(1 for a, b in zip(norm_row, norm_hdr) if a and b and a == b)
    non_empty_row = sum(1 for a in norm_row if a)
    return non_empty_row >= 2 and matches >= max(2, non_empty_row - 1)


def _classify_non_product_row(
    *,
    vals: list[Any],
    hspan: int,
    header_vals: list[Any],
    col_map: dict[str, Optional[int]],
    has_item_number_col: bool,
) -> tuple[str, str, Optional[str]]:
    non_empty = [str(v).strip() for v in vals if v is not None and str(v).strip()]
    if not non_empty:
        return "EMPTY_ROW", "Linha vazia", None

    if _is_repeated_header_row(vals, header_vals):
        return "REPEATED_HEADER", "Cabeçalho repetido", None

    def get_val(field_name: str) -> Any:
        pos = col_map.get(field_name)
        return vals[pos] if pos is not None and pos < len(vals) else None

    raw_item = format_item_number_cell(get_val("item_number"))
    raw_desc = _optional_str(get_val("description"))
    raw_brand = _optional_str(get_val("brand"))
    raw_mfg = _optional_str(get_val("manufacturer"))
    raw_unit = _optional_str(get_val("unit"))
    raw_qty = _optional_str(get_val("quantity"))
    raw_price = _optional_str(get_val("price"))
    raw_model = _optional_str(get_val("model"))
    raw_code = _optional_str(get_val("commercial_code"))

    first_text = non_empty[0]
    joined_text = " ".join(non_empty)

    if raw_item is None and (
        _SUBTOTAL_RE.match(first_text)
        or (raw_desc is not None and _SUBTOTAL_RE.match(raw_desc))
        or (
            raw_desc is None
            and raw_brand is None
            and raw_unit is None
            and raw_price is not None
        )
    ):
        return "SUBTOTAL_ROW", "Linha de subtotal ou total", None

    has_commercial_or_unit = any(
        x is not None
        for x in (raw_brand, raw_mfg, raw_unit, raw_qty, raw_price, raw_model, raw_code)
    )

    if (
        (raw_item is None or _LOT_SEPARATOR_RE.match(raw_item))
        and not has_commercial_or_unit
        and (
            _LOT_SEPARATOR_RE.match(first_text)
            or (raw_desc is not None and _LOT_SEPARATOR_RE.match(raw_desc))
            or (hspan >= 3 and len(non_empty) == 1)
        )
    ):
        target_text = raw_desc or first_text
        if _LOT_SEPARATOR_RE.match(target_text):
            return "LOT_SEPARATOR", "Separador de lote ou grupo", target_text
        if _NOTE_RE.match(target_text):
            return "NOTE_ROW", "Observação, rodapé ou metadado", target_text
        if hspan >= 3 and len(non_empty) == 1:
            return "LOT_SEPARATOR", "Linha mesclada de título/seção", target_text

    if raw_item is None and not has_commercial_or_unit and _NOTE_RE.match(joined_text):
        return "NOTE_ROW", "Observação, rodapé ou metadado", raw_desc or first_text

    if raw_desc is None:
        if raw_item is not None and has_commercial_or_unit:
            return (
                "DOUBTFUL_ROW",
                "Linha com número/dados comerciais sem descrição do produto",
                None,
            )
        return (
            "NOTE_ROW",
            "Linha sem descrição de produto",
            None,
        )

    if has_item_number_col and raw_item is None and not has_commercial_or_unit:
        return (
            "DOUBTFUL_ROW",
            "Descrição sem número do item e sem dados comerciais (pode ser subtítulo ou item sem numeração)",
            raw_desc,
        )

    return "PRODUCT", "", raw_desc


def _compute_preview_token(file_sha256: str, effective_config: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"file_sha256": file_sha256, "config": effective_config},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def analyze_proposal_excel(
    file_bytes: bytes,
    *,
    filename: str = "proposta.xlsx",
    conference_domain: Optional[str] = "MEDICAL_DEVICES",
    sheet_name: Optional[str] = None,
    header_row: Optional[int] = None,
    column_mapping: Optional[dict[str, Optional[int]]] = None,
    search_selection_mode: Optional[str] = None,
    selected_rows: Optional[list[int]] = None,
    generate_missing_item_numbers: Optional[bool] = None,
    included_doubtful_rows: Optional[list[int]] = None,
    number_convention: str = "AUTO",
) -> AnalyzedProposalWorkbook:
    if not file_bytes:
        raise InvalidExcelProposalError("Arquivo Excel vazio.")

    file_sha256 = hashlib.sha256(file_bytes).hexdigest()
    try:
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise InvalidExcelProposalError(
            "Não foi possível ler o arquivo Excel (.xlsx). Verifique se o arquivo está íntegro e no formato .xlsx."
        ) from exc

    try:
        if not wb.sheetnames:
            raise InvalidExcelProposalError("Planilha Excel não possui abas.")

        active_title = wb.active.title if wb.active else wb.sheetnames[0]
        sheet_candidates: list[SheetCandidate] = []
        sheet_grids: dict[str, tuple[list[tuple[int, list[Any], int]], int]] = {}

        for idx, sname in enumerate(wb.sheetnames):
            ws = wb[sname]
            grid, eff_cols = _extract_sheet_grid(ws)
            sheet_grids[sname] = (grid, eff_cols)
            det_header, _cands = _detect_header_candidates(grid)
            score = 0
            reason = "Sem cabeçalho compatível detectado"
            src_hint = "generic"

            if grid and det_header is not None:
                hdr_vals = next((v for r, v, _h in grid if r == det_header), [])
                src_hint = _detect_source_system(sname, hdr_vals)
                h_score, col_map = _score_header_row(hdr_vals, 1)
                score += h_score
                data_rows = max(
                    0,
                    len(
                        [
                            r
                            for r, v, _h in grid
                            if r > det_header
                            and any(x is not None and str(x).strip() != "" for x in v)
                        ]
                    ),
                )
                score += min(data_rows, 30)
                norm_title = _strip_accents(sname).lower()
                if any(h in norm_title for h in _PROPOSAL_SHEET_HINTS):
                    score += 15
                if (
                    any(h in norm_title for h in _SUMMARY_SHEET_HINTS)
                    and data_rows < 15
                ):
                    score -= 20
                if sname == active_title:
                    score += 3
                matched_labels = [
                    FIELD_LABELS_PT[f]
                    for f in PROPOSAL_FIELDS
                    if col_map.get(f) is not None
                ]
                if matched_labels:
                    reason = f"Cabeçalho na linha {det_header} ({', '.join(matched_labels[:4])}) • ~{data_rows} linhas"
            elif not grid:
                reason = "Aba vazia"

            sheet_candidates.append(
                SheetCandidate(
                    name=sname,
                    index=idx,
                    is_active=(sname == active_title),
                    row_count=len(grid),
                    col_count=eff_cols,
                    detected_header_row=det_header,
                    score=max(0, score),
                    is_recommended=False,
                    source_system_hint=src_hint,
                    reason=reason,
                )
            )

        best_sheet = max(
            sheet_candidates,
            key=lambda s: (s.score, 1 if s.is_active else 0, -s.index),
        )
        for sc in sheet_candidates:
            sc.is_recommended = sc.name == best_sheet.name

        if sheet_name is not None:
            if sheet_name not in sheet_grids:
                raise InvalidExcelProposalError(
                    f"Aba '{sheet_name}' não encontrada na planilha."
                )
            target_sheet_name = sheet_name
        else:
            target_sheet_name = best_sheet.name

        grid, eff_cols = sheet_grids[target_sheet_name]
        if not grid:
            raise InvalidExcelProposalError(
                f"Aba '{target_sheet_name}' não possui linhas preenchidas."
            )

        auto_header_row, header_candidates = _detect_header_candidates(grid)
        if header_row is not None:
            if header_row < 1 or header_row > grid[-1][0]:
                raise InvalidExcelProposalError(
                    f"Linha de cabeçalho {header_row} fora do intervalo da aba '{target_sheet_name}'."
                )
            target_header_row = header_row
        elif auto_header_row is not None:
            target_header_row = auto_header_row
        else:
            target_header_row = grid[0][0]

        header_vals = next(
            (vals for r_idx, vals, _h in grid if r_idx == target_header_row),
            [None] * eff_cols,
        )
        col_map, detected_cols, map_issues = map_columns_smart(
            header_vals, manual_mapping=column_mapping
        )
        source_system = _detect_source_system(target_sheet_name, header_vals)

        norm_conv = (number_convention or "AUTO").strip().upper()
        if norm_conv not in NUMBER_CONVENTIONS:
            raise InvalidExcelProposalError(
                f"Convenção numérica inválida: {number_convention}."
            )

        if search_selection_mode:
            resolved_mode = search_selection_mode.strip().upper()
            if resolved_mode not in SEARCH_SELECTION_MODES:
                raise InvalidExcelProposalError(
                    f"Modo de seleção para pesquisa inválido: {search_selection_mode}."
                )
        else:
            resolved_mode = (
                "QUOTED_ONLY" if source_system in ("sicp", "digitagrp") else "ALL_ITEMS"
            )

        included_doubtful_set = set(included_doubtful_rows or [])
        selected_rows_set = set(selected_rows or [])
        has_item_num_col = col_map.get("item_number") is not None

        ignored_rows: list[IgnoredRowInfo] = []
        doubtful_rows: list[DoubtfulRowInfo] = []
        ambiguities: list[ImportIssueInfo] = list(map_issues)

        if col_map.get("description") is None:
            ambiguities.append(
                ImportIssueInfo(
                    code="MISSING_DESCRIPTION_COLUMN",
                    severity="blocking",
                    field="description",
                    message=(
                        "Nenhuma coluna de Descrição do produto foi reconhecida automaticamente. Selecione a coluna correspondente no mapeamento."
                    ),
                )
            )

        raw_products: list[
            tuple[int, list[Any], Optional[str], Optional[str], list[str]]
        ] = []

        if col_map.get("description") is not None:
            for r_idx, vals, hspan in grid:
                if r_idx < target_header_row:
                    if any(v is not None and str(v).strip() != "" for v in vals):
                        ignored_rows.append(
                            IgnoredRowInfo(
                                excel_row=r_idx,
                                reason_code="PRE_HEADER_TITLE",
                                reason="Linha anterior ao cabeçalho (título institucional ou metadado)",
                                raw_preview=_row_preview_text(vals),
                            )
                        )
                    continue
                if r_idx == target_header_row:
                    continue

                row_kind, reason, desc_cand = _classify_non_product_row(
                    vals=vals,
                    hspan=hspan,
                    header_vals=header_vals,
                    col_map=col_map,
                    has_item_number_col=has_item_num_col,
                )

                if row_kind in (
                    "EMPTY_ROW",
                    "REPEATED_HEADER",
                    "LOT_SEPARATOR",
                    "SUBTOTAL_ROW",
                    "NOTE_ROW",
                ):
                    ignored_rows.append(
                        IgnoredRowInfo(
                            excel_row=r_idx,
                            reason_code=row_kind,
                            reason=reason,
                            raw_preview=_row_preview_text(vals),
                        )
                    )
                    continue

                if row_kind == "DOUBTFUL_ROW":
                    is_inc = r_idx in included_doubtful_set
                    doubtful_rows.append(
                        DoubtfulRowInfo(
                            excel_row=r_idx,
                            reason=reason,
                            raw_preview=_row_preview_text(vals),
                            description_candidate=desc_cand,
                            included=is_inc,
                        )
                    )
                    if not is_inc:
                        continue
                    if not desc_cand:
                        ignored_rows.append(
                            IgnoredRowInfo(
                                excel_row=r_idx,
                                reason_code="MISSING_DESCRIPTION",
                                reason="Linha sem descrição do produto não pode ser pesquisada",
                                raw_preview=_row_preview_text(vals),
                            )
                        )
                        continue

                item_pos = col_map.get("item_number")
                raw_item_no = (
                    format_item_number_cell(vals[item_pos])
                    if item_pos is not None and item_pos < len(vals)
                    else None
                )
                desc_text = desc_cand or ""
                if not desc_text:
                    ignored_rows.append(
                        IgnoredRowInfo(
                            excel_row=r_idx,
                            reason_code="MISSING_DESCRIPTION",
                            reason="Descrição vazia",
                            raw_preview=_row_preview_text(vals),
                        )
                    )
                    continue

                raw_products.append((r_idx, vals, raw_item_no, desc_text, []))

        existing_numbers = {
            item_no for _r, _v, item_no, _d, _w in raw_products if item_no is not None
        }
        missing_numbers_count = sum(
            1 for _r, _v, item_no, _d, _w in raw_products if item_no is None
        )

        if generate_missing_item_numbers is None:
            resolved_gen_missing = missing_numbers_count > 0
        else:
            resolved_gen_missing = bool(generate_missing_item_numbers)

        if missing_numbers_count > 0:
            if resolved_gen_missing:
                ambiguities.append(
                    ImportIssueInfo(
                        code="GENERATED_ITEM_NUMBERS",
                        severity="warning",
                        field="item_number",
                        message=(
                            f"Numeração sequencial será gerada automaticamente para {missing_numbers_count} "
                            f"{'item sem número original' if missing_numbers_count == 1 else 'itens sem número original'}."
                        ),
                    )
                )
            else:
                ambiguities.append(
                    ImportIssueInfo(
                        code="MISSING_ITEM_NUMBERS_BLOCKED",
                        severity="blocking",
                        field="item_number",
                        message=(
                            f"{missing_numbers_count} {'item está sem número' if missing_numbers_count == 1 else 'itens estão sem número'}. "
                            "Mapeie a coluna de Item ou habilite a geração sequencial explícita."
                        ),
                    )
                )

        next_seq = 1
        used_generated: set[str] = set(existing_numbers)
        assigned_numbers: list[tuple[str, bool]] = []
        for _r, _v, raw_item_no, _d, _w in raw_products:
            if raw_item_no is not None:
                assigned_numbers.append((raw_item_no, False))
            elif resolved_gen_missing:
                while str(next_seq) in used_generated:
                    next_seq += 1
                gen = str(next_seq)
                used_generated.add(gen)
                next_seq += 1
                assigned_numbers.append((gen, True))
            else:
                assigned_numbers.append(("", False))

        number_to_rows: dict[str, list[int]] = {}
        for (r_idx, _v, _raw_no, _d, _w), (eff_no, _is_gen) in zip(
            raw_products, assigned_numbers
        ):
            if eff_no:
                number_to_rows.setdefault(eff_no, []).append(r_idx)

        duplicate_infos = [
            DuplicateItemNumberInfo(
                item_number=num, excel_rows=rows_list, count=len(rows_list)
            )
            for num, rows_list in number_to_rows.items()
            if len(rows_list) > 1
        ]
        dup_set = {d.item_number for d in duplicate_infos}
        if duplicate_infos:
            sample_dups = ", ".join(
                f"'{d.item_number}' ({d.count}x)" for d in duplicate_infos[:5]
            )
            ambiguities.append(
                ImportIssueInfo(
                    code="DUPLICATE_ITEM_NUMBERS",
                    severity="warning",
                    field="item_number",
                    message=(
                        f"Identificados {len(duplicate_infos)} números de item duplicados ({sample_dups}). "
                        "Os itens serão preservados sem renumeração, mas importações externas futuras bloquearão associação automática ambígua."
                    ),
                )
            )

        def cell_from(vals: list[Any], key: str) -> Any:
            pos = col_map.get(key)
            return vals[pos] if pos is not None and pos < len(vals) else None

        items: list[AnalyzedProposalItem] = []
        ambiguous_numbers_count = 0

        for idx, (
            (r_idx, vals, _raw_no, desc_text, row_warnings),
            (eff_no, is_gen),
        ) in enumerate(zip(raw_products, assigned_numbers), start=1):
            brand_val = _optional_str(cell_from(vals, "brand"))
            unit_val = _optional_str(cell_from(vals, "unit"))
            mfg_val = _optional_str(cell_from(vals, "manufacturer"))
            model_val = _optional_str(cell_from(vals, "model"))
            code_val = _optional_str(cell_from(vals, "commercial_code"))

            qty_res = parse_numeric_cell(cell_from(vals, "quantity"), norm_conv)
            price_res = parse_numeric_cell(cell_from(vals, "price"), norm_conv)

            item_warnings = list(row_warnings)
            if is_gen:
                item_warnings.append(f"Número '{eff_no}' gerado sequencialmente")
            if eff_no in dup_set:
                item_warnings.append(f"Número '{eff_no}' duplicado na planilha")
            if qty_res.is_ambiguous:
                ambiguous_numbers_count += 1
                item_warnings.append(qty_res.warning or "Quantidade numérica ambígua")
                ambiguities.append(
                    ImportIssueInfo(
                        code="AMBIGUOUS_NUMERIC_VALUE",
                        severity="warning",
                        excel_row=r_idx,
                        field="quantity",
                        message=f"Linha {r_idx} (Quantidade): {qty_res.warning}",
                    )
                )
            elif qty_res.is_invalid:
                item_warnings.append(qty_res.warning or "Quantidade inválida")

            if price_res.is_ambiguous:
                ambiguous_numbers_count += 1
                item_warnings.append(price_res.warning or "Valor unitário ambíguo")
                ambiguities.append(
                    ImportIssueInfo(
                        code="AMBIGUOUS_NUMERIC_VALUE",
                        severity="warning",
                        excel_row=r_idx,
                        field="price",
                        message=f"Linha {r_idx} (Valor unitário): {price_res.warning}",
                    )
                )
            elif price_res.is_invalid:
                item_warnings.append(price_res.warning or "Valor unitário inválido")

            has_price = (
                price_res.decimal_value is not None
                and price_res.decimal_value > Decimal("0")
            ) or price_res.is_positive_ambiguous
            is_quoted = bool(brand_val) or has_price
            has_incomplete = (
                (not desc_text)
                or (is_quoted and (not brand_val or not has_price))
                or price_res.is_ambiguous
                or qty_res.is_ambiguous
            )

            if resolved_mode == "ALL_ITEMS":
                selected = True
            elif resolved_mode == "QUOTED_ONLY":
                selected = is_quoted
            else:
                selected = (
                    r_idx in selected_rows_set
                    if selected_rows is not None
                    else is_quoted
                )

            items.append(
                AnalyzedProposalItem(
                    row_order=idx,
                    excel_row=r_idx,
                    source_sheet_name=target_sheet_name,
                    item_number=eff_no,
                    item_number_generated=is_gen,
                    is_duplicate_item_number=eff_no in dup_set,
                    description=desc_text,
                    unit=unit_val,
                    quantity=qty_res.formatted_value,
                    offered_brand=brand_val,
                    unit_price=price_res.formatted_value,
                    extra_manufacturer=mfg_val,
                    extra_model=model_val,
                    extra_commercial_code=code_val,
                    is_quoted=is_quoted,
                    selected_for_search=selected,
                    has_incomplete_data=has_incomplete,
                    warnings=item_warnings,
                )
            )

        if not items and col_map.get("description") is not None:
            ambiguities.append(
                ImportIssueInfo(
                    code="NO_ITEMS_FOUND",
                    severity="blocking",
                    message=(
                        f"Nenhum produto válido encontrado na aba '{target_sheet_name}' a partir da linha {target_header_row + 1}."
                    ),
                )
            )

        effective_config = {
            "sheet_name": target_sheet_name,
            "header_row": target_header_row,
            "column_mapping": {f: col_map.get(f) for f in PROPOSAL_FIELDS},
            "search_selection_mode": resolved_mode,
            "selected_rows": (
                sorted(i.excel_row for i in items if i.selected_for_search)
                if resolved_mode == "MANUAL"
                else []
            ),
            "generate_missing_item_numbers": resolved_gen_missing,
            "included_doubtful_rows": sorted(
                d.excel_row for d in doubtful_rows if d.included
            ),
            "number_convention": norm_conv,
            "conference_domain": (conference_domain or "MEDICAL_DEVICES")
            .strip()
            .upper(),
        }

        has_blocking = (
            any(a.severity == "blocking" for a in ambiguities) or len(items) == 0
        )
        has_warnings = (
            any(a.severity == "warning" for a in ambiguities) or len(doubtful_rows) > 0
        )
        can_confirm = not has_blocking
        requires_manual = has_blocking or has_warnings

        preview_token = _compute_preview_token(file_sha256, effective_config)

        quoted_count = sum(1 for i in items if i.is_quoted)
        return AnalyzedProposalWorkbook(
            file_sha256=file_sha256,
            preview_token=preview_token,
            filename=filename,
            source_system=source_system,
            can_confirm=can_confirm,
            requires_manual_intervention=requires_manual,
            effective_config=effective_config,
            sheets=sheet_candidates,
            header_candidates=header_candidates,
            columns=detected_cols,
            items=items,
            total_items=len(items),
            selected_for_search_items=sum(1 for i in items if i.selected_for_search),
            quoted_items=quoted_count,
            unquoted_items=len(items) - quoted_count,
            incomplete_items=sum(1 for i in items if i.has_incomplete_data),
            ignored_rows=ignored_rows,
            doubtful_rows=doubtful_rows,
            ambiguities=ambiguities,
            duplicate_item_numbers=duplicate_infos,
            generated_item_numbers_count=sum(
                1 for i in items if i.item_number_generated
            ),
            missing_item_numbers_count=missing_numbers_count,
            ambiguous_numbers_count=ambiguous_numbers_count,
        )
    finally:
        wb.close()
