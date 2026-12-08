import io
import re
from dataclasses import dataclass, field
from decimal import Decimal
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
from src.services.excel_import_analyzer import (
    analyze_proposal_excel,
    format_item_number_cell,
    map_columns_smart,
    parse_numeric_cell,
)
from src.utils.device_search_tokens import build_official_urls

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

DECISION_LABELS_PT = {
    SanitaryDecisionType.PENDING.value: "Pendente",
    SanitaryDecisionType.REGISTERED.value: "Registrado na ANVISA",
    SanitaryDecisionType.NOTIFIED.value: "Notificado na ANVISA",
    SanitaryDecisionType.NUMBER_PROVIDED.value: "Número informado (a classificar)",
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
    selected_for_search: bool = False
    excel_row: Optional[int] = None
    source_sheet_name: Optional[str] = None
    item_number_generated: bool = False
    is_duplicate_item_number: bool = False


@dataclass
class ParsedProposalWorkbook:
    source_system: str
    items: list[ImportedProposalItem]
    total_items: int
    quoted_items: int
    incomplete_items: int
    source_sheet_name: Optional[str] = None
    header_row: int = 1
    file_sha256: Optional[str] = None
    preview_token: Optional[str] = None
    warnings: list[dict[str, Any]] = field(default_factory=list)


def sanitize_excel_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def _parse_decimal(raw_val: Any) -> Optional[Decimal]:
    return parse_numeric_cell(raw_val).decimal_value


def _format_item_number(raw_val: Any) -> Optional[str]:
    return format_item_number_cell(raw_val)


def _map_columns(headers: list[str]) -> dict[str, int]:
    col_map, _detected, _issues = map_columns_smart(headers)
    return {k: v for k, v in col_map.items() if v is not None}


def _optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def parse_proposal_excel(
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
    expected_file_sha256: Optional[str] = None,
    expected_preview_token: Optional[str] = None,
) -> ParsedProposalWorkbook:
    analyzed = analyze_proposal_excel(
        file_bytes,
        filename=filename,
        conference_domain=conference_domain,
        sheet_name=sheet_name,
        header_row=header_row,
        column_mapping=column_mapping,
        search_selection_mode=search_selection_mode,
        selected_rows=selected_rows,
        generate_missing_item_numbers=generate_missing_item_numbers,
        included_doubtful_rows=included_doubtful_rows,
        number_convention=number_convention,
    )

    if expected_file_sha256 and analyzed.file_sha256 != expected_file_sha256:
        raise InvalidExcelProposalError(
            "O arquivo enviado difere da planilha analisada na prévia. Gere uma nova prévia antes de confirmar."
        )
    if expected_preview_token and analyzed.preview_token != expected_preview_token:
        raise InvalidExcelProposalError(
            "A configuração ou planilha enviada difere da prévia analisada. Gere uma nova prévia antes de confirmar."
        )

    if not analyzed.can_confirm:
        blocking = next(
            (a.message for a in analyzed.ambiguities if a.severity == "blocking"),
            "Não foi possível confirmar a importação da planilha.",
        )
        raise InvalidExcelProposalError(blocking)

    items = [
        ImportedProposalItem(
            row_order=item.row_order,
            item_number=item.item_number,
            description=item.description,
            unit=item.unit,
            quantity=item.quantity,
            offered_brand=item.offered_brand,
            unit_price=item.unit_price,
            extra_manufacturer=item.extra_manufacturer,
            extra_model=item.extra_model,
            extra_commercial_code=item.extra_commercial_code,
            is_quoted=item.is_quoted,
            has_incomplete_data=item.has_incomplete_data,
            selected_for_search=item.selected_for_search,
            excel_row=item.excel_row,
            source_sheet_name=item.source_sheet_name,
            item_number_generated=item.item_number_generated,
            is_duplicate_item_number=item.is_duplicate_item_number,
        )
        for item in analyzed.items
    ]

    warnings_payload = [
        {
            "code": a.code,
            "severity": a.severity,
            "message": a.message,
            "excel_row": a.excel_row,
            "field": a.field,
        }
        for a in analyzed.ambiguities
    ]

    return ParsedProposalWorkbook(
        source_system=analyzed.source_system,
        items=items,
        total_items=analyzed.total_items,
        quoted_items=analyzed.quoted_items,
        incomplete_items=analyzed.incomplete_items,
        source_sheet_name=analyzed.effective_config["sheet_name"],
        header_row=analyzed.effective_config["header_row"],
        file_sha256=analyzed.file_sha256,
        preview_token=analyzed.preview_token,
        warnings=warnings_payload,
    )


def _resolve_exported_registration_identifier(item: ConferenceItemEntity) -> str:
    return (
        item.selected_presentation_registration_number
        or item.selected_registration_number
        or ""
    )


def _build_reg_export_text(item: ConferenceItemEntity, label: str) -> str:
    reg_identifier = _resolve_exported_registration_identifier(item)
    base = f"{label} nº {reg_identifier}".strip()
    if item.selected_model:
        base += f" | Modelo: {item.selected_model}"
    if item.manual_unverified:
        base += " (informação manual pendente de verificação na base)"
    return base


def build_anvisa_export_text(item: ConferenceItemEntity) -> str:
    if item.custom_export_text and item.custom_export_text.strip():
        return item.custom_export_text.strip()

    dtype = item.decision_type
    if dtype == SanitaryDecisionType.REGISTERED.value:
        return _build_reg_export_text(item, "Registro ANVISA")
    if dtype == SanitaryDecisionType.NOTIFIED.value:
        return _build_reg_export_text(item, "Notificação ANVISA")
    if dtype == SanitaryDecisionType.NUMBER_PROVIDED.value:
        return _build_reg_export_text(item, "Regularização ANVISA")
    if dtype == SanitaryDecisionType.EXEMPT.value:
        if item.normative_act and item.normative_act.strip():
            act = item.normative_act.strip()
            if item.normative_article and item.normative_article.strip():
                act = f"{act} ({item.normative_article.strip()})"
            return f"ISENTO — {act}"
        return "ISENTO"
    if dtype == SanitaryDecisionType.NOT_APPLICABLE.value:
        return "NÃO APLICÁVEL"
    if dtype == SanitaryDecisionType.OTHER.value:
        if item.justification and item.justification.strip():
            return item.justification.strip()
        if item.normative_act and item.normative_act.strip():
            return item.normative_act.strip()
        return ""
    return "Pendente de conferência sanitária" if item.is_quoted else "Item não cotado"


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


_EXPORT_HEADERS = [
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

_EXPORT_WIDTHS = [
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


_EXPORT_TEXT_IDENTIFIER_COLS = {1, 9}


def _build_export_row_values(item: ConferenceItemEntity) -> list[str]:
    return [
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
        sanitize_excel_text(_resolve_exported_registration_identifier(item)),
        sanitize_excel_text(item.selected_model),
        sanitize_excel_text(item.selected_commercial_name),
        sanitize_excel_text(item.selected_holder_name or ""),
        sanitize_excel_text(item.selected_manufacturer_name or ""),
        sanitize_excel_text(_build_normative_foundation(item)),
        sanitize_excel_text(item.justification),
        sanitize_excel_text(_build_export_link(item)),
        sanitize_excel_text(item.notes),
        sanitize_excel_text(_build_conference_status_label(item)),
    ]


def _write_summary_sheet(
    wb: Workbook,
    conference: ConferenceEntity,
    items: list[ConferenceItemEntity],
    header_style: tuple[Font, PatternFill],
) -> None:
    ws_summary = wb.create_sheet(title="Resumo_Conferencia")
    quoted = [i for i in items if i.is_quoted]
    unquoted_count = len(items) - len(quoted)
    pending_count = sum(
        1 for i in quoted if i.decision_type == SanitaryDecisionType.PENDING.value
    )
    is_complete = pending_count == 0 and conference.status == "COMPLETED"
    summary_rows = [
        ("Campo", "Valor"),
        ("Conferência", sanitize_excel_text(conference.name)),
        ("Arquivo de origem", sanitize_excel_text(conference.source_filename)),
        ("Sistema de origem", sanitize_excel_text(conference.source_system)),
        ("Total de itens na proposta", str(len(items))),
        ("Itens cotados", str(len(quoted))),
        ("Itens cotados com decisão", str(len(quoted) - pending_count)),
        ("Itens cotados pendentes", str(pending_count)),
        ("Itens não cotados", str(unquoted_count)),
        (
            "Status da exportação",
            (
                "Conferência finalizada"
                if is_complete
                else (
                    "Relatório completo (todos os itens cotados com decisão)"
                    if pending_count == 0
                    else f"Exportação parcial — {pending_count} itens cotados pendentes"
                )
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
            c1.font, c1.fill = header_style
            c2.font, c2.fill = header_style
    ws_summary.column_dimensions["A"].width = 36
    ws_summary.column_dimensions["B"].width = 76


def export_conference_excel(
    conference: ConferenceEntity,
    items: list[ConferenceItemEntity],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_Conferida"

    header_style = (
        Font(name="Calibri", size=11, bold=True, color="FFFFFF"),
        PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid"),
    )
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    for col_idx, header in enumerate(_EXPORT_HEADERS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font, cell.fill = header_style
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, item in enumerate(items, start=2):
        for col_idx, val in enumerate(_build_export_row_values(item), start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            c.data_type = "s"
            if col_idx in _EXPORT_TEXT_IDENTIFIER_COLS:
                c.number_format = "@"
            c.border = thin_border
            c.alignment = Alignment(vertical="center")

    for idx, width in enumerate(_EXPORT_WIDTHS, start=1):
        col_dim = ws.column_dimensions[get_column_letter(idx)]
        col_dim.width = width
        if idx in _EXPORT_TEXT_IDENTIFIER_COLS:
            col_dim.number_format = "@"
    ws.freeze_panes = "A2"

    _write_summary_sheet(wb, conference, items, header_style)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


_INVISIBLE_CHARS_RE = re.compile(r"[\u00a0\u200b\u200c\u200d\ufeff\t\r\n]+")


@dataclass
class ExternalResultRow:
    excel_row: int
    item_number: str
    description: str
    brand: Optional[str]
    raw_sanitary: str
    normalized_sanitary: str
    had_invisible_chars: bool
    stored_as_text: bool
    stored_as_numeric: bool
    numeric_warning: Optional[str]


@dataclass
class ParsedExternalWorkbook:
    sheet_name: str
    rows: list[ExternalResultRow]


def _map_external_columns(headers: list[str]) -> dict[str, int]:
    col_map = _map_columns(headers)
    if "sanitary" not in col_map:
        priority_groups = (
            (
                "número de regularização",
                "numero de regularizacao",
                "número do registro",
                "numero do registro",
                "registro anvisa",
            ),
            ("regularização", "regularizacao", "registro"),
            ("informação anvisa", "informacao anvisa", "anvisa", "sanit"),
        )
        for group in priority_groups:
            for idx, name in enumerate(headers):
                if any(token in name for token in group):
                    col_map["sanitary"] = idx
                    break
            if "sanitary" in col_map:
                break
    if "sanitary" not in col_map:
        for idx, name in enumerate(headers):
            if name.strip() == "ms":
                col_map["sanitary"] = idx
                break
    return col_map


def _clean_external_sanitary_cell(
    cell,
) -> tuple[str, str, bool, bool, bool, Optional[str]]:
    val = cell.value
    if val is None:
        return "", "", False, False, False, None

    stored_as_numeric = cell.data_type == "n" or isinstance(val, (int, float))
    numeric_warning: Optional[str] = None
    if isinstance(val, float):
        raw_str = str(val)
        if val.is_integer():
            text_for_clean = str(int(val))
        else:
            text_for_clean = raw_str
            numeric_warning = (
                "Valor decimal/científico armazenado como número no Excel."
            )
    else:
        raw_str = str(val)
        text_for_clean = raw_str

    had_invisible = bool(_INVISIBLE_CHARS_RE.search(text_for_clean)) or (
        text_for_clean != text_for_clean.strip()
    )
    cleaned_spaces = _INVISIBLE_CHARS_RE.sub(" ", text_for_clean)
    collapsed = re.sub(r"\s+", " ", cleaned_spaces).strip()
    compact_no_space = re.sub(r"\s+", "", cleaned_spaces).strip()

    if compact_no_space.isdigit():
        normalized = compact_no_space
        if stored_as_numeric and len(normalized) < 11 and numeric_warning is None:
            numeric_warning = (
                f"Armazenado como número no Excel ({len(normalized)} dígitos); "
                "possível perda de zeros à esquerda se o original iniciava com 0."
            )
        elif stored_as_numeric and numeric_warning is None:
            numeric_warning = "Célula armazenada em formato numérico no Excel."
    else:
        normalized = collapsed

    stored_as_text = bool(normalized) and not stored_as_numeric
    return (
        raw_str,
        normalized,
        had_invisible,
        stored_as_text,
        stored_as_numeric,
        numeric_warning,
    )


def parse_external_results_excel(file_bytes: bytes) -> ParsedExternalWorkbook:
    if not file_bytes:
        raise InvalidExcelProposalError("Arquivo Excel vazio.")

    try:
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise InvalidExcelProposalError(
            "Não foi possível ler o arquivo Excel (.xlsx)."
        ) from exc

    try:
        ws = wb.active
        sheet_name = ws.title or ""
        if ws.max_row < 1:
            raise InvalidExcelProposalError("Planilha Excel sem linhas.")

        headers = [
            (
                str(ws.cell(1, col).value).strip().lower()
                if ws.cell(1, col).value is not None
                else ""
            )
            for col in range(1, ws.max_column + 1)
        ]
        col_map = _map_external_columns(headers)
        if "item_number" not in col_map or "sanitary" not in col_map:
            raise InvalidExcelProposalError(
                "Planilha deve conter ao menos as colunas de Item e Informação/Registro Anvisa."
            )

        rows: list[ExternalResultRow] = []
        for r_idx in range(2, ws.max_row + 1):
            row_cells = [ws.cell(r_idx, col) for col in range(1, ws.max_column + 1)]
            if all(c.value is None or str(c.value).strip() == "" for c in row_cells):
                continue

            item_no = _format_item_number(row_cells[col_map["item_number"]].value)
            raw_desc = (
                row_cells[col_map["description"]].value
                if "description" in col_map
                else None
            )
            desc = str(raw_desc).strip() if raw_desc is not None else ""
            if item_no is None and not desc:
                continue
            if item_no is None:
                raise InvalidExcelProposalError(
                    f"Linha {r_idx}: número do item ausente."
                )

            brand_val = (
                _optional_str(row_cells[col_map["brand"]].value)
                if "brand" in col_map
                else None
            )
            (
                raw_san,
                norm_san,
                had_inv,
                stored_txt,
                stored_num,
                num_warn,
            ) = _clean_external_sanitary_cell(row_cells[col_map["sanitary"]])

            rows.append(
                ExternalResultRow(
                    excel_row=r_idx,
                    item_number=item_no,
                    description=desc,
                    brand=brand_val,
                    raw_sanitary=raw_san,
                    normalized_sanitary=norm_san,
                    had_invisible_chars=had_inv,
                    stored_as_text=stored_txt,
                    stored_as_numeric=stored_num,
                    numeric_warning=num_warn,
                )
            )

        if not rows:
            raise InvalidExcelProposalError(
                "Nenhum item encontrado na planilha informada."
            )
        return ParsedExternalWorkbook(sheet_name=sheet_name, rows=rows)
    finally:
        wb.close()
