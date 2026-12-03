import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    AliasKind,
    BusinessNameType,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    ResolutionMatchType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    KnowledgeImportBatchEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    validate_cnpj,
)
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.commercial_official_sync_service import CommercialOfficialSyncService
from src.services.legacy_knowledge_import_service import LegacyKnowledgeImportService
from src.tasks.import_legacy_knowledge import main as cli_import_main


def _make_cnpj(base12: str) -> str:
    digits = "".join(ch for ch in base12 if ch.isdigit()).zfill(12)[:12]

    def calc(val: str, weights: tuple[int, ...]) -> int:
        rem = sum(int(d) * w for d, w in zip(val, weights)) % 11
        return 0 if rem < 2 else 11 - rem

    d1 = calc(digits, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    d2 = calc(digits + str(d1), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return f"{digits}{d1}{d2}"


def _write_json(path: Path, laboratories: list[dict]) -> Path:
    path.write_text(
        json.dumps({"laboratories": laboratories}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def test_short_alias_jp_exact_and_shielded(db: Session, tmp_path: Path):
    cnpj_jp = _make_cnpj("034855720001")
    cnpj_other = _make_cnpj("112233440001")
    json_file = _write_json(
        tmp_path / "legacy_jp.json",
        [
            {
                "full_name": "JP INDUSTRIA FARMACEUTICA SINTETICA S/A",
                "cnpj": cnpj_jp,
                "abbreviations": ["jp", "j.p."],
            },
            {
                "full_name": "JPMED EQUIPAMENTOS SINTETICOS LTDA",
                "cnpj": cnpj_other,
                "abbreviations": ["jpmed", "jpx"],
            },
        ],
    )
    LegacyKnowledgeImportService(db).import_from_file(json_file)
    resolver = CommercialIdentityResolverService(db)

    res_jp = resolver.resolve(brand_or_lab="JP")
    assert res_jp.resolved is True
    assert res_jp.is_ambiguous is False
    assert len(res_jp.candidates) == 1
    assert res_jp.candidates[0].cnpj == cnpj_jp
    assert res_jp.candidates[0].match_type == ResolutionMatchType.ALIAS_EXACT

    res_jpm = resolver.resolve(brand_or_lab="jpm")
    assert res_jpm.resolved is False
    assert res_jpm.candidates == []

    res_jp_dots = resolver.resolve(brand_or_lab="j.p.")
    assert res_jp_dots.resolved is True
    assert len(res_jp_dots.candidates) == 1
    assert res_jp_dots.candidates[0].cnpj == cnpj_jp


def test_teuto_abbreviation_resolution(db: Session, tmp_path: Path):
    cnpj_teuto = _make_cnpj("021112220001")
    json_file = _write_json(
        tmp_path / "legacy_teuto.json",
        [
            {
                "full_name": "LABORATORIO TEUTO SINTETICO S/A",
                "cnpj": cnpj_teuto,
                "abbreviations": ["teuto", "teuto brasileiro"],
            }
        ],
    )
    LegacyKnowledgeImportService(db).import_from_file(json_file)
    res = CommercialIdentityResolverService(db).resolve(brand_or_lab="Teuto")

    assert res.resolved is True
    assert res.is_ambiguous is False
    assert len(res.candidates) == 1
    assert res.candidates[0].cnpj == cnpj_teuto
    assert res.candidates[0].reference_name == "LABORATORIO TEUTO SINTETICO S/A"
    assert res.candidates[0].match_type in (
        ResolutionMatchType.ALIAS_EXACT,
        ResolutionMatchType.ALIAS_NORMALIZED,
    )


def test_ambiguous_aliases_ems_and_nikkho_stay_explicit(db: Session, tmp_path: Path):
    cnpj_ems_1 = _make_cnpj("551112220001")
    cnpj_ems_2 = _make_cnpj("553334440001")
    cnpj_nik_1 = _make_cnpj("661112220001")
    cnpj_nik_2 = _make_cnpj("663334440001")

    json_file = _write_json(
        tmp_path / "legacy_ambig.json",
        [
            {
                "full_name": "EMS SINTETICA S/A",
                "cnpj": cnpj_ems_1,
                "abbreviations": ["ems"],
            },
            {
                "full_name": "EMS SIGMA SINTETICA LTDA",
                "cnpj": cnpj_ems_2,
                "abbreviations": ["ems"],
            },
            {
                "full_name": "QUIMICA NIKKHO SINTETICA LTDA",
                "cnpj": cnpj_nik_1,
                "abbreviations": ["nikkho"],
            },
            {
                "full_name": "ZYDUS NIKKHO SINTETICA LTDA",
                "cnpj": cnpj_nik_2,
                "abbreviations": ["nikkho"],
            },
        ],
    )
    report = LegacyKnowledgeImportService(db).import_from_file(json_file)
    assert len(report.ambiguous_aliases) == 2

    resolver = CommercialIdentityResolverService(db)
    res_ems = resolver.resolve(brand_or_lab="EMS")
    assert res_ems.resolved is True
    assert res_ems.is_ambiguous is True
    assert {c.cnpj for c in res_ems.candidates} == {cnpj_ems_1, cnpj_ems_2}

    res_nik = resolver.resolve(brand_or_lab="NIKKHO")
    assert res_nik.resolved is True
    assert res_nik.is_ambiguous is True
    assert {c.cnpj for c in res_nik.candidates} == {cnpj_nik_1, cnpj_nik_2}


def test_duplicate_cnpj_consolidates_without_losing_names(db: Session, tmp_path: Path):
    cnpj_dup = _make_cnpj("461790080001")
    json_file = _write_json(
        tmp_path / "legacy_dup.json",
        [
            {
                "full_name": "BRASTERAPICA SINTETICA EIRELI",
                "cnpj": cnpj_dup,
                "abbreviations": ["brasterapica"],
                "linked": ["BRASTERAPICA SINTETICA LTDA"],
            },
            {
                "full_name": "BRASTERAPICA SINTETICA LTDA",
                "cnpj": cnpj_dup,
                "abbreviations": ["brasterapica", "brasterapica sa"],
                "linked": ["BRASTERAPICA SINTETICA EIRELI"],
            },
        ],
    )
    report = LegacyKnowledgeImportService(db).import_from_file(json_file)

    assert report.entries_read == 2
    assert report.distinct_cnpjs == 1
    assert report.identities_created == 1
    assert report.aliases_created == 2
    assert len(report.duplicate_cnpjs) == 1
    assert len(report.consolidated_duplicate_aliases) == 1
    assert len(report.consolidated_relationships) == 1
    assert report.duplicate_cnpjs[0]["cnpj"] == cnpj_dup

    identities = (
        db.execute(
            select(BusinessIdentityEntity).where(
                BusinessIdentityEntity.cnpj == cnpj_dup
            )
        )
        .scalars()
        .all()
    )
    assert len(identities) == 1
    names = CommercialKnowledgeRepository(db).list_names_for_identity(identities[0].id)
    assert {n.name for n in names} == {
        "BRASTERAPICA SINTETICA EIRELI",
        "BRASTERAPICA SINTETICA LTDA",
    }
    aliases = CommercialKnowledgeRepository(db).list_aliases_for_identity(
        identities[0].id
    )
    brast_alias = next(a for a in aliases if a.alias == "brasterapica")
    assert "BRASTERAPICA SINTETICA EIRELI" in (brast_alias.source_reference or "")
    assert "BRASTERAPICA SINTETICA LTDA" in (brast_alias.source_reference or "")

    rels = CommercialKnowledgeRepository(db).list_relationships_from(identities[0].id)
    assert len(rels) == 1
    assert "BRASTERAPICA SINTETICA EIRELI->BRASTERAPICA SINTETICA LTDA" in (
        rels[0].evidence or ""
    )
    assert "BRASTERAPICA SINTETICA LTDA->BRASTERAPICA SINTETICA EIRELI" in (
        rels[0].evidence or ""
    )

    res = CommercialIdentityResolverService(db).resolve(
        brand_or_lab="BRASTERAPICA SINTETICA LTDA"
    )
    assert res.resolved is True
    assert len(res.candidates) == 1
    assert res.candidates[0].cnpj == cnpj_dup


def test_unverified_relationship_is_preserved_and_not_auto_expanded(
    db: Session, tmp_path: Path
):
    cnpj_bio = _make_cnpj("771112220001")
    cnpj_partner = _make_cnpj("773334440001")
    json_file = _write_json(
        tmp_path / "legacy_links.json",
        [
            {
                "full_name": "BIOSINTETICA FARMACEUTICA SINTETICA LTDA",
                "cnpj": cnpj_bio,
                "abbreviations": ["biosintetica"],
                "linked": [
                    "ACHE LABORATORIOS SINTETICOS S/A",
                    "PARCEIRO INEXISTENTE NA BASE LTDA",
                ],
            },
            {
                "full_name": "ACHE LABORATORIOS SINTETICOS S/A",
                "cnpj": cnpj_partner,
                "abbreviations": ["ache"],
            },
        ],
    )
    report = LegacyKnowledgeImportService(db).import_from_file(json_file)

    assert report.relationships_created == 2
    assert report.relationships_unresolved_target == 1
    assert report.unresolved_links[0]["unresolved_target_name"] == (
        "PARCEIRO INEXISTENTE NA BASE LTDA"
    )

    rels = db.execute(select(BusinessRelationshipEntity)).scalars().all()
    assert len(rels) == 2
    assert all(r.relationship_type == RelationshipType.LEGACY_UNTYPED for r in rels)
    assert all(r.verification_status == VerificationStatus.UNVERIFIED for r in rels)
    assert any(r.target_identity_id is None for r in rels)

    res = CommercialIdentityResolverService(db).resolve(brand_or_lab="biosintetica")
    assert res.resolved is True
    assert len(res.candidates) == 1
    assert res.candidates[0].cnpj == cnpj_bio


def test_softaid_punctuation_variant_alias_and_brand_resolution(
    db: Session, tmp_path: Path
):
    cnpj_soft = _make_cnpj("881112220001")
    repo = CommercialKnowledgeRepository(db)
    now = datetime.now(timezone.utc)
    identity = repo.create_identity(
        cnpj=cnpj_soft,
        reference_name="FABRICANTE SINTETICO HOSPITALAR LTDA",
        country="BRASIL",
        source=KnowledgeSource.OPERATOR_CURATION.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
        now=now,
    )
    repo.ensure_alias(
        identity_id=identity.id,
        alias="SOFT+AID",
        alias_kind=AliasKind.PUNCTUATION_VARIANT.value,
        source=KnowledgeSource.OPERATOR_CURATION.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    repo.ensure_brand_with_association(
        brand_name="SOFT-AID",
        identity_id=identity.id,
        evidence_type="CURATED_BRAND",
        source=KnowledgeSource.OPERATOR_CURATION.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    db.commit()

    resolver = CommercialIdentityResolverService(db)
    res_compact = resolver.resolve(brand_or_lab="SOFTAID")
    assert res_compact.resolved is True
    assert res_compact.is_ambiguous is False
    assert len(res_compact.candidates) == 1
    assert res_compact.candidates[0].cnpj == cnpj_soft
    assert res_compact.candidates[0].match_type == ResolutionMatchType.ALIAS_COMPACT

    res_spaced = resolver.resolve(brand_or_lab="SOFT AID")
    assert res_spaced.resolved is True
    assert len(res_spaced.candidates) == 1
    assert res_spaced.candidates[0].cnpj == cnpj_soft


def test_company_without_cnpj_persisted_and_resolved(db: Session, tmp_path: Path):
    json_file = _write_json(
        tmp_path / "legacy_no_cnpj.json",
        [
            {
                "full_name": "FABRICANTE SEM CNPJ SINTETICO LTDA",
                "cnpj": "",
                "abbreviations": ["semcnpj"],
            }
        ],
    )
    report = LegacyKnowledgeImportService(db).import_from_file(json_file)
    assert report.distinct_cnpjs == 0
    assert report.identities_created == 1

    res = CommercialIdentityResolverService(db).resolve(brand_or_lab="semcnpj")
    assert res.resolved is True
    assert len(res.candidates) == 1
    assert res.candidates[0].cnpj is None
    assert res.candidates[0].reference_name == "FABRICANTE SEM CNPJ SINTETICO LTDA"


def test_foreign_manufacturer_and_official_sync_reconciliation(db: Session):
    holder_cnpj = _make_cnpj("034855720001")
    old_drug_cnpj = _make_cnpj("019998880001")
    extra_manual_cnpj = _make_cnpj("098765430001")

    repo = CommercialKnowledgeRepository(db)
    now = datetime.now(timezone.utc)
    existing_holder = repo.create_identity(
        cnpj=holder_cnpj,
        reference_name="IMPORTADORA ANTIGA SINTETICA LTDA",
        country="BRASIL",
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        status=IdentityStatus.UNVERIFIED.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        now=now,
    )
    repo.ensure_name(
        identity_id=existing_holder.id,
        name="IMPORTADORA ANTIGA SINTETICA LTDA",
        name_type=BusinessNameType.LEGAL_NAME.value,
        source=KnowledgeSource.LEGACY_DICTIONARY.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        is_primary=True,
        observed_at=now,
    )
    repo.ensure_alias(
        identity_id=existing_holder.id,
        alias="IMPORTADORA MANUAL",
        alias_kind=AliasKind.QUOTATION_NAME.value,
        source=KnowledgeSource.OPERATOR_CURATION.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
    )
    repo.create_identity(
        cnpj=extra_manual_cnpj,
        reference_name="EMPRESA PRESERVADA FORA DA ANVISA LTDA",
        country="BRASIL",
        source=KnowledgeSource.OPERATOR_CURATION.value,
        status=IdentityStatus.ACTIVE.value,
        verification_status=VerificationStatus.MANUAL_VERIFIED.value,
        now=now,
    )
    db.add(
        IngestionMetadataEntity(
            dataset_key="medical_devices",
            source_url="https://example.invalid/medical_devices.csv",
            source_updated_at="03/12/2026 10:00:00",
            row_count=1,
            distinct_registrations=1,
            last_ingested_at=now,
        )
    )
    db.add(
        DrugEntity(
            registration_number="100000001",
            product_name="MEDICAMENTO SINTETICO",
            product_name_normalized="medicamento sintetico",
            regulatory_category="SIMILAR",
            regulatory_category_normalized="similar",
            registration_holder=f"{old_drug_cnpj} - LABORATORIO FARMACEUTICO SINTETICO S/A",
            registration_holder_normalized="laboratorio farmaceutico sintetico s a",
            registration_status="VALIDO",
            is_registration_valid=True,
        )
    )
    db.add(
        MedicalDeviceEntity(
            registration_number="800000001",
            process_number="25351.000001/2026-01",
            commercial_name="CATETER SINTETICO",
            commercial_name_normalized="cateter sintetico",
            technical_name="Cateter",
            technical_name_normalized="cateter",
            risk_class="II",
            holder_cnpj=holder_cnpj,
            holder_name="IMPORTADORA NOVA SINTETICA S/A",
            holder_name_normalized="importadora nova sinteticas a",
            manufacturer_name="ALEMANHA MED GMBH",
            manufacturer_name_normalized="alemanha med gmbh",
            manufacturer_country="ALEMANHA",
            validity_raw="INDETERMINADA",
            is_indeterminate_validity=True,
            source_updated_at="03/12/2026 10:00:00",
        )
    )
    db.commit()

    sync_report = CommercialOfficialSyncService(db).sync_from_official_bases()
    assert sync_report.holders_reconciled == 2
    assert sync_report.name_changes_recorded == 0
    assert sync_report.manufacturers_created == 1
    assert sync_report.relationships_created == 1

    updated_holder = repo.get_by_cnpj(holder_cnpj)
    assert updated_holder is not None
    assert updated_holder.reference_name == "IMPORTADORA NOVA SINTETICA S/A"
    assert updated_holder.verification_status == VerificationStatus.OFFICIAL_MATCH
    assert updated_holder.cnpj.startswith("0")
    assert len(updated_holder.cnpj) == 14

    holder_names = repo.list_names_for_identity(updated_holder.id)
    assert any(
        n.name == "IMPORTADORA ANTIGA SINTETICA LTDA"
        and n.name_type == BusinessNameType.LEGACY_INDETERMINATE
        for n in holder_names
    )
    assert not any(n.name_type == BusinessNameType.PREVIOUS_NAME for n in holder_names)
    assert any(
        n.name == "IMPORTADORA NOVA SINTETICA S/A"
        and n.name_type == BusinessNameType.LEGAL_NAME
        and n.is_primary is True
        for n in holder_names
    )

    rels = repo.list_relationships_from(updated_holder.id)
    assert len(rels) == 1
    assert "800000001" in (rels[0].evidence or "")
    assert "portfolio_equivalence=false" in (rels[0].evidence or "")

    _, _, drug_variant_changed = repo.reconcile_official_cnpj_identity(
        cnpj=holder_cnpj,
        official_legal_name="IMPORTADORA NOVA SINTETICA",
        official_source=KnowledgeSource.ANVISA_DRUGS.value,
        now=datetime.now(timezone.utc),
        source_updated_at="03/12/2026 10:00:00",
    )
    assert drug_variant_changed is False
    db.flush()
    assert (
        repo.get_by_cnpj(holder_cnpj).reference_name == "IMPORTADORA NOVA SINTETICA S/A"
    )
    assert any(
        n.name == "IMPORTADORA NOVA SINTETICA"
        and n.name_type == BusinessNameType.OFFICIAL_VARIANT
        for n in repo.list_names_for_identity(updated_holder.id)
    )

    _, _, historical_changed = repo.reconcile_official_cnpj_identity(
        cnpj=holder_cnpj,
        official_legal_name="IMPORTADORA RENOMEADA OFICIAL S/A",
        official_source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
        now=datetime.now(timezone.utc),
        source_updated_at="04/12/2026 10:00:00",
    )
    assert historical_changed is True
    db.flush()
    assert (
        repo.get_by_cnpj(holder_cnpj).reference_name
        == "IMPORTADORA RENOMEADA OFICIAL S/A"
    )
    assert any(
        n.name == "IMPORTADORA NOVA SINTETICA S/A"
        and n.name_type == BusinessNameType.PREVIOUS_NAME
        for n in repo.list_names_for_identity(updated_holder.id)
    )

    aliases = repo.list_aliases_for_identity(updated_holder.id)
    assert any(a.alias == "IMPORTADORA MANUAL" for a in aliases)

    preserved_missing = repo.get_by_cnpj(extra_manual_cnpj)
    assert preserved_missing is not None

    res_foreign = CommercialIdentityResolverService(db).resolve(
        manufacturer="ALEMANHA MED GMBH"
    )
    assert res_foreign.resolved is True
    assert len(res_foreign.candidates) == 1
    assert res_foreign.candidates[0].cnpj is None
    assert res_foreign.candidates[0].country == "ALEMANHA"
    assert res_foreign.candidates[0].cnpj != holder_cnpj

    res_by_cnpj = CommercialIdentityResolverService(db).resolve(
        business_identifier=holder_cnpj
    )
    assert res_by_cnpj.resolved is True
    assert res_by_cnpj.candidates[0].cnpj == holder_cnpj
    assert res_by_cnpj.candidates[0].match_type == ResolutionMatchType.CNPJ_EXACT


def test_idempotent_reimport_dry_run_and_rollback(db: Session, tmp_path: Path):
    cnpj_lead_zero = _make_cnpj("005544330001")
    assert cnpj_lead_zero.startswith("0")

    json_file = _write_json(
        tmp_path / "legacy_idemp.json",
        [
            {
                "full_name": "EMPRESA ZERO ESQUERDA SINTETICA LTDA",
                "cnpj": cnpj_lead_zero,
                "abbreviations": ["zeroesq", "ze"],
            }
        ],
    )
    service = LegacyKnowledgeImportService(db)

    dry_report = service.import_from_file(json_file, dry_run=True)
    assert dry_report.dry_run is True
    assert dry_report.identities_created == 1
    assert db.scalar(select(func.count(BusinessIdentityEntity.id))) == 0
    assert db.scalar(select(func.count(KnowledgeImportBatchEntity.id))) == 0

    first = service.import_from_file(json_file, dry_run=False)
    assert first.identities_created == 1
    assert first.names_created == 1
    assert first.aliases_created == 2

    stored = db.execute(select(BusinessIdentityEntity)).scalar_one()
    assert stored.cnpj == cnpj_lead_zero
    assert isinstance(stored.cnpj, str)
    assert len(stored.cnpj) == 14

    second = service.import_from_file(json_file, dry_run=False)
    assert second.identities_created == 0
    assert second.identities_reused == 1
    assert second.names_created == 0
    assert second.aliases_created == 0
    assert second.relationships_created == 0
    assert db.scalar(select(func.count(BusinessIdentityEntity.id))) == 1
    assert db.scalar(select(func.count(BusinessNameEntity.id))) == 1
    assert db.scalar(select(func.count(BusinessAliasEntity.id))) == 2
    assert db.scalar(select(func.count(KnowledgeImportBatchEntity.id))) == 2


def test_import_rollback_on_failure(db: Session, tmp_path: Path, monkeypatch):
    cnpj_ok = _make_cnpj("123456780001")
    json_file = _write_json(
        tmp_path / "legacy_fail.json",
        [
            {
                "full_name": "EMPRESA QUE DEVE SOFRER ROLLBACK LTDA",
                "cnpj": cnpj_ok,
                "abbreviations": ["rollback"],
            }
        ],
    )
    service = LegacyKnowledgeImportService(db)

    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated failure during batch persistence")

    monkeypatch.setattr(
        service._LegacyKnowledgeImportService__repo, "add_import_batch", boom
    )

    with pytest.raises(RuntimeError, match="simulated failure"):
        service.import_from_file(json_file, dry_run=False)

    assert db.scalar(select(func.count(BusinessIdentityEntity.id))) == 0
    assert db.scalar(select(func.count(BusinessNameEntity.id))) == 0
    assert db.scalar(select(func.count(BusinessAliasEntity.id))) == 0
    assert db.scalar(select(func.count(KnowledgeImportBatchEntity.id))) == 0


def test_cli_isolated_database_dry_run_and_import(tmp_path: Path):
    cnpj_cli = _make_cnpj("076543210001")
    json_file = _write_json(
        tmp_path / "legacy_cli.json",
        [
            {
                "full_name": "CLI EMPRESA ISOLADA LTDA",
                "cnpj": cnpj_cli,
                "abbreviations": ["clitest"],
            }
        ],
    )
    db_file = tmp_path / "isolated_cli.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    rc_dry = cli_import_main(
        ["--file", str(json_file), "--database-url", db_url, "--dry-run"]
    )
    assert rc_dry == 0

    engine = create_engine(db_url)
    with Session(engine) as s:
        assert s.scalar(select(func.count(BusinessIdentityEntity.id))) == 0

    rc_real = cli_import_main(["--file", str(json_file), "--database-url", db_url])
    assert rc_real == 0

    with Session(engine) as s:
        assert s.scalar(select(func.count(BusinessIdentityEntity.id))) == 1
        assert validate_cnpj(cnpj_cli) == cnpj_cli
    engine.dispose()
