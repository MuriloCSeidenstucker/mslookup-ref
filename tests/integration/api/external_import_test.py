import io
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.models.conferences import (
    DecisionOrigin,
    DecisionSource,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.main import app
from src.services.conference_search_service import ConferenceSearchService
from src.services.conference_service import ConferenceService, DecisionPayload
from src.services.external_import_service import (
    ExternalImportResolutions,
    ExternalImportService,
)


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _proposal_bytes(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_DigitaGRP"
    ws.append(
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca",
            "Valor Unitário",
        ]
    )
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _external_results_bytes(
    rows: list[list], *, numeric_rows: set[int] | None = None
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_DigitaGRP"
    ws.append(
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca",
            "Registro Anvisa",
        ]
    )
    for idx, row in enumerate(rows, start=2):
        ws.append(row)
        cell = ws.cell(row=idx, column=6)
        if numeric_rows and idx in numeric_rows and isinstance(row[5], int):
            cell.data_type = "n"
        elif isinstance(cell.value, str):
            cell.data_type = "s"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _seed_bases(db: Session) -> None:
    db.add(
        IngestionMetadataEntity(
            dataset_key="medical_devices",
            source_url="https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
            source_updated_at="11/30/2026 19:00:00",
            row_count=2,
            distinct_registrations=2,
        )
    )
    db.add_all(
        [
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
            MedicalDeviceEntity(
                registration_number="80698130001",
                process_number="25351999999202001",
                technical_name="Ataduras",
                technical_name_normalized="ataduras",
                risk_class="I",
                commercial_name="ATADURA ERIMAX",
                commercial_name_normalized="atadura erimax",
                holder_cnpj="44444444000144",
                holder_name="ERIMAX LTDA",
                holder_name_normalized="erimax ltda",
                manufacturer_name="ERIMAX LTDA",
                manufacturer_name_normalized="erimax ltda",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
            DrugEntity(
                registration_number="115200003",
                product_name="RIODENE IODOPOVIDONA",
                product_name_normalized="riodene iodopovidona",
                active_ingredient="IODOPOVIDONA",
                active_ingredient_normalized="iodopovidona",
                regulatory_category="Similar",
                regulatory_category_normalized="similar",
                registration_holder="RIOQUIMICA S/A",
                registration_holder_normalized="rioquimica sa",
                registration_status="ATIVO",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
        ]
    )
    db.commit()


def test_external_import_preview_apply_idempotency_conflicts_and_export(
    db: Session, client: TestClient
):
    _seed_bases(db)
    svc = ConferenceService(db)
    conf = svc.import_proposal(
        file_bytes=_proposal_bytes(
            [
                [1, "Fixador cefalico", "UN", "10", "POLAR", "5.00"],
                [5, "Atadura crepe", "PC", "20", "NATHY", "3.00"],
                [28, "Riodene solucao", "FR", "10", "RIOQUIMICA", "12.00"],
                [51, "Algodao hidrofilo", "UN", "5", "NATHY", "8.00"],
                [104, "Agulha coleta", "UN", "100", "LABOR", "1.00"],
                [181, "Tela cirurgica", "UN", "2", "MARLEX", "40.00"],
                [200, "Sonda com decisao previa", "UN", "15", "DESCARPACK", "4.00"],
            ]
        ),
        filename="proposta.xlsx",
        name="Conferencia Externa Teste",
    )
    conf_id = conf["id"]

    # Record an existing decision on item 200 to test conflict handling & history preservation
    items_res = svc.list_items(conf_id, page_size=50)["items"]
    by_num = {it["item_number"]: it for it in items_res}
    svc.set_item_decision(
        conf_id,
        by_num["200"]["id"],
        DecisionPayload(
            decision_type=SanitaryDecisionType.REGISTERED.value,
            registration_number="80698130001",
            notes="Decisão prévia manual",
        ),
    )

    ext_bytes = _external_results_bytes(
        [
            [1, "Fixador cefalico", "UN", "10", "POLAR", "\xa008003400137"],
            [5, "Atadura crepe", "PC", "20", "ERIMAX", "\xa080698130001"],
            [28, "Riodene solucao", "FR", "10", "RIOQUIMICA", 115200003],
            [51, "Algodao hidrofilo", "UN", "5", "NATHY", "ISENTO"],
            [53, "Item nao cotado ausente", "UN", "1", "", "80698130001"],
            [104, "Agulha coleta", "UN", "100", "LABOR", "10064010117"],
            [181, "Tela cirurgica", "UN", "2", "MARLEX", None],
            [200, "Sonda com decisao previa", "UN", "15", "DESCARPACK", "08003400137"],
        ],
        numeric_rows={4},
    )

    # Preview via HTTP API
    preview_res = client.post(
        f"/conferences/{conf_id}/external-import/preview",
        files={
            "file": (
                "resultados.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert preview_res.status_code == 200
    preview = preview_res.json()
    summary = preview["summary"]
    assert summary["total_spreadsheet_rows"] == 8
    assert summary["matched_items"] == 7
    assert summary["exact_matches"] == 6
    assert summary["unmatched_items"] == 1
    assert summary["brand_divergences"] == 1
    assert summary["decision_conflicts"] == 1
    assert summary["in_medical_devices"] == 3  # items 1, 5, 200
    assert summary["in_drugs"] == 1  # item 28
    assert summary["absent_from_bases"] == 1  # item 104
    assert summary["exempt_declarations"] == 1  # item 51
    assert summary["empty_sanitary_items"] == 1  # item 181
    assert summary["invisible_char_occurrences"] == 2
    assert summary["numeric_storage_warnings"] == 1
    assert preview["brand_divergences"][0]["item_number"] == "5"
    assert preview["decision_conflicts"][0]["item_number"] == "200"

    # Apply skipping brand divergence and conflict
    apply_res = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "resultados.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": '{"brand_divergence_policy":"skip","conflict_policy":"skip"}'
        },
    )
    assert apply_res.status_code == 200
    applied = apply_res.json()
    assert applied["applied_count"] == 4  # items 1, 28, 51, 104
    assert applied["skipped_empty"] == 1  # item 181
    assert applied["skipped_conflict_or_divergence"] == 2  # items 5 and 200
    assert applied["skipped_unmatched"] == 1  # item 53

    # Verify conference items count did NOT grow (53 not created)
    items_after = svc.list_items(conf_id, page_size=50)["items"]
    assert len(items_after) == 7
    after_by_num = {it["item_number"]: it for it in items_after}

    # Item 1: medical_devices match, leading zero preserved, NUMBER_PROVIDED, EXTERNAL_SPREADSHEET
    assert (
        after_by_num["1"]["decision_type"] == SanitaryDecisionType.NUMBER_PROVIDED.value
    )
    assert (
        after_by_num["1"]["decision_source"]
        == DecisionSource.EXTERNAL_SPREADSHEET.value
    )
    assert after_by_num["1"]["selected_registration_number"] == "08003400137"
    assert after_by_num["1"]["selected_commercial_name"] == "FIXADOR POLAR FIX"
    assert after_by_num["1"]["manual_unverified"] is False
    assert after_by_num["1"]["official_verified"] is False

    # Item 28: drugs match, metadata bound, NUMBER_PROVIDED
    assert (
        after_by_num["28"]["decision_type"]
        == SanitaryDecisionType.NUMBER_PROVIDED.value
    )
    assert after_by_num["28"]["selected_registration_number"] == "115200003"
    assert after_by_num["28"]["selected_commercial_name"] == "RIODENE IODOPOVIDONA"
    assert after_by_num["28"]["selected_holder_name"] == "RIOQUIMICA S/A"
    assert after_by_num["28"]["manual_unverified"] is False

    # Item 51: ISENTO without justification
    assert after_by_num["51"]["decision_type"] == SanitaryDecisionType.EXEMPT.value
    assert after_by_num["51"]["justification"] is None
    assert after_by_num["51"]["export_preview_text"] == "ISENTO"

    # Item 104: absent from bases -> manual_unverified=True, NUMBER_PROVIDED
    assert (
        after_by_num["104"]["decision_type"]
        == SanitaryDecisionType.NUMBER_PROVIDED.value
    )
    assert after_by_num["104"]["selected_registration_number"] == "10064010117"
    assert after_by_num["104"]["manual_unverified"] is True

    # Item 181: empty cell stays PENDING
    assert after_by_num["181"]["decision_type"] == SanitaryDecisionType.PENDING.value

    # Item 5 & 200 skipped -> preserved original brand and previous decision
    assert after_by_num["5"]["decision_type"] == SanitaryDecisionType.PENDING.value
    assert after_by_num["5"]["offered_brand"] == "NATHY"
    assert after_by_num["200"]["decision_type"] == SanitaryDecisionType.REGISTERED.value
    assert after_by_num["200"]["selected_registration_number"] == "80698130001"

    # Zero artificial search events created
    # pylint: disable=not-callable
    search_events_count = (
        db.execute(select(func.count(ConferenceSearchEventEntity.id))).scalar() or 0
    )
    # pylint: enable=not-callable
    assert search_events_count == 0

    # Verify item 1 decision event traceability
    hist_1 = svc.get_item_history(conf_id, after_by_num["1"]["id"])
    assert len(hist_1["decision_events"]) == 1
    ev1 = hist_1["decision_events"][0]
    assert ev1["decision_origin"] == DecisionOrigin.EXTERNAL_SPREADSHEET.value
    assert ev1["external_import_id"] == applied["import_id"]
    assert ev1["external_raw_value"] == "\xa008003400137"
    assert ev1["external_normalized_value"] == "08003400137"
    assert ev1["selected_candidate_rank"] is None

    # Idempotent re-import -> 0 applied, 4 skipped_unchanged, no duplicate events
    reapply_res = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "resultados.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": '{"brand_divergence_policy":"skip","conflict_policy":"skip"}'
        },
    )
    assert reapply_res.status_code == 200
    reapply = reapply_res.json()
    assert reapply["applied_count"] == 0
    assert reapply["skipped_unchanged"] == 4
    hist_1_after = svc.get_item_history(conf_id, after_by_num["1"]["id"])
    assert len(hist_1_after["decision_events"]) == 1

    # Explicitly apply brand divergence on item 5 while preserving offered_brand="NATHY"
    apply_brand_res = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "resultados.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": '{"brand_divergence_policy":"apply","conflict_policy":"skip"}'
        },
    )
    assert apply_brand_res.status_code == 200
    assert apply_brand_res.json()["applied_count"] == 1
    item5_after = svc.get_item(conf_id, after_by_num["5"]["id"])
    assert item5_after["selected_registration_number"] == "80698130001"
    assert item5_after["offered_brand"] == "NATHY"

    # Export Excel and verify numbers preserved as text
    export_res = client.get(f"/conferences/{conf_id}/export")
    assert export_res.status_code == 200
    wb_out = load_workbook(io.BytesIO(export_res.content))
    ws_out = wb_out["Proposta_Conferida"]
    reg_cell_1 = ws_out.cell(row=2, column=9)
    assert reg_cell_1.value == "08003400137"
    assert reg_cell_1.data_type == "s"
    assert "08003400137" in str(ws_out.cell(row=2, column=7).value)


