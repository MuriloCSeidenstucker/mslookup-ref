import io

import pytest
from openpyxl import Workbook, load_workbook

from src.core.errors.domain_errors import InvalidExcelProposalError
from src.core.models.conferences import (
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.services.excel_proposal_service import (
    export_conference_excel,
    parse_external_results_excel,
    parse_proposal_excel,
    sanitize_excel_text,
)


def _make_workbook_bytes(
    sheet_title: str, headers: list[str], rows: list[list]
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_parse_digitagrp_and_sicp_workbooks():
    dg_bytes = _make_workbook_bytes(
        "Proposta_DigitaGRP",
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca (cp1252, máx 50)",
            "Valor Unitário (R$ - 2 decimais)",
        ],
        [
            [1, "SERINGA DESCARTAVEL 10ML", "UN", 100, "DESCARPACK", "0,45"],
            [2, "ALGODAO HIDROFILO 500G", "RL", 50, "", ""],
            [3, "LANCETA 28G", "UN", 200, "BD", ""],
        ],
    )
    parsed = parse_proposal_excel(dg_bytes)
    assert parsed.source_system == "digitagrp"
    assert parsed.total_items == 3
    assert parsed.quoted_items == 2
    assert parsed.incomplete_items == 1
    assert parsed.items[0].item_number == "1"
    assert parsed.items[0].is_quoted is True
    assert parsed.items[1].is_quoted is False
    assert parsed.items[2].has_incomplete_data is True

    sicp_bytes = _make_workbook_bytes(
        "Proposta_SICP",
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca (Máx 20 caracteres)",
            "Valor Unitário (R$)",
        ],
        [["001", "ATADURA DE CREPE", "RL", 10, "SANFARMA", 1.25]],
    )
    parsed_sicp = parse_proposal_excel(sicp_bytes)
    assert parsed_sicp.source_system == "sicp"
    assert parsed_sicp.items[0].item_number == "001"


def test_parse_invalid_workbook_raises():
    bad_bytes = _make_workbook_bytes("Sheet1", ["ColunaA", "ColunaB"], [[1, 2]])
    with pytest.raises(InvalidExcelProposalError):
        parse_proposal_excel(bad_bytes)


