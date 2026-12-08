import io
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.infra.db.entities.operational_memory_entity import (
    OperationalProductEntity,
    OperationalSanitaryAssociationEntity,
)
from src.main import app


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _wb_bytes(builder_fn) -> bytes:
    wb = Workbook()
    builder_fn(wb)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _seed_bases(db: Session) -> None:
    db.add(
        DrugEntity(
            registration_number="126750312",
            product_name="PARACETAMOL",
            product_name_normalized="paracetamol",
            active_ingredient="PARACETAMOL",
            active_ingredient_normalized="paracetamol",
            regulatory_category="Genérico",
            regulatory_category_normalized="generico",
            registration_holder="11111111000111 - MEDLEY FARMACEUTICA LTDA",
            registration_holder_normalized="11111111000111 medley farmaceutica ltda",
            registration_status="ATIVO",
            registration_expiration_date=None,
            is_registration_valid=True,
        )
    )
    db.add(
        MedicalDeviceEntity(
            registration_number="10237610014",
            process_number="250000179809554",
            technical_name="Pincas",
            technical_name_normalized="pincas",
            risk_class="I",
            commercial_name="PINCA ANATOMICA KOLPLAST",
            commercial_name_normalized="pinca anatomica kolplast",
            holder_cnpj="12345678000199",
            holder_name="KOLPLAST CI LTDA",
            holder_name_normalized="kolplast ci ltda",
            manufacturer_name="KOLPLAST CI LTDA",
            manufacturer_name_normalized="kolplast ci ltda",
            manufacturer_country="BRASIL",
            publication_date=None,
            validity_raw="VIGENTE",
            validity_date=None,
            is_indeterminate_validity=True,
            source_updated_at="11/30/2026 19:00:00",
        )
    )
    db.add(
        IngestionMetadataEntity(
            dataset_key="medical_devices",
            source_url="https://dados.anvisa.gov.br/test.csv",
            source_updated_at="11/30/2026 19:00:00",
            row_count=1,
            distinct_registrations=1,
        )
    )
    db.commit()


