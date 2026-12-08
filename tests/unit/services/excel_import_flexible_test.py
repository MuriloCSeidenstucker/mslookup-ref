import io

import pytest
from openpyxl import Workbook, load_workbook

from src.core.errors.domain_errors import InvalidExcelProposalError
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.services.excel_import_analyzer import analyze_proposal_excel
from src.services.excel_proposal_service import (
    export_conference_excel,
    parse_proposal_excel,
)


def _wb_bytes(builder_fn) -> bytes:
    wb = Workbook()
    builder_fn(wb)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_sicp_and_digitagrp_compatibility_preserved():
    def build_sicp(wb: Workbook):
        ws = wb.active
        ws.title = "Proposta_SICP"
        ws.append(
            [
                "Item",
                "Descrição do Objeto",
                "Unidade",
                "Quantidade",
                "Marca (Máx 20 caracteres)",
                "Valor Unitário (R$)",
            ]
        )
        ws.append(["001", "ATADURA DE CREPE 15CM", "RL", 10, "SANFARMA", 1.25])
        ws.append(["002", "GAZE ESTERIL", "PCT", 5, "", ""])

    analyzed = analyze_proposal_excel(_wb_bytes(build_sicp))
    assert analyzed.source_system == "sicp"
    assert analyzed.effective_config["search_selection_mode"] == "QUOTED_ONLY"
    assert analyzed.items[0].item_number == "001"
    assert analyzed.items[0].selected_for_search is True
    assert analyzed.items[1].is_quoted is False
    assert analyzed.items[1].selected_for_search is False


