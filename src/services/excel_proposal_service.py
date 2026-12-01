import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.core.errors.domain_errors import InvalidExcelProposalError
from src.core.models.conferences import SanitaryDecisionType
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.utils.device_search_tokens import build_official_urls

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

DECISION_LABELS_PT = {
    SanitaryDecisionType.PENDING.value: "Pendente",
    SanitaryDecisionType.REGISTERED.value: "Registrado na ANVISA",
    SanitaryDecisionType.NOTIFIED.value: "Notificado na ANVISA",
    SanitaryDecisionType.EXEMPT.value: "Isento / Dispensado",
    SanitaryDecisionType.NOT_APPLICABLE.value: "Não aplicável",
    SanitaryDecisionType.OTHER.value: "Outra condição regulatória",
}


@dataclass
class ImportedProposalItem:
    row_order: int
    item_number: str
    description: str
    unit: Optional[str]
    quantity: Optional[str]
    offered_brand: Optional[str]
    unit_price: Optional[str]
    extra_manufacturer: Optional[str]
    extra_model: Optional[str]
    extra_commercial_code: Optional[str]
    is_quoted: bool
    has_incomplete_data: bool


@dataclass
class ParsedProposalWorkbook:
    source_system: str
    items: list[ImportedProposalItem]
    total_items: int
    quoted_items: int
    incomplete_items: int


def sanitize_excel_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def _parse_decimal(raw_val: Any) -> Optional[Decimal]:
    if raw_val is None:
        return None
    if isinstance(raw_val, Decimal):
        return raw_val
    if isinstance(raw_val, (int, float)):
        return Decimal(str(raw_val))
    cleaned = str(raw_val).strip().replace("R$", "").replace(" ", "")
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _format_item_number(raw_val: Any) -> Optional[str]:
    if raw_val is None:
        return None
    if isinstance(raw_val, int):
        return str(raw_val)
    if isinstance(raw_val, float):
        if raw_val.is_integer():
            return str(int(raw_val))
        return str(raw_val)
    text = str(raw_val).strip()
    if not text:
        return None
    if re.fullmatch(r"\d+\.0+", text):
        return text.split(".", maxsplit=1)[0]
    return text


def _detect_source_system(sheet_title: str, headers: list[str]) -> str:
    title_low = sheet_title.strip().lower()
    joined = " ".join(headers)
    if "digitagrp" in title_low or "cp1252" in joined:
        return "digitagrp"
    if "sicp" in title_low:
        return "sicp"
    return "generic"


def _map_columns(headers: list[str]) -> dict[str, int]:
    col_map: dict[str, int] = {}
    for idx, name in enumerate(headers):
        if "item" in name and "item_number" not in col_map:
            col_map["item_number"] = idx
        elif "descri" in name and "description" not in col_map:
            col_map["description"] = idx
        elif "unid" in name and "unit" not in col_map:
            col_map["unit"] = idx
        elif "quant" in name and "quantity" not in col_map:
            col_map["quantity"] = idx
        elif "marca" in name and "brand" not in col_map:
            col_map["brand"] = idx
        elif (
            "valor" in name or "preco" in name or "preço" in name
        ) and "price" not in col_map:
            col_map["price"] = idx
        elif "fabric" in name and "manufacturer" not in col_map:
            col_map["manufacturer"] = idx
        elif "modelo" in name and "model" not in col_map:
            col_map["model"] = idx
        elif (
            "codigo" in name or "código" in name or "refer" in name
        ) and "commercial_code" not in col_map:
            col_map["commercial_code"] = idx
    return col_map


def _row_cell(row: tuple, col_map: dict[str, int], key: str) -> Any:
    pos = col_map.get(key)
    if pos is None or pos >= len(row):
        return None
    return row[pos]


def _optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _parse_proposal_row(
    row_order: int, row: tuple, col_map: dict[str, int]
) -> Optional[ImportedProposalItem]:
    item_number = _format_item_number(_row_cell(row, col_map, "item_number"))
    raw_desc = _row_cell(row, col_map, "description")
    description = str(raw_desc).strip() if raw_desc is not None else ""
    if item_number is None and not description:
        return None
    if item_number is None:
        raise InvalidExcelProposalError(
            f"Linha {row_order + 1}: número do item ausente."
        )

    brand_val = _optional_str(_row_cell(row, col_map, "brand"))
    price_dec = _parse_decimal(_row_cell(row, col_map, "price"))
    qty_dec = _parse_decimal(_row_cell(row, col_map, "quantity"))
    has_price = price_dec is not None and price_dec > Decimal("0")
    is_quoted = bool(brand_val) or has_price
    has_incomplete = (not description) or (
        is_quoted and (not brand_val or not has_price)
    )

    return ImportedProposalItem(
        row_order=row_order,
        item_number=item_number,
        description=description,
        unit=_optional_str(_row_cell(row, col_map, "unit")),
        quantity=str(qty_dec) if qty_dec is not None else None,
        offered_brand=brand_val,
        unit_price=str(price_dec) if price_dec is not None else None,
        extra_manufacturer=_optional_str(_row_cell(row, col_map, "manufacturer")),
        extra_model=_optional_str(_row_cell(row, col_map, "model")),
        extra_commercial_code=_optional_str(_row_cell(row, col_map, "commercial_code")),
        is_quoted=is_quoted,
        has_incomplete_data=has_incomplete,
    )


