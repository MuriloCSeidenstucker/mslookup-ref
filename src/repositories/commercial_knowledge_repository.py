import re
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    BusinessNameType,
    IdentityStatus,
    KnowledgeSource,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BrandBusinessAssociationEntity,
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    CommercialBrandEntity,
    KnowledgeImportBatchEntity,
)
from src.utils.normalizer import normalize_text

_PUNCT_SPACE_RE = re.compile(r"[^a-z0-9]+")


def normalize_commercial_text(value: Optional[str]) -> str:
    norm = normalize_text(value) or ""
    if not norm:
        return ""
    return _PUNCT_SPACE_RE.sub(" ", norm).strip()


def compact_commercial_text(value: Optional[str]) -> str:
    norm = normalize_text(value) or ""
    if not norm:
        return ""
    return _PUNCT_SPACE_RE.sub("", norm)


def validate_cnpj(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) != 14 or digits == digits[0] * 14:
        return None

    def calc_digit(base: str, weights: tuple[int, ...]) -> int:
        total = sum(int(d) * w for d, w in zip(base, weights))
        rem = total % 11
        return 0 if rem < 2 else 11 - rem

    w1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    w2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    d1 = calc_digit(digits[:12], w1)
    d2 = calc_digit(digits[:12] + str(d1), w2)
    if digits[12:] != f"{d1}{d2}":
        return None
    return digits


class CommercialKnowledgeRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_identity(self, identity_id: str) -> Optional[BusinessIdentityEntity]:
        return self.session.get(BusinessIdentityEntity, identity_id)

    def get_by_cnpj(self, cnpj_digits: str) -> Optional[BusinessIdentityEntity]:
        return self.session.execute(
            select(BusinessIdentityEntity).where(
                BusinessIdentityEntity.cnpj == cnpj_digits
            )
        ).scalar_one_or_none()

    def get_by_external_id(
        self, ext_value: str, ext_type: Optional[str] = None
    ) -> list[BusinessIdentityEntity]:
        stmt = select(BusinessIdentityEntity).where(
            BusinessIdentityEntity.external_id_value == ext_value
        )
        if ext_type:
            stmt = stmt.where(BusinessIdentityEntity.external_id_type == ext_type)
        return list(self.session.execute(stmt).scalars().all())

    def find_identities_by_reference_name_norm(
        self, name_norm: str
    ) -> list[BusinessIdentityEntity]:
        return list(
            self.session.execute(
                select(BusinessIdentityEntity).where(
                    BusinessIdentityEntity.reference_name_normalized == name_norm
                )
            )
            .scalars()
            .all()
        )

    def find_names_by_normalized(
        self, name_norm: str
    ) -> list[tuple[BusinessNameEntity, BusinessIdentityEntity]]:
        rows = self.session.execute(
            select(BusinessNameEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessNameEntity.identity_id,
            )
            .where(BusinessNameEntity.name_normalized == name_norm)
        ).all()
        return [(r[0], r[1]) for r in rows]

    def find_names_by_compact(
        self, name_compact: str
    ) -> list[tuple[BusinessNameEntity, BusinessIdentityEntity]]:
        rows = self.session.execute(
            select(BusinessNameEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessNameEntity.identity_id,
            )
            .where(BusinessNameEntity.name_compact == name_compact)
        ).all()
        return [(r[0], r[1]) for r in rows]

    def find_aliases_by_normalized(
        self, alias_norm: str
    ) -> list[tuple[BusinessAliasEntity, BusinessIdentityEntity]]:
        rows = self.session.execute(
            select(BusinessAliasEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessAliasEntity.identity_id,
            )
            .where(BusinessAliasEntity.alias_normalized == alias_norm)
        ).all()
        return [(r[0], r[1]) for r in rows]

    def find_aliases_by_compact(
        self, alias_compact: str
    ) -> list[tuple[BusinessAliasEntity, BusinessIdentityEntity]]:
        rows = self.session.execute(
            select(BusinessAliasEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessAliasEntity.identity_id,
            )
            .where(BusinessAliasEntity.alias_compact == alias_compact)
        ).all()
        return [(r[0], r[1]) for r in rows]

    def find_brand_associations_by_normalized(self, brand_norm: str) -> list[
        tuple[
            CommercialBrandEntity,
            BrandBusinessAssociationEntity,
            BusinessIdentityEntity,
        ]
    ]:
        rows = self.session.execute(
            select(
                CommercialBrandEntity,
                BrandBusinessAssociationEntity,
                BusinessIdentityEntity,
            )
            .join(
                BrandBusinessAssociationEntity,
                BrandBusinessAssociationEntity.brand_id == CommercialBrandEntity.id,
            )
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BrandBusinessAssociationEntity.identity_id,
            )
            .where(CommercialBrandEntity.brand_name_normalized == brand_norm)
        ).all()
        return [(r[0], r[1], r[2]) for r in rows]

    def find_brand_associations_by_compact(self, brand_compact: str) -> list[
        tuple[
            CommercialBrandEntity,
            BrandBusinessAssociationEntity,
            BusinessIdentityEntity,
        ]
    ]:
        rows = self.session.execute(
            select(
                CommercialBrandEntity,
                BrandBusinessAssociationEntity,
                BusinessIdentityEntity,
            )
            .join(
                BrandBusinessAssociationEntity,
                BrandBusinessAssociationEntity.brand_id == CommercialBrandEntity.id,
            )
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BrandBusinessAssociationEntity.identity_id,
            )
            .where(CommercialBrandEntity.brand_name_compact == brand_compact)
        ).all()
        return [(r[0], r[1], r[2]) for r in rows]

    def list_names_for_identity(self, identity_id: str) -> list[BusinessNameEntity]:
        return list(
            self.session.execute(
                select(BusinessNameEntity)
                .where(BusinessNameEntity.identity_id == identity_id)
                .order_by(BusinessNameEntity.is_primary.desc(), BusinessNameEntity.name)
            )
            .scalars()
            .all()
        )

    def list_aliases_for_identity(self, identity_id: str) -> list[BusinessAliasEntity]:
        return list(
            self.session.execute(
                select(BusinessAliasEntity)
                .where(BusinessAliasEntity.identity_id == identity_id)
                .order_by(BusinessAliasEntity.alias)
            )
            .scalars()
            .all()
        )

    def list_relationships_from(
        self, identity_id: str
    ) -> list[BusinessRelationshipEntity]:
        return list(
            self.session.execute(
                select(BusinessRelationshipEntity)
                .where(BusinessRelationshipEntity.source_identity_id == identity_id)
                .order_by(BusinessRelationshipEntity.created_at)
            )
            .scalars()
            .all()
        )

    def ensure_name(
        self,
        *,
        identity_id: str,
        name: str,
        name_type: str,
        source: str,
        verification_status: str,
        is_primary: bool = False,
        observed_at: Optional[datetime] = None,
        source_reference: Optional[str] = None,
    ) -> tuple[BusinessNameEntity, bool]:
        clean = name.strip()
        existing = self.session.execute(
            select(BusinessNameEntity).where(
                BusinessNameEntity.identity_id == identity_id,
                BusinessNameEntity.name == clean,
                BusinessNameEntity.name_type == name_type,
                BusinessNameEntity.source == source,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False
        entity = BusinessNameEntity(
            id=str(uuid4()),
            identity_id=identity_id,
            name=clean,
            name_normalized=normalize_commercial_text(clean),
            name_compact=compact_commercial_text(clean),
            name_type=name_type,
            source=source,
            verification_status=verification_status,
            is_primary=is_primary,
            observed_at=observed_at,
            source_reference=source_reference,
        )
        self.session.add(entity)
        return entity, True

    def ensure_alias(
        self,
        *,
        identity_id: str,
        alias: str,
        alias_kind: str,
        source: str,
        verification_status: str,
        source_reference: Optional[str] = None,
    ) -> tuple[BusinessAliasEntity, bool]:
        clean = alias.strip()
        clean_ref = source_reference.strip() if source_reference else None
        existing = self.session.execute(
            select(BusinessAliasEntity).where(
                BusinessAliasEntity.identity_id == identity_id,
                BusinessAliasEntity.alias == clean,
            )
        ).scalar_one_or_none()
        if existing is not None:
            if clean_ref:
                current_refs = [
                    part.strip()
                    for part in (existing.source_reference or "").split(" | ")
                    if part.strip()
                ]
                if clean_ref not in current_refs:
                    current_refs.append(clean_ref)
                    existing.source_reference = " | ".join(current_refs)
            return existing, False
        entity = BusinessAliasEntity(
            id=str(uuid4()),
            identity_id=identity_id,
            alias=clean,
            alias_normalized=normalize_commercial_text(clean),
            alias_compact=compact_commercial_text(clean),
            alias_kind=alias_kind,
            source=source,
            source_reference=clean_ref,
            verification_status=verification_status,
        )
        self.session.add(entity)
        return entity, True

    def ensure_brand_with_association(
        self,
        *,
        brand_name: str,
        identity_id: str,
        evidence_type: str,
        source: str,
        verification_status: str,
        evidence_detail: Optional[str] = None,
    ) -> tuple[CommercialBrandEntity, BrandBusinessAssociationEntity]:
        clean = brand_name.strip()
        norm = normalize_commercial_text(clean)
        brand = self.session.execute(
            select(CommercialBrandEntity).where(
                CommercialBrandEntity.brand_name_normalized == norm
            )
        ).scalar_one_or_none()
        if brand is None:
            brand = CommercialBrandEntity(
                id=str(uuid4()),
                brand_name=clean,
                brand_name_normalized=norm,
                brand_name_compact=compact_commercial_text(clean),
                source=source,
                verification_status=verification_status,
            )
            self.session.add(brand)
            self.session.flush()

        assoc = self.session.execute(
            select(BrandBusinessAssociationEntity).where(
                BrandBusinessAssociationEntity.brand_id == brand.id,
                BrandBusinessAssociationEntity.identity_id == identity_id,
                BrandBusinessAssociationEntity.source == source,
            )
        ).scalar_one_or_none()
        if assoc is None:
            assoc = BrandBusinessAssociationEntity(
                id=str(uuid4()),
                brand_id=brand.id,
                identity_id=identity_id,
                evidence_type=evidence_type,
                evidence_detail=evidence_detail,
                source=source,
                verification_status=verification_status,
            )
            self.session.add(assoc)
        return brand, assoc

    def ensure_relationship(
        self,
        *,
        source_identity_id: str,
        target_identity_id: Optional[str],
        unresolved_target_name: Optional[str],
        relationship_type: str,
        source: str,
        evidence: Optional[str],
        verification_status: str,
    ) -> tuple[BusinessRelationshipEntity, bool]:
        if target_identity_id is not None:
            existing = self.session.execute(
                select(BusinessRelationshipEntity).where(
                    BusinessRelationshipEntity.source_identity_id == source_identity_id,
                    BusinessRelationshipEntity.target_identity_id == target_identity_id,
                    BusinessRelationshipEntity.relationship_type == relationship_type,
                    BusinessRelationshipEntity.source == source,
                )
            ).scalar_one_or_none()
        else:
            unres_norm = normalize_commercial_text(unresolved_target_name)
            existing = self.session.execute(
                select(BusinessRelationshipEntity).where(
                    BusinessRelationshipEntity.source_identity_id == source_identity_id,
                    BusinessRelationshipEntity.target_identity_id.is_(None),
                    BusinessRelationshipEntity.unresolved_target_name_normalized
                    == unres_norm,
                    BusinessRelationshipEntity.relationship_type == relationship_type,
                    BusinessRelationshipEntity.source == source,
                )
            ).scalar_one_or_none()

        if existing is not None:
            clean_ev = evidence.strip() if evidence else None
            if clean_ev:
                if clean_ev.startswith("ANVISA ") and (
                    existing.evidence or ""
                ).startswith("ANVISA "):
                    existing.evidence = clean_ev
                else:
                    parts = [
                        part.strip()
                        for part in (existing.evidence or "").split(" | ")
                        if part.strip()
                    ]
                    if clean_ev not in parts:
                        parts.append(clean_ev)
                        existing.evidence = " | ".join(parts)
            return existing, False

        entity = BusinessRelationshipEntity(
            id=str(uuid4()),
            source_identity_id=source_identity_id,
            target_identity_id=target_identity_id,
            unresolved_target_name=(
                unresolved_target_name.strip() if unresolved_target_name else None
            ),
            unresolved_target_name_normalized=(
                normalize_commercial_text(unresolved_target_name)
                if unresolved_target_name
                else None
            ),
            relationship_type=relationship_type,
            source=source,
            evidence=evidence,
            verification_status=verification_status,
        )
        self.session.add(entity)
        return entity, True

    def create_identity(
        self,
        *,
        cnpj: Optional[str],
        external_id_type: Optional[str] = None,
        external_id_value: Optional[str] = None,
        reference_name: str,
        country: Optional[str],
        source: str,
        status: str,
        verification_status: str,
        now: datetime,
        last_official_sync_at: Optional[datetime] = None,
        source_updated_at: Optional[str] = None,
    ) -> BusinessIdentityEntity:
        clean_ref = reference_name.strip()
        entity = BusinessIdentityEntity(
            id=str(uuid4()),
            cnpj=cnpj,
            external_id_type=external_id_type,
            external_id_value=external_id_value,
            reference_name=clean_ref,
            reference_name_normalized=normalize_commercial_text(clean_ref),
            country=country,
            source=source,
            status=status,
            verification_status=verification_status,
            first_seen_at=now,
            last_seen_at=now,
            last_official_sync_at=last_official_sync_at,
            source_updated_at=source_updated_at,
        )
        self.session.add(entity)
        self.session.flush()
        return entity

    def reconcile_official_cnpj_identity(
        self,
        *,
        cnpj: str,
        official_legal_name: str,
        official_source: str,
        now: datetime,
        source_updated_at: Optional[str] = None,
        country: str = "BRASIL",
        is_historical_change_confirmed: bool = False,
    ) -> tuple[BusinessIdentityEntity, bool, bool]:
        clean_name = official_legal_name.strip()
        clean_norm = normalize_commercial_text(clean_name)
        existing = self.get_by_cnpj(cnpj)

        if existing is None:
            identity = self.create_identity(
                cnpj=cnpj,
                reference_name=clean_name,
                country=country,
                source=official_source,
                status=IdentityStatus.ACTIVE.value,
                verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                now=now,
                last_official_sync_at=now,
                source_updated_at=source_updated_at,
            )
            self.ensure_name(
                identity_id=identity.id,
                name=clean_name,
                name_type=BusinessNameType.LEGAL_NAME.value,
                source=official_source,
                verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                is_primary=True,
                observed_at=now,
                source_reference=source_updated_at,
            )
            return identity, True, False

        name_changed = False
        previous_ref = existing.reference_name
        previous_norm = normalize_commercial_text(previous_ref)
        was_official = (
            existing.source
            in (
                KnowledgeSource.ANVISA_DRUGS.value,
                KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
            )
            and existing.last_official_sync_at is not None
        )

        if previous_norm != clean_norm:
            if not was_official:
                self.ensure_name(
                    identity_id=existing.id,
                    name=previous_ref,
                    name_type=BusinessNameType.LEGACY_INDETERMINATE.value,
                    source=existing.source,
                    verification_status=existing.verification_status,
                    is_primary=False,
                    observed_at=existing.last_seen_at,
                    source_reference=existing.source_updated_at,
                )
                for current_primary in self.list_names_for_identity(existing.id):
                    if current_primary.is_primary:
                        current_primary.is_primary = False
                existing.reference_name = clean_name
                existing.reference_name_normalized = clean_norm
                existing.source = official_source
                if source_updated_at:
                    existing.source_updated_at = source_updated_at
                self.ensure_name(
                    identity_id=existing.id,
                    name=clean_name,
                    name_type=BusinessNameType.LEGAL_NAME.value,
                    source=official_source,
                    verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                    is_primary=True,
                    observed_at=now,
                    source_reference=source_updated_at,
                )
            elif is_historical_change_confirmed or (
                existing.source == official_source
                and source_updated_at
                and existing.source_updated_at
                and source_updated_at != existing.source_updated_at
            ):
                name_changed = True
                self.ensure_name(
                    identity_id=existing.id,
                    name=previous_ref,
                    name_type=BusinessNameType.PREVIOUS_NAME.value,
                    source=existing.source,
                    verification_status=existing.verification_status,
                    is_primary=False,
                    observed_at=existing.last_seen_at,
                    source_reference=existing.source_updated_at,
                )
                for current_primary in self.list_names_for_identity(existing.id):
                    if current_primary.is_primary:
                        current_primary.is_primary = False
                existing.reference_name = clean_name
                existing.reference_name_normalized = clean_norm
                existing.source = official_source
                if source_updated_at:
                    existing.source_updated_at = source_updated_at
                self.ensure_name(
                    identity_id=existing.id,
                    name=clean_name,
                    name_type=BusinessNameType.LEGAL_NAME.value,
                    source=official_source,
                    verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                    is_primary=True,
                    observed_at=now,
                    source_reference=source_updated_at,
                )
            else:
                new_is_truncated_prefix = previous_norm.startswith(clean_norm) and len(
                    previous_ref
                ) > len(clean_name)
                old_is_truncated_prefix = clean_norm.startswith(previous_norm) and len(
                    clean_name
                ) > len(previous_ref)
                prefer_new = not new_is_truncated_prefix and (
                    old_is_truncated_prefix
                    or official_source == KnowledgeSource.ANVISA_MEDICAL_DEVICES.value
                )
                if prefer_new:
                    for current_name in self.list_names_for_identity(existing.id):
                        if current_name.is_primary:
                            current_name.is_primary = False
                            if (
                                current_name.name_type
                                == BusinessNameType.LEGAL_NAME.value
                            ):
                                current_name.name_type = (
                                    BusinessNameType.OFFICIAL_VARIANT.value
                                )
                    self.ensure_name(
                        identity_id=existing.id,
                        name=previous_ref,
                        name_type=BusinessNameType.OFFICIAL_VARIANT.value,
                        source=existing.source,
                        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                        is_primary=False,
                        observed_at=existing.last_seen_at,
                        source_reference=existing.source_updated_at,
                    )
                    existing.reference_name = clean_name
                    existing.reference_name_normalized = clean_norm
                    existing.source = official_source
                    if source_updated_at:
                        existing.source_updated_at = source_updated_at
                    self.ensure_name(
                        identity_id=existing.id,
                        name=clean_name,
                        name_type=BusinessNameType.LEGAL_NAME.value,
                        source=official_source,
                        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                        is_primary=True,
                        observed_at=now,
                        source_reference=source_updated_at,
                    )
                else:
                    self.ensure_name(
                        identity_id=existing.id,
                        name=clean_name,
                        name_type=BusinessNameType.OFFICIAL_VARIANT.value,
                        source=official_source,
                        verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                        is_primary=False,
                        observed_at=now,
                        source_reference=source_updated_at,
                    )
        else:
            existing.source = official_source
            if source_updated_at:
                existing.source_updated_at = source_updated_at
            self.ensure_name(
                identity_id=existing.id,
                name=clean_name,
                name_type=BusinessNameType.LEGAL_NAME.value,
                source=official_source,
                verification_status=VerificationStatus.OFFICIAL_MATCH.value,
                is_primary=True,
                observed_at=now,
                source_reference=source_updated_at,
            )

        existing.status = IdentityStatus.ACTIVE.value
        existing.verification_status = VerificationStatus.OFFICIAL_MATCH.value
        existing.country = existing.country or country
        existing.last_seen_at = now
        existing.last_official_sync_at = now
        return existing, False, name_changed

    def add_import_batch(self, batch: KnowledgeImportBatchEntity) -> None:
        self.session.add(batch)
