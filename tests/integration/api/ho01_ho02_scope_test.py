import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.main import app


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _digitagrp_excel(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_DigitaGRP"
    ws.append(
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca (cp1252, máx 50)",
            "Valor Unitário (R$ - 2 decimais)",
        ]
    )
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _generic_excel(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Itens"
    ws.append(["Item", "Descrição", "Unidade", "Quantidade"])
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _external_results_excel(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resultados"
    ws.append(["Item", "Descrição", "Marca", "Informação Anvisa"])
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _seed_catalog(db: Session) -> None:
    db.add(
        DrugEntity(
            registration_number="113430186",
            product_name="ACIDO TRANEXAMICO",
            product_name_normalized="acido tranexamico",
            active_ingredient="ACIDO TRANEXAMICO",
            active_ingredient_normalized="acido tranexamico",
            regulatory_category="Similar",
            regulatory_category_normalized="similar",
            registration_holder="19570720000110 - HIPOLABOR FARMACEUTICA LTDA",
            registration_holder_normalized="19570720000110 hipolabor farmaceutica ltda",
            registration_status="Ativo",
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
    db.commit()


def test_out_of_scope_item_blocks_decision_and_research_and_allows_explicit_include(
    client: TestClient, db: Session
):
    _seed_catalog(db)
    xlsx = _digitagrp_excel(
        [
            [11, "ACIDO TRANEXAMICO 50 MG/ML", "AMP", 10, "HIPOLABOR", "8,38"],
            [12, "ACIDO TRICLOROACETICO 85%", "FR", 5, "", ""],
            [13, "PINCA ANATOMICA 14CM", "UN", 3, "KOLPLAST", "18,50"],
        ]
    )
    imp = client.post(
        "/conferences/import",
        data={"name": "HO02 Mixed", "conference_domain": "MIXED"},
        files={
            "file": (
                "pp076.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 201
    conf_id = imp.json()["id"]

    items = client.get(f"/conferences/{conf_id}/items").json()["items"]
    by_num = {i["item_number"]: i for i in items}
    assert by_num["11"]["selected_for_search"] is True
    assert by_num["12"]["selected_for_search"] is False
    assert by_num["13"]["selected_for_search"] is True

    # Batch search respects scope even when explicit item_ids contains item 12
    batch_res = client.post(
        f"/conferences/{conf_id}/search",
        json={
            "item_ids": [by_num["11"]["id"], by_num["12"]["id"], by_num["13"]["id"]],
            "only_selected": True,
            "run_async": False,
        },
    )
    assert batch_res.status_code == 200
    assert batch_res.json()["search_total"] == 2

    # Direct research on out-of-scope item 12 is blocked
    res_12 = client.post(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}/research",
        json={},
    )
    assert res_12.status_code == 400
    assert "fora do escopo" in res_12.json()["errors"][0]["detail"].lower()

    # Direct sanitary decision on out-of-scope item 12 is blocked
    dec_12 = client.put(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}/decision",
        json={
            "decision_type": "REGISTERED",
            "registration_number": "113430186",
        },
    )
    assert dec_12.status_code == 400
    assert "fora do escopo" in dec_12.json()["errors"][0]["detail"].lower()

    # Item 12 remains PENDING with no decision events
    hist_12_before = client.get(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}/history"
    ).json()
    assert hist_12_before["decision_events"] == []
    assert hist_12_before["search_events"] == []

    # Deciding item 11 points next_pending_item_id directly to item 13 (skips 12)
    dec_11 = client.put(
        f"/conferences/{conf_id}/items/{by_num['11']['id']}/decision",
        json={"decision_type": "REGISTERED", "registration_number": "113430186"},
    )
    assert dec_11.status_code == 200
    assert dec_11.json()["next_pending_item_id"] == by_num["13"]["id"]

    # Summary counts are coherent with effective scope
    prog = client.get(f"/conferences/{conf_id}/progress").json()["summary"]
    assert prog["total_items"] == 3
    assert prog["in_scope_items"] == 2
    assert prog["out_of_scope_items"] == 1
    assert prog["in_scope_decided"] == 1
    assert prog["in_scope_pending"] == 1
    assert prog["out_of_scope_decided"] == 0

    # External import skips out-of-scope item 12 without assigning a registration
    ext_xlsx = _external_results_excel(
        [[12, "ACIDO TRICLOROACETICO 85%", "", "113430186"]]
    )
    ext_apply = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "ext.xlsx",
                ext_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": '{"brand_divergence_policy":"skip","description_divergence_policy":"apply","conflict_policy":"skip","item_actions":{}}'
        },
    )
    assert ext_apply.status_code == 200
    assert ext_apply.json()["applied_count"] == 0
    item_12_after_ext = client.get(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}"
    ).json()
    assert item_12_after_ext["decision_type"] == "PENDING"
    assert item_12_after_ext["selected_registration_number"] is None

    # Export preserves original item numbers and leaves unquoted item 12 without registration
    export_res = client.get(f"/conferences/{conf_id}/export")
    assert export_res.status_code == 200
    wb = load_workbook(io.BytesIO(export_res.content))
    ws = wb["Proposta_Conferida"]
    exported_rows = {
        ws.cell(r, 1).value: (ws.cell(r, 7).value, ws.cell(r, 9).value)
        for r in range(2, ws.max_row + 1)
    }
    assert list(exported_rows.keys()) == ["11", "12", "13"]
    assert exported_rows["12"] == ("Item não cotado", None) or exported_rows["12"] == (
        "Item não cotado",
        "",
    )

    # Explicit inclusion in scope unlocks item 12 and logs UPDATE_SEARCH_SELECTION
    inc_res = client.patch(
        f"/conferences/{conf_id}/items/selection",
        json={"item_ids": [by_num["12"]["id"]], "selected_for_search": True},
    )
    assert inc_res.status_code == 200
    assert inc_res.json()["updated"] == 1

    hist_12_after_inc = client.get(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}/history"
    ).json()
    assert any(
        ev["action_type"] == "UPDATE_SEARCH_SELECTION"
        for ev in hist_12_after_inc["decision_events"]
    )

    # Decision now succeeds and subsequent exclusion preserves history without deletion
    dec_12_ok = client.put(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}/decision",
        json={"decision_type": "EXEMPT", "normative_act": "RDC 751/2022"},
    )
    assert dec_12_ok.status_code == 200

    exc_res = client.patch(
        f"/conferences/{conf_id}/items/selection",
        json={"item_ids": [by_num["12"]["id"]], "selected_for_search": False},
    )
    assert exc_res.status_code == 200
    item_12_preserved = client.get(
        f"/conferences/{conf_id}/items/{by_num['12']['id']}"
    ).json()
    assert item_12_preserved["decision_type"] == "EXEMPT"
    prog_after = client.get(f"/conferences/{conf_id}/progress").json()["summary"]
    assert prog_after["out_of_scope_items"] == 1
    assert prog_after["out_of_scope_decided"] == 1
    assert prog_after["in_scope_items"] == 2


