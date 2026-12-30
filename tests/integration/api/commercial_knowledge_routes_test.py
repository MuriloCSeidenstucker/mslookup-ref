from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.core.models.commercial_knowledge import (
    AliasKind,
    BusinessNameType,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessIdentityEntity,
    CommercialCurationEventEntity,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_session
from src.infra.db.settings.create_tables import ensure_fts_index
from src.main import app
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
)
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.commercial_search_bridge_service import (
    CommercialSearchBridgeService,
    _get_commercial_device_map,
)


def _make_cnpj(base12: str) -> str:
    digits = "".join(ch for ch in base12 if ch.isdigit()).zfill(12)[:12]

    def calc(val: str, weights: tuple[int, ...]) -> int:
        rem = sum(int(d) * w for d, w in zip(val, weights)) % 11
        return 0 if rem < 2 else 11 - rem

    d1 = calc(digits, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    d2 = calc(digits + str(d1), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return f"{digits}{d1}{d2}"


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def test_crud_pagination_leading_zeros_and_cnpjless_identities(client, db: Session):
    cnpj_zero = _make_cnpj("010574280001")
    assert cnpj_zero.startswith("0")

    r1 = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "ALPHA HOSPITALAR LTDA",
            "cnpj": cnpj_zero,
            "country": "BRASIL",
            "evidence": "Contrato social",
        },
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["cnpj"] == cnpj_zero
    assert b1["verification_status"] == "MANUAL_VERIFIED"

    r_dup_cnpj = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "OUTRA ALPHA LTDA",
            "cnpj": cnpj_zero,
        },
    )
    assert r_dup_cnpj.status_code == 400

    r_nocnpj = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "MEDGLOBAL GMBH",
            "cnpj": None,
            "country": "ALEMANHA",
            "verification_status": "UNVERIFIED",
        },
    )
    assert r_nocnpj.status_code == 201
    assert r_nocnpj.json()["cnpj"] is None

    r_dup_nocnpj = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "MEDGLOBAL GMBH",
            "country": "ALEMANHA",
        },
    )
    assert r_dup_nocnpj.status_code == 400

    for idx in range(3):
        res = client.post(
            "/commercial-knowledge/identities",
            json={
                "reference_name": f"EMPRESA PAGINADA {idx}",
                "cnpj": _make_cnpj(f"22333444000{idx}"),
            },
        )
        assert res.status_code == 201

    p1 = client.get("/commercial-knowledge/identities?page=1&page_size=2")
    assert p1.status_code == 200
    d1 = p1.json()
    assert d1["tables_available"] is True
    assert d1["total"] == 5
    assert d1["count"] == 2

    q_cnpj = client.get(
        f"/commercial-knowledge/identities?q={cnpj_zero}&search_type=cnpj"
    )
    assert q_cnpj.status_code == 200
    assert q_cnpj.json()["total"] == 1
    assert q_cnpj.json()["items"][0]["cnpj"] == cnpj_zero

    q_unverified = client.get(
        "/commercial-knowledge/identities?pending_filter=unverified"
    )
    assert q_unverified.status_code == 200
    assert q_unverified.json()["total"] == 1
    assert q_unverified.json()["items"][0]["reference_name"] == "MEDGLOBAL GMBH"