def parse_proposal_excel(file_bytes: bytes) -> ParsedProposalWorkbook:
    if not file_bytes:
        raise InvalidExcelProposalError("Arquivo Excel vazio.")

    try:
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
    except Exception as exc:
        raise InvalidExcelProposalError(
            "Não foi possível ler o arquivo Excel (.xlsx)."
        ) from exc

    try:
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        sheet_title = ws.title or ""
    finally:
        wb.close()

    if not rows:
        raise InvalidExcelProposalError("Planilha Excel sem linhas.")

    headers = [str(h).strip().lower() if h is not None else "" for h in rows[0]]
    col_map = _map_columns(headers)
    if "item_number" not in col_map or "description" not in col_map:
        raise InvalidExcelProposalError(
            "Planilha deve conter ao menos as colunas de Item e Descrição."
        )
    if "brand" not in col_map and "price" not in col_map:
        raise InvalidExcelProposalError(
            "Planilha deve conter ao menos uma coluna de Marca ou Valor Unitário."
        )

    source_system = _detect_source_system(sheet_title, headers)
    items: list[ImportedProposalItem] = []
    for row_order, row in enumerate(rows[1:], start=1):
        parsed_item = _parse_proposal_row(row_order, row, col_map)
        if parsed_item is not None:
            items.append(parsed_item)

    if not items:
        raise InvalidExcelProposalError("Nenhum item encontrado na planilha importada.")

    return ParsedProposalWorkbook(
        source_system=source_system,
        items=items,
        total_items=len(items),
        quoted_items=sum(1 for item in items if item.is_quoted),
        incomplete_items=sum(1 for item in items if item.has_incomplete_data),
    )


def build_anvisa_export_text(item: ConferenceItemEntity) -> str:
    if item.custom_export_text and item.custom_export_text.strip():
        return item.custom_export_text.strip()

    dtype = item.decision_type
    if dtype == SanitaryDecisionType.REGISTERED.value:
        base = f"Registro ANVISA nº {item.selected_registration_number or ''}".strip()
        if item.selected_model:
            base += f" | Modelo: {item.selected_model}"
        if item.manual_unverified:
            base += " (informação manual pendente de verificação na base)"
        return base
    if dtype == SanitaryDecisionType.NOTIFIED.value:
        base = (
            f"Notificação ANVISA nº {item.selected_registration_number or ''}".strip()
        )
        if item.selected_model:
            base += f" | Modelo: {item.selected_model}"
        if item.manual_unverified:
            base += " (informação manual pendente de verificação na base)"
        return base
    if dtype == SanitaryDecisionType.EXEMPT.value:
        parts = ["Produto isento/dispensado de regularização sanitária"]
        if item.normative_act:
            act = item.normative_act
            if item.normative_article:
                act += f" ({item.normative_article})"
            parts.append(act)
        if item.justification:
            parts.append(item.justification)
        return " - ".join(parts)
    if dtype == SanitaryDecisionType.NOT_APPLICABLE.value:
        parts = ["Regularização como dispositivo médico não aplicável"]
        if item.justification:
            parts.append(item.justification)
        return " - ".join(parts)
    if dtype == SanitaryDecisionType.OTHER.value:
        parts = ["Outra condição regulatória"]
        if item.normative_act:
            parts.append(item.normative_act)
        if item.justification:
            parts.append(item.justification)
        return " - ".join(parts)
    if not item.is_quoted:
        return "Item não cotado"
    return "Pendente de conferência sanitária"


def _build_normative_foundation(item: ConferenceItemEntity) -> str:
    parts = [p for p in (item.normative_act, item.normative_article) if p]
    return " - ".join(parts)


def _build_export_link(item: ConferenceItemEntity) -> str:
    if item.supporting_link and item.supporting_link.strip():
        return item.supporting_link.strip()
    if item.selected_registration_number:
        portal_url, detail_url, _ = build_official_urls(
            item.selected_process_number, item.selected_registration_number
        )
        return detail_url or portal_url
    return ""