def test_external_import_duplicate_items_and_rollback_on_failure(db: Session):
    _seed_bases(db)
    svc = ConferenceService(db)
    conf = svc.import_proposal(
        file_bytes=_proposal_bytes([[1, "Fixador", "UN", "1", "POLAR", "5.00"]]),
        filename="proposta.xlsx",
    )
    conf_id = conf["id"]
    ext_svc = ExternalImportService(db)

    # Duplicate item_number in spreadsheet -> flagged and not applied
    dup_bytes = _external_results_bytes(
        [
            [1, "Fixador", "UN", "1", "POLAR", "08003400137"],
            [1, "Fixador", "UN", "1", "POLAR", "80698130001"],
        ]
    )
    preview_dup = ext_svc.preview_external_import(
        conf_id, file_bytes=dup_bytes, filename="dup.xlsx"
    )
    assert preview_dup["summary"]["duplicate_items"] == 2
    res_dup = ext_svc.apply_external_import(
        conf_id,
        file_bytes=dup_bytes,
        filename="dup.xlsx",
        resolutions=ExternalImportResolutions(),
    )
    assert res_dup["applied_count"] == 0
    assert res_dup["skipped_duplicate"] == 2

    # Rollback on DB failure during commit
    valid_bytes = _external_results_bytes(
        [[1, "Fixador", "UN", "1", "POLAR", "08003400137"]]
    )
    with patch.object(db, "commit", side_effect=RuntimeError("Falha simulada")):
        with pytest.raises(RuntimeError, match="Falha simulada"):
            ext_svc.apply_external_import(
                conf_id,
                file_bytes=valid_bytes,
                filename="ok.xlsx",
                resolutions=ExternalImportResolutions(),
            )

    item1 = db.execute(
        select(ConferenceItemEntity).where(
            ConferenceItemEntity.conference_id == conf_id
        )
    ).scalar_one()
    assert item1.decision_type == SanitaryDecisionType.PENDING.value
    # pylint: disable=not-callable
    assert (
        db.execute(select(func.count(ConferenceDecisionEventEntity.id))).scalar() or 0
    ) == 0
    # pylint: enable=not-callable