def test_official_records_protected_and_complementable(client, db: Session):
    repo = CommercialKnowledgeRepository(db)
    now = datetime.now(timezone.utc)
    cnpj_off = _make_cnpj("334445550001")
    off_identity, _, _ = repo.reconcile_official_cnpj_identity(
        cnpj=cnpj_off,
        official_legal_name="OFICIAL ANVISA EQUIPAMENTOS LTDA",
        official_source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
        now=now,
        source_updated_at="12/01/2026 19:00:00",
    )
    db.commit()

    r_edit = client.patch(
        f"/commercial-knowledge/identities/{off_identity.id}",
        json={"reference_name": "NOME ALTERADO MANUALMENTE"},
    )
    assert r_edit.status_code == 400

    r_deact = client.post(
        f"/commercial-knowledge/identities/{off_identity.id}/deactivate",
        json={"reason": "Teste"},
    )
    assert r_deact.status_code == 400

    detail = client.get(f"/commercial-knowledge/identities/{off_identity.id}").json()
    off_name_id = detail["names"][0]["id"]
    r_name_edit = client.patch(
        f"/commercial-knowledge/names/{off_name_id}",
        json={"name": "OVERRIDE"},
    )
    assert r_name_edit.status_code == 400

    r_prev_unconfirmed = client.post(
        f"/commercial-knowledge/identities/{off_identity.id}/names",
        json={
            "name": "ANTIGA RAZAO SOCIAL",
            "name_type": "PREVIOUS_NAME",
            "evidence": "Ata junta comercial",
            "is_historical_change_confirmed": False,
        },
    )
    assert r_prev_unconfirmed.status_code == 400

    r_prev_ok = client.post(
        f"/commercial-knowledge/identities/{off_identity.id}/names",
        json={
            "name": "ANTIGA RAZAO SOCIAL",
            "name_type": "PREVIOUS_NAME",
            "evidence": "Alteracao contratual 2024",
            "is_historical_change_confirmed": True,
        },
    )
    assert r_prev_ok.status_code == 201

    r_official_forged = client.post(
        f"/commercial-knowledge/identities/{off_identity.id}/aliases",
        json={
            "alias": "OFC",
            "verification_status": "OFFICIAL_MATCH",
        },
    )
    assert r_official_forged.status_code == 400


def test_aliases_ambiguity_and_multi_company_brands(client, db: Session):
    id1 = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "EMS S/A", "cnpj": _make_cnpj("441112220001")},
    ).json()["id"]
    id2 = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "EMS SIGMA PHARMA", "cnpj": _make_cnpj("551112220001")},
    ).json()["id"]

    a1 = client.post(
        f"/commercial-knowledge/identities/{id1}/aliases",
        json={"alias": "EMS", "alias_kind": "ABBREVIATION", "evidence": "Proposta A"},
    )
    assert a1.status_code == 201
    assert a1.json()["is_shared"] is False

    a_dup = client.post(
        f"/commercial-knowledge/identities/{id1}/aliases",
        json={"alias": "ems", "alias_kind": "ABBREVIATION"},
    )
    assert a_dup.status_code == 400

    a2 = client.post(
        f"/commercial-knowledge/identities/{id2}/aliases",
        json={"alias": "EMS", "alias_kind": "ABBREVIATION", "evidence": "Proposta B"},
    )
    assert a2.status_code == 201
    assert a2.json()["is_shared"] is True
    assert len(a2.json()["shared_identities"]) == 1

    prev = client.get("/commercial-knowledge/preview?term=EMS").json()
    assert prev["resolved"] is True
    assert prev["is_ambiguous"] is True
    assert len(prev["candidates"]) == 2

    a1_id = a1.json()["alias"]["id"]
    a_corr = client.patch(
        f"/commercial-knowledge/aliases/{a1_id}",
        json={"alias": "EMS MATRIX", "verification_status": "AMBIGUOUS"},
    )
    assert a_corr.status_code == 200
    assert a_corr.json()["alias"]["alias"] == "EMS MATRIX"

    b1 = client.post(
        "/commercial-knowledge/brands/associations",
        json={
            "brand_name": "SOFTAID",
            "identity_id": id1,
            "evidence_type": "CATALOG_EVIDENCE",
            "evidence_detail": "Catalogo 2026",
        },
    )
    assert b1.status_code == 201
    b2 = client.post(
        "/commercial-knowledge/brands/associations",
        json={
            "brand_name": "SOFTAID",
            "identity_id": id2,
            "evidence_type": "CONFERENCE_CURATION",
            "evidence_detail": "Distribuidor B",
        },
    )
    assert b2.status_code == 201
    assert b2.json()["is_shared"] is True

    q_brand = client.get("/commercial-knowledge/identities?q=SOFTAID&search_type=brand")
    assert q_brand.status_code == 200
    assert q_brand.json()["total"] == 2