def _build_conference_status_label(item: ConferenceItemEntity) -> str:
    if item.decision_type == SanitaryDecisionType.PENDING.value:
        return "Pendente" if item.is_quoted else "Item não cotado"
    if item.base_change_alert:
        return "Pendente de revisão (alteração na base ANVISA)"
    if item.official_verified:
        return "Concluído (consulta oficial confirmada pelo usuário)"
    return "Concluído (pendente de confirmação oficial)"


def export_conference_excel(
    conference: ConferenceEntity,
    items: list[ConferenceItemEntity],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_Conferida"

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="1F497D", end_color="1F497D", fill_type="solid"
    )
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    headers = [
        "Item",
        "Descrição do Objeto",
        "Unidade",
        "Quantidade",
        "Marca Ofertada",
        "Valor Unitário",
        "Informação Anvisa",
        "Tipo de Enquadramento",
        "Número de Regularização",
        "Modelo Confirmado",
        "Nome Comercial",
        "Detentor",
        "Fabricante",
        "Fundamentação Normativa",
        "Justificativa",
        "Link Oficial / Comprobatório",
        "Observações",
        "Situação da Conferência",
    ]

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, item in enumerate(items, start=2):
        holder_mfg = item.selected_holder_name or ""
        mfg_name = item.selected_manufacturer_name or ""
        reg_num = item.selected_registration_number or ""

        row_values = [
            sanitize_excel_text(item.item_number),
            sanitize_excel_text(item.description),
            sanitize_excel_text(item.unit),
            sanitize_excel_text(item.quantity),
            sanitize_excel_text(item.offered_brand),
            sanitize_excel_text(item.unit_price),
            sanitize_excel_text(build_anvisa_export_text(item)),
            sanitize_excel_text(
                DECISION_LABELS_PT.get(item.decision_type, item.decision_type)
            ),
            sanitize_excel_text(reg_num),
            sanitize_excel_text(item.selected_model),
            sanitize_excel_text(item.selected_commercial_name),
            sanitize_excel_text(holder_mfg),
            sanitize_excel_text(mfg_name),
            sanitize_excel_text(_build_normative_foundation(item)),
            sanitize_excel_text(item.justification),
            sanitize_excel_text(_build_export_link(item)),
            sanitize_excel_text(item.notes),
            sanitize_excel_text(_build_conference_status_label(item)),
        ]

        for col_idx, val in enumerate(row_values, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            c.data_type = "s"
            c.border = thin_border
            c.alignment = Alignment(vertical="center")

    widths = [
        10,
        48,
        12,
        14,
        24,
        16,
        46,
        24,
        22,
        24,
        36,
        34,
        34,
        30,
        38,
        42,
        32,
        34,
    ]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"

    ws_summary = wb.create_sheet(title="Resumo_Conferencia")
    quoted = [i for i in items if i.is_quoted]
    decided_quoted = [
        i for i in quoted if i.decision_type != SanitaryDecisionType.PENDING.value
    ]
    pending_quoted = [
        i for i in quoted if i.decision_type == SanitaryDecisionType.PENDING.value
    ]
    is_complete = len(pending_quoted) == 0 and conference.status == "COMPLETED"
    summary_rows = [
        ("Campo", "Valor"),
        ("Conferência", sanitize_excel_text(conference.name)),
        ("Arquivo de origem", sanitize_excel_text(conference.source_filename)),
        ("Sistema de origem", sanitize_excel_text(conference.source_system)),
        ("Total de itens na proposta", str(len(items))),
        ("Itens cotados", str(len(quoted))),
        ("Itens cotados com decisão", str(len(decided_quoted))),
        ("Itens cotados pendentes", str(len(pending_quoted))),
        (
            "Status da exportação",
            (
                "Conferência finalizada"
                if is_complete
                else "Exportação parcial - proposta incompleta (pendências identificadas)"
            ),
        ),
        (
            "Data de atualização da base ANVISA",
            sanitize_excel_text(conference.last_base_updated_at or "Não informada"),
        ),
        (
            "Aviso regulatório",
            "A pesquisa local apoia a preparação da proposta e não substitui a confirmação oficial no portal da ANVISA.",
        ),
    ]
    for r_idx, (k, v) in enumerate(summary_rows, start=1):
        c1 = ws_summary.cell(row=r_idx, column=1, value=k)
        c2 = ws_summary.cell(row=r_idx, column=2, value=v)
        c2.data_type = "s"
        if r_idx == 1:
            c1.font = header_font
            c1.fill = header_fill
            c2.font = header_font
            c2.fill = header_fill
    ws_summary.column_dimensions["A"].width = 36
    ws_summary.column_dimensions["B"].width = 76

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
