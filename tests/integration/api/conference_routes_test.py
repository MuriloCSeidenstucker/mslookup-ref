import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.settings.base import Base
from src.main import app
from src.services.conference_service import ConferenceService, DecisionPayload


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _excel_bytes(rows: list[list]) -> bytes:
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


def _seed_devices_and_drug(db: Session) -> None:
    db.add(
        DrugEntity(
            registration_number="987654321",
            product_name="DIPIRONA",
            product_name_normalized="dipirona",
            active_ingredient="DIPIRONA SODICA",
            active_ingredient_normalized="dipirona sodica",
            regulatory_category="Novo",
            regulatory_category_normalized="novo",
            registration_holder="MEDLEY",
            registration_holder_normalized="medley",
            registration_status="ATIVO",
            registration_expiration_date=None,
            is_registration_valid=True,
        )
    )
    db.add_all(
        [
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
            ),
            MedicalDeviceEntity(
                registration_number="08003400137",
                process_number="25351008808202208",
                technical_name="Fixadores",
                technical_name_normalized="fixadores",
                risk_class="I",
                commercial_name="FIXADOR POLAR FIX",
                commercial_name_normalized="fixador polar fix",
                holder_cnpj="33333333000133",
                holder_name="POLAR FIX LTDA",
                holder_name_normalized="polar fix ltda",
                manufacturer_name="POLAR FIX LTDA",
                manufacturer_name_normalized="polar fix ltda",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
        ]
    )
    db.commit()


def test_full_conference_workflow_and_sanitary_decisions(
    client: TestClient, db: Session
):
    _seed_devices_and_drug(db)

    xlsx = _excel_bytes(
        [
            [1, "PINCA ANATOMICA 14CM", "UN", 10, "KOLPLAST", "18,50"],
            [2, "PINCA DENTE DE RATO INEXISTENTE", "UN", 5, "ABC", "22,00"],
            [3, "ALGODAO NAO REGULADO EXEMPLO", "UN", 2, "MARCA Y", "5,00"],
            [4, "ITEM NAO COTADO", "UN", 100, "", ""],
            [5, "OUTRO ITEM NOTIFICADO", "UN", 3, "MARCA Z", "8,00"],
        ]
    )

    imp = client.post(
        "/conferences/import",
        data={"name": "Nova Ponte PP 058/2026"},
        files={
            "file": (
                "nova_ponte.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp.status_code == 201
    conf = imp.json()
    conf_id = conf["id"]
    assert conf["total_items"] == 5
    assert conf["quoted_items"] == 4

    search_res = client.post(
        f"/conferences/{conf_id}/search",
        json={"only_selected": True, "run_async": False},
    )
    assert search_res.status_code == 200
    assert search_res.json()["search_total"] == 4

    items_res = client.get(f"/conferences/{conf_id}/items").json()
    items_by_num = {i["item_number"]: i for i in items_res["items"]}

    assert items_by_num["1"]["search_status"] == "CANDIDATES_AVAILABLE"
    assert items_by_num["1"]["decision_type"] == "PENDING"
    assert items_by_num["1"]["official_verified"] is False
    assert items_by_num["2"]["search_status"] == "INSUFFICIENT_MATCH"
    assert items_by_num["3"]["search_status"] == "NOT_FOUND"
    assert items_by_num["4"]["search_status"] == "AWAITING_SEARCH"

    prog = client.get(f"/conferences/{conf_id}/progress")
    assert prog.status_code == 200
    assert prog.json()["search_processed"] == 4
    assert prog.json()["search_running"] is False

    no_cand = client.get(f"/conferences/{conf_id}/items?no_candidates_only=true")
    assert no_cand.status_code == 200
    assert no_cand.json()["total"] == 2
    assert {i["item_number"] for i in no_cand.json()["items"]} == {"3", "5"}

    cand_res = client.get(
        f"/conferences/{conf_id}/items/{items_by_num['1']['id']}/candidates"
    ).json()
    assert cand_res["total_found"] == 1
    cand_id = cand_res["candidates"][0]["id"]

    wrong_item = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={"decision_type": "REGISTERED", "candidate_id": cand_id},
    )
    assert wrong_item.status_code == 404

    dec1 = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['1']['id']}/decision",
        json={
            "decision_type": "REGISTERED",
            "candidate_id": cand_id,
            "model": "MOD-14CM",
            "official_verified": True,
            "notes": "Conferido no portal",
        },
    )
    assert dec1.status_code == 200
    assert dec1.json()["review_status"] == "OFFICIAL_VERIFIED"
    assert dec1.json()["selected_registration_number"] == "10237610014"
    assert dec1.json()["next_pending_item_id"] == items_by_num["2"]["id"]

    bad_exempt = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={
            "decision_type": "EXEMPT",
            "normative_act": "RDC 751/2022",
        },
    )
    assert bad_exempt.status_code == 400

    dec2 = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={
            "decision_type": "REGISTERED",
            "registration_number": "99988877766",
            "model": "REF-DR16",
        },
    )
    assert dec2.status_code == 200
    assert dec2.json()["manual_unverified"] is True
    assert dec2.json()["decision_source"] == "MANUAL_ENTRY"

    dec3 = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['3']['id']}/decision",
        json={
            "decision_type": "EXEMPT",
            "normative_act": "RDC 751/2022",
            "normative_article": "Art. 5º, §1º",
            "justification": "Produto enquadrado como material de apoio não invasivo conforme edital e ficha técnica.",
            "supporting_link": "https://exemplo.gov.br/nota",
            "custom_export_text": "Dispensado de registro ANVISA conforme justificativa técnica.",
        },
    )
    assert dec3.status_code == 200
    assert (
        dec3.json()["export_preview_text"]
        == "Dispensado de registro ANVISA conforme justificativa técnica."
    )

    blocked_fin = client.post(f"/conferences/{conf_id}/finalize")
    assert blocked_fin.status_code == 400
    assert "5" in blocked_fin.json()["errors"][0]["detail"]

    partial_export = client.get(f"/conferences/{conf_id}/export")
    assert partial_export.status_code == 200
    wb_partial = load_workbook(io.BytesIO(partial_export.content))
    ws_sum_p = wb_partial["Resumo_Conferencia"]
    assert any(
        "Exportação parcial" in str(ws_sum_p.cell(r, 2).value)
        for r in range(1, ws_sum_p.max_row + 1)
    )

    dec5 = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['5']['id']}/decision",
        json={
            "decision_type": "NOTIFIED",
            "registration_number": "08003400137",
        },
    )
    assert dec5.status_code == 200
    assert dec5.json()["manual_unverified"] is False
    assert dec5.json()["selected_registration_number"] == "08003400137"

    research2 = client.post(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/research",
        json={"q": "pinca"},
    )
    assert research2.status_code == 200
    assert research2.json()["decision_type"] == "REGISTERED"
    assert research2.json()["selected_registration_number"] == "99988877766"

    fin = client.post(f"/conferences/{conf_id}/finalize")
    assert fin.status_code == 200
    assert fin.json()["status"] == "COMPLETED"

    full_export = client.get(f"/conferences/{conf_id}/export?require_complete=true")
    assert full_export.status_code == 200
    wb_full = load_workbook(io.BytesIO(full_export.content))
    ws_full = wb_full["Proposta_Conferida"]
    assert ws_full.max_row == 6
    assert ws_full.cell(row=6, column=9).value == "08003400137"
    assert (
        ws_full.cell(row=4, column=7).value
        == "Dispensado de registro ANVISA conforme justificativa técnica."
    )

    removed = client.delete(
        f"/conferences/{conf_id}/items/{items_by_num['5']['id']}/decision"
    )
    assert removed.status_code == 200
    assert removed.json()["decision_type"] == "PENDING"
    assert client.get(f"/conferences/{conf_id}").json()["status"] == "IN_REVIEW"

    drugs_res = client.get("/drugs/?product_name=DIPIRONA")
    assert drugs_res.status_code == 200
    assert drugs_res.json()["data"][0]["registration_number"] == "987654321"