def test_contextualized_relationships_and_pending_resolution(client, db: Session):
    id_src = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "DETENTORA X LTDA", "cnpj": _make_cnpj("661112220001")},
    ).json()["id"]
    id_tgt = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "FABRICANTE Y GMBH", "country": "ALEMANHA"},
    ).json()["id"]

    r_legacy_manual = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": id_src,
            "target_identity_id": id_tgt,
            "relationship_type": "LEGACY_UNTYPED",
            "evidence": "Teste",
        },
    )
    assert r_legacy_manual.status_code == 400

    r_hm_no_ctx = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": id_src,
            "target_identity_id": id_tgt,
            "relationship_type": "HOLDER_MANUFACTURER",
            "evidence": "Sem registro",
        },
    )
    assert r_hm_no_ctx.status_code == 400

    r_hm_ok = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": id_src,
            "target_identity_id": id_tgt,
            "relationship_type": "HOLDER_MANUFACTURER",
            "evidence": "Consultado no portal",
            "registration_number": "80100000099",
        },
    )
    assert r_hm_ok.status_code == 201
    assert "portfolio_equivalence=false" in r_hm_ok.json()["evidence"]
    assert "registro=80100000099" in r_hm_ok.json()["evidence"]

    r_self = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": id_src,
            "target_identity_id": id_src,
            "relationship_type": "COMMERCIAL_REPRESENTATION",
            "evidence": "Autovinculo",
        },
    )
    assert r_self.status_code == 400

    repo = CommercialKnowledgeRepository(db)
    pending_rel, _ = repo.ensure_relationship(
        source_identity_id=id_src,
        target_identity_id=None,
        unresolved_target_name="FABRICANTE Y LTDA",
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="laboratories.json",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    db.commit()

    pend_list = client.get(
        "/commercial-knowledge/pending-relationships?review_filter=missing_target"
    ).json()
    assert pend_list["total"] == 1

    resolved = client.post(
        f"/commercial-knowledge/relationships/{pending_rel.id}/resolve",
        json={
            "target_identity_id": id_tgt,
            "evidence": "Confirmado em contrato de representacao",
            "reclassified_type": "COMMERCIAL_REPRESENTATION",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["target_identity_id"] == id_tgt
    assert resolved.json()["relationship_type"] == "COMMERCIAL_REPRESENTATION"
    assert resolved.json()["verification_status"] == "UNVERIFIED"
    assert resolved.json()["unresolved_target_name"] == "FABRICANTE Y LTDA"

    confirmed = client.post(
        f"/commercial-knowledge/relationships/{pending_rel.id}/review",
        json={"verification_status": "MANUAL_VERIFIED"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["verification_status"] == "MANUAL_VERIFIED"


def test_deactivation_preserves_history_excludes_resolver_and_invalidates_cache(
    client, db: Session, monkeypatch
):
    db.add(
        MedicalDeviceEntity(
            registration_number="80100000077",
            process_number="25351.000077/2026-01",
            commercial_name="CATETER BETA",
            commercial_name_normalized="cateter beta",
            technical_name="Cateteres",
            technical_name_normalized="cateteres",
            risk_class="II",
            holder_cnpj=_make_cnpj("771112220001"),
            holder_name="BETA MEDICA LTDA",
            holder_name_normalized="beta medica ltda",
            validity_raw="VIGENTE",
            is_indeterminate_validity=True,
            source_updated_at="12/01/2026 19:00:00",
        )
    )
    db.commit()

    device_map_before = _get_commercial_device_map(db)
    assert device_map_before is _get_commercial_device_map(db)

    id_beta = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "BETA COMERCIAL LTDA",
            "cnpj": _make_cnpj("771112220001"),
        },
    ).json()["id"]

    # Cache must be invalidated on commercial curation mutation
    device_map_after = _get_commercial_device_map(db)
    assert device_map_after is not device_map_before

    alias_res = client.post(
        f"/commercial-knowledge/identities/{id_beta}/aliases",
        json={"alias": "BETAMED", "alias_kind": "ABBREVIATION", "evidence": "Nota"},
    )
    alias_id = alias_res.json()["alias"]["id"]

    resolver = CommercialIdentityResolverService(db)
    assert resolver.resolve(brand_or_lab="BETAMED").resolved is True

    deact_alias = client.post(
        f"/commercial-knowledge/aliases/{alias_id}/deactivate",
        json={"reason": "Alias incorreto"},
    )
    assert deact_alias.status_code == 200
    assert deact_alias.json()["is_active"] is False

    assert resolver.resolve(brand_or_lab="BETAMED").resolved is False

    monkeypatch.setenv("MSLOOKUP_COMMERCIAL_INTEGRATION", "1")
    bridge = CommercialSearchBridgeService(db)
    ctx_after_alias = bridge.resolve_for_medical_device_search(offered_brand="BETAMED")
    assert ctx_after_alias.all_regs == set()

    deact_id = client.post(
        f"/commercial-knowledge/identities/{id_beta}/deactivate",
        json={"reason": "Empresa encerrada"},
    )
    assert deact_id.status_code == 200
    assert (
        resolver.resolve(business_identifier=_make_cnpj("771112220001")).resolved
        is False
    )

    detail_with_inactive = client.get(
        f"/commercial-knowledge/identities/{id_beta}?include_inactive=true"
    ).json()
    assert detail_with_inactive["identity"]["is_active"] is False
    assert len(detail_with_inactive["aliases"]) == 1
    assert detail_with_inactive["aliases"][0]["is_active"] is False
    events = (
        db.execute(
            select(CommercialCurationEventEntity).where(
                CommercialCurationEventEntity.identity_id == id_beta
            )
        )
        .scalars()
        .all()
    )
    actions = {e.action for e in events}
    assert "CREATE" in actions
    assert "DEACTIVATE" in actions


def test_contextual_creation_preserves_sanitary_decision_and_blocks_unresolved_divergence(
    client, db: Session
):
    conf = ConferenceEntity(
        id="conf-ctx-1",
        name="Pregão Teste Contextual",
        source_filename="prop.xlsx",
        source_system="digitagrp",
        status="IN_REVIEW",
        total_items=2,
        quoted_items=2,
        incomplete_items=0,
        search_total=2,
        search_processed=2,
        search_running=False,
    )
    item_ok = ConferenceItemEntity(
        id="item-ctx-ok",
        conference_id="conf-ctx-1",
        row_order=1,
        item_number="10",
        description="Seringa descartavel 10ml",
        offered_brand="DESCARPACK",
        extra_manufacturer="DESCARPACK IND",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status="CANDIDATES_AVAILABLE",
        candidate_count=1,
        review_status="DECISION_RECORDED",
        decision_type="NUMBER_PROVIDED",
        decision_source="CANDIDATE_SELECTION",
        selected_registration_number="80000000001",
    )
    item_div = ConferenceItemEntity(
        id="item-ctx-div",
        conference_id="conf-ctx-1",
        row_order=2,
        item_number="20",
        description="Atadura de crepe",
        offered_brand="NATHY",
        original_offered_brand="NATHY",
        brand_divergence_status="UNRESOLVED",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status="CANDIDATES_AVAILABLE",
        candidate_count=1,
        review_status="AWAITING_REVIEW",
        decision_type="PENDING",
    )
    db.add_all([conf, item_ok, item_div])
    db.commit()

    # Rollback test: invalid punctuation-only term with new_identity must not create orphan identity
    bad_ctx = client.post(
        "/commercial-knowledge/contextual",
        json={
            "conference_id": "conf-ctx-1",
            "item_id": "item-ctx-ok",
            "association_kind": "BRAND",
            "term": "---",
            "new_identity": {
                "reference_name": "ORFA NAO DEVE EXISTIR LTDA",
                "cnpj": _make_cnpj("881112220001"),
            },
            "evidence": "Teste rollback",
        },
    )
    assert bad_ctx.status_code == 400
    assert (
        db.execute(
            select(BusinessIdentityEntity).where(
                BusinessIdentityEntity.reference_name == "ORFA NAO DEVE EXISTIR LTDA"
            )
        ).scalar_one_or_none()
        is None
    )

    ok_ctx = client.post(
        "/commercial-knowledge/contextual",
        json={
            "conference_id": "conf-ctx-1",
            "item_id": "item-ctx-ok",
            "association_kind": "BRAND",
            "term": "DESCARPACK",
            "new_identity": {
                "reference_name": "DESCARPACK HOSPITALAR LTDA",
                "cnpj": _make_cnpj("010574280001"),
                "country": "BRASIL",
            },
            "evidence_type": "CONFERENCE_CURATION",
            "evidence": "Embalagem conferida no item 10",
        },
    )
    assert ok_ctx.status_code == 201
    assert ok_ctx.json()["created_identity"] is True

    db.refresh(item_ok)
    assert item_ok.decision_type == "NUMBER_PROVIDED"
    assert item_ok.review_status == "DECISION_RECORDED"
    assert item_ok.selected_registration_number == "80000000001"
    assert item_ok.search_status == "CANDIDATES_AVAILABLE"

    blocked_ctx = client.post(
        "/commercial-knowledge/contextual",
        json={
            "conference_id": "conf-ctx-1",
            "item_id": "item-ctx-div",
            "association_kind": "BRAND",
            "term": "NATHY",
            "identity_id": ok_ctx.json()["identity"]["id"],
            "evidence": "Tentativa com divergencia",
        },
    )
    assert blocked_ctx.status_code == 400
    assert "UNRESOLVED" in blocked_ctx.json()["errors"][0]["detail"]

    # Conference decisions remain unblocked
    dec_res = client.put(
        "/conferences/conf-ctx-1/items/item-ctx-div/decision",
        json={
            "decision_type": "EXEMPT",
            "normative_act": "RDC 185/2001",
            "official_verified": False,
        },
    )
    assert dec_res.status_code == 200


def test_missing_commercial_tables_and_feature_flag_independence(monkeypatch):
    monkeypatch.delenv("MSLOOKUP_COMMERCIAL_INTEGRATION", raising=False)
    iso_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    legacy_tables = [
        t
        for name, t in Base.metadata.tables.items()
        if not name.startswith(("business_", "commercial_", "brand_", "knowledge_"))
    ]
    Base.metadata.create_all(iso_engine, tables=legacy_tables)
    ensure_fts_index(iso_engine)

    def override_session():
        with Session(iso_engine, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_session] = override_session
    try:
        iso_client = TestClient(app)

        st = iso_client.get("/commercial-knowledge/status")
        assert st.status_code == 200
        assert st.json()["tables_available"] is False
        assert st.json()["commercial_integration_enabled"] is False

        lst = iso_client.get("/commercial-knowledge/identities")
        assert lst.status_code == 200
        assert lst.json()["tables_available"] is False
        assert lst.json()["items"] == []

        crt = iso_client.post(
            "/commercial-knowledge/identities",
            json={"reference_name": "SEM TABELAS LTDA"},
        )
        assert crt.status_code == 503
        assert crt.json()["errors"][0]["title"] == "CommercialKnowledgeUnavailable"

        confs = iso_client.get("/conferences/")
        assert confs.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_ems_short_token_search_relevance_and_excludes_systems(client, db: Session):
    id_ems = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "EMS S/A", "cnpj": _make_cnpj("575073780003")},
    ).json()["id"]
    client.post(
        f"/commercial-knowledge/identities/{id_ems}/aliases",
        json={"alias": "EMS", "alias_kind": "ABBREVIATION"},
    )
    client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "EMS ELECTRO MEDICAL SYSTEMS SA", "country": "SUICA"},
    )
    client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "EMS SIGMA PHARMA LTDA",
            "cnpj": _make_cnpj("009231400001"),
        },
    )
    client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "BETA SYSTEMS HOSPITALAR LTDA",
            "cnpj": _make_cnpj("113334440001"),
        },
    )
    client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "MEDSYSTEMS EQUIPAMENTOS LTDA",
            "cnpj": _make_cnpj("224445550001"),
        },
    )

    res_ems = client.get("/commercial-knowledge/identities?q=EMS").json()
    names = [item["reference_name"] for item in res_ems["items"]]
    assert res_ems["total"] == 3
    assert "BETA SYSTEMS HOSPITALAR LTDA" not in names
    assert "MEDSYSTEMS EQUIPAMENTOS LTDA" not in names
    assert names[0] == "EMS S/A"

    res_sys = client.get("/commercial-knowledge/identities?q=SYSTEMS").json()
    sys_names = [item["reference_name"] for item in res_sys["items"]]
    assert "BETA SYSTEMS HOSPITALAR LTDA" in sys_names
    assert "MEDSYSTEMS EQUIPAMENTOS LTDA" in sys_names
    assert sys_names.index("BETA SYSTEMS HOSPITALAR LTDA") < sys_names.index(
        "MEDSYSTEMS EQUIPAMENTOS LTDA"
    )