def test_resume_batch_search_only_unsearched_preserves_decisions_and_exact_item_lookup(
    db: Session, client: TestClient
):
    _seed_bases(db)
    svc = ConferenceService(db)
    conf = svc.import_proposal(
        file_bytes=_proposal_bytes(
            [
                [1, "Fixador POLAR FIX", "UN", "1", "POLAR", "5.00"],
                [5, "Atadura crepe", "PC", "2", "ERIMAX", "3.00"],
                [54, "Item numero 54", "UN", "1", "MARCA", "4.00"],
            ]
        ),
        filename="proposta.xlsx",
    )
    conf_id = conf["id"]
    items = svc.list_items(conf_id, page_size=50)["items"]
    by_num = {it["item_number"]: it for it in items}

    # Simulate item 1 already searched and decided manually/candidate, while 5 and 54 await search
    svc.set_item_decision(
        conf_id,
        by_num["1"]["id"],
        DecisionPayload(
            decision_type=SanitaryDecisionType.NUMBER_PROVIDED.value,
            registration_number="08003400137",
            notes="Manter decisão",
        ),
    )
    search_svc = ConferenceSearchService(db)
    search_svc.start_batch_search(
        conf_id, item_ids=[by_num["1"]["id"]], run_async=False
    )

    # Resume batch search with only_unsearched=True -> searches only items 5 and 54, preserves item 1 decision
    res = client.post(
        f"/conferences/{conf_id}/search",
        json={"only_selected": True, "only_unsearched": True, "run_async": False},
    )
    assert res.status_code == 200
    assert res.json()["search_total"] == 2

    item1_after = svc.get_item(conf_id, by_num["1"]["id"])
    assert item1_after["decision_type"] == SanitaryDecisionType.NUMBER_PROVIDED.value
    assert item1_after["selected_registration_number"] == "08003400137"
    assert item1_after["notes"] == "Manter decisão"
    item5_after = svc.get_item(conf_id, by_num["5"]["id"])
    assert item5_after["search_status"] != ItemSearchStatus.AWAITING_SEARCH.value

    # Exact item_number lookup and query prioritization
    exact_res = client.get(f"/conferences/{conf_id}/items?item_number=5")
    assert exact_res.status_code == 200
    assert exact_res.json()["total"] == 1
    assert exact_res.json()["items"][0]["item_number"] == "5"

    # Searching q="5" matches both item 5 and item 54 ("Item numero 54"), but item 5 comes FIRST
    q_res = client.get(f"/conferences/{conf_id}/items?q=5")
    assert q_res.status_code == 200
    q_items = q_res.json()["items"]
    assert q_items[0]["item_number"] == "5"