def test_generic_all_items_scope_allows_items_without_brand_or_price(
    client: TestClient, db: Session
):
    _seed_catalog(db)
    xlsx = _generic_excel(
        [
            [1, "PINCA ANATOMICA 14CM", "UN", 10],
            [2, "SERINGA DESCARTAVEL 10ML", "UN", 20],
        ]
    )
    imp = client.post(
        "/conferences/import",
        data={
            "name": "Generica Sem Preco",
            "conference_domain": "MEDICAL_DEVICES",
            "search_selection_mode": "ALL_ITEMS",
        },
        files={
            "file": (
                "generica.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 201
    conf = imp.json()
    conf_id = conf["id"]
    assert conf["summary"]["quoted_items"] == 0
    assert conf["summary"]["in_scope_items"] == 2
    assert conf["summary"]["in_scope_pending"] == 2

    items = client.get(f"/conferences/{conf_id}/items").json()["items"]
    assert all(
        i["is_quoted"] is False and i["selected_for_search"] is True for i in items
    )

    # Finalize blocks because 2 in-scope items are pending even though is_quoted=False
    fin_blocked = client.post(f"/conferences/{conf_id}/finalize")
    assert fin_blocked.status_code == 400
    assert "no escopo" in fin_blocked.json()["errors"][0]["detail"].lower()

    # Decision works on unquoted-but-in-scope items
    for i in items:
        res = client.put(
            f"/conferences/{conf_id}/items/{i['id']}/decision",
            json={"decision_type": "EXEMPT"},
        )
        assert res.status_code == 200

    fin_ok = client.post(f"/conferences/{conf_id}/finalize")
    assert fin_ok.status_code == 200
    assert fin_ok.json()["status"] == "COMPLETED"