def test_descriptions_only_generic_sheet_generates_sequential_numbers():
    def build(wb: Workbook):
        ws = wb.active
        ws.title = "Produtos"
        ws.append(["Descrição do Produto"])
        ws.append(["PARACETAMOL 500MG COMPRIMIDO"])
        ws.append(["SERINGA DESCARTAVEL 10ML"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.source_system == "generic"
    assert analyzed.can_confirm is True
    assert analyzed.effective_config["search_selection_mode"] == "ALL_ITEMS"
    assert analyzed.generated_item_numbers_count == 2
    assert [i.item_number for i in analyzed.items] == ["1", "2"]
    assert all(i.item_number_generated for i in analyzed.items)
    assert all(i.selected_for_search for i in analyzed.items)
    assert any(a.code == "GENERATED_ITEM_NUMBERS" for a in analyzed.ambiguities)

    blocked = analyze_proposal_excel(
        _wb_bytes(build), generate_missing_item_numbers=False
    )
    assert blocked.can_confirm is False
    assert any(a.code == "MISSING_ITEM_NUMBERS_BLOCKED" for a in blocked.ambiguities)


def test_description_and_brand_without_price():
    def build(wb: Workbook):
        ws = wb.active
        ws.title = "Cotacao"
        ws.append(["Descrição", "Marca"])
        ws.append(["LUVA CIRURGICA 7,5", "DESCARPACK"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.can_confirm is True
    assert analyzed.items[0].offered_brand == "DESCARPACK"
    assert analyzed.items[0].is_quoted is True
    assert analyzed.items[0].has_incomplete_data is True
    assert analyzed.items[0].selected_for_search is True


def test_alternative_headers_and_fourth_row_with_merged_title():
    def build(wb: Workbook):
        ws = wb.active
        ws.title = "Lista"
        ws.append(["PREFEITURA MUNICIPAL MODELO - PREGÃO 12/2026"])
        ws.merge_cells("A1:H1")
        ws.append(["Secretaria de Saúde"])
        ws.append([])
        ws.append(
            [
                "Nº do Item",
                "Especificação Técnica",
                "Unid.",
                "Qtd.",
                "Lab.",
                "Fabr.",
                "Vlr. Unit.",
                "Cód. Ref.",
            ]
        )
        ws.append(
            [
                "007",
                "DIPIRONA SODICA 500MG",
                "CP",
                "200",
                "MEDLEY",
                "SANOFI",
                "0,35",
                "CAT-007",
            ]
        )

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.effective_config["header_row"] == 4
    col_map = analyzed.effective_config["column_mapping"]
    assert col_map["item_number"] == 0
    assert col_map["description"] == 1
    assert col_map["unit"] == 2
    assert col_map["quantity"] == 3
    assert col_map["brand"] == 4
    assert col_map["manufacturer"] == 5
    assert col_map["price"] == 6
    assert col_map["commercial_code"] == 7
    item = analyzed.items[0]
    assert item.item_number == "007"
    assert item.excel_row == 5
    assert item.offered_brand == "MEDLEY"
    assert item.extra_manufacturer == "SANOFI"
    assert item.unit_price == "0.35"
    assert item.extra_commercial_code == "CAT-007"


def test_multi_sheet_recommendation_and_manual_override():
    def build(wb: Workbook):
        ws_capa = wb.active
        ws_capa.title = "Capa"
        ws_capa.append(["Resumo do Edital"])
        ws_capa.append(["Cliente", "Hospital X"])

        ws_itens = wb.create_sheet("Itens_Cotacao")
        ws_itens.append(["Item", "Descrição", "Marca", "Valor Unitário"])
        ws_itens.append(["1", "CATETER VENOSO 20G", "BD", "1,90"])
        ws_itens.append(["2", "EQUIPO MACROGOTAS", "DESCARPACK", "2,10"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.effective_config["sheet_name"] == "Itens_Cotacao"
    assert any(s.name == "Itens_Cotacao" and s.is_recommended for s in analyzed.sheets)
    assert analyzed.total_items == 2

    capa_res = analyze_proposal_excel(_wb_bytes(build), sheet_name="Capa")
    assert capa_res.effective_config["sheet_name"] == "Capa"
    assert capa_res.can_confirm is False


def test_column_collisions_resolved_and_manufacturer_not_brand():
    def build(wb: Workbook):
        ws = wb.active
        ws.title = "Dados"
        ws.append(
            [
                "Código do Produto",
                "Descrição do Item",
                "Valor Total",
                "Fabricante",
            ]
        )
        ws.append(["COD-99", "SERINGA 5ML", "500,00", "IND MEDICA LTDA"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    col_map = analyzed.effective_config["column_mapping"]
    assert col_map["commercial_code"] == 0
    assert col_map["description"] == 1
    assert col_map["item_number"] is None
    assert col_map["price"] is None
    assert col_map["manufacturer"] == 3
    assert col_map["brand"] is None

    item = analyzed.items[0]
    assert item.description == "SERINGA 5ML"
    assert item.extra_commercial_code == "COD-99"
    assert item.extra_manufacturer == "IND MEDICA LTDA"
    assert item.offered_brand is None
    assert item.unit_price is None
    assert any(a.code == "TOTAL_PRICE_NOT_USED_AS_UNIT" for a in analyzed.ambiguities)


def test_simultaneous_unit_and_total_price_uses_unit_price():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição", "Valor Total", "Valor Unitário"])
        ws.append(["1", "TERMOMETRO DIGITAL", "1000,00", "25,00"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.effective_config["column_mapping"]["price"] == 3
    assert analyzed.items[0].unit_price == "25.00"


def test_ambiguous_brand_manufacturer_column_flagged_and_manual_mapping():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(["Código", "Objeto", "Marca/Fabricante"])
        ws.append(["10", "ATADURA 10CM", "CREMER"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert any(
        a.code == "AMBIGUOUS_BRAND_MANUFACTURER_COLUMN" for a in analyzed.ambiguities
    )
    assert analyzed.requires_manual_intervention is True

    manual = analyze_proposal_excel(
        _wb_bytes(build),
        column_mapping={"description": 1, "brand": 2, "commercial_code": 0},
    )
    assert manual.items[0].offered_brand == "CREMER"
    assert manual.items[0].extra_manufacturer is None


def test_partial_missing_numbers_and_duplicates_preserve_existing():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição", "Marca", "Valor Unitário"])
        ws.append(["01", "PRODUTO A", "M1", "10,00"])
        ws.append(["", "PRODUTO SEM NUMERO", "M2", "15,00"])
        ws.append(["01", "PRODUTO A DUPLICADO", "M3", "20,00"])
        ws.append(["05", "PRODUTO B", "M4", "30,00"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert [i.item_number for i in analyzed.items] == ["01", "1", "01", "05"]
    assert analyzed.items[0].item_number_generated is False
    assert analyzed.items[1].item_number_generated is True
    assert analyzed.items[0].is_duplicate_item_number is True
    assert analyzed.items[2].is_duplicate_item_number is True
    assert len(analyzed.duplicate_item_numbers) == 1
    assert analyzed.duplicate_item_numbers[0].item_number == "01"
    assert analyzed.duplicate_item_numbers[0].excel_rows == [2, 4]


def test_structural_rows_lot_separators_subtotals_notes_and_doubtful():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(
            ["Item", "Descrição", "Unidade", "Quantidade", "Marca", "Valor Unitário"]
        )
        ws.append(["LOTE 01 - MATERIAL HOSPITALAR", "", "", "", "", ""])
        ws.merge_cells("A2:F2")
        ws.append(["1", "SERINGA 10ML", "UN", "100", "DESCARPACK", "0,50"])
        ws.append([])
        ws.append(
            ["Item", "Descrição", "Unidade", "Quantidade", "Marca", "Valor Unitário"]
        )
        ws.append(["", "SUBTOTAL LOTE 01", "", "", "", "50,00"])
        ws.append(["", "SUBGRUPO CURATIVOS ESPECIAIS", "", "", "", ""])
        ws.append(["", "Obs.: Validade mínima 12 meses.", "", "", "", ""])
        ws.append(["2", "GAZE 7,5X7,5", "PCT", "50", "CREMER", "4,00"])

    analyzed = analyze_proposal_excel(_wb_bytes(build))
    assert analyzed.total_items == 2
    assert [i.item_number for i in analyzed.items] == ["1", "2"]
    reason_codes = {r.reason_code for r in analyzed.ignored_rows}
    assert {
        "LOT_SEPARATOR",
        "EMPTY_ROW",
        "REPEATED_HEADER",
        "SUBTOTAL_ROW",
        "NOTE_ROW",
    } <= reason_codes
    assert len(analyzed.doubtful_rows) == 1
    assert analyzed.doubtful_rows[0].excel_row == 7
    assert analyzed.doubtful_rows[0].included is False

    with_doubtful = analyze_proposal_excel(_wb_bytes(build), included_doubtful_rows=[7])
    assert with_doubtful.total_items == 3
    assert with_doubtful.doubtful_rows[0].included is True


def test_ambiguous_numeric_values_not_silently_assumed():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição", "Quantidade", "Valor Unitário"])
        ws.append(["1", "AMOXICILINA 500MG", "1.000", "1.000"])

    auto_res = analyze_proposal_excel(_wb_bytes(build), number_convention="AUTO")
    assert auto_res.ambiguous_numbers_count == 2
    assert auto_res.items[0].quantity == "1.000"
    assert auto_res.items[0].unit_price == "1.000"
    assert auto_res.items[0].is_quoted is True
    assert any(a.code == "AMBIGUOUS_NUMERIC_VALUE" for a in auto_res.ambiguities)

    br_res = analyze_proposal_excel(_wb_bytes(build), number_convention="BR")
    assert br_res.ambiguous_numbers_count == 0
    assert br_res.items[0].quantity == "1000"
    assert br_res.items[0].unit_price == "1000"

    us_res = analyze_proposal_excel(_wb_bytes(build), number_convention="US")
    assert us_res.ambiguous_numbers_count == 0
    assert us_res.items[0].quantity == "1.000"
    assert us_res.items[0].unit_price == "1.000"


def test_leading_zeros_preserved_on_import_and_export():
    def build(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição"])
        ws.append(["00042", "CATETER COM ZERO A ESQUERDA"])

    parsed = parse_proposal_excel(_wb_bytes(build))
    assert parsed.items[0].item_number == "00042"

    conf = ConferenceEntity(
        id="c-gen",
        name="Generica",
        source_filename="gen.xlsx",
        source_system="generic",
        status="IN_REVIEW",
        total_items=1,
        quoted_items=0,
        incomplete_items=0,
    )
    item = ConferenceItemEntity(
        id="i-gen",
        conference_id="c-gen",
        row_order=1,
        item_number=parsed.items[0].item_number,
        description=parsed.items[0].description,
        is_quoted=False,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status="CANDIDATES_AVAILABLE",
        candidate_count=1,
        review_status="DECISION_RECORDED",
        decision_type="REGISTERED",
        selected_registration_number="08003400137",
        manual_unverified=False,
        official_verified=False,
    )
    out = export_conference_excel(conf, [item])
    wb = load_workbook(io.BytesIO(out), data_only=False)
    ws = wb["Proposta_Conferida"]
    assert ws.cell(row=2, column=1).value == "00042"
    assert ws.cell(row=2, column=1).number_format == "@"
    assert ws.cell(row=2, column=9).value == "08003400137"


def test_preview_token_rejects_mismatched_file_or_config():
    def build_a(wb: Workbook):
        ws = wb.active
        ws.append(["Descrição"])
        ws.append(["PRODUTO A"])

    def build_b(wb: Workbook):
        ws = wb.active
        ws.append(["Descrição"])
        ws.append(["PRODUTO B"])

    bytes_a = _wb_bytes(build_a)
    bytes_b = _wb_bytes(build_b)
    preview = analyze_proposal_excel(bytes_a)

    with pytest.raises(InvalidExcelProposalError):
        parse_proposal_excel(
            bytes_b,
            expected_file_sha256=preview.file_sha256,
            expected_preview_token=preview.preview_token,
        )

    with pytest.raises(InvalidExcelProposalError):
        parse_proposal_excel(
            bytes_a,
            search_selection_mode="MANUAL",
            expected_file_sha256=preview.file_sha256,
            expected_preview_token=preview.preview_token,
        )