def test_sanitize_excel_text_prevents_formula_injection():
    assert sanitize_excel_text("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert sanitize_excel_text("+1+1") == "'+1+1"
    assert sanitize_excel_text("-cmd") == "'-cmd"
    assert sanitize_excel_text("@alert") == "'@alert"
    assert sanitize_excel_text("08003400137") == "08003400137"


def test_export_preserves_leading_zeros_and_marks_partial():
    conf = ConferenceEntity(
        id="c1",
        name="Nova Ponte 058/2026",
        source_filename="nova_ponte.xlsx",
        source_system="digitagrp",
        status="IN_REVIEW",
        total_items=2,
        quoted_items=2,
        incomplete_items=0,
        last_base_updated_at="11/30/2026 19:00:00",
    )
    item1 = ConferenceItemEntity(
        id="i1",
        conference_id="c1",
        row_order=1,
        item_number="1",
        description="=FIXADOR POLAR",
        unit="UN",
        quantity="10",
        offered_brand="POLAR FIX",
        unit_price="5.00",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status=ItemSearchStatus.CANDIDATES_AVAILABLE.value,
        candidate_count=1,
        review_status=ItemReviewStatus.DECISION_RECORDED.value,
        decision_type=SanitaryDecisionType.REGISTERED.value,
        selected_registration_number="08003400137",
        selected_commercial_name="FIXADOR POLAR",
        selected_holder_name="POLAR FIX",
        selected_manufacturer_name="POLAR FIX",
        manual_unverified=False,
        official_verified=False,
    )
    item2 = ConferenceItemEntity(
        id="i2",
        conference_id="c1",
        row_order=2,
        item_number="2",
        description="ITEM PENDENTE",
        unit="UN",
        quantity="5",
        offered_brand="MARCA X",
        unit_price="10.00",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status=ItemSearchStatus.NOT_FOUND.value,
        candidate_count=0,
        review_status=ItemReviewStatus.AWAITING_REVIEW.value,
        decision_type=SanitaryDecisionType.PENDING.value,
        manual_unverified=False,
        official_verified=False,
    )

    xlsx_bytes = export_conference_excel(conf, [item1, item2])
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
    assert wb.sheetnames == ["Proposta_Conferida", "Resumo_Conferencia"]

    ws = wb["Proposta_Conferida"]
    assert ws.cell(row=2, column=2).value == "'=FIXADOR POLAR"
    assert ws.cell(row=2, column=9).value == "08003400137"
    assert ws.cell(row=2, column=9).data_type == "s"
    assert ws.cell(row=2, column=9).number_format == "@"
    assert ws.cell(row=3, column=9).value in (None, "")
    assert ws.cell(row=3, column=9).number_format == "@"
    assert ws.column_dimensions["I"].number_format == "@"
    assert ws.cell(row=3, column=18).value == "Pendente"

    ws_sum = wb["Resumo_Conferencia"]
    summary_text = " ".join(
        str(ws_sum.cell(r, 2).value) for r in range(1, ws_sum.max_row + 1)
    )
    assert "Exportação parcial" in summary_text


def test_round_trip_leading_zero_text_vs_numeric_excel_cells():
    conf = ConferenceEntity(
        id="c-rt",
        name="Round Trip 0",
        source_filename="rt.xlsx",
        source_system="digitagrp",
        status="IN_REVIEW",
        total_items=2,
        quoted_items=2,
        incomplete_items=0,
    )
    items = [
        ConferenceItemEntity(
            id="i-zero-1",
            conference_id="c-rt",
            row_order=1,
            item_number="007",
            description="CATETER COM ZERO A ESQUERDA",
            unit="UN",
            quantity="10",
            offered_brand="MEDIX",
            unit_price="5.00",
            is_quoted=True,
            has_incomplete_data=False,
            selected_for_search=True,
            search_status=ItemSearchStatus.CANDIDATES_AVAILABLE.value,
            candidate_count=1,
            review_status=ItemReviewStatus.DECISION_RECORDED.value,
            decision_type=SanitaryDecisionType.REGISTERED.value,
            selected_registration_number="00123456789",
            manual_unverified=False,
            official_verified=False,
        ),
        ConferenceItemEntity(
            id="i-zero-2",
            conference_id="c-rt",
            row_order=2,
            item_number="010",
            description="ITEM PENDENTE VAZIO",
            unit="UN",
            quantity="2",
            offered_brand="SR",
            unit_price="2.00",
            is_quoted=True,
            has_incomplete_data=False,
            selected_for_search=True,
            search_status=ItemSearchStatus.NOT_FOUND.value,
            candidate_count=0,
            review_status=ItemReviewStatus.AWAITING_REVIEW.value,
            decision_type=SanitaryDecisionType.PENDING.value,
            manual_unverified=False,
            official_verified=False,
        ),
    ]

    exported = export_conference_excel(conf, items)
    parsed_rt = parse_external_results_excel(exported)
    assert len(parsed_rt.rows) == 2
    row0 = parsed_rt.rows[0]
    assert row0.item_number == "007"
    assert row0.normalized_sanitary == "00123456789"
    assert row0.stored_as_text is True
    assert row0.stored_as_numeric is False
    assert row0.numeric_warning is None

    wb_num = Workbook()
    ws_num = wb_num.active
    ws_num.title = "Proposta_DigitaGRP"
    ws_num.append(["Item", "Descrição", "Marca", "Registro Anvisa"])
    ws_num.append(["1", "Item texto", "A", "08003400137"])
    ws_num.append(["2", "Item numerico", "B", 8003400137])
    ws_num.cell(row=2, column=4).number_format = "@"
    out_num = io.BytesIO()
    wb_num.save(out_num)

    parsed_mixed = parse_external_results_excel(out_num.getvalue())
    r_txt, r_num = parsed_mixed.rows[0], parsed_mixed.rows[1]
    assert r_txt.stored_as_text is True
    assert r_txt.stored_as_numeric is False
    assert r_txt.normalized_sanitary == "08003400137"
    assert r_num.stored_as_text is False
    assert r_num.stored_as_numeric is True
    assert r_num.normalized_sanitary == "8003400137"
    assert r_num.numeric_warning is not None