def test_relationship_model_events_multiple_links_end_vs_deactivate_and_reciprocals(
    client, db: Session
):
    gsk_id = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "GLAXOSMITHKLINE BRASIL LTDA",
            "cnpj": _make_cnpj("332477430001"),
        },
    ).json()["id"]
    nov_id = client.post(
        "/commercial-knowledge/identities",
        json={
            "reference_name": "NOVARTIS BIOCIENCIAS S.A",
            "cnpj": _make_cnpj("569945020001"),
        },
    ).json()["id"]

    # OTHER without detail fails
    r_other_bad = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": gsk_id,
            "target_identity_id": nov_id,
            "relationship_type": "OTHER",
            "evidence": "Teste",
        },
    )
    assert r_other_bad.status_code == 400

    # Multiple distinct transactions/events between the same two companies
    ev1 = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": gsk_id,
            "target_identity_id": nov_id,
            "relationship_type": "PORTFOLIO_ASSET_TRANSFER",
            "is_event": True,
            "event_date": "2015-03-02",
            "validity_status": "ENDED",
            "end_reason": "Transacao pontual de ativos concluida em 02/03/2015",
            "evidence_scope": "SPECIFIC_PRODUCTS",
            "scope_detail": "Oncologia e vacinas",
            "evidence": "Comunicado oficial 2015",
        },
    )
    assert ev1.status_code == 201
    assert ev1.json()["is_event"] is True
    assert ev1.json()["validity_status"] == "ENDED"
    assert ev1.json()["is_active"] is True

    ev2 = client.post(
        "/commercial-knowledge/relationships",
        json={
            "source_identity_id": gsk_id,
            "target_identity_id": nov_id,
            "relationship_type": "PORTFOLIO_ASSET_TRANSFER",
            "is_event": True,
            "event_date": "2018-06-01",
            "validity_status": "ACTIVE",
            "evidence_scope": "GLOBAL_GROUP",
            "scope_detail": "Aquisicao integral da joint venture",
            "evidence": "Comunicado oficial 2018",
        },
    )
    assert ev2.status_code == 201

    # End historical relationship vs deactivate incorrect record
    end_res = client.post(
        f"/commercial-knowledge/relationships/{ev2.json()['id']}/end",
        json={"end_reason": "Operacao historica encerrada"},
    )
    assert end_res.status_code == 200
    assert end_res.json()["validity_status"] == "ENDED"
    assert end_res.json()["is_active"] is True

    # Reciprocal review test on bidirectional legacy pair
    repo = CommercialKnowledgeRepository(db)
    r_ab, _ = repo.ensure_relationship(
        source_identity_id=gsk_id,
        target_identity_id=nov_id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:A->B",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    r_ba, _ = repo.ensure_relationship(
        source_identity_id=nov_id,
        target_identity_id=gsk_id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:B->A",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    db.commit()

    rev = client.post(
        f"/commercial-knowledge/relationships/{r_ab.id}/review",
        json={
            "reclassified_type": "COMMERCIAL_PARTNERSHIP",
            "verification_status": "MANUAL_VERIFIED",
            "validity_status": "ACTIVE",
            "evidence_scope": "SPECIFIC_PRODUCTS",
            "scope_detail": "Parceria especifica",
            "evidence": "Relatorio anual",
            "apply_to_reciprocal_id": r_ba.id,
        },
    )
    assert rev.status_code == 200
    assert "legacy_linked:A->B" in rev.json()["evidence"]
    assert "Relatorio anual" in rev.json()["evidence"]

    db.refresh(r_ba)
    assert r_ba.relationship_type == "COMMERCIAL_PARTNERSHIP"
    assert r_ba.verification_status == "MANUAL_VERIFIED"
    assert "legacy_linked:B->A" in (r_ba.evidence or "")
    assert "Relatorio anual" in (r_ba.evidence or "")


def test_review_filters_indicators_and_selective_transfer_dry_run_apply(
    client, db: Session
):
    from src.services.commercial_curation_transfer_service import (
        CommercialCurationTransferService,
    )

    c1 = _make_cnpj("493242210001")
    c2 = _make_cnpj("014405900001")
    id1 = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "FRESENIUS KABI BRASIL LTDA", "cnpj": c1},
    ).json()["id"]
    id2 = client.post(
        "/commercial-knowledge/identities",
        json={"reference_name": "FRESENIUS MEDICAL CARE LTDA", "cnpj": c2},
    ).json()["id"]

    repo = CommercialKnowledgeRepository(db)
    rel, _ = repo.ensure_relationship(
        source_identity_id=id1,
        target_identity_id=None,
        unresolved_target_name="FRESENIUS MEDICAL CARE LTDA",
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:laboratories.json#96",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    db.commit()

    st = client.get("/commercial-knowledge/status").json()
    assert st["summary"]["relationships_missing_target"] == 1
    assert st["summary"]["relationships_unverified"] == 1
    assert st["summary"]["relationships_unclassified"] == 1
    assert st["summary"]["relationships_unknown_validity"] == 1

    # Review identifying target while intentionally keeping LEGACY_UNTYPED and MANUAL_VERIFIED
    res_rev = client.post(
        f"/commercial-knowledge/relationships/{rel.id}/review",
        json={
            "target_identity_id": id2,
            "reclassified_type": "LEGACY_UNTYPED",
            "verification_status": "MANUAL_VERIFIED",
            "validity_status": "UNKNOWN",
            "evidence_scope": "GLOBAL_GROUP",
            "evidence": "Relacao indireta internacional",
        },
    )
    assert res_rev.status_code == 200

    st2 = client.get("/commercial-knowledge/status").json()
    assert st2["summary"]["relationships_missing_target"] == 0
    assert st2["summary"]["relationships_unclassified"] == 1
    assert st2["summary"]["relationships_unknown_validity"] == 1

    q_unclass = client.get(
        "/commercial-knowledge/pending-relationships?review_filter=unclassified"
    ).json()
    assert q_unclass["total"] == 1

    # Export from db (expire_all so test session sees TestClient commit) and apply to isolated target DB
    db.expire_all()
    export_payload = CommercialCurationTransferService(db).export_reviews()
    assert export_payload["summary"]["relationships"] == 1

    tgt_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(tgt_engine)
    with Session(tgt_engine) as tgt_db:
        tgt_repo = CommercialKnowledgeRepository(tgt_db)
        now = datetime.now(timezone.utc)
        t_id1 = tgt_repo.create_identity(
            cnpj=c1,
            reference_name="FRESENIUS KABI BRASIL LTDA",
            country="BRASIL",
            source=KnowledgeSource.ANVISA_DRUGS.value,
            status=IdentityStatus.ACTIVE.value,
            verification_status=VerificationStatus.OFFICIAL_MATCH.value,
            now=now,
        )
        tgt_repo.create_identity(
            cnpj=c2,
            reference_name="FRESENIUS MEDICAL CARE LTDA",
            country="BRASIL",
            source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
            status=IdentityStatus.ACTIVE.value,
            verification_status=VerificationStatus.OFFICIAL_MATCH.value,
            now=now,
        )
        tgt_rel, _ = tgt_repo.ensure_relationship(
            source_identity_id=t_id1.id,
            target_identity_id=None,
            unresolved_target_name="FRESENIUS MEDICAL CARE LTDA",
            relationship_type=RelationshipType.LEGACY_UNTYPED.value,
            source=KnowledgeSource.LEGACY_DICTIONARY.value,
            evidence="legacy_linked:laboratories.json#96",
            verification_status=VerificationStatus.UNVERIFIED.value,
        )
        tgt_db.commit()

        transfer = CommercialCurationTransferService(tgt_db)
        dry_rep = transfer.apply_export(export_payload, dry_run=True)
        assert dry_rep.relationships_applied == 1
        tgt_db.refresh(tgt_rel)
        assert tgt_rel.target_identity_id is None  # dry-run rolled back

        real_rep = transfer.apply_export(export_payload, dry_run=False)
        assert real_rep.relationships_applied == 1
        tgt_db.refresh(tgt_rel)
        assert tgt_rel.target_identity_id is not None
        assert tgt_rel.verification_status == "MANUAL_VERIFIED"
        assert tgt_rel.relationship_type == "LEGACY_UNTYPED"
        assert tgt_rel.evidence_scope == "GLOBAL_GROUP"


def test_link_context_consolidates_reciprocal_filters_secondary_and_classifies(
    client, db: Session
):
    repo = CommercialKnowledgeRepository(db)
    now = datetime.now(timezone.utc)
    c_neo = _make_cnpj("297858700001")
    c_brain = _make_cnpj("051610690001")
    c_hypera = _make_cnpj("029320740001")
    c_cazi = _make_cnpj("440104370001")
    c_cellera = _make_cnpj("331730970002")
    c_ems1 = _make_cnpj("575073780003")
    c_ems2 = _make_cnpj("009231400001")

    id_neo = repo.create_identity(
        cnpj=c_neo,
        reference_name="LABORATORIO NEO QUIMICA LTDA",
        country="BRASIL",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        now=now,
    )
    id_brain = repo.create_identity(
        cnpj=c_brain,
        reference_name="BRAINFARMA INDUSTRIA QUIMICA E FARMACEUTICA S.A",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    id_hypera = repo.create_identity(
        cnpj=c_hypera,
        reference_name="HYPERA S.A.",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    repo.create_identity(
        cnpj=c_cazi,
        reference_name="CAZI QUIMICA FARMACEUTICA",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    id_cellera = repo.create_identity(
        cnpj=c_cellera,
        reference_name="CELLERA FARMACEUTICA S.A.",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    id_ems1 = repo.create_identity(
        cnpj=c_ems1,
        reference_name="EMS S/A",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    id_ems2 = repo.create_identity(
        cnpj=c_ems2,
        reference_name="EMS SIGMA PHARMA LTDA",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_DRUGS.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )

    repo.ensure_alias(
        identity_id=id_neo.id,
        alias="NEO QUIMICA",
        alias_kind="LEGACY_ABBREVIATION",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    repo.ensure_alias(
        identity_id=id_cellera.id,
        alias="DELTA",
        alias_kind="LEGACY_ABBREVIATION",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    repo.ensure_alias(
        identity_id=id_ems1.id,
        alias="EMS",
        alias_kind="LEGACY_ABBREVIATION",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    repo.ensure_alias(
        identity_id=id_ems2.id,
        alias="EMS",
        alias_kind="LEGACY_ABBREVIATION",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )

    repo.ensure_relationship(
        source_identity_id=id_neo.id,
        target_identity_id=id_brain.id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:a | Evidencia 1",
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    repo.ensure_relationship(
        source_identity_id=id_brain.id,
        target_identity_id=id_neo.id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:b | Evidencia 2",
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    repo.ensure_relationship(
        source_identity_id=id_brain.id,
        target_identity_id=id_hypera.id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_linked:h | Secundario Hypera",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    db.commit()

    r_brain = client.get(
        "/commercial-knowledge/link-context",
        params={"term": "NEO QUIMICA", "holder_cnpj": c_brain},
    )
    assert r_brain.status_code == 200
    d_brain = r_brain.json()
    assert d_brain["matched"] is True
    assert d_brain["match_classification"] == "CONFIRMED_LINK"
    assert d_brain["term_is_ambiguous"] is False
    assert len(d_brain["consolidated_relationships"]) == 1
    cr = d_brain["consolidated_relationships"][0]
    assert cr["is_bidirectional"] is True
    assert cr["direction_count"] == 2
    assert len(cr["evidences"]) == 2
    assert all(
        "HYPERA" not in r.get("target_identity_name", "")
        and "HYPERA" not in r.get("source_identity_name", "")
        for r in d_brain["relationships"]
    )

    r_delta = client.get(
        "/commercial-knowledge/link-context",
        params={"term": "DELTA", "holder_cnpj": c_cellera},
    )
    assert r_delta.status_code == 200
    d_delta = r_delta.json()
    assert d_delta["matched"] is True
    assert d_delta["match_classification"] == "UNVERIFIED_LINK"
    assert len(d_delta["links"]) == 1
    assert d_delta["consolidated_relationships"] == []

    r_cazi = client.get(
        "/commercial-knowledge/link-context",
        params={"term": "NEO QUIMICA", "holder_cnpj": c_cazi},
    )
    assert r_cazi.status_code == 200
    d_cazi = r_cazi.json()
    assert d_cazi["matched"] is False
    assert d_cazi["match_classification"] == "TEXT_HYPOTHESIS_ONLY"
    assert d_cazi["links"] == []
    assert d_cazi["consolidated_relationships"] == []

    r_ems = client.get(
        "/commercial-knowledge/link-context",
        params={"term": "EMS", "holder_cnpj": c_ems1},
    )
    assert r_ems.status_code == 200
    d_ems = r_ems.json()
    assert d_ems["match_classification"] == "AMBIGUOUS_IDENTITY"
    assert d_ems["term_is_ambiguous"] is True
    assert d_ems["term_identity_count"] == 2