def test_mark_pending_revision_and_selection_toggle(client: TestClient):
    xlsx = _excel_bytes([[1, "SONDA FOLEY", "UN", 10, "", ""]])
    conf = client.post(
        "/conferences/import",
        data={"name": "Sem Preco"},
        files={
            "file": (
                "sem_preco.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    conf_id = conf["id"]
    item = client.get(f"/conferences/{conf_id}/items").json()["items"][0]
    assert item["selected_for_search"] is False

    tog = client.patch(
        f"/conferences/{conf_id}/items/selection",
        json={"item_ids": [item["id"]], "selected_for_search": True},
    )
    assert tog.status_code == 200
    assert tog.json()["updated"] == 1

    pend = client.post(
        f"/conferences/{conf_id}/items/{item['id']}/mark-pending",
        json={"notes": "Confirmar calibre com fornecedor"},
    )
    assert pend.status_code == 200
    assert pend.json()["review_status"] == "PENDING_REVISION"
    assert pend.json()["notes"] == "Confirmar calibre com fornecedor"


def test_persistence_across_engine_restart(tmp_path: Path):
    db_file = tmp_path / "restart.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    engine1 = create_engine(db_url)
    Base.metadata.create_all(engine1)
    with Session(engine1) as session1:
        service1 = ConferenceService(session1)
        xlsx = _excel_bytes([[1, "ALGODAO", "UN", 1, "CREMER", "10,00"]])
        conf = service1.import_proposal(
            file_bytes=xlsx, filename="p.xlsx", name="Teste Restart"
        )
        conf_id = conf["id"]
        item_id = service1.list_items(conf_id)["items"][0]["id"]
        service1.set_item_decision(
            conf_id,
            item_id,
            DecisionPayload(
                decision_type="NOT_APPLICABLE",
                justification="Item de uso administrativo fora do escopo sanitário.",
            ),
        )
    engine1.dispose()

    engine2 = create_engine(db_url)
    with Session(engine2) as session2:
        service2 = ConferenceService(session2)
        reloaded = service2.get_conference(conf_id)
        reloaded_item = service2.get_item(conf_id, item_id)
        assert reloaded["name"] == "Teste Restart"
        assert reloaded_item["decision_type"] == "NOT_APPLICABLE"
        assert "administrativo" in reloaded_item["justification"]
    engine2.dispose()