def test_preview_does_not_persist_and_token_protects_confirmation(
    client: TestClient, db: Session
):
    _seed_bases(db)

    def build(wb: Workbook):
        ws_capa = wb.active
        ws_capa.title = "Capa"
        ws_capa.append(["Pregão 01/2026"])

        ws = wb.create_sheet("Itens")
        ws.append(["Título Institucional"])
        ws.append([])
        ws.append([])
        ws.append(["Especificação Técnica"])
        ws.append(["PINCA ANATOMICA KOLPLAST 14CM"])
        ws.append(["PARACETAMOL 500 MG COMPRIMIDO"])

    xlsx = _wb_bytes(build)
    prev_res = client.post(
        "/conferences/import/preview",
        data={"conference_domain": "MIXED"},
        files={
            "file": (
                "generica.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert prev_res.status_code == 200
    preview = prev_res.json()
    assert preview["source_system"] == "generic"
    assert preview["effective_config"]["sheet_name"] == "Itens"
    assert preview["effective_config"]["header_row"] == 4
    assert preview["effective_config"]["search_selection_mode"] == "ALL_ITEMS"
    assert preview["summary"]["total_items"] == 2
    assert preview["summary"]["selected_for_search_items"] == 2
    assert preview["summary"]["quoted_items"] == 0
    assert preview["summary"]["generated_item_numbers_count"] == 2
    assert preview["can_confirm"] is True

    # pylint: disable=not-callable
    assert db.scalar(select(func.count()).select_from(ConferenceEntity)) == 0
    assert db.scalar(select(func.count()).select_from(ConferenceItemEntity)) == 0
    assert db.scalar(select(func.count()).select_from(OperationalProductEntity)) == 0
    assert (
        db.scalar(
            select(func.count()).select_from(OperationalSanitaryAssociationEntity)
        )
        == 0
    )
    # pylint: enable=not-callable

    other_xlsx = _wb_bytes(
        lambda wb: wb.active.append(["Descrição"]) or wb.active.append(["OUTRO"])
    )
    bad_file_confirm = client.post(
        "/conferences/import",
        data={
            "name": "Divergente",
            "conference_domain": "MIXED",
            "expected_file_sha256": preview["file_sha256"],
            "preview_token": preview["preview_token"],
        },
        files={
            "file": (
                "outra.xlsx",
                other_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_file_confirm.status_code == 400

    bad_cfg_confirm = client.post(
        "/conferences/import",
        data={
            "name": "Config Alterada",
            "conference_domain": "MIXED",
            "sheet_name": preview["effective_config"]["sheet_name"],
            "header_row": str(preview["effective_config"]["header_row"]),
            "column_mapping_json": json.dumps(
                preview["effective_config"]["column_mapping"]
            ),
            "search_selection_mode": "QUOTED_ONLY",
            "generate_missing_item_numbers": "true",
            "expected_file_sha256": preview["file_sha256"],
            "preview_token": preview["preview_token"],
        },
        files={
            "file": (
                "generica.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_cfg_confirm.status_code == 400

    ok_confirm = client.post(
        "/conferences/import",
        data={
            "name": "Conferencia Mista Generica",
            "conference_domain": "MIXED",
            "sheet_name": preview["effective_config"]["sheet_name"],
            "header_row": str(preview["effective_config"]["header_row"]),
            "column_mapping_json": json.dumps(
                preview["effective_config"]["column_mapping"]
            ),
            "search_selection_mode": preview["effective_config"][
                "search_selection_mode"
            ],
            "generate_missing_item_numbers": "true",
            "included_doubtful_rows_json": json.dumps(
                preview["effective_config"]["included_doubtful_rows"]
            ),
            "number_convention": preview["effective_config"]["number_convention"],
            "expected_file_sha256": preview["file_sha256"],
            "preview_token": preview["preview_token"],
        },
        files={
            "file": (
                "generica.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert ok_confirm.status_code == 201
    conf = ok_confirm.json()
    assert conf["source_sheet_name"] == "Itens"
    assert conf["header_row_number"] == 4
    assert conf["total_items"] == 2
    assert conf["quoted_items"] == 0
    assert conf["summary"]["selected_for_search_count"] == 2

    search_res = client.post(
        f"/conferences/{conf['id']}/search",
        json={"only_selected": True, "run_async": False},
    )
    assert search_res.status_code == 200
    assert search_res.json()["search_total"] == 2

    items_res = client.get(f"/conferences/{conf['id']}/items").json()
    assert len(items_res["items"]) == 2
    assert items_res["items"][0]["source_sheet_name"] == "Itens"
    assert items_res["items"][0]["source_row_number"] == 5
    assert items_res["items"][0]["item_number_generated"] is True
    assert items_res["items"][0]["item_domain"] == "MEDICAL_DEVICE"
    assert items_res["items"][0]["search_status"] == "CANDIDATES_AVAILABLE"
    assert items_res["items"][1]["item_domain"] == "MEDICATION"
    assert items_res["items"][1]["search_status"] == "CANDIDATES_AVAILABLE"


@pytest.mark.parametrize(
    "domain,desc",
    [
        ("MEDICAL_DEVICES", "PINCA ANATOMICA KOLPLAST"),
        ("MEDICATIONS", "PARACETAMOL 500 MG COMPRIMIDO"),
    ],
)
def test_generic_import_supports_devices_and_medications_without_price_or_brand(
    client: TestClient, db: Session, domain: str, desc: str
):
    _seed_bases(db)
    xlsx = _wb_bytes(
        lambda wb: (
            wb.active.append(["Objeto"]),
            wb.active.append([desc]),
        )
    )
    imp = client.post(
        "/conferences/import",
        data={"name": f"Teste {domain}", "conference_domain": domain},
        files={
            "file": (
                "simples.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 201
    conf = imp.json()
    assert conf["conference_domain"] == domain
    assert conf["summary"]["selected_for_search_count"] == 1

    search_res = client.post(
        f"/conferences/{conf['id']}/search",
        json={"only_selected": True, "run_async": False},
    )
    assert search_res.status_code == 200
    assert search_res.json()["search_total"] == 1

    exp = client.get(f"/conferences/{conf['id']}/export")
    assert exp.status_code == 200
    wb_exp = load_workbook(io.BytesIO(exp.content))
    ws_exp = wb_exp["Proposta_Conferida"]
    assert ws_exp.cell(row=2, column=1).value == "1"
    assert ws_exp.cell(row=2, column=2).value == desc


def test_duplicate_item_numbers_block_ambiguous_external_import(
    client: TestClient, db: Session
):
    _seed_bases(db)

    def build_dup(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição"])
        ws.append(["10", "PINCA ANATOMICA 14CM"])
        ws.append(["10", "PINCA CIRURGICA 16CM"])
        ws.append(["20", "ITEM UNICO"])

    imp = client.post(
        "/conferences/import",
        data={"name": "Com Duplicados"},
        files={
            "file": (
                "dup.xlsx",
                _wb_bytes(build_dup),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 201
    conf_id = imp.json()["id"]

    items = client.get(f"/conferences/{conf_id}/items").json()["items"]
    assert [i["item_number"] for i in items] == ["10", "10", "20"]
    assert items[0]["has_duplicate_item_number"] is True
    assert items[1]["has_duplicate_item_number"] is True
    assert items[2]["has_duplicate_item_number"] is False

    def build_ext(wb: Workbook):
        ws = wb.active
        ws.append(["Item", "Descrição", "Registro Anvisa"])
        ws.append(["10", "PINCA ANATOMICA 14CM", "10237610014"])
        ws.append(["20", "ITEM UNICO", "10237610014"])

    ext_bytes = _wb_bytes(build_ext)
    ext_prev = client.post(
        f"/conferences/{conf_id}/external-import/preview",
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert ext_prev.status_code == 200
    assert ext_prev.json()["summary"]["duplicate_items"] == 1
    assert ext_prev.json()["summary"]["matched_items"] == 1

    ext_apply = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        data={"resolutions_json": "{}"},
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert ext_apply.status_code == 200
    assert ext_apply.json()["skipped_duplicate"] == 1
    assert ext_apply.json()["applied_count"] == 1

    after_items = client.get(f"/conferences/{conf_id}/items").json()["items"]
    assert after_items[0]["decision_type"] == "PENDING"
    assert after_items[1]["decision_type"] == "PENDING"
    assert after_items[2]["decision_type"] == "NUMBER_PROVIDED"
