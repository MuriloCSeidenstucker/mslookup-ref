import uuid
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.core.models.conferences import (
    ConferenceStatus,
    DecisionSource,
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.core.models.operational_memory import (
    AssociationOrigin,
    OfficialPresenceStatus,
    OperationalReviewStatus,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.infra.db.entities.operational_memory_entity import (
    ensure_operational_memory_tables,
)
from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_session
from src.infra.db.settings.create_tables import ensure_fts_index
from src.main import app
from src.services.operational_memory_recovery_service import (
    OperationalMemoryRecoveryService,
)
from src.services.operational_memory_service import OperationalMemoryService


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _seed_device(
    db: Session, reg: str, name: str, source_updated_at: str = "12/01/2026 19:00:00"
):
    if db.get(IngestionMetadataEntity, "medical_devices") is None:
        db.add(
            IngestionMetadataEntity(
                dataset_key="medical_devices",
                source_url="https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
                source_updated_at=source_updated_at,
                row_count=1,
                distinct_registrations=1,
            )
        )
    db.add(
        MedicalDeviceEntity(
            registration_number=reg,
            process_number=f"25351{reg[:8]}",
            technical_name="Dispositivo Teste",
            technical_name_normalized="dispositivo teste",
            risk_class="II",
            commercial_name=name,
            commercial_name_normalized=name.lower(),
            holder_cnpj="11222333000181",
            holder_name="EMPRESA DETENTORA TESTE LTDA",
            holder_name_normalized="empresa detentora teste ltda",
            validity_raw="VIGENTE",
            is_indeterminate_validity=False,
            source_updated_at=source_updated_at,
        )
    )
    db.commit()


def _seed_conference_with_item(
    db: Session,
    *,
    conf_id: str,
    conf_name: str,
    item_id: str,
    item_number: str = "1",
    description: str,
    brand: str | None,
    candidate_reg: str | None = None,
    brand_divergence_status: str | None = None,
):
    db.add(
        ConferenceEntity(
            id=conf_id,
            name=conf_name,
            source_filename="teste.xlsx",
            source_system="digitagrp",
            status=ConferenceStatus.IN_REVIEW.value,
            total_items=1,
        )
    )
    db.flush()
    db.add(
        ConferenceItemEntity(
            id=item_id,
            conference_id=conf_id,
            row_order=1,
            item_number=item_number,
            description=description,
            offered_brand=brand,
            brand_divergence_status=brand_divergence_status,
            is_quoted=True,
            selected_for_search=True,
            search_status=(
                ItemSearchStatus.CANDIDATES_AVAILABLE.value
                if candidate_reg
                else ItemSearchStatus.NOT_FOUND.value
            ),
            candidate_count=1 if candidate_reg else 0,
            review_status=ItemReviewStatus.AWAITING_REVIEW.value,
            decision_type=SanitaryDecisionType.PENDING.value,
        )
    )
    db.flush()
    if candidate_reg:
        cand_id = f"cand-{item_id}"
        db.add(
            ConferenceItemCandidateEntity(
                id=cand_id,
                item_id=item_id,
                rank_order=1,
                registration_number=candidate_reg,
                process_number="25351000001",
                commercial_name="PRODUTO CANDIDATO",
                technical_name="Dispositivo",
                risk_class="II",
                holder_cnpj="11222333000181",
                holder_name="EMPRESA DETENTORA TESTE LTDA",
                manufacturers_json="[]",
                models_json="[]",
                validity_raw="VIGENTE",
                is_indeterminate_validity=False,
                source_updated_at="12/01/2026 19:00:00",
                match_evidences_json="[]",
                official_portal_url="https://consultas.anvisa.gov.br/#/saude/",
            )
        )
    db.commit()


def test_status_and_graceful_degradation_without_tables(monkeypatch):
    monkeypatch.setenv("MSLOOKUP_COMMERCIAL_INTEGRATION", "0")
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(
        bind=engine,
        tables=[
            ConferenceEntity.__table__,
            ConferenceItemEntity.__table__,
            ConferenceItemCandidateEntity.__table__,
            ConferenceSearchEventEntity.__table__,
            ConferenceDecisionEventEntity.__table__,
            MedicalDeviceEntity.__table__,
            IngestionMetadataEntity.__table__,
        ],
    )
    ensure_fts_index(engine)

    with Session(engine, expire_on_commit=False) as isolated_db:
        _seed_device(isolated_db, "80012340001", "SERINGA ISOLADA")
        _seed_conference_with_item(
            isolated_db,
            conf_id="conf-no-mem",
            conf_name="Conferência Sem Tabela Memória",
            item_id="item-no-mem",
            description="Seringa descartavel 10ml sem agulha",
            brand="BD",
            candidate_reg="80012340001",
        )

        def _override_session():
            yield isolated_db

        app.dependency_overrides[get_session] = _override_session
        try:
            with TestClient(app) as tc:
                st = tc.get("/operational-memory/status")
                assert st.status_code == 200
                assert st.json()["tables_available"] is False

                lst = tc.get("/operational-memory/products")
                assert lst.status_code == 200
                assert lst.json()["tables_available"] is False
                assert lst.json()["items"] == []

                refs = tc.get(
                    "/operational-memory/conferences/conf-no-mem/items/item-no-mem/references"
                )
                assert refs.status_code == 200
                assert refs.json()["tables_available"] is False

                reval = tc.post("/operational-memory/revaluate", json={})
                assert reval.status_code == 503
                assert (
                    reval.json()["errors"][0]["title"] == "OperationalMemoryUnavailable"
                )

                dec = tc.put(
                    "/conferences/conf-no-mem/items/item-no-mem/decision",
                    json={
                        "decision_type": "REGISTERED",
                        "candidate_id": "cand-item-no-mem",
                        "official_verified": False,
                    },
                )
                assert dec.status_code == 200
                assert dec.json()["selected_registration_number"] == "80012340001"
                assert (
                    dec.json()["operational_memory_capture"]["tables_available"]
                    is False
                )
        finally:
            app.dependency_overrides.clear()


def test_automatic_capture_idempotency_origin_correction_and_failure_isolation(
    client, db: Session, monkeypatch
):
    monkeypatch.setenv("MSLOOKUP_COMMERCIAL_INTEGRATION", "0")
    ensure_operational_memory_tables(db.get_bind())
    _seed_device(db, "80010000001", "SERINGA 10ML BD")
    _seed_device(db, "80020000002", "SERINGA 10ML BD ALT")
    _seed_conference_with_item(
        db,
        conf_id="conf-cap-1",
        conf_name="Conferência A",
        item_id="item-a1",
        item_number="1",
        description="Seringa descartavel 10ml sem agulha",
        brand="BD",
        candidate_reg="80010000001",
    )
    _seed_conference_with_item(
        db,
        conf_id="conf-cap-2",
        conf_name="Conferência B",
        item_id="item-b1",
        item_number="7",
        description="Seringa descartavel 10ml sem agulha",
        brand="BD",
        candidate_reg="80010000001",
    )

    r_dec1 = client.put(
        "/conferences/conf-cap-1/items/item-a1/decision",
        json={
            "decision_type": "REGISTERED",
            "candidate_id": "cand-item-a1",
            "official_verified": False,
        },
    )
    assert r_dec1.status_code == 200
    cap1 = r_dec1.json()["operational_memory_capture"]
    assert cap1["captured"] is True
    assert cap1["review_status"] == OperationalReviewStatus.UNREVIEWED_REFERENCE

    r_dec2 = client.put(
        "/conferences/conf-cap-2/items/item-b1/decision",
        json={
            "decision_type": "REGISTERED",
            "candidate_id": "cand-item-b1",
            "official_verified": False,
            "confirm_in_operational_memory": True,
            "operational_memory_evidence": "Confirmado na conferência B",
        },
    )
    assert r_dec2.status_code == 200
    cap2 = r_dec2.json()["operational_memory_capture"]
    assert cap2["review_status"] == OperationalReviewStatus.OPERATIONAL_CONFIRMED
    assert cap2["product_id"] == cap1["product_id"]

    # Correção da decisão do item-a1 para outro registro: deve corrigir só a associação do item-a1,
    # mantendo intacta e ativa a associação confirmada do item-b1 que compartilhava 80010000001.
    r_corr = client.put(
        "/conferences/conf-cap-1/items/item-a1/decision",
        json={
            "decision_type": "REGISTERED",
            "registration_number": "80020000002",
            "official_verified": False,
        },
    )
    assert r_corr.status_code == 200

    detail = client.get(f"/operational-memory/products/{cap1['product_id']}").json()
    active_assocs = [a for a in detail["associations"] if a["is_active"]]
    inactive_assocs = [a for a in detail["associations"] if not a["is_active"]]
    assert len(inactive_assocs) == 1
    assert inactive_assocs[0]["conference_item_id"] == "item-a1"
    assert inactive_assocs[0]["review_status"] == OperationalReviewStatus.CORRECTED
    active_by_item = {a["conference_item_id"]: a for a in active_assocs}
    assert active_by_item["item-b1"]["registration_number"] == "80010000001"
    assert (
        active_by_item["item-b1"]["review_status"]
        == OperationalReviewStatus.OPERATIONAL_CONFIRMED
    )
    assert active_by_item["item-a1"]["registration_number"] == "80020000002"

    # Falha transacional simulada na captura: decisão sanitária deve permanecer salva sem corrupção.
    def _failing_capture(*_args, **_kwargs):
        raise RuntimeError("Erro simulado na memória operacional")

    monkeypatch.setattr(
        OperationalMemoryService, "capture_conference_decision", _failing_capture
    )
    r_fail_safe = client.put(
        "/conferences/conf-cap-1/items/item-a1/decision",
        json={"decision_type": "EXEMPT", "normative_act": "RDC 999"},
    )
    assert r_fail_safe.status_code == 200
    assert r_fail_safe.json()["decision_type"] == "EXEMPT"
    assert r_fail_safe.json()["operational_memory_capture"]["captured"] is False


def test_references_recovery_self_exclusion_categories_conflicts_and_revaluation(
    client, db: Session
):
    ensure_operational_memory_tables(db.get_bind())
    _seed_device(
        db, "80030000001", "LUVA NITRILICA SEM PO ALPHA", "12/01/2026 19:00:00"
    )
    _seed_device(db, "80030000002", "LUVA COM PO BETA", "12/01/2026 19:00:00")

    mem = OperationalMemoryService(db)
    prod_exact, obs_exact, _ = mem.record_observation(
        description="Luva de procedimento nitrilica sem latex sem po tamanho M",
        brand="SUPERMAX",
        conference_id="conf-hist-1",
        conference_item_id="hist-item-1",
        item_number="12",
        conference_name="Conferência Histórica 2025",
    )
    assoc_confirmed, _ = mem.register_association(
        product_id=prod_exact.id,
        registration_number="80030000001",
        origin=AssociationOrigin.CONFERENCE_SELECTION.value,
        conference_id="conf-hist-1",
        conference_item_id="hist-item-1",
        source_observation_id=obs_exact.id,
        confirm=True,
        confirmed_by="auditor_1",
        evidence="Registro conferido em edital anterior",
    )

    prod_ext, obs_ext, _ = mem.record_observation(
        description="Luva de procedimento nitrilica sem latex sem po tamanho M",
        brand="SUPERMAX",
        conference_id="conf-hist-2",
        conference_item_id="hist-item-2",
        item_number="20",
        conference_name="Conferência Externa",
    )
    # Adiciona associação externa não revisada no mesmo produto + registro ausente da base local
    mem.register_association(
        product_id=prod_ext.id,
        registration_number="80999999999",
        origin=AssociationOrigin.EXTERNAL_SPREADSHEET.value,
        conference_id="conf-hist-2",
        conference_item_id="hist-item-2",
        source_observation_id=obs_ext.id,
        confirm=False,
    )

    # Produto tecnicamente incompatível ("com po") e produto com atributos ausentes
    prod_incompat, _, _ = mem.record_observation(
        description="Luva de procedimento com po tamanho M",
        brand="SUPERMAX",
        conference_id="conf-hist-3",
        conference_item_id="hist-item-3",
        item_number="3",
        conference_name="Conferência Com Pó",
    )
    mem.register_association(
        product_id=prod_incompat.id,
        registration_number="80030000002",
        origin=AssociationOrigin.MANUAL_ENTRY.value,
        conference_id="conf-hist-3",
        conference_item_id="hist-item-3",
        confirm=True,
        confirmed_by="op",
        evidence="Luva com pó",
    )

    # Produto sem especificação de tamanho/latex (atributos ausentes não equivalem a compatibilidade)
    prod_missing_traits, _, _ = mem.record_observation(
        description="Luva de procedimento descartavel",
        brand="SUPERMAX",
        conference_id="conf-hist-4",
        conference_item_id="hist-item-4",
        item_number="4",
    )
    mem.register_association(
        product_id=prod_missing_traits.id,
        registration_number="80030000001",
        origin=AssociationOrigin.MANUAL_ENTRY.value,
        conference_id="conf-hist-4",
        conference_item_id="hist-item-4",
        confirm=False,
    )

    # Conferência alvo com 1 item já decidido (para testar auto-exclusão) e 1 item com divergência UNRESOLVED
    _seed_conference_with_item(
        db,
        conf_id="conf-target",
        conf_name="Conferência Destino",
        item_id="target-item-1",
        item_number="5",
        description="Luva de procedimento nitrilica sem latex sem po tamanho M",
        brand="SUPERMAX",
    )
    client.put(
        "/conferences/conf-target/items/target-item-1/decision",
        json={
            "decision_type": "NUMBER_PROVIDED",
            "registration_number": "80030000001",
            "official_verified": False,
        },
    )

    refs_res = client.get(
        "/operational-memory/conferences/conf-target/items/target-item-1/references"
    )
    assert refs_res.status_code == 200
    body = refs_res.json()
    assert body["tables_available"] is True
    assert body["excluded_self_references_count"] == 1
    assert len(body["conflicting_references"]) == 2
    assert len(body["insufficient_or_incompatible_references"]) >= 1
    assert all(
        ref["can_direct_reuse"] is False
        for ref in body["insufficient_or_incompatible_references"]
    )
    assert any(
        ref["source_item_id"] == "hist-item-1"
        and ref["registration_number"] == "80030000001"
        for ref in body["conflicting_references"]
    )
    assert all(
        ref["source_item_id"] != "target-item-1"
        for bucket in (
            body["recommended_references"],
            body["unreviewed_references"],
            body["conflicting_references"],
            body["absent_from_official_references"],
            body["pending_revaluation_references"],
            body["insufficient_or_incompatible_references"],
        )
        for ref in bucket
    )

    # Bloqueio UNRESOLVED na conferência
    _seed_conference_with_item(
        db,
        conf_id="conf-div",
        conf_name="Conferência Divergente",
        item_id="div-item-1",
        item_number="1",
        description="Luva de procedimento nitrilica sem latex sem po tamanho M",
        brand="SUPERMAX",
        brand_divergence_status="UNRESOLVED",
    )
    div_refs = client.get(
        "/operational-memory/conferences/conf-div/items/div-item-1/references"
    ).json()
    assert div_refs["blocked_by_brand_divergence"] is True
    assert all(
        r["can_direct_reuse"] is False
        for r in (
            div_refs["recommended_references"]
            + div_refs["conflicting_references"]
            + div_refs["unreviewed_references"]
        )
    )

    # Simula mudança nas bases oficiais (remoção do registro confirmado -> reavaliação sinaliza PENDING_REVALUATION)
    db.delete(
        db.query(MedicalDeviceEntity).filter_by(registration_number="80030000001").one()
    )
    db.commit()

    reval = client.post("/operational-memory/revaluate", json={"actor": "reval_op"})
    assert reval.status_code == 200
    assert reval.json()["flagged_for_revaluation"] >= 1

    detail = client.get(f"/operational-memory/products/{prod_exact.id}").json()
    target_assoc = next(
        a for a in detail["associations"] if a["id"] == assoc_confirmed.id
    )
    assert target_assoc["review_status"] == OperationalReviewStatus.PENDING_REVALUATION
    assert target_assoc["official_presence_status"] == OfficialPresenceStatus.ABSENT
    assert target_assoc["current_official_presence"] == OfficialPresenceStatus.ABSENT
    assert target_assoc["official_snapshot"] is not None

    # Listagem paginada filtrando pendentes de reavaliação e correção via API
    filtered = client.get(
        "/operational-memory/products?filter_mode=pending_revaluation&q=80030000001"
    ).json()
    assert filtered["total"] >= 1

    corr_api = client.post(
        f"/operational-memory/associations/{assoc_confirmed.id}/correct",
        json={
            "new_registration_number": "80030000002",
            "reason": "Atualizado após revisão",
            "confirm_new": True,
        },
    )
    assert corr_api.status_code == 200
    assert corr_api.json()["superseded_association"]["review_status"] == "CORRECTED"
    assert (
        corr_api.json()["new_association"]["review_status"] == "OPERATIONAL_CONFIRMED"
    )


def _make_external_xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Conferencia"
    ws.append(["Item", "Descrição", "Unidade", "Qtd", "Marca", "Registro Anvisa"])
    for idx, row in enumerate(rows, start=2):
        ws.append(row)
        ws.cell(row=idx, column=6).data_type = "s"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_external_import_capture_reimport_failure_and_reconciliation(
    client, db: Session, monkeypatch
):
    ensure_operational_memory_tables(db.get_bind())
    _seed_device(db, "80010000001", "SERINGA ZERO ESQUERDA")
    _seed_device(db, "80010000002", "SERINGA CORRIGIDA EXTERNA")

    db.add(
        ConferenceEntity(
            id="conf-ext-mem",
            name="Conferência Importação Externa",
            source_filename="ext.xlsx",
            source_system="digitagrp",
            status=ConferenceStatus.IN_REVIEW.value,
            total_items=3,
        )
    )
    db.flush()
    db.add_all(
        [
            ConferenceItemEntity(
                id="ext-i1",
                conference_id="conf-ext-mem",
                row_order=1,
                item_number="1",
                description="Seringa descartavel 10ml sem agulha",
                offered_brand="DESCARPACK",
                is_quoted=True,
                selected_for_search=True,
                search_status=ItemSearchStatus.NOT_FOUND.value,
                review_status=ItemReviewStatus.AWAITING_REVIEW.value,
                decision_type=SanitaryDecisionType.PENDING.value,
            ),
            ConferenceItemEntity(
                id="ext-i2",
                conference_id="conf-ext-mem",
                row_order=2,
                item_number="2",
                description="Abaixador de lingua madeira",
                offered_brand="THEOTO",
                is_quoted=True,
                selected_for_search=True,
                search_status=ItemSearchStatus.NOT_FOUND.value,
                review_status=ItemReviewStatus.AWAITING_REVIEW.value,
                decision_type=SanitaryDecisionType.PENDING.value,
            ),
            ConferenceItemEntity(
                id="ext-i3",
                conference_id="conf-ext-mem",
                row_order=3,
                item_number="3",
                description="Atadura de crepe 15cm x 1,8m",
                offered_brand="AMED",
                is_quoted=True,
                selected_for_search=True,
                search_status=ItemSearchStatus.NOT_FOUND.value,
                review_status=ItemReviewStatus.AWAITING_REVIEW.value,
                decision_type=SanitaryDecisionType.PENDING.value,
            ),
        ]
    )
    db.commit()

    xlsx_1 = _make_external_xlsx(
        [
            [
                1,
                "Seringa descartavel 10ml sem agulha",
                "UN",
                "10",
                "DESCARPACK",
                "00801000001",
            ],
            [2, "Abaixador de lingua madeira", "PCT", "5", "THEOTO", "ISENTO"],
            [
                3,
                "Atadura de crepe 15cm x 1,8m",
                "RL",
                "20",
                "OUTRA_MARCA",
                "80010000002",
            ],
        ]
    )

    prev_res = client.post(
        "/conferences/conf-ext-mem/external-import/preview",
        files={
            "file": (
                "ext1.xlsx",
                xlsx_1,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert prev_res.status_code == 200
    assert (
        client.get("/operational-memory/status").json()["summary"]["products_total"]
        == 0
    )

    app_res = client.post(
        "/conferences/conf-ext-mem/external-import/apply",
        files={
            "file": (
                "ext1.xlsx",
                xlsx_1,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "resolutions_json": '{"brand_divergence_policy": "apply_keep_brand", "description_divergence_policy": "apply", "conflict_policy": "overwrite"}'
        },
    )
    assert app_res.status_code == 200
    assert app_res.json()["applied_count"] == 3
    assert app_res.json()["operational_memory_capture"]["captured_count"] == 3

    mem = OperationalMemoryService(db)
    assocs_1 = mem.list_associations(registration_number="00801000001")
    assert len(assocs_1) == 1
    assert assocs_1[0]["origin"] == AssociationOrigin.EXTERNAL_SPREADSHEET
    assert assocs_1[0]["review_status"] == OperationalReviewStatus.UNREVIEWED_REFERENCE
    # EXEMPT (item 2) não cria associação reutilizável
    assert mem.repo.list_associations_by_conference_item("ext-i2") == []

    # Reimporta corrigindo registro do item 1 para 80010000002, mas simulando falha na captura
    xlsx_2 = _make_external_xlsx(
        [
            [
                1,
                "Seringa descartavel 10ml sem agulha",
                "UN",
                "10",
                "DESCARPACK",
                "80010000002",
            ],
        ]
    )

    def _boom(*_args, **_kwargs):
        raise RuntimeError("Falha simulada pós-commit externo")

    with monkeypatch.context() as mp:
        mp.setattr(OperationalMemoryService, "capture_conference_decision", _boom)
        app_fail = client.post(
            "/conferences/conf-ext-mem/external-import/apply",
            files={
                "file": (
                    "ext2.xlsx",
                    xlsx_2,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"resolutions_json": '{"conflict_policy": "overwrite"}'},
        )
        assert app_fail.status_code == 200
        assert app_fail.json()["applied_count"] == 1
        assert app_fail.json()["operational_memory_capture"]["failed_count"] == 1

    # Decisão na conferência já está com 80010000002, mas catálogo ainda aponta para 00801000001
    assert (
        client.get("/conferences/conf-ext-mem/items/ext-i1").json()[
            "selected_registration_number"
        ]
        == "80010000002"
    )
    assert len(mem.list_associations(registration_number="00801000001")) == 1

    # Reconciliação idempotente recupera correção sem reativar associação anterior
    rec_res = OperationalMemoryRecoveryService(db).reconcile_conference_decisions(
        "conf-ext-mem"
    )
    assert rec_res["reconciled_changes"] == 1
    assert mem.list_associations(registration_number="00801000001") == []
    assert len(mem.list_associations(registration_number="80010000002")) >= 1

    # Cancela item 1 para PENDING com falha simulada e reconcilia em seguida
    with monkeypatch.context() as mp:
        mp.setattr(OperationalMemoryService, "capture_conference_decision", _boom)
        del_res = client.delete("/conferences/conf-ext-mem/items/ext-i1/decision")
        assert del_res.status_code == 200
        assert del_res.json()["decision_type"] == "PENDING"

    rec_cancel = OperationalMemoryRecoveryService(db).reconcile_conference_decisions(
        "conf-ext-mem"
    )
    assert rec_cancel["reconciled_changes"] == 1
    assert mem.repo.list_associations_by_conference_item("ext-i1") == []
    # Reexecução totalmente idempotente e sem reativar antigas associações obsoletas
    rec_idem = OperationalMemoryRecoveryService(db).reconcile_conference_decisions(
        "conf-ext-mem"
    )
    assert rec_idem["reconciled_changes"] == 0
    assert mem.repo.list_associations_by_conference_item("ext-i1") == []
