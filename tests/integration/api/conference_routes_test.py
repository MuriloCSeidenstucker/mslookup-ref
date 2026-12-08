import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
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

    exempt_with_rdc_only = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={
            "decision_type": "EXEMPT",
            "normative_act": "RDC 751/2022",
        },
    )
    assert exempt_with_rdc_only.status_code == 200
    assert exempt_with_rdc_only.json()["export_preview_text"] == "ISENTO — RDC 751/2022"

    exempt_no_just = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={"decision_type": "EXEMPT"},
    )
    assert exempt_no_just.status_code == 200
    assert exempt_no_just.json()["export_preview_text"] == "ISENTO"

    bad_other = client.put(
        f"/conferences/{conf_id}/items/{items_by_num['2']['id']}/decision",
        json={"decision_type": "OTHER"},
    )
    assert bad_other.status_code == 400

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
    assert (
        "Existem 1 itens cotados pendentes" in blocked_fin.json()["errors"][0]["detail"]
    )

    partial_export_even_with_flag = client.get(
        f"/conferences/{conf_id}/export?require_complete=true"
    )
    assert partial_export_even_with_flag.status_code == 200
    assert client.get(f"/conferences/{conf_id}").json()["status"] == "IN_REVIEW"

    partial_export = client.get(f"/conferences/{conf_id}/export")
    assert partial_export.status_code == 200
    wb_partial = load_workbook(io.BytesIO(partial_export.content))
    ws_sum_p = wb_partial["Resumo_Conferencia"]
    assert any(
        "Exportação parcial" in str(ws_sum_p.cell(r, 2).value)
        for r in range(1, ws_sum_p.max_row + 1)
    )

    conf_summary = client.get(f"/conferences/{conf_id}").json()["summary"]
    assert conf_summary["quoted_items"] == 4
    assert conf_summary["unquoted_items"] == 1
    assert conf_summary["quoted_decided"] == 3
    assert conf_summary["quoted_pending"] == 1
    assert sum(conf_summary["by_decision_type_quoted"].values()) == 4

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
        assert reloaded_item["export_preview_text"] == "NÃO APLICÁVEL"
    engine2.dispose()


