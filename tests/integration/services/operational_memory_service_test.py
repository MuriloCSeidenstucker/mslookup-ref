import uuid

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.core.errors.domain_errors import BadRequestDomainError
from src.core.models.commercial_knowledge import (
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    VerificationStatus,
)
from src.core.models.conferences import (
    ConferenceStatus,
    DecisionSource,
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.core.models.operational_memory import (
    AssociationOrigin,
    MemoryMatchClassification,
    OfficialPresenceStatus,
    OperationalCatalogSource,
    OperationalReviewStatus,
    ProductDomain,
    SanitaryCategory,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessRelationshipEntity,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.entities.operational_memory_entity import (
    ensure_operational_memory_tables,
)
from src.infra.db.settings.base import Base
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.operational_memory_recovery_service import (
    OperationalMemoryRecoveryService,
)
from src.services.operational_memory_service import OperationalMemoryService
from src.utils.operational_product_identifier import identify_product


@pytest.fixture(name="isolated_session")
def fixture_isolated_session():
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

    Base.metadata.create_all(engine)
    ensure_operational_memory_tables(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session


def _seed_official_device(
    session: Session,
    *,
    reg: str,
    commercial_name: str,
    holder_name: str = "EMPRESA DETENTORA LTDA",
    holder_cnpj: str = "11222333000181",
):
    session.add(
        MedicalDeviceEntity(
            registration_number=reg,
            process_number=f"25351{reg[:8]}",
            holder_cnpj=holder_cnpj,
            holder_name=holder_name,
            holder_name_normalized=holder_name.lower(),
            commercial_name=commercial_name,
            commercial_name_normalized=commercial_name.lower(),
            technical_name="Dispositivo Teste",
            technical_name_normalized="dispositivo teste",
            risk_class="II",
            validity_raw="VIGENTE",
            is_indeterminate_validity=False,
            source_updated_at="12/01/2026 19:00:00",
        )
    )
    session.commit()


def test_product_repetition_and_idempotent_observation(isolated_session: Session):
    svc = OperationalMemoryService(isolated_session)

    prod1, obs1, created1 = svc.record_observation(
        description="(Exclusivo ME) Seringa descartável 10ml sem agulha luer lock",
        brand="Descarpack",
        conference_id="conf-1",
        conference_item_id="item-1",
        item_number="1",
        idempotency_key="obs:conf-1:item-1",
    )
    prod2, obs2, created2 = svc.record_observation(
        description="COTA RESERVADA - Seringa descartavel 10 ml sem agulha luer lock",
        brand="DESCARPACK",
        conference_id="conf-2",
        conference_item_id="item-9",
        item_number="9",
        idempotency_key="obs:conf-2:item-9",
    )
    prod3, obs3, created3 = svc.record_observation(
        description="COTA RESERVADA - Seringa descartavel 10 ml sem agulha luer lock",
        brand="DESCARPACK",
        conference_id="conf-2",
        conference_item_id="item-9",
        item_number="9",
        idempotency_key="obs:conf-2:item-9",
    )

    assert created1 is True
    assert created2 is False
    assert created3 is False
    assert prod1.id == prod2.id == prod3.id
    assert obs1.id != obs2.id
    assert obs2.id == obs3.id
    assert len(svc.repo.list_observations_for_product(prod1.id)) == 2


def test_different_descriptions_yield_hypothesis_without_auto_merge(
    isolated_session: Session,
):
    svc = OperationalMemoryService(isolated_session)
    prod1, _, _ = svc.record_observation(
        description="Seringa descartavel 10ml sem agulha bico luer lock esteril",
        brand="BD",
    )
    prod2, _, _ = svc.record_observation(
        description="Seringa plastica de 10ml bico rosqueavel luer lock sem agulha esteril",
        brand="BD",
    )

    assert prod1.id != prod2.id
    matches = svc.find_matching_products(
        description="Seringa descartavel 10ml sem agulha bico luer lock esteril",
        brand="BD",
    )
    classifications = {m["product"]["id"]: m for m in matches}
    assert (
        classifications[prod1.id]["classification"]
        == MemoryMatchClassification.EXACT_FINGERPRINT
    )
    assert classifications[prod2.id]["is_hypothesis_only"] is True
    assert classifications[prod2.id]["classification"] in {
        MemoryMatchClassification.HYPOTHESIS_TEXTUAL_AND_TRAITS,
        MemoryMatchClassification.HYPOTHESIS_DESCRIPTION_ONLY,
    }


def test_same_description_different_brands_stay_distinct(isolated_session: Session):
    svc = OperationalMemoryService(isolated_session)
    p_bd, _, _ = svc.record_observation(
        description="Cateter intravenoso periferico 20G esteril",
        brand="BD",
    )
    p_labor, _, _ = svc.record_observation(
        description="Cateter intravenoso periferico 20G esteril",
        brand="LABOR",
    )

    assert p_bd.id != p_labor.id
    matches = svc.find_matching_products(
        description="Cateter intravenoso periferico 20G esteril",
        brand="BD",
    )
    by_id = {m["product"]["id"]: m for m in matches}
    assert (
        by_id[p_labor.id]["classification"] == MemoryMatchClassification.BRAND_CONFLICT
    )
    dups = svc.detect_duplicates_and_conflicts()
    assert len(dups["brand_variant_groups"]) == 1


@pytest.mark.parametrize(
    ("desc_a", "desc_b", "expected_conflict_prefix"),
    [
        (
            "Sonda uretral em PVC 12Fr esteril",
            "Sonda uretral em silicone 12Fr esteril",
            "material:",
        ),
        (
            "Solucao cloreto de sodio 0,9% frasco 100ml",
            "Solucao cloreto de sodio 10% frasco 100ml",
            "concentration:",
        ),
        (
            "Dipirona sodica 500mg comprimido",
            "Dipirona sodica 750mg comprimido",
            "spec[mg]:",
        ),
        (
            "Seringa descartavel 10ml sem agulha",
            "Seringa descartavel 20ml sem agulha",
            "spec[ml]:",
        ),
        (
            "Atadura de crepe 15cm x 1,8m",
            "Atadura de crepe 10cm x 1,8m",
            "spec[cm]:",
        ),
        (
            "Compressa de gaze esteril 13 fios",
            "Compressa de gaze nao esteril 13 fios",
            "sterility:",
        ),
        (
            "Luva de procedimento em latex tamanho M",
            "Luva de procedimento sem latex nitrilica tamanho M",
            "latex:",
        ),
        (
            "Luva cirurgica com po numero 7,5",
            "Luva cirurgica sem po numero 7,5",
            "powder:",
        ),
    ],
)
def test_relevant_technical_differences_are_preserved_and_never_merged(
    isolated_session: Session,
    desc_a: str,
    desc_b: str,
    expected_conflict_prefix: str,
):
    svc = OperationalMemoryService(isolated_session)
    prod_a, _, _ = svc.record_observation(description=desc_a, brand="MARCA_X")
    prod_b, _, _ = svc.record_observation(description=desc_b, brand="MARCA_X")

    assert prod_a.id != prod_b.id
    assert prod_a.identity_key != prod_b.identity_key
    assert prod_a.technical_fingerprint != prod_b.technical_fingerprint

    matches = svc.find_matching_products(description=desc_a, brand="MARCA_X")
    match_b = next(m for m in matches if m["product"]["id"] == prod_b.id)
    assert match_b["classification"] == MemoryMatchClassification.TECHNICAL_CONFLICT
    assert any(
        c.startswith(expected_conflict_prefix) for c in match_b["technical_conflicts"]
    )


def test_multiple_contradictory_associations_and_leading_zeros(
    isolated_session: Session,
):
    _seed_official_device(
        isolated_session,
        reg="008012345",
        commercial_name="SERINGA EXEMPLO ZERO ESQUERDA",
    )
    svc = OperationalMemoryService(isolated_session)
    prod, _, _ = svc.record_observation(
        description="Seringa descartavel 5ml sem agulha",
        brand="MARCA_Z",
        domain=ProductDomain.MEDICAL_DEVICE,
    )

    assoc1, created1 = svc.register_association(
        product_id=prod.id,
        registration_number="008012345",
        sanitary_category=SanitaryCategory.NUMBER_PROVIDED,
        origin=AssociationOrigin.CONFERENCE_SELECTION,
    )
    assoc2, created2 = svc.register_association(
        product_id=prod.id,
        registration_number="009998887",
        sanitary_category=SanitaryCategory.NUMBER_PROVIDED,
        origin=AssociationOrigin.MANUAL_ENTRY,
        evidence="Registro alternativo observado em edital posterior",
    )
    _, created_dup = svc.register_association(
        product_id=prod.id,
        registration_number="008012345",
        sanitary_category=SanitaryCategory.NUMBER_PROVIDED,
        origin=AssociationOrigin.CONFERENCE_SELECTION,
    )

    assert created1 is True
    assert created2 is True
    assert created_dup is False
    assert assoc1.registration_number == "008012345"
    assert assoc1.official_presence_status == OfficialPresenceStatus.PRESENT_SINGLE
    assert assoc1.review_status == OperationalReviewStatus.UNREVIEWED_REFERENCE
    assert assoc2.registration_number == "009998887"
    assert assoc2.official_presence_status == OfficialPresenceStatus.ABSENT

    listed = svc.list_associations(product_id=prod.id)
    assert [item["registration_number"] for item in listed] == [
        "008012345",
        "009998887",
    ]
    dups = svc.detect_duplicates_and_conflicts()
    assert len(dups["product_association_conflicts"]) == 1
    assert dups["product_association_conflicts"][0][
        "distinct_registration_numbers"
    ] == [
        "008012345",
        "009998887",
    ]


def test_imported_vs_confirmed_associations_and_commercial_guardrails(
    isolated_session: Session,
):
    id_a = str(uuid.uuid4())
    id_b = str(uuid.uuid4())
    isolated_session.add_all(
        [
            BusinessIdentityEntity(
                id=id_a,
                cnpj="11222333000181",
                reference_name="DETENTORA UNIFICADA LTDA",
                reference_name_normalized="detentora unificada ltda",
                source=KnowledgeSource.ANVISA_MEDICAL_DEVICES,
                status=IdentityStatus.ACTIVE,
                verification_status=VerificationStatus.OFFICIAL_MATCH,
            ),
            BusinessIdentityEntity(
                id=id_b,
                cnpj="44555666000199",
                reference_name="FABRICANTE REPRESENTADO SA",
                reference_name_normalized="fabricante representado sa",
                source=KnowledgeSource.OPERATOR_CURATION,
                status=IdentityStatus.ACTIVE,
                verification_status=VerificationStatus.MANUAL_VERIFIED,
            ),
        ]
    )
    isolated_session.flush()
    isolated_session.add_all(
        [
            BusinessAliasEntity(
                id=str(uuid.uuid4()),
                identity_id=id_a,
                alias="MARCA_ALPHA",
                alias_normalized="marca alpha",
                alias_compact="marcaalpha",
                alias_kind="ABBREVIATION",
                source=KnowledgeSource.OPERATOR_CURATION,
                verification_status=VerificationStatus.MANUAL_VERIFIED,
            ),
            BusinessRelationshipEntity(
                id=str(uuid.uuid4()),
                source_identity_id=id_a,
                target_identity_id=id_b,
                relationship_type=RelationshipType.COMMERCIAL_REPRESENTATION,
                source=KnowledgeSource.OPERATOR_CURATION,
                verification_status=VerificationStatus.MANUAL_VERIFIED,
            ),
        ]
    )
    isolated_session.commit()

    svc = OperationalMemoryService(isolated_session)
    prod_alpha, _, _ = svc.record_observation(
        description="Luva cirurgica esteril 7,5",
        brand="MARCA_ALPHA",
    )
    prod_other, _, _ = svc.record_observation(
        description="Luva cirurgica esteril 7,5",
        brand="DETENTORA UNIFICADA LTDA",
    )
    assert prod_alpha.commercial_identity_id == id_a
    assert prod_alpha.id != prod_other.id

    with pytest.raises(BadRequestDomainError):
        svc.register_association(
            product_id=prod_alpha.id,
            registration_number="80123450001",
            origin=AssociationOrigin.EXTERNAL_SPREADSHEET,
            confirm=True,
        )

    with pytest.raises(BadRequestDomainError):
        svc.register_association(
            product_id=prod_alpha.id,
            registration_number="80123450001",
            origin=AssociationOrigin.CONFERENCE_SELECTION,
            brand_divergence_status="UNRESOLVED",
            confirm=True,
        )

    unresolved_assoc, _ = svc.register_association(
        product_id=prod_alpha.id,
        registration_number="80123450001",
        origin=AssociationOrigin.CONFERENCE_SELECTION,
        brand_divergence_status="UNRESOLVED",
        confirm=False,
    )
    with pytest.raises(BadRequestDomainError):
        svc.confirm_association(
            association_id=unresolved_assoc.id,
            evidence="Tentativa com divergência não resolvida",
            actor="operador_1",
        )

    clean_assoc, _ = svc.register_association(
        product_id=prod_alpha.id,
        registration_number="80123450002",
        origin=AssociationOrigin.EXTERNAL_SPREADSHEET,
        confirm=False,
    )
    assert clean_assoc.review_status == OperationalReviewStatus.UNREVIEWED_REFERENCE
    confirmed = svc.confirm_association(
        association_id=clean_assoc.id,
        evidence="Conferido no portal ANVISA e rótulo físico",
        actor="operador_1",
    )
    assert confirmed.review_status == OperationalReviewStatus.OPERATIONAL_CONFIRMED
    assert confirmed.confirmed_by == "operador_1"


def test_non_destructive_correction_deactivation_history_and_revaluation(
    isolated_session: Session,
):
    _seed_official_device(
        isolated_session,
        reg="80011122001",
        commercial_name="GAZE ESTERIL ALPHA",
    )
    svc = OperationalMemoryService(isolated_session)
    prod, _, _ = svc.record_observation(
        description="Compressa de gaze esteril 13 fios",
        brand="CREMER",
        domain=ProductDomain.MEDICAL_DEVICE,
    )
    assoc, _ = svc.register_association(
        product_id=prod.id,
        registration_number="80011122001",
        origin=AssociationOrigin.CONFERENCE_SELECTION,
        confirm=True,
        confirmed_by="operador_1",
        evidence="Selecionado na conferência",
    )

    old_assoc, new_assoc = svc.correct_association(
        association_id=assoc.id,
        new_registration_number="80011122099",
        reason="Registro anterior pertencia a outra embalagem",
        actor="operador_2",
    )
    assert old_assoc.is_active is False
    assert old_assoc.review_status == OperationalReviewStatus.CORRECTED
    assert new_assoc.supersedes_association_id == old_assoc.id
    assert new_assoc.is_active is True
    assert new_assoc.review_status == OperationalReviewStatus.UNREVIEWED_REFERENCE

    confirmed_new = svc.confirm_association(
        association_id=new_assoc.id,
        evidence="Validado após atualização cadastral",
        actor="operador_2",
    )
    _seed_official_device(
        isolated_session,
        reg="80011122099",
        commercial_name="GAZE ESTERIL CORRIGIDA",
    )
    reval_1 = svc.revaluate_against_official_bases(product_id=prod.id)
    assert reval_1["checked_count"] == 1
    isolated_session.refresh(confirmed_new)
    assert (
        confirmed_new.official_presence_status == OfficialPresenceStatus.PRESENT_SINGLE
    )

    device_row = (
        isolated_session.query(MedicalDeviceEntity)
        .filter_by(registration_number="80011122099")
        .one()
    )
    isolated_session.delete(device_row)
    isolated_session.commit()

    reval_2 = svc.revaluate_against_official_bases(product_id=prod.id)
    assert reval_2["flagged_for_revaluation"] == 1
    isolated_session.refresh(confirmed_new)
    assert confirmed_new.review_status == OperationalReviewStatus.PENDING_REVALUATION
    assert confirmed_new.is_active is True

    deactivated = svc.deactivate_association(
        association_id=confirmed_new.id,
        reason="Produto descontinuado",
        actor="operador_2",
    )
    assert deactivated.is_active is False
    assert deactivated.review_status == OperationalReviewStatus.DEACTIVATED

    all_assocs = svc.list_associations(product_id=prod.id, include_inactive=True)
    assert len(all_assocs) == 2
    history = svc.get_history(product_id=prod.id)
    actions = [ev["action"] for ev in history]
    assert "CORRECT_ASSOCIATION" in actions
    assert "MARK_PENDING_REVALUATION" in actions
    assert "DEACTIVATE_ASSOCIATION" in actions


def test_rollback_preservation_and_search_engine_independence(
    isolated_session: Session, monkeypatch
):
    svc = OperationalMemoryService(isolated_session)
    with pytest.raises(RuntimeError):
        original_record_event = svc._record_event

        def _boom(*args, **kwargs):
            original_record_event(*args, **kwargs)
            raise RuntimeError("Falha simulada durante persistência")

        monkeypatch.setattr(svc, "_record_event", _boom)
        svc.record_observation(
            description="Cateter vesical de demora 14Fr silicone",
            brand="FOYOMED",
        )

    assert svc.repo.list_products(include_inactive=True) == []

    monkeypatch.undo()
    _seed_official_device(
        isolated_session,
        reg="80055511001",
        commercial_name="CATETER FOYOMED SILICONE",
    )
    isolated_session.add(
        ConferenceEntity(
            id="conf-hist",
            name="Conferência Histórica",
            source_filename="arquivo.xlsx",
            source_system="digitagrp",
            status=ConferenceStatus.COMPLETED,
            total_items=1,
        )
    )
    isolated_session.add(
        ConferenceItemEntity(
            id="item-hist-1",
            conference_id="conf-hist",
            row_order=1,
            item_number="1",
            description="Cateter vesical de demora 14Fr silicone",
            offered_brand="FOYOMED",
            search_status=ItemSearchStatus.CANDIDATES_AVAILABLE,
            review_status=ItemReviewStatus.DECISION_RECORDED,
            decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
            decision_source=DecisionSource.CANDIDATE_SELECTION,
            selected_registration_number="80055511001",
        )
    )
    isolated_session.commit()

    prod, obs, _ = svc.record_observation(
        description="Cateter vesical de demora 14Fr silicone",
        brand="FOYOMED",
        conference_id="conf-hist",
        conference_item_id="item-hist-1",
        item_number="1",
        source=OperationalCatalogSource.CONFERENCE_HISTORY,
    )
    assoc, _ = svc.register_association(
        product_id=prod.id,
        registration_number="80055511001",
        origin=AssociationOrigin.CONFERENCE_SELECTION,
        conference_id="conf-hist",
        conference_item_id="item-hist-1",
        source_observation_id=obs.id,
    )

    isolated_session.delete(isolated_session.get(ConferenceEntity, "conf-hist"))
    isolated_session.commit()
    assert svc.repo.get_product_by_id(prod.id) is not None
    assert svc.repo.get_association_by_id(assoc.id) is not None

    devices_repo = MedicalDevicesRepository(isolated_session)
    search_res = devices_repo.search_conference_auto(
        description="Cateter vesical silicone",
        offered_brand="FOYOMED",
    )
    assert search_res["total_found"] >= 0


def test_conference_recovery_preview_conflicts_exempt_and_idempotency(
    isolated_session: Session,
):
    _seed_official_device(
        isolated_session,
        reg="80010000001",
        commercial_name="SERINGA 10ML DESCARPACK",
    )
    isolated_session.add(
        DrugEntity(
            product_name="DIPIRONA SODICA",
            product_name_normalized="dipirona sodica",
            active_ingredient="DIPIRONA",
            active_ingredient_normalized="dipirona",
            regulatory_category="SIMILAR",
            regulatory_category_normalized="similar",
            registration_holder="11222333000181 - MEDLEY FARMACEUTICA",
            registration_holder_normalized="11222333000181 - medley farmaceutica",
            registration_number="101810001",
            registration_status="Válido",
            is_registration_valid=True,
        )
    )
    isolated_session.add(
        ConferenceEntity(
            id="conf-rec",
            name="Conferência Sintética",
            source_filename="sint.xlsx",
            source_system="digitagrp",
            status=ConferenceStatus.IN_REVIEW,
            total_items=6,
        )
    )
    isolated_session.add_all(
        [
            ConferenceItemEntity(
                id="i1",
                conference_id="conf-rec",
                row_order=1,
                item_number="1",
                description="Seringa descartavel 10ml sem agulha",
                offered_brand="DESCARPACK",
                search_status=ItemSearchStatus.CANDIDATES_AVAILABLE,
                review_status=ItemReviewStatus.DECISION_RECORDED,
                decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
                decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
                selected_registration_number="80010000001",
            ),
            ConferenceItemEntity(
                id="i2",
                conference_id="conf-rec",
                row_order=2,
                item_number="2",
                description="Seringa descartavel 10ml sem agulha",
                offered_brand="DESCARPACK",
                search_status=ItemSearchStatus.CANDIDATES_AVAILABLE,
                review_status=ItemReviewStatus.DECISION_RECORDED,
                decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
                decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
                selected_registration_number="80019999999",
            ),
            ConferenceItemEntity(
                id="i3",
                conference_id="conf-rec",
                row_order=3,
                item_number="3",
                description="Abaixador de lingua em madeira",
                offered_brand="THEOTO",
                search_status=ItemSearchStatus.NOT_FOUND,
                review_status=ItemReviewStatus.DECISION_RECORDED,
                decision_type=SanitaryDecisionType.EXEMPT,
                decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
            ),
            ConferenceItemEntity(
                id="i4",
                conference_id="conf-rec",
                row_order=4,
                item_number="4",
                description="Item pendente sem decisao",
                search_status=ItemSearchStatus.AWAITING_SEARCH,
                review_status=ItemReviewStatus.AWAITING_REVIEW,
                decision_type=SanitaryDecisionType.PENDING,
            ),
            ConferenceItemEntity(
                id="i5",
                conference_id="conf-rec",
                row_order=5,
                item_number="5",
                description="Dipirona sodica 500mg comprimido",
                offered_brand="MEDLEY",
                search_status=ItemSearchStatus.CANDIDATES_AVAILABLE,
                review_status=ItemReviewStatus.DECISION_RECORDED,
                decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
                decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
                selected_registration_number="101810001",
                brand_divergence_status="UNRESOLVED",
            ),
            ConferenceItemEntity(
                id="i6",
                conference_id="conf-rec",
                row_order=6,
                item_number="6",
                description="Seringa descartavel 10ml sem agulha",
                offered_brand="SR",
                search_status=ItemSearchStatus.CANDIDATES_AVAILABLE,
                review_status=ItemReviewStatus.DECISION_RECORDED,
                decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
                decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
                selected_registration_number="80010000001",
            ),
        ]
    )
    isolated_session.flush()
    isolated_session.add(
        ConferenceDecisionEventEntity(
            id="ev-1",
            conference_id="conf-rec",
            item_id="i1",
            event_sequence=1,
            action_type="SET_DECISION",
            item_description_snapshot="Seringa descartavel 10ml sem agulha",
            decision_origin="EXTERNAL_SPREADSHEET",
            decision_type=SanitaryDecisionType.NUMBER_PROVIDED,
            decision_source=DecisionSource.EXTERNAL_SPREADSHEET,
            review_status=ItemReviewStatus.DECISION_RECORDED,
            selected_registration_number="80010000001",
        )
    )
    isolated_session.commit()

    rec = OperationalMemoryRecoveryService(isolated_session)
    preview = rec.preview_conference_recovery("conf-rec")
    assert preview["total_items"] == 6
    assert preview["numbered_items_count"] == 4
    assert preview["exempt_or_non_numbered_count"] == 1
    assert preview["pending_skipped_count"] == 1
    assert preview["unresolved_brand_divergence_count"] == 1
    assert preview["official_presence"][OfficialPresenceStatus.PRESENT_SINGLE] == 3
    assert preview["official_presence"][OfficialPresenceStatus.ABSENT] == 1
    assert (
        preview["conflicts_and_ambiguities"][
            "exact_product_conflicting_registrations_count"
        ]
        == 1
    )
    assert preview["conflicts_and_ambiguities"]["same_desc_different_brands_count"] == 1

    apply_1 = rec.apply_preview_to_isolated_catalog("conf-rec")
    assert apply_1["products_created"] == 3
    assert apply_1["observations_created"] == 4
    assert apply_1["associations_created"] == 3
    assert apply_1["skipped_exempt"] == 1
    assert apply_1["skipped_pending"] == 1
    assert apply_1["blocked_unresolved_associations"] == 1

    apply_2 = rec.apply_preview_to_isolated_catalog("conf-rec")
    assert apply_2["products_created"] == 0
    assert apply_2["observations_reused"] == 4
    assert apply_2["associations_reused"] == 3

    mem = OperationalMemoryService(isolated_session)
    all_assocs = mem.list_associations(include_inactive=True)
    assert all(
        a["review_status"] == OperationalReviewStatus.UNREVIEWED_REFERENCE
        for a in all_assocs
    )
    ident_check = identify_product(
        description="Solucao cloreto de sodio 0,9% frasco 100ml",
        brand="JP",
    )
    assert "0.9%" in ident_check.technical_profile.concentrations


def test_commercial_identity_update_does_not_duplicate_existing_product(
    isolated_session: Session,
):
    svc = OperationalMemoryService(isolated_session)
    prod1, obs1, created1 = svc.record_observation(
        description="Compressa de gaze esteril 13 fios",
        brand="MARCA_FUTURA",
        official_base="drugs",
    )
    assert created1 is True
    assert prod1.commercial_identity_id is None

    ident_id = str(uuid.uuid4())
    isolated_session.add(
        BusinessIdentityEntity(
            id=ident_id,
            cnpj="11222333000181",
            reference_name="EMPRESA FUTURA LTDA",
            reference_name_normalized="empresa futura ltda",
            source=KnowledgeSource.OPERATOR_CURATION,
            status=IdentityStatus.ACTIVE,
            verification_status=VerificationStatus.MANUAL_VERIFIED,
        )
    )
    isolated_session.flush()
    isolated_session.add(
        BusinessAliasEntity(
            id=str(uuid.uuid4()),
            identity_id=ident_id,
            alias="MARCA_FUTURA",
            alias_normalized="marca futura",
            alias_compact="marcafutura",
            alias_kind="ABBREVIATION",
            source=KnowledgeSource.OPERATOR_CURATION,
            verification_status=VerificationStatus.MANUAL_VERIFIED,
        )
    )
    isolated_session.commit()

    prod2, obs2, created2 = svc.record_observation(
        description="Compressa de gaze esteril 13 fios",
        brand="MARCA_FUTURA",
        official_base="medical_devices",
    )
    assert created2 is False
    assert prod2.id == prod1.id
    assert obs2.id != obs1.id
    assert obs2.commercial_identity_id == ident_id
