import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    BusinessNameType,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import BusinessIdentityEntity
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    normalize_commercial_text,
    validate_cnpj,
)

_DRUG_HOLDER_RE = re.compile(r"^\s*(\d{14})\s*-\s*(.+?)\s*$")


@dataclass
class OfficialSyncReport:
    dry_run: bool
    holders_reconciled: int
    holders_created: int
    holders_updated: int
    name_changes_recorded: int
    manufacturers_reconciled: int
    manufacturers_created: int
    relationships_created: int


class CommercialOfficialSyncService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = CommercialKnowledgeRepository(session)

    def sync_from_official_bases(
        self,
        *,
        include_drugs: bool = True,
        include_medical_devices: bool = True,
        dry_run: bool = False,
    ) -> OfficialSyncReport:
        if dry_run:
            savepoint = self.__session.begin_nested()
            try:
                return self._execute_sync(
                    include_drugs=include_drugs,
                    include_medical_devices=include_medical_devices,
                    dry_run=True,
                )
            finally:
                savepoint.rollback()

        try:
            report = self._execute_sync(
                include_drugs=include_drugs,
                include_medical_devices=include_medical_devices,
                dry_run=False,
            )
            self.__session.commit()
            return report
        except Exception:
            self.__session.rollback()
            raise

    def _get_ingestion_timestamp(self, dataset_key: str) -> Optional[str]:
        meta = self.__session.execute(
            select(IngestionMetadataEntity).where(
                IngestionMetadataEntity.dataset_key == dataset_key
            )
        ).scalar_one_or_none()
        return meta.source_updated_at if meta is not None else None

    def _find_or_create_cnpjless_manufacturer(
        self,
        *,
        manufacturer_name: str,
        country: Optional[str],
        source_updated_at: Optional[str],
        now: datetime,
    ) -> tuple[BusinessIdentityEntity, bool]:
        clean_name = manufacturer_name.strip()
        m_norm = normalize_commercial_text(clean_name)
        clean_country = country.strip() if country and country.strip() else None

        candidates = list(
            self.__session.execute(
                select(BusinessIdentityEntity).where(
                    BusinessIdentityEntity.cnpj.is_(None),
                    BusinessIdentityEntity.reference_name_normalized == m_norm,
                )
            )
            .scalars()
            .all()
        )
        matched: Optional[BusinessIdentityEntity] = None
        for cand in candidates:
            cand_country = normalize_commercial_text(cand.country)
            req_country = normalize_commercial_text(clean_country)
            if not req_country or not cand_country or cand_country == req_country:
                matched = cand
                break

        created = False
        if matched is None:
            matched = self.__repo.create_identity(
                cnpj=None,
                reference_name=clean_name,
                country=clean_country,
                source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
                status=IdentityStatus.ACTIVE.value,
                verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                now=now,
                last_official_sync_at=now,
                source_updated_at=source_updated_at,
            )
            created = True
        else:
            if not matched.country and clean_country:
                matched.country = clean_country
            matched.last_seen_at = now
            matched.last_official_sync_at = now
            if source_updated_at:
                matched.source_updated_at = source_updated_at

        self.__repo.ensure_name(
            identity_id=matched.id,
            name=clean_name,
            name_type=BusinessNameType.LEGAL_NAME.value,
            source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
            verification_status=VerificationStatus.OFFICIAL_MATCH.value,
            is_primary=True,
            observed_at=now,
            source_reference=source_updated_at,
        )
        return matched, created

    def _execute_sync(
        self,
        *,
        include_drugs: bool,
        include_medical_devices: bool,
        dry_run: bool,
    ) -> OfficialSyncReport:
        now = datetime.now(timezone.utc)
        holders_reconciled = 0
        holders_created = 0
        holders_updated = 0
        name_changes_recorded = 0
        manufacturers_reconciled = 0
        manufacturers_created = 0
        relationships_created = 0

        if include_drugs:
            drugs_source_updated = self._get_ingestion_timestamp("drugs")
            raw_holders = (
                self.__session.execute(
                    select(DrugEntity.registration_holder)
                    .where(DrugEntity.registration_holder.is_not(None))
                    .distinct()
                )
                .scalars()
                .all()
            )
            by_cnpj: dict[str, str] = {}
            for raw_holder in raw_holders:
                if not raw_holder:
                    continue
                match = _DRUG_HOLDER_RE.match(raw_holder)
                if not match:
                    continue
                cnpj = validate_cnpj(match.group(1))
                legal_name = match.group(2).strip()
                if cnpj and legal_name:
                    by_cnpj[cnpj] = legal_name

            for cnpj, legal_name in sorted(by_cnpj.items()):
                _, created, name_changed = self.__repo.reconcile_official_cnpj_identity(
                    cnpj=cnpj,
                    official_legal_name=legal_name,
                    official_source=KnowledgeSource.ANVISA_DRUGS.value,
                    now=now,
                    source_updated_at=drugs_source_updated,
                    country="BRASIL",
                )
                holders_reconciled += 1
                if created:
                    holders_created += 1
                else:
                    holders_updated += 1
                if name_changed:
                    name_changes_recorded += 1

        if include_medical_devices:
            med_source_updated = self._get_ingestion_timestamp("medical_devices")
            holder_rows = self.__session.execute(
                select(
                    MedicalDeviceEntity.holder_cnpj,
                    MedicalDeviceEntity.holder_name,
                    MedicalDeviceEntity.source_updated_at,
                )
                .where(MedicalDeviceEntity.holder_cnpj.is_not(None))
                .distinct()
            ).all()

            med_holders: dict[str, tuple[str, Optional[str]]] = {}
            for raw_cnpj, raw_name, row_updated in holder_rows:
                cnpj = validate_cnpj(raw_cnpj)
                clean_name = (raw_name or "").strip()
                if not cnpj or not clean_name:
                    continue
                med_holders[cnpj] = (clean_name, row_updated or med_source_updated)

            holder_identity_by_cnpj: dict[str, BusinessIdentityEntity] = {}
            for cnpj, (legal_name, src_updated) in sorted(med_holders.items()):
                (
                    identity,
                    created,
                    name_changed,
                ) = self.__repo.reconcile_official_cnpj_identity(
                    cnpj=cnpj,
                    official_legal_name=legal_name,
                    official_source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
                    now=now,
                    source_updated_at=src_updated,
                    country="BRASIL",
                )
                holder_identity_by_cnpj[cnpj] = identity
                holders_reconciled += 1
                if created:
                    holders_created += 1
                else:
                    holders_updated += 1
                if name_changed:
                    name_changes_recorded += 1

            self.__session.flush()

            mfr_rows = self.__session.execute(
                select(
                    MedicalDeviceEntity.manufacturer_name,
                    MedicalDeviceEntity.manufacturer_country,
                    MedicalDeviceEntity.holder_cnpj,
                    MedicalDeviceEntity.registration_number,
                    MedicalDeviceEntity.source_updated_at,
                )
                .where(MedicalDeviceEntity.manufacturer_name.is_not(None))
                .distinct()
            ).all()

            seen_manufacturers: dict[
                tuple[str, Optional[str]], BusinessIdentityEntity
            ] = {}
            pair_registrations: dict[tuple[str, str], set[str]] = {}
            pair_entities: dict[tuple[str, str], tuple[str, str]] = {}
            for (
                raw_mfr,
                raw_country,
                raw_holder_cnpj,
                raw_reg_num,
                row_updated,
            ) in mfr_rows:
                clean_mfr = (raw_mfr or "").strip()
                if not clean_mfr:
                    continue
                m_norm = normalize_commercial_text(clean_mfr)
                if not m_norm:
                    continue
                clean_country = (raw_country or "").strip() or None
                country_norm = normalize_commercial_text(clean_country)
                valid_holder_cnpj = validate_cnpj(raw_holder_cnpj)
                holder_identity = (
                    holder_identity_by_cnpj.get(valid_holder_cnpj)
                    if valid_holder_cnpj
                    else None
                )
                if (
                    holder_identity is not None
                    and holder_identity.reference_name_normalized == m_norm
                    and (not country_norm or country_norm == "brasil")
                ):
                    continue

                key = (m_norm, country_norm or None)

                mfr_identity = seen_manufacturers.get(key)
                if mfr_identity is None:
                    mfr_identity, created = self._find_or_create_cnpjless_manufacturer(
                        manufacturer_name=clean_mfr,
                        country=clean_country,
                        source_updated_at=row_updated or med_source_updated,
                        now=now,
                    )
                    seen_manufacturers[key] = mfr_identity
                    manufacturers_reconciled += 1
                    if created:
                        manufacturers_created += 1

                if (
                    holder_identity is not None
                    and holder_identity.id != mfr_identity.id
                ):
                    pair_key = (holder_identity.id, mfr_identity.id)
                    pair_entities[pair_key] = pair_key
                    if raw_reg_num:
                        pair_registrations.setdefault(pair_key, set()).add(
                            str(raw_reg_num).strip()
                        )

            for pair_key in sorted(pair_entities.keys()):
                holder_id, mfr_id = pair_key
                regs = sorted(pair_registrations.get(pair_key, set()))
                sample = ",".join(regs[:20])
                evidence_str = (
                    f"ANVISA medical_devices HOLDER_MANUFACTURER "
                    f"(registrations_count={len(regs)}; sample=[{sample}]; "
                    f"portfolio_equivalence=false)"
                )
                _, rel_created = self.__repo.ensure_relationship(
                    source_identity_id=holder_id,
                    target_identity_id=mfr_id,
                    unresolved_target_name=None,
                    relationship_type=RelationshipType.HOLDER_MANUFACTURER.value,
                    source=KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
                    evidence=evidence_str,
                    verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                )
                if rel_created:
                    relationships_created += 1

        return OfficialSyncReport(
            dry_run=dry_run,
            holders_reconciled=holders_reconciled,
            holders_created=holders_created,
            holders_updated=holders_updated,
            name_changes_recorded=name_changes_recorded,
            manufacturers_reconciled=manufacturers_reconciled,
            manufacturers_created=manufacturers_created,
            relationships_created=relationships_created,
        )