def test_brand_divergence_context_and_reimport_resolution_preserves_history(
    db: Session, client: TestClient
):
    _seed_bases(db)
    svc = ConferenceService(db)
    conf = svc.import_proposal(
        file_bytes=_proposal_bytes(
            [
                [
                    5,
                    "Atadura crepe tecido natural extensivel",
                    "PC",
                    "20",
                    "NATHY",
                    "3.00",
                ],
                [
                    93,
                    "Agulha hipodermica descartavel 25x6",
                    "UN",
                    "50",
                    "MEDIX",
                    "0.20",
                ],
                [467, "Laringoscopio laminas inox", "CJ", "1", "PREMIUM", "400.00"],
            ]
        ),
        filename="divergencia.xlsx",
    )
    conf_id = conf["id"]
    ConferenceSearchService(db).start_batch_search(conf_id, run_async=False)

    ext_bytes = _external_results_bytes(
        [
            [
                5,
                "Atadura crepe tecido natural extensivel",
                "PC",
                "20",
                "ERIMAX",
                "80698130001",
            ],
            [
                93,
                "Agulha hipodermica descartavel 25x6",
                "UN",
                "50",
                "SR",
                "08003400137",
            ],
            [467, "Laringoscopio laminas inox", "CJ", "1", "MYKATOS", "80698130001"],
        ]
    )

    prev = client.post(
        f"/conferences/{conf_id}/external-import/preview",
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    assert prev["summary"]["brand_divergences"] == 3
    issue_5 = next(x for x in prev["brand_divergences"] if x["item_number"] == "5")
    assert (
        issue_5["conference_description"] == "Atadura crepe tecido natural extensivel"
    )
    assert issue_5["conference_brand"] == "NATHY"
    assert issue_5["spreadsheet_brand"] == "ERIMAX"
    assert issue_5["normalized_sanitary"] == "80698130001"
    assert issue_5["base_commercial_name"] == "ATADURA ERIMAX"
    assert issue_5["stored_as_text"] is True

    # Simulate earlier import keeping old brands
    first_apply = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"resolutions_json": '{"brand_divergence_policy":"apply"}'},
    )
    assert first_apply.status_code == 200
    assert first_apply.json()["applied_count"] == 3

    # Re-open preview: item 5 still shows brand divergence & can now be resolved explicitly
    prev2 = client.post(
        f"/conferences/{conf_id}/external-import/preview",
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    issue_5_b = next(x for x in prev2["brand_divergences"] if x["item_number"] == "5")
    assert issue_5_b["already_applied"] is True

    # Apply: item 5 updated to ERIMAX, item 93 kept consciously as MEDIX, item 467 skipped
    resolve_apply = client.post(
        f"/conferences/{conf_id}/external-import/apply",
        files={
            "file": (
                "ext.xlsx",
                ext_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": (
                '{"brand_divergence_policy":"skip",'
                '"item_actions":{"5":"update_brand_and_apply","93":"apply_keep_brand","467":"skip"}}'
            )
        },
    )
    assert resolve_apply.status_code == 200
    res_body = resolve_apply.json()
    assert res_body["applied_count"] == 2
    assert res_body["updated_brands_count"] == 1

    items_map = {
        it["item_number"]: it for it in svc.list_items(conf_id, page_size=50)["items"]
    }
    assert items_map["5"]["offered_brand"] == "ERIMAX"
    assert items_map["5"]["original_offered_brand"] == "NATHY"
    assert items_map["5"]["brand_divergence_status"] == "UPDATED_TO_SPREADSHEET"
    assert items_map["93"]["offered_brand"] == "MEDIX"
    assert items_map["93"]["brand_divergence_status"] == "KEPT_ORIGINAL_CONSCIOUSLY"
    assert items_map["467"]["offered_brand"] == "PREMIUM"

    hist_5 = svc.get_item_history(conf_id, items_map["5"]["id"])
    assert len(hist_5["decision_events"]) == 2
    assert (
        hist_5["decision_events"][-1]["external_metadata"]["previous_brand"] == "NATHY"
    )

    # Also test direct resolve-brand endpoint on item 467 without running search automatically
    prev_search_count = len(
        svc.get_item_history(conf_id, items_map["467"]["id"])["search_events"]
    )
    direct = client.post(
        f"/conferences/{conf_id}/items/{items_map['467']['id']}/resolve-brand",
        json={"action": "update_brand", "target_brand": "MYKATOS"},
    )
    assert direct.status_code == 200
    d_item = direct.json()
    assert d_item["offered_brand"] == "MYKATOS"
    assert d_item["original_offered_brand"] == "PREMIUM"
    assert d_item["brand_divergence_status"] == "UPDATED_TO_SPREADSHEET"
    assert (
        len(svc.get_item_history(conf_id, items_map["467"]["id"])["search_events"])
        == prev_search_count
    )
