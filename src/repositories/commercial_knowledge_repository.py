# pylint: disable=E1102:not-callable

import json
import re
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    BusinessNameType,
    EvidenceScope,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    ValidityStatus,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BrandBusinessAssociationEntity,
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    CommercialBrandEntity,
    CommercialCurationEventEntity,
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
        self, name_norm: str, *, active_only: bool = True
    ) -> list[tuple[BusinessNameEntity, BusinessIdentityEntity]]:
        stmt = (
            select(BusinessNameEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessNameEntity.identity_id,
            )
            .where(BusinessNameEntity.name_normalized == name_norm)
        )
        if active_only:
            stmt = stmt.where(
                BusinessNameEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1]) for r in rows]

    def find_names_by_compact(
        self, name_compact: str, *, active_only: bool = True
    ) -> list[tuple[BusinessNameEntity, BusinessIdentityEntity]]:
        stmt = (
            select(BusinessNameEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessNameEntity.identity_id,
            )
            .where(BusinessNameEntity.name_compact == name_compact)
        )
        if active_only:
            stmt = stmt.where(
                BusinessNameEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1]) for r in rows]

    def find_aliases_by_normalized(
        self, alias_norm: str, *, active_only: bool = True
    ) -> list[tuple[BusinessAliasEntity, BusinessIdentityEntity]]:
        stmt = (
            select(BusinessAliasEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessAliasEntity.identity_id,
            )
            .where(BusinessAliasEntity.alias_normalized == alias_norm)
        )
        if active_only:
            stmt = stmt.where(
                BusinessAliasEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1]) for r in rows]

    def find_aliases_by_compact(
        self, alias_compact: str, *, active_only: bool = True
    ) -> list[tuple[BusinessAliasEntity, BusinessIdentityEntity]]:
        stmt = (
            select(BusinessAliasEntity, BusinessIdentityEntity)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessAliasEntity.identity_id,
            )
            .where(BusinessAliasEntity.alias_compact == alias_compact)
        )
        if active_only:
            stmt = stmt.where(
                BusinessAliasEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1]) for r in rows]

    def find_brand_associations_by_normalized(
        self, brand_norm: str, *, active_only: bool = True
    ) -> list[
        tuple[
            CommercialBrandEntity,
            BrandBusinessAssociationEntity,
            BusinessIdentityEntity,
        ]
    ]:
        stmt = (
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
        )
        if active_only:
            stmt = stmt.where(
                CommercialBrandEntity.is_active.is_(True),
                BrandBusinessAssociationEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1], r[2]) for r in rows]

    def find_brand_associations_by_compact(
        self, brand_compact: str, *, active_only: bool = True
    ) -> list[
        tuple[
            CommercialBrandEntity,
            BrandBusinessAssociationEntity,
            BusinessIdentityEntity,
        ]
    ]:
        stmt = (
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
        )
        if active_only:
            stmt = stmt.where(
                CommercialBrandEntity.is_active.is_(True),
                BrandBusinessAssociationEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1], r[2]) for r in rows]

    def list_names_for_identity(
        self, identity_id: str, *, active_only: bool = True
    ) -> list[BusinessNameEntity]:
        stmt = select(BusinessNameEntity).where(
            BusinessNameEntity.identity_id == identity_id
        )
        if active_only:
            stmt = stmt.where(BusinessNameEntity.is_active.is_(True))
        stmt = stmt.order_by(
            BusinessNameEntity.is_primary.desc(), BusinessNameEntity.name
        )
        return list(self.session.execute(stmt).scalars().all())

    def list_aliases_for_identity(
        self, identity_id: str, *, active_only: bool = True
    ) -> list[BusinessAliasEntity]:
        stmt = select(BusinessAliasEntity).where(
            BusinessAliasEntity.identity_id == identity_id
        )
        if active_only:
            stmt = stmt.where(BusinessAliasEntity.is_active.is_(True))
        stmt = stmt.order_by(BusinessAliasEntity.alias)
        return list(self.session.execute(stmt).scalars().all())

    def list_relationships_from(
        self, identity_id: str, *, active_only: bool = True
    ) -> list[BusinessRelationshipEntity]:
        stmt = select(BusinessRelationshipEntity).where(
            BusinessRelationshipEntity.source_identity_id == identity_id
        )
        if active_only:
            stmt = stmt.where(BusinessRelationshipEntity.is_active.is_(True))
        stmt = stmt.order_by(BusinessRelationshipEntity.created_at)
        return list(self.session.execute(stmt).scalars().all())

    def list_relationships_to(
        self, identity_id: str, *, active_only: bool = True
    ) -> list[BusinessRelationshipEntity]:
        stmt = select(BusinessRelationshipEntity).where(
            BusinessRelationshipEntity.target_identity_id == identity_id
        )
        if active_only:
            stmt = stmt.where(BusinessRelationshipEntity.is_active.is_(True))
        stmt = stmt.order_by(BusinessRelationshipEntity.created_at)
        return list(self.session.execute(stmt).scalars().all())

    def list_brand_associations_for_identity(
        self, identity_id: str, *, active_only: bool = True
    ) -> list[tuple[CommercialBrandEntity, BrandBusinessAssociationEntity]]:
        stmt = (
            select(CommercialBrandEntity, BrandBusinessAssociationEntity)
            .join(
                BrandBusinessAssociationEntity,
                BrandBusinessAssociationEntity.brand_id == CommercialBrandEntity.id,
            )
            .where(BrandBusinessAssociationEntity.identity_id == identity_id)
        )
        if active_only:
            stmt = stmt.where(
                CommercialBrandEntity.is_active.is_(True),
                BrandBusinessAssociationEntity.is_active.is_(True),
            )
        stmt = stmt.order_by(CommercialBrandEntity.brand_name)
        rows = self.session.execute(stmt).all()
        return [(r[0], r[1]) for r in rows]

    def get_name(self, name_id: str) -> Optional[BusinessNameEntity]:
        return self.session.get(BusinessNameEntity, name_id)

    def get_alias(self, alias_id: str) -> Optional[BusinessAliasEntity]:
        return self.session.get(BusinessAliasEntity, alias_id)

    def get_brand_association(
        self, association_id: str
    ) -> Optional[BrandBusinessAssociationEntity]:
        return self.session.get(BrandBusinessAssociationEntity, association_id)

    def get_relationship(
        self, relationship_id: str
    ) -> Optional[BusinessRelationshipEntity]:
        return self.session.get(BusinessRelationshipEntity, relationship_id)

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

    def create_manual_relationship(
        self,
        *,
        source_identity_id: str,
        target_identity_id: Optional[str],
        unresolved_target_name: Optional[str] = None,
        relationship_type: str,
        relationship_type_detail: Optional[str] = None,
        source: str,
        evidence: Optional[str],
        verification_status: str,
        validity_status: str = ValidityStatus.UNKNOWN.value,
        evidence_scope: str = EvidenceScope.UNDETERMINED.value,
        scope_detail: Optional[str] = None,
        temporal_reference: Optional[str] = None,
        is_event: bool = False,
        event_date: Optional[str] = None,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
    ) -> BusinessRelationshipEntity:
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
            relationship_type_detail=(
                relationship_type_detail.strip() if relationship_type_detail else None
            ),
            source=source,
            evidence=evidence,
            verification_status=verification_status,
            validity_status=validity_status,
            evidence_scope=evidence_scope,
            scope_detail=scope_detail.strip() if scope_detail else None,
            temporal_reference=(
                temporal_reference.strip() if temporal_reference else None
            ),
            is_event=is_event,
            event_date=event_date.strip() if event_date else None,
            valid_from=valid_from.strip() if valid_from else None,
            valid_until=valid_until.strip() if valid_until else None,
        )
        self.session.add(entity)
        return entity

    def find_reciprocal_relationships(
        self, source_identity_id: str, target_identity_id: Optional[str]
    ) -> list[BusinessRelationshipEntity]:
        if not target_identity_id:
            return []
        return list(
            self.session.execute(
                select(BusinessRelationshipEntity)
                .where(
                    BusinessRelationshipEntity.source_identity_id == target_identity_id,
                    BusinessRelationshipEntity.target_identity_id == source_identity_id,
                    BusinessRelationshipEntity.is_active.is_(True),
                )
                .order_by(BusinessRelationshipEntity.created_at.asc())
            )
            .scalars()
            .all()
        )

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

    def record_curation_event(
        self,
        *,
        entity_type: str,
        entity_id: str,
        identity_id: Optional[str],
        action: str,
        previous_state: Optional[dict] = None,
        new_state: Optional[dict] = None,
        evidence: Optional[str] = None,
        reason: Optional[str] = None,
        context_conference_id: Optional[str] = None,
        context_item_id: Optional[str] = None,
    ) -> CommercialCurationEventEntity:
        event = CommercialCurationEventEntity(
            id=str(uuid4()),
            entity_type=entity_type,
            entity_id=entity_id,
            identity_id=identity_id,
            action=action,
            previous_state_json=(
                json.dumps(previous_state, ensure_ascii=False, sort_keys=True)
                if previous_state is not None
                else None
            ),
            new_state_json=(
                json.dumps(new_state, ensure_ascii=False, sort_keys=True)
                if new_state is not None
                else None
            ),
            evidence=evidence,
            reason=reason,
            context_conference_id=context_conference_id,
            context_item_id=context_item_id,
        )
        self.session.add(event)
        return event

    def list_curation_events_for_identity(
        self, identity_id: str, *, limit: int = 50
    ) -> list[CommercialCurationEventEntity]:
        return list(
            self.session.execute(
                select(CommercialCurationEventEntity)
                .where(CommercialCurationEventEntity.identity_id == identity_id)
                .order_by(CommercialCurationEventEntity.created_at.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )

    def list_active_identities_for_alias_norm(
        self, alias_norm: str, *, exclude_identity_id: Optional[str] = None
    ) -> list[BusinessIdentityEntity]:
        if not alias_norm:
            return []
        stmt = (
            select(BusinessIdentityEntity)
            .join(
                BusinessAliasEntity,
                BusinessAliasEntity.identity_id == BusinessIdentityEntity.id,
            )
            .where(
                BusinessAliasEntity.alias_normalized == alias_norm,
                BusinessAliasEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
            .distinct()
            .order_by(BusinessIdentityEntity.reference_name)
        )
        if exclude_identity_id:
            stmt = stmt.where(BusinessIdentityEntity.id != exclude_identity_id)
        return list(self.session.execute(stmt).scalars().all())

    def list_active_identities_for_brand_norm(
        self, brand_norm: str, *, exclude_identity_id: Optional[str] = None
    ) -> list[BusinessIdentityEntity]:
        if not brand_norm:
            return []
        stmt = (
            select(BusinessIdentityEntity)
            .join(
                BrandBusinessAssociationEntity,
                BrandBusinessAssociationEntity.identity_id == BusinessIdentityEntity.id,
            )
            .join(
                CommercialBrandEntity,
                CommercialBrandEntity.id == BrandBusinessAssociationEntity.brand_id,
            )
            .where(
                CommercialBrandEntity.brand_name_normalized == brand_norm,
                CommercialBrandEntity.is_active.is_(True),
                BrandBusinessAssociationEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
            .distinct()
            .order_by(BusinessIdentityEntity.reference_name)
        )
        if exclude_identity_id:
            stmt = stmt.where(BusinessIdentityEntity.id != exclude_identity_id)
        return list(self.session.execute(stmt).scalars().all())

    def get_shared_alias_norms(self) -> set[str]:
        rows = self.session.execute(
            select(BusinessAliasEntity.alias_normalized)
            .join(
                BusinessIdentityEntity,
                BusinessIdentityEntity.id == BusinessAliasEntity.identity_id,
            )
            .where(
                BusinessAliasEntity.is_active.is_(True),
                BusinessIdentityEntity.is_active.is_(True),
            )
            .group_by(BusinessAliasEntity.alias_normalized)
            .having(func.count(func.distinct(BusinessAliasEntity.identity_id)) > 1)
        ).scalars()
        return set(rows.all())

    def get_summary_counts(self) -> dict[str, int]:
        identities_total = (
            self.session.execute(
                select(func.count(BusinessIdentityEntity.id)).where(
                    BusinessIdentityEntity.is_active.is_(True)
                )
            ).scalar_one()
            or 0
        )
        unverified_identities = (
            self.session.execute(
                select(func.count(BusinessIdentityEntity.id)).where(
                    BusinessIdentityEntity.is_active.is_(True),
                    BusinessIdentityEntity.verification_status
                    == VerificationStatus.UNVERIFIED.value,
                )
            ).scalar_one()
            or 0
        )
        ambiguous_aliases = len(self.get_shared_alias_norms())
        relationships_missing_target = (
            self.session.execute(
                select(func.count(BusinessRelationshipEntity.id)).where(
                    BusinessRelationshipEntity.is_active.is_(True),
                    BusinessRelationshipEntity.target_identity_id.is_(None),
                )
            ).scalar_one()
            or 0
        )
        relationships_unverified = (
            self.session.execute(
                select(func.count(BusinessRelationshipEntity.id)).where(
                    BusinessRelationshipEntity.is_active.is_(True),
                    BusinessRelationshipEntity.verification_status
                    == VerificationStatus.UNVERIFIED.value,
                )
            ).scalar_one()
            or 0
        )
        relationships_unclassified = (
            self.session.execute(
                select(func.count(BusinessRelationshipEntity.id)).where(
                    BusinessRelationshipEntity.is_active.is_(True),
                    BusinessRelationshipEntity.relationship_type
                    == RelationshipType.LEGACY_UNTYPED.value,
                )
            ).scalar_one()
            or 0
        )
        relationships_unknown_validity = (
            self.session.execute(
                select(func.count(BusinessRelationshipEntity.id)).where(
                    BusinessRelationshipEntity.is_active.is_(True),
                    BusinessRelationshipEntity.validity_status
                    == ValidityStatus.UNKNOWN.value,
                )
            ).scalar_one()
            or 0
        )
        relationships_ended_or_inactive = (
            self.session.execute(
                select(func.count(BusinessRelationshipEntity.id)).where(
                    or_(
                        BusinessRelationshipEntity.is_active.is_(False),
                        BusinessRelationshipEntity.validity_status
                        == ValidityStatus.ENDED.value,
                    )
                )
            ).scalar_one()
            or 0
        )
        brands_total = (
            self.session.execute(
                select(
                    func.count(func.distinct(BrandBusinessAssociationEntity.brand_id))
                ).where(BrandBusinessAssociationEntity.is_active.is_(True))
            ).scalar_one()
            or 0
        )
        return {
            "identities_total": int(identities_total),
            "unverified_identities": int(unverified_identities),
            "ambiguous_aliases": int(ambiguous_aliases),
            "unresolved_relationships": int(relationships_missing_target),
            "relationships_missing_target": int(relationships_missing_target),
            "relationships_unverified": int(relationships_unverified),
            "relationships_unclassified": int(relationships_unclassified),
            "relationships_unknown_validity": int(relationships_unknown_validity),
            "relationships_ended_or_inactive": int(relationships_ended_or_inactive),
            "brands_total": int(brands_total),
        }

    @staticmethod
    def _word_boundary_match(column, token: str):
        return (" " + column + " ").like(f"% {token} %")

    @staticmethod
    def _has_all_whole_words(text_norm: str, query_tokens: list[str]) -> bool:
        if not text_norm or not query_tokens:
            return False
        words = set(text_norm.split())
        return all(tok in words for tok in query_tokens)

    def _compute_identity_relevance_tier(
        self,
        *,
        identity: BusinessIdentityEntity,
        raw_q: str,
        q_norm: str,
        q_digits: str,
        q_tokens: list[str],
        search_type: str,
        names: list[BusinessNameEntity],
        aliases: list[BusinessAliasEntity],
        brands: list[CommercialBrandEntity],
    ) -> int:
        raw_cf = raw_q.strip().casefold()

        if q_digits and identity.cnpj == q_digits and search_type in ("all", "cnpj"):
            return 1

        if search_type in ("all", "name"):
            if identity.reference_name.strip().casefold() == raw_cf:
                return 2
            if any(n.name.strip().casefold() == raw_cf for n in names):
                return 2
        if search_type in ("all", "alias"):
            if any(a.alias.strip().casefold() == raw_cf for a in aliases):
                return 2

        if q_norm:
            if search_type in ("all", "name"):
                if identity.reference_name_normalized == q_norm or any(
                    n.name_normalized == q_norm for n in names
                ):
                    return 3
            if search_type in ("all", "alias"):
                if any(a.alias_normalized == q_norm for a in aliases):
                    return 3
            if search_type in ("all", "brand"):
                if any(b.brand_name_normalized == q_norm for b in brands):
                    return 3

            if search_type in ("all", "name"):
                if self._has_all_whole_words(
                    identity.reference_name_normalized, q_tokens
                ) or any(
                    self._has_all_whole_words(n.name_normalized, q_tokens)
                    for n in names
                ):
                    return 4
            if search_type in ("all", "alias"):
                if any(
                    self._has_all_whole_words(a.alias_normalized, q_tokens)
                    for a in aliases
                ):
                    return 4
            if search_type in ("all", "brand"):
                if any(
                    self._has_all_whole_words(b.brand_name_normalized, q_tokens)
                    for b in brands
                ):
                    return 4

        return 5

    def search_identities(
        self,
        *,
        q: Optional[str] = None,
        search_type: str = "all",
        source: Optional[str] = None,
        verification_status: Optional[str] = None,
        pending_filter: str = "all",
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[BusinessIdentityEntity], int]:
        stmt = select(BusinessIdentityEntity)

        if not include_inactive:
            stmt = stmt.where(BusinessIdentityEntity.is_active.is_(True))

        if source:
            stmt = stmt.where(BusinessIdentityEntity.source == source)

        if verification_status:
            stmt = stmt.where(
                BusinessIdentityEntity.verification_status == verification_status
            )

        if pending_filter == "unverified":
            stmt = stmt.where(
                or_(
                    BusinessIdentityEntity.verification_status
                    == VerificationStatus.UNVERIFIED.value,
                    exists().where(
                        BusinessAliasEntity.identity_id == BusinessIdentityEntity.id,
                        BusinessAliasEntity.is_active.is_(True),
                        BusinessAliasEntity.verification_status
                        == VerificationStatus.UNVERIFIED.value,
                    ),
                    exists().where(
                        BrandBusinessAssociationEntity.identity_id
                        == BusinessIdentityEntity.id,
                        BrandBusinessAssociationEntity.is_active.is_(True),
                        BrandBusinessAssociationEntity.verification_status
                        == VerificationStatus.UNVERIFIED.value,
                    ),
                )
            )
        elif pending_filter == "ambiguous":
            shared_norms = self.get_shared_alias_norms()
            amb_clauses = [
                BusinessIdentityEntity.verification_status
                == VerificationStatus.AMBIGUOUS.value,
                exists().where(
                    BusinessAliasEntity.identity_id == BusinessIdentityEntity.id,
                    BusinessAliasEntity.is_active.is_(True),
                    BusinessAliasEntity.verification_status
                    == VerificationStatus.AMBIGUOUS.value,
                ),
            ]
            if shared_norms:
                amb_clauses.append(
                    exists().where(
                        BusinessAliasEntity.identity_id == BusinessIdentityEntity.id,
                        BusinessAliasEntity.is_active.is_(True),
                        BusinessAliasEntity.alias_normalized.in_(shared_norms),
                    )
                )
            stmt = stmt.where(or_(*amb_clauses))
        elif pending_filter == "unresolved_relationships":
            stmt = stmt.where(
                exists().where(
                    BusinessRelationshipEntity.source_identity_id
                    == BusinessIdentityEntity.id,
                    BusinessRelationshipEntity.is_active.is_(True),
                    BusinessRelationshipEntity.target_identity_id.is_(None),
                )
            )
        elif pending_filter == "legacy_indeterminate":
            stmt = stmt.where(
                exists().where(
                    BusinessNameEntity.identity_id == BusinessIdentityEntity.id,
                    BusinessNameEntity.is_active.is_(True),
                    BusinessNameEntity.name_type
                    == BusinessNameType.LEGACY_INDETERMINATE.value,
                )
            )

        raw_q = (q or "").strip()
        if not raw_q:
            total = (
                self.session.execute(
                    select(func.count()).select_from(stmt.subquery())
                ).scalar_one()
                or 0
            )
            offset = max(0, (page - 1) * page_size)
            items = list(
                self.session.execute(
                    stmt.order_by(
                        BusinessIdentityEntity.is_active.desc(),
                        BusinessIdentityEntity.reference_name.asc(),
                    )
                    .offset(offset)
                    .limit(page_size)
                )
                .scalars()
                .all()
            )
            return items, int(total)

        q_norm = normalize_commercial_text(raw_q)
        q_digits = re.sub(r"\D", "", raw_q)
        q_tokens = q_norm.split() if q_norm else []
        is_short_query = bool(q_norm) and len(q_norm) <= 3

        def _text_predicate(col):
            if not q_norm:
                return col.like(f"%{raw_q.lower()}%")
            if is_short_query:
                return self._word_boundary_match(col, q_norm)
            return col.like(f"%{q_norm}%")

        name_exists = select(BusinessNameEntity.id).where(
            BusinessNameEntity.identity_id == BusinessIdentityEntity.id,
            _text_predicate(BusinessNameEntity.name_normalized),
        )
        alias_exists = select(BusinessAliasEntity.id).where(
            BusinessAliasEntity.identity_id == BusinessIdentityEntity.id,
            _text_predicate(BusinessAliasEntity.alias_normalized),
        )
        brand_exists = (
            select(BrandBusinessAssociationEntity.id)
            .join(
                CommercialBrandEntity,
                CommercialBrandEntity.id == BrandBusinessAssociationEntity.brand_id,
            )
            .where(
                BrandBusinessAssociationEntity.identity_id == BusinessIdentityEntity.id,
                _text_predicate(CommercialBrandEntity.brand_name_normalized),
            )
        )
        if not include_inactive:
            name_exists = name_exists.where(BusinessNameEntity.is_active.is_(True))
            alias_exists = alias_exists.where(BusinessAliasEntity.is_active.is_(True))
            brand_exists = brand_exists.where(
                BrandBusinessAssociationEntity.is_active.is_(True),
                CommercialBrandEntity.is_active.is_(True),
            )

        cnpj_clause = (
            BusinessIdentityEntity.cnpj.like(f"%{q_digits}%") if q_digits else None
        )
        name_clause = or_(
            _text_predicate(BusinessIdentityEntity.reference_name_normalized),
            exists(name_exists),
        )
        alias_clause = exists(alias_exists)
        brand_clause = exists(brand_exists)

        if search_type == "cnpj":
            stmt = stmt.where(
                cnpj_clause
                if cnpj_clause is not None
                else BusinessIdentityEntity.id == "__never__"
            )
        elif search_type == "name":
            stmt = stmt.where(name_clause)
        elif search_type == "alias":
            stmt = stmt.where(alias_clause)
        elif search_type == "brand":
            stmt = stmt.where(brand_clause)
        else:
            clauses = [name_clause, alias_clause, brand_clause]
            if cnpj_clause is not None:
                clauses.append(cnpj_clause)
            stmt = stmt.where(or_(*clauses))

        candidates = list(self.session.execute(stmt).scalars().all())
        if not candidates:
            return [], 0

        cand_ids = [c.id for c in candidates]
        names_by_id: dict[str, list[BusinessNameEntity]] = {cid: [] for cid in cand_ids}
        aliases_by_id: dict[str, list[BusinessAliasEntity]] = {
            cid: [] for cid in cand_ids
        }
        brands_by_id: dict[str, list[CommercialBrandEntity]] = {
            cid: [] for cid in cand_ids
        }

        name_stmt = select(BusinessNameEntity).where(
            BusinessNameEntity.identity_id.in_(cand_ids)
        )
        alias_stmt = select(BusinessAliasEntity).where(
            BusinessAliasEntity.identity_id.in_(cand_ids)
        )
        brand_stmt = (
            select(BrandBusinessAssociationEntity.identity_id, CommercialBrandEntity)
            .join(
                CommercialBrandEntity,
                CommercialBrandEntity.id == BrandBusinessAssociationEntity.brand_id,
            )
            .where(BrandBusinessAssociationEntity.identity_id.in_(cand_ids))
        )
        if not include_inactive:
            name_stmt = name_stmt.where(BusinessNameEntity.is_active.is_(True))
            alias_stmt = alias_stmt.where(BusinessAliasEntity.is_active.is_(True))
            brand_stmt = brand_stmt.where(
                BrandBusinessAssociationEntity.is_active.is_(True),
                CommercialBrandEntity.is_active.is_(True),
            )

        for n_row in self.session.execute(name_stmt).scalars().all():
            names_by_id[n_row.identity_id].append(n_row)
        for a_row in self.session.execute(alias_stmt).scalars().all():
            aliases_by_id[a_row.identity_id].append(a_row)
        for iid, b_row in self.session.execute(brand_stmt).all():
            brands_by_id[iid].append(b_row)

        ranked = sorted(
            candidates,
            key=lambda item: (
                0 if item.is_active else 1,
                self._compute_identity_relevance_tier(
                    identity=item,
                    raw_q=raw_q,
                    q_norm=q_norm,
                    q_digits=q_digits,
                    q_tokens=q_tokens,
                    search_type=search_type,
                    names=names_by_id[item.id],
                    aliases=aliases_by_id[item.id],
                    brands=brands_by_id[item.id],
                ),
                item.reference_name.casefold(),
            ),
        )
        total = len(ranked)
        offset = max(0, (page - 1) * page_size)
        return ranked[offset : offset + page_size], total

    def list_pending_relationships(
        self,
        *,
        review_filter: str = "all_reviewable",
        q: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        include_inactive: bool = False,
    ) -> tuple[list[BusinessRelationshipEntity], int]:
        stmt = select(BusinessRelationshipEntity)

        if review_filter == "missing_target":
            stmt = stmt.where(
                BusinessRelationshipEntity.is_active.is_(True),
                BusinessRelationshipEntity.target_identity_id.is_(None),
            )
        elif review_filter == "unverified":
            stmt = stmt.where(
                BusinessRelationshipEntity.is_active.is_(True),
                BusinessRelationshipEntity.verification_status
                == VerificationStatus.UNVERIFIED.value,
            )
        elif review_filter == "unclassified":
            stmt = stmt.where(
                BusinessRelationshipEntity.is_active.is_(True),
                BusinessRelationshipEntity.relationship_type
                == RelationshipType.LEGACY_UNTYPED.value,
            )
        elif review_filter == "unknown_validity":
            stmt = stmt.where(
                BusinessRelationshipEntity.is_active.is_(True),
                BusinessRelationshipEntity.validity_status
                == ValidityStatus.UNKNOWN.value,
            )
        elif review_filter == "ended_or_inactive":
            stmt = stmt.where(
                or_(
                    BusinessRelationshipEntity.is_active.is_(False),
                    BusinessRelationshipEntity.validity_status
                    == ValidityStatus.ENDED.value,
                )
            )
        elif review_filter == "all":
            if not include_inactive:
                stmt = stmt.where(BusinessRelationshipEntity.is_active.is_(True))
        else:
            stmt = stmt.where(
                BusinessRelationshipEntity.is_active.is_(True),
                or_(
                    BusinessRelationshipEntity.target_identity_id.is_(None),
                    BusinessRelationshipEntity.verification_status
                    == VerificationStatus.UNVERIFIED.value,
                    BusinessRelationshipEntity.relationship_type
                    == RelationshipType.LEGACY_UNTYPED.value,
                    BusinessRelationshipEntity.validity_status
                    == ValidityStatus.UNKNOWN.value,
                ),
            )

        raw_q = (q or "").strip()
        if raw_q:
            q_norm = normalize_commercial_text(raw_q)
            like_norm = f"%{q_norm}%" if q_norm else f"%{raw_q.lower()}%"
            q_digits = re.sub(r"\D", "", raw_q)
            src_match = exists().where(
                BusinessIdentityEntity.id
                == BusinessRelationshipEntity.source_identity_id,
                or_(
                    BusinessIdentityEntity.reference_name_normalized.like(like_norm),
                    (
                        BusinessIdentityEntity.cnpj.like(f"%{q_digits}%")
                        if q_digits
                        else BusinessIdentityEntity.id == "__never__"
                    ),
                ),
            )
            tgt_match = exists().where(
                BusinessIdentityEntity.id
                == BusinessRelationshipEntity.target_identity_id,
                or_(
                    BusinessIdentityEntity.reference_name_normalized.like(like_norm),
                    (
                        BusinessIdentityEntity.cnpj.like(f"%{q_digits}%")
                        if q_digits
                        else BusinessIdentityEntity.id == "__never__"
                    ),
                ),
            )
            stmt = stmt.where(
                or_(
                    src_match,
                    tgt_match,
                    BusinessRelationshipEntity.unresolved_target_name_normalized.like(
                        like_norm
                    ),
                    BusinessRelationshipEntity.evidence.ilike(f"%{raw_q}%"),
                )
            )

        total = (
            self.session.execute(
                select(func.count()).select_from(stmt.subquery())
            ).scalar_one()
            or 0
        )
        offset = max(0, (page - 1) * page_size)
        rows = list(
            self.session.execute(
                stmt.order_by(
                    BusinessRelationshipEntity.target_identity_id.is_(None).desc(),
                    (
                        BusinessRelationshipEntity.verification_status
                        == VerificationStatus.UNVERIFIED.value
                    ).desc(),
                    BusinessRelationshipEntity.created_at.desc(),
                )
                .offset(offset)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return rows, int(total)