def test_repeated_and_all_pending_exports_and_incomplete_filter(
    client: TestClient,
):
    xlsx = _excel_bytes(
        [
            [1, "ITEM COMPLETO", "UN", 10, "MARCA A", "5,00"],
            [2, "ITEM INCOMPLETO", "UN", 10, "MARCA B", ""],
            [3, "ITEM NAO COTADO", "UN", 10, "", ""],
        ]
    )
    conf = client.post(
        "/conferences/import",
        data={"name": "PP 058/2026 — Exportações Repetidas"},
        files={
            "file": (
                "exp.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    conf_id = conf["id"]
    assert conf["incomplete_items"] == 1
    assert conf["summary"]["quoted_items"] == 2
    assert conf["summary"]["unquoted_items"] == 1
    assert conf["summary"]["quoted_pending"] == 2
    assert conf["summary"]["by_decision_type_quoted"] == {"PENDING": 2}

    inc = client.get(f"/conferences/{conf_id}/items?incomplete_only=true").json()
    assert inc["total"] == 1
    assert inc["items"][0]["item_number"] == "2"

    exp_all_pending_1 = client.get(f"/conferences/{conf_id}/export")
    exp_all_pending_2 = client.get(f"/conferences/{conf_id}/export?only_quoted=true")
    assert exp_all_pending_1.status_code == 200
    assert exp_all_pending_2.status_code == 200
    assert client.get(f"/conferences/{conf_id}").json()["status"] == "IMPORTED"

    wb1 = load_workbook(io.BytesIO(exp_all_pending_1.content))
    assert wb1["Proposta_Conferida"].max_row == 4
    wb2 = load_workbook(io.BytesIO(exp_all_pending_2.content))
    assert wb2["Proposta_Conferida"].max_row == 3


def test_search_and_decision_history_preservation_and_non_destructive_migration(
    client: TestClient,
    db: Session,
    tmp_path,
):
    _seed_devices_and_drug(db)
    db.add(
        IngestionMetadataEntity(
            dataset_key="medical_devices",
            source_url="https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
            source_updated_at="11/30/2026 19:00:00",
            row_count=2,
            distinct_registrations=2,
        )
    )
    db.commit()

    xlsx = _excel_bytes(
        [
            [
                1,
                "PINCA ANATOMICA 14CM",
                "UN",
                100,
                "KOLPLAST",
                "1,50",
            ],
            [2, "ALGODAO HIDROFILO 500G", "PCT", 10, "CREMER", "8,00"],
        ]
    )
    conf = client.post(
        "/conferences/import",
        data={"name": "Teste Historico"},
        files={
            "file": (
                "hist.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    conf_id = conf["id"]
    items = client.get(f"/conferences/{conf_id}/items").json()["items"]
    item1_id = items[0]["id"]
    item2_id = items[1]["id"]

    batch = client.post(
        f"/conferences/{conf_id}/search",
        json={"only_selected": True, "run_async": False},
    )
    assert batch.status_code == 200

    cands_auto = client.get(
        f"/conferences/{conf_id}/items/{item1_id}/candidates"
    ).json()["candidates"]
    assert len(cands_auto) == 1
    auto_cand_id = cands_auto[0]["id"]

    dec_auto = client.put(
        f"/conferences/{conf_id}/items/{item1_id}/decision",
        json={"decision_type": "REGISTERED", "candidate_id": auto_cand_id},
    )
    assert dec_auto.status_code == 200

    res_comp = client.post(
        f"/conferences/{conf_id}/items/{item1_id}/research",
        json={"commercial_name": "FIXADOR POLAR FIX"},
    )
    assert res_comp.status_code == 200
    cands_comp = client.get(
        f"/conferences/{conf_id}/items/{item1_id}/candidates"
    ).json()["candidates"]
    assert len(cands_comp) == 1
    comp_cand_id = cands_comp[0]["id"]
    assert comp_cand_id != auto_cand_id

    dec_comp = client.put(
        f"/conferences/{conf_id}/items/{item1_id}/decision",
        json={
            "decision_type": "NOTIFIED",
            "candidate_id": comp_cand_id,
            "official_verified": True,
        },
    )
    assert dec_comp.status_code == 200

    dec_manual = client.put(
        f"/conferences/{conf_id}/items/{item1_id}/decision",
        json={"decision_type": "REGISTERED", "registration_number": "99999999999"},
    )
    assert dec_manual.status_code == 200

    dec_exempt = client.put(
        f"/conferences/{conf_id}/items/{item1_id}/decision",
        json={"decision_type": "EXEMPT", "normative_act": "RDC 751/2022"},
    )
    assert dec_exempt.status_code == 200

    cleared = client.delete(f"/conferences/{conf_id}/items/{item1_id}/decision")
    assert cleared.status_code == 200

    hist = client.get(f"/conferences/{conf_id}/items/{item1_id}/history").json()
    search_events = hist["search_events"]
    decision_events = hist["decision_events"]

    assert len(search_events) == 2
    assert search_events[0]["search_origin"] == "BATCH_AUTO"
    assert search_events[0]["algorithm_version"] == "medical_devices_search_v2"
    assert search_events[0]["base_source_updated_at"] == "11/30/2026 19:00:00"
    assert search_events[0]["results"][0]["registration_number"] == "10237610014"
    assert search_events[0]["results"][0]["rank_order"] == 1
    assert search_events[1]["search_origin"] == "COMPLEMENTARY_SEARCH"
    assert search_events[1]["algorithm_version"] == "medical_devices_criteria_v1"
    assert (
        search_events[1]["complementary_criteria"]["commercial_name"]
        == "FIXADOR POLAR FIX"
    )
    assert search_events[1]["results"][0]["registration_number"] == "08003400137"

    assert len(decision_events) == 5
    assert [e["event_sequence"] for e in decision_events] == [1, 2, 3, 4, 5]

    e1, e2, e3, e4, e5 = decision_events
    assert e1["decision_origin"] == "AUTO_CANDIDATE"
    assert e1["candidate_found"] is True
    assert e1["candidate_chosen"] is True
    assert e1["manual_registration"] is False
    assert e1["non_numbered_framing"] is False
    assert e1["selected_candidate_rank"] == 1
    assert e1["selected_registration_number"] == "10237610014"
    assert e1["official_verified"] is False
    assert e1["is_correction"] is False
    assert e1["search_event_id"] == search_events[0]["id"]

    assert e2["decision_origin"] == "COMPLEMENTARY_CANDIDATE"
    assert e2["candidate_chosen"] is True
    assert e2["selected_candidate_rank"] == 1
    assert e2["selected_registration_number"] == "08003400137"
    assert e2["official_verified"] is True
    assert e2["is_correction"] is True
    assert e2["supersedes_event_id"] == e1["id"]
    assert e2["search_event_id"] == search_events[1]["id"]

    assert e3["decision_origin"] == "MANUAL_REGISTRATION"
    assert e3["candidate_chosen"] is False
    assert e3["manual_registration"] is True
    assert e3["manual_unverified"] is True
    assert e3["is_correction"] is True
    assert e3["supersedes_event_id"] == e2["id"]

    assert e4["decision_origin"] == "MANUAL_NON_NUMBERED"
    assert e4["non_numbered_framing"] is True
    assert e4["manual_registration"] is False
    assert e4["is_correction"] is True
    assert e4["supersedes_event_id"] == e3["id"]

    assert e5["action_type"] == "CLEAR_DECISION"
    assert e5["decision_origin"] == "CLEAR_TO_PENDING"
    assert e5["decision_type"] == "PENDING"
    assert e5["is_correction"] is True
    assert e5["supersedes_event_id"] == e4["id"]

    dec2 = client.put(
        f"/conferences/{conf_id}/items/{item2_id}/decision",
        json={"decision_type": "NOT_APPLICABLE"},
    )
    assert dec2.status_code == 200
    hist2 = client.get(f"/conferences/{conf_id}/items/{item2_id}/history").json()
    assert len(hist2["decision_events"]) == 1
    assert hist2["decision_events"][0]["decision_origin"] == "MANUAL_NON_NUMBERED"
    assert hist2["decision_events"][0]["candidate_found"] is False

    from sqlalchemy import create_engine, text

    from src.infra.db.settings.create_tables import ensure_conference_history_schema

    legacy_db = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{legacy_db}")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE conference_items (id VARCHAR PRIMARY KEY, description TEXT)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO conference_items (id, description) VALUES ('i1', 'TESTE')"
            )
        )
    ensure_conference_history_schema(eng)
    with eng.connect() as conn:
        cols = {
            r[1]
            for r in conn.execute(
                text("PRAGMA table_info(conference_items)")
            ).fetchall()
        }
        row = conn.execute(
            text("SELECT id, description, last_search_event_id FROM conference_items")
        ).fetchone()
    assert "last_search_event_id" in cols
    assert row == ("i1", "TESTE", None)
    eng.dispose()


def test_rename_and_transactional_delete_conference(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    from sqlalchemy import func, select

    from src.infra.db.entities.conference_entity import (
        ConferenceDecisionEventEntity,
        ConferenceEntity,
        ConferenceItemCandidateEntity,
        ConferenceItemEntity,
        ConferenceSearchEventEntity,
    )
    from src.infra.db.entities.drug_entity import DrugEntity
    from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity

    _seed_devices_and_drug(db)

    xlsx = _excel_bytes(
        [
            [1, "PINCA ANATOMICA 14CM", "UN", 10, "KOLPLAST", "18,50"],
        ]
    )
    conf1 = client.post(
        "/conferences/import",
        data={"name": "Conferencia Teste Exclusao"},
        files={
            "file": (
                "c1.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    conf2 = client.post(
        "/conferences/import",
        data={"name": "Conferencia Preservada"},
        files={
            "file": (
                "c2.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    c1_id = conf1["id"]
    c2_id = conf2["id"]

    assert (
        client.post(
            f"/conferences/{c1_id}/search",
            json={"only_selected": True, "run_async": False},
        ).status_code
        == 200
    )
    item1_id = client.get(f"/conferences/{c1_id}/items").json()["items"][0]["id"]
    cand_id = client.get(f"/conferences/{c1_id}/items/{item1_id}/candidates").json()[
        "candidates"
    ][0]["id"]
    assert (
        client.put(
            f"/conferences/{c1_id}/items/{item1_id}/decision",
            json={"decision_type": "REGISTERED", "candidate_id": cand_id},
        ).status_code
        == 200
    )

    bad_rename = client.patch(f"/conferences/{c1_id}", json={"name": "   "})
    assert bad_rename.status_code == 400

    renamed = client.patch(
        f"/conferences/{c1_id}",
        json={"name": "Conferencia Teste Renomeada"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Conferencia Teste Renomeada"

    def fail_commit(_self):
        raise RuntimeError("Simulated commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Simulated commit failure"):
        client.delete(f"/conferences/{c1_id}")
    monkeypatch.undo()
    db.expire_all()

    assert client.get(f"/conferences/{c1_id}").status_code == 200

    deleted = client.delete(f"/conferences/{c1_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": c1_id}

    assert client.get(f"/conferences/{c1_id}").status_code == 404
    listed_ids = {c["id"] for c in client.get("/conferences/").json()}
    assert listed_ids == {c2_id}

    # pylint: disable=not-callable
    assert (
        db.execute(
            select(func.count(ConferenceEntity.id)).where(ConferenceEntity.id == c1_id)
        ).scalar()
        == 0
    )
    assert (
        db.execute(
            select(func.count(ConferenceItemEntity.id)).where(
                ConferenceItemEntity.conference_id == c1_id
            )
        ).scalar()
        == 0
    )
    assert (
        db.execute(
            select(func.count(ConferenceItemCandidateEntity.id)).where(
                ConferenceItemCandidateEntity.item_id == item1_id
            )
        ).scalar()
        == 0
    )
    assert (
        db.execute(
            select(func.count(ConferenceSearchEventEntity.id)).where(
                ConferenceSearchEventEntity.conference_id == c1_id
            )
        ).scalar()
        == 0
    )
    assert (
        db.execute(
            select(func.count(ConferenceDecisionEventEntity.id)).where(
                ConferenceDecisionEventEntity.conference_id == c1_id
            )
        ).scalar()
        == 0
    )
    assert db.execute(select(func.count(MedicalDeviceEntity.id))).scalar() == 2
    assert db.execute(select(func.count(DrugEntity.id))).scalar() == 1
    # pylint: enable=not-callable
