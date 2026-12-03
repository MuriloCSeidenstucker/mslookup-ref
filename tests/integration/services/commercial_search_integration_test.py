import json
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    AliasKind,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    VerificationStatus,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.settings.base import Base
from src.infra.db.settings.create_tables import ensure_fts_index
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
)
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.commercial_search_bridge_service import (
    invalidate_commercial_device_cache,
    is_commercial_integration_enabled,
)
from src.services.conference_search_service import ConferenceSearchService


def _make_cnpj(base12: str) -> str:
    digits = "".join(ch for ch in base12 if ch.isdigit()).zfill(12)[:12]

    def calc(val: str, weights: tuple[int, ...]) -> int:
        rem = sum(int(d) * w for d, w in zip(val, weights)) % 11
        return 0 if rem < 2 else 11 - rem

    d1 = calc(digits, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    d2 = calc(digits + str(d1), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return f"{digits}{d1}{d2}"


def _rebuild_fts(db: Session) -> None:
    db.execute(
        text("INSERT INTO medical_devices_fts(medical_devices_fts) VALUES('rebuild')")
    )
    db.commit()


def test_feature_flag_default_off_and_works_without_commercial_tables(monkeypatch):
    monkeypatch.delenv("MSLOOKUP_COMMERCIAL_INTEGRATION", raising=False)
    assert is_commercial_integration_enabled() is False

    engine = create_engine("sqlite:///:memory:")
    legacy_tables = [
        t
        for name, t in Base.metadata.tables.items()
        if not name.startswith(("business_", "commercial_", "brand_", "knowledge_"))
    ]
    Base.metadata.create_all(engine, tables=legacy_tables)
    ensure_fts_index(engine)

    with Session(engine) as session:
        session.add(
            MedicalDeviceEntity(
                registration_number="80100000001",
                process_number="25351.000001/2026-01",
                commercial_name="LUVA CIRURGICA ALPHA",
                commercial_name_normalized="luva cirurgica alpha",
                technical_name="Luvas Cirurgicas",
                technical_name_normalized="luvas cirurgicas",
                risk_class="II",
                holder_cnpj=_make_cnpj("112223330001"),
                holder_name="ALPHA IMPORTADORA LTDA",
                holder_name_normalized="alpha importadora ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            )
        )
        _rebuild_fts(session)

        repo = MedicalDevicesRepository(session)
        off_res = repo.search_conference_auto(
            description="LUVA CIRURGICA ESTERIL",
            offered_brand="ALPHA",
        )
        assert off_res["commercial_resolution"]["enabled"] is False
        assert len(off_res["groups"]) == 1
        assert off_res["groups"][0].registration_number == "80100000001"

        on_no_tables = repo.search_conference_auto(
            description="LUVA CIRURGICA ESTERIL",
            offered_brand="ALPHA",
            use_commercial_integration=True,
        )
        assert on_no_tables["commercial_resolution"]["enabled"] is True
        assert on_no_tables["commercial_resolution"]["tables_available"] is False
        assert len(on_no_tables["groups"]) == 1
        assert on_no_tables["groups"][0].registration_number == "80100000001"
    engine.dispose()


def test_commercial_integration_trust_tier_and_incompatible_product_guard(
    db: Session,
):
    invalidate_commercial_device_cache(db.get_bind())
    cnpj_official = _make_cnpj("211112220001")
    cnpj_legacy = _make_cnpj("311112220001")
    cnpj_linked = _make_cnpj("411112220001")
    cnpj_incompat = _make_cnpj("511112220001")

    db.add_all(
        [
            MedicalDeviceEntity(
                registration_number="80200000001",
                process_number="25351.000101/2026-01",
                commercial_name="SERINGA DESCARTAVEL 10ML ESTERIL",
                commercial_name_normalized="seringa descartavel 10ml esteril",
                technical_name="Seringas",
                technical_name_normalized="seringas",
                risk_class="II",
                holder_cnpj=cnpj_official,
                holder_name="DISTRIBUIDORA OFICIAL BETA LTDA",
                holder_name_normalized="distribuidora oficial beta ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="80200000002",
                process_number="25351.000102/2026-01",
                commercial_name="SERINGA DESCARTAVEL 10ML ESTERIL",
                commercial_name_normalized="seringa descartavel 10ml esteril",
                technical_name="Seringas",
                technical_name_normalized="seringas",
                risk_class="II",
                holder_cnpj=cnpj_legacy,
                holder_name="COMERCIAL LEGADA GAMMA LTDA",
                holder_name_normalized="comercial legada gamma ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="80200000003",
                process_number="25351.000103/2026-01",
                commercial_name="SERINGA DESCARTAVEL 10ML ESTERIL",
                commercial_name_normalized="seringa descartavel 10ml esteril",
                technical_name="Seringas",
                technical_name_normalized="seringas",
                risk_class="II",
                holder_cnpj=cnpj_linked,
                holder_name="PARCEIRO NAO EXPANDIDO DELTA LTDA",
                holder_name_normalized="parceiro nao expandido delta ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="80200000004",
                process_number="25351.000104/2026-01",
                commercial_name="SERINGA DESCARTAVEL 10ML NAO ESTERIL",
                commercial_name_normalized="seringa descartavel 10ml nao esteril",
                technical_name="Seringas",
                technical_name_normalized="seringas",
                risk_class="II",
                holder_cnpj=cnpj_incompat,
                holder_name="CONTRADICAO TECNICA LTDA",
                holder_name_normalized="contradicao tecnica ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="80200000005",
                process_number="25351.000105/2026-01",
                commercial_name="ESTETOSCOPIO CLINICO ADULTO",
                commercial_name_normalized="estetoscopio clinico adulto",
                technical_name="Estetoscopios",
                technical_name_normalized="estetoscopios",
                risk_class="I",
                holder_cnpj=cnpj_official,
                holder_name="DISTRIBUIDORA OFICIAL BETA LTDA",
                holder_name_normalized="distribuidora oficial beta ltda",
                validity_raw="VIGENTE",
                is_indeterminate_validity=True,
                source_updated_at="03/12/2026 10:00:00",
            ),
        ]
    )
    _rebuild_fts(db)

    repo_kb = CommercialKnowledgeRepository(db)
    now = datetime.now(timezone.utc)
    id_official = repo_kb.create_identity(
        cnpj=cnpj_official,
        reference_name="DISTRIBUIDORA OFICIAL BETA LTDA",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    repo_kb.ensure_brand_with_association(
        brand_name="MARCAEXCLUSIVA",
        identity_id=id_official.id,
        evidence_type="CURATED_BRAND",
        source=KnowledgeSource.OPERATOR_CURATION.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )

    id_legacy = repo_kb.create_identity(
        cnpj=cnpj_legacy,
        reference_name="COMERCIAL LEGADA GAMMA LTDA",
        country="BRASIL",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        status=IdentityStatus.UNVERIFIED.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        now=now,
    )
    repo_kb.ensure_alias(
        identity_id=id_legacy.id,
        alias="MARCAEXCLUSIVA",
        alias_kind=AliasKind.LEGACY_ABBREVIATION.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )

    id_linked = repo_kb.create_identity(
        cnpj=cnpj_linked,
        reference_name="PARCEIRO NAO EXPANDIDO DELTA LTDA",
        country="BRASIL",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        status=IdentityStatus.UNVERIFIED.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        now=now,
    )
    repo_kb.ensure_relationship(
        source_identity_id=id_official.id,
        target_identity_id=id_linked.id,
        unresolved_target_name=None,
        relationship_type=RelationshipType.LEGACY_UNTYPED.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        evidence="legacy_unverified_link",
        verification_status=VerificationStatus.UNVERIFIED.value,
    )

    id_incompat = repo_kb.create_identity(
        cnpj=cnpj_incompat,
        reference_name="CONTRADICAO TECNICA LTDA",
        country="BRASIL",
        source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
        now=now,
    )
    repo_kb.ensure_alias(
        identity_id=id_incompat.id,
        alias="MARCAINCOMP",
        alias_kind=AliasKind.QUOTATION_NAME.value,
        source=KnowledgeSource.OPERATOR_CURATION.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    db.commit()

    med_repo = MedicalDevicesRepository(db)

    res_single_off = med_repo.search_conference_auto(
        description="SERINGA DESCARTAVEL 10ML ESTERIL",
        offered_brand="MARCAEXCLUSIVA",
        use_commercial_integration=True,
        commercial_allowed_sources={KnowledgeSource.OPERATOR_CURATION.value},
    )
    assert res_single_off["commercial_resolution"]["is_ambiguous"] is False
    resolved_cnpjs_off = {
        c["cnpj"] for c in res_single_off["commercial_resolution"]["candidates"]
    }
    assert resolved_cnpjs_off == {cnpj_official}
    by_reg_off = {g.registration_number: g for g in res_single_off["groups"]}
    assert res_single_off["groups"][0].registration_number == "80200000001"
    assert any(
        ev.startswith("comercial_oficial")
        for ev in by_reg_off["80200000001"].match_evidences
    )
    assert "80200000005" not in by_reg_off
    assert not any(
        ev.startswith("comercial_") for ev in by_reg_off["80200000003"].match_evidences
    )

    res_ambig = med_repo.search_conference_auto(
        description="SERINGA DESCARTAVEL 10ML ESTERIL",
        offered_brand="MARCAEXCLUSIVA",
        use_commercial_integration=True,
    )
    assert res_ambig["commercial_resolution"]["is_ambiguous"] is True
    resolved_cnpjs_ambig = {
        c["cnpj"] for c in res_ambig["commercial_resolution"]["candidates"]
    }
    assert resolved_cnpjs_ambig == {cnpj_official, cnpj_legacy}
    by_reg_ambig = {g.registration_number: g for g in res_ambig["groups"]}
    assert any(
        ev.startswith("comercial_ambiguo")
        for ev in by_reg_ambig["80200000001"].match_evidences
    )
    assert any(
        ev.startswith("comercial_ambiguo")
        for ev in by_reg_ambig["80200000002"].match_evidences
    )
    assert not any(
        ev.startswith("comercial_")
        for ev in by_reg_ambig["80200000003"].match_evidences
    )
    assert "80200000005" not in by_reg_ambig

    res_contra = med_repo.search_conference_auto(
        description="SERINGA DESCARTAVEL 10ML ESTERIL",
        offered_brand="MARCAINCOMP",
        use_commercial_integration=True,
    )
    contra_regs = [g.registration_number for g in res_contra["groups"]]
    assert contra_regs[0] in {"80200000001", "80200000002", "80200000003"}
    assert contra_regs.index("80200000001") < contra_regs.index("80200000004")


def test_commercial_resolution_audit_persisted_in_search_event(
    db: Session, monkeypatch
):
    invalidate_commercial_device_cache(db.get_bind())
    cnpj_teuto = _make_cnpj("171592290001")
    db.add(
        MedicalDeviceEntity(
            registration_number="80300000001",
            process_number="25351.000201/2026-01",
            commercial_name="CATETER INTRAVENOSO 20G",
            commercial_name_normalized="cateter intravenoso 20g",
            technical_name="Cateteres",
            technical_name_normalized="cateteres",
            risk_class="II",
            holder_cnpj=cnpj_teuto,
            holder_name="LABORATORIO SINTETICO TEUTO S/A",
            holder_name_normalized="laboratorio sintetico teuto s a",
            validity_raw="VIGENTE",
            is_indeterminate_validity=True,
            source_updated_at="03/12/2026 10:00:00",
        )
    )
    _rebuild_fts(db)

    repo_kb = CommercialKnowledgeRepository(db)
    ident = repo_kb.create_identity(
        cnpj=cnpj_teuto,
        reference_name="LABORATORIO SINTETICO TEUTO S/A",
        country="BRASIL",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        status=IdentityStatus.UNVERIFIED.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        now=datetime.now(timezone.utc),
    )
    repo_kb.ensure_alias(
        identity_id=ident.id,
        alias="APELIDOTEUTO",
        alias_kind=AliasKind.LEGACY_ABBREVIATION.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )

    conf = ConferenceEntity(
        id="conf-4b-test",
        name="Teste 4B Historico",
        source_filename="teste.xlsx",
        source_system="sicp",
        status="IMPORTED",
        total_items=1,
        quoted_items=1,
        incomplete_items=0,
    )
    item = ConferenceItemEntity(
        id="item-4b-1",
        conference_id="conf-4b-test",
        row_order=1,
        item_number="1",
        description="CATETER INTRAVENOSO PERIFERICO 20G",
        offered_brand="APELIDOTEUTO",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status="AWAITING_SEARCH",
        review_status="AWAITING_REVIEW",
        decision_type="PENDING",
    )
    db.add(conf)
    db.add(item)
    db.commit()

    monkeypatch.setenv("MSLOOKUP_COMMERCIAL_INTEGRATION", "1")
    ConferenceSearchService(db).start_batch_search("conf-4b-test", run_async=False)

    events = (
        db.query(ConferenceSearchEventEntity)
        .filter(ConferenceSearchEventEntity.item_id == "item-4b-1")
        .all()
    )
    assert len(events) == 1
    crit = json.loads(events[0].original_criteria_json)
    assert crit["commercial_resolution"]["enabled"] is True
    assert crit["commercial_resolution"]["resolved_count"] == 1
    assert crit["commercial_resolution"]["candidates"][0]["cnpj"] == cnpj_teuto

    results = json.loads(events[0].results_json)
    assert len(results) == 1
    assert any(
        ev.startswith("comercial_legado") for ev in results[0]["match_evidences"]
    )
