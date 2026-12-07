# pylint: disable=E1102:not-callable

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.infra.db.settings.base import Base


class BusinessIdentityEntity(Base):
    __tablename__ = "business_identities"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    cnpj: Mapped[str | None] = mapped_column(String(14), nullable=True, unique=True)
    external_id_type: Mapped[str | None] = mapped_column(String, nullable=True)
    external_id_value: Mapped[str | None] = mapped_column(String, nullable=True)
    reference_name: Mapped[str] = mapped_column(String, nullable=False)
    reference_name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    country: Mapped[str | None] = mapped_column(String, nullable=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_official_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class BusinessNameEntity(Base):
    __tablename__ = "business_names"
    __table_args__ = (
        UniqueConstraint(
            "identity_id",
            "name",
            "name_type",
            "source",
            name="uq_bn_identity_name_type_src",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    identity_id: Mapped[str] = mapped_column(
        String, ForeignKey("business_identities.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    name_compact: Mapped[str] = mapped_column(String, nullable=False)
    name_type: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    valid_from: Mapped[str | None] = mapped_column(String, nullable=True)
    valid_until: Mapped[str | None] = mapped_column(String, nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class BusinessAliasEntity(Base):
    __tablename__ = "business_aliases"
    __table_args__ = (
        UniqueConstraint("identity_id", "alias", name="uq_ba_identity_alias"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    identity_id: Mapped[str] = mapped_column(
        String, ForeignKey("business_identities.id", ondelete="CASCADE"), nullable=False
    )
    alias: Mapped[str] = mapped_column(String, nullable=False)
    alias_normalized: Mapped[str] = mapped_column(String, nullable=False)
    alias_compact: Mapped[str] = mapped_column(String, nullable=False)
    alias_kind: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class CommercialBrandEntity(Base):
    __tablename__ = "commercial_brands"
    __table_args__ = (
        UniqueConstraint("brand_name_normalized", name="uq_cb_brand_norm"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_name: Mapped[str] = mapped_column(String, nullable=False)
    brand_name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    brand_name_compact: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class BrandBusinessAssociationEntity(Base):
    __tablename__ = "brand_business_associations"
    __table_args__ = (
        UniqueConstraint(
            "brand_id",
            "identity_id",
            "source",
            name="uq_bba_brand_identity_src",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(
        String, ForeignKey("commercial_brands.id", ondelete="CASCADE"), nullable=False
    )
    identity_id: Mapped[str] = mapped_column(
        String, ForeignKey("business_identities.id", ondelete="CASCADE"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String, nullable=False)
    evidence_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    valid_from: Mapped[str | None] = mapped_column(String, nullable=True)
    valid_until: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class BusinessRelationshipEntity(Base):
    __tablename__ = "business_relationships"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_identity_id: Mapped[str] = mapped_column(
        String, ForeignKey("business_identities.id", ondelete="CASCADE"), nullable=False
    )
    target_identity_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("business_identities.id", ondelete="SET NULL"), nullable=True
    )
    unresolved_target_name: Mapped[str | None] = mapped_column(String, nullable=True)
    unresolved_target_name_normalized: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    relationship_type: Mapped[str] = mapped_column(String, nullable=False)
    relationship_type_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String, nullable=False)
    validity_status: Mapped[str] = mapped_column(
        String, nullable=False, default="UNKNOWN"
    )
    evidence_scope: Mapped[str] = mapped_column(
        String, nullable=False, default="UNDETERMINED"
    )
    scope_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    temporal_reference: Mapped[str | None] = mapped_column(String, nullable=True)
    is_event: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    event_date: Mapped[str | None] = mapped_column(String, nullable=True)
    valid_from: Mapped[str | None] = mapped_column(String, nullable=True)
    valid_until: Mapped[str | None] = mapped_column(String, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class KnowledgeImportBatchEntity(Base):
    __tablename__ = "knowledge_import_batches"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_name: Mapped[str] = mapped_column(String, nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    entries_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CommercialCurationEventEntity(Base):
    __tablename__ = "commercial_curation_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    entity_id: Mapped[str] = mapped_column(String, nullable=False)
    identity_id: Mapped[str | None] = mapped_column(String, nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False)
    previous_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_conference_id: Mapped[str | None] = mapped_column(String, nullable=True)
    context_item_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


Index("ix_cce_identity_id", CommercialCurationEventEntity.identity_id)
Index("ix_cce_entity_id", CommercialCurationEventEntity.entity_id)
Index("ix_cce_created_at", CommercialCurationEventEntity.created_at)


Index("ix_bi_cnpj", BusinessIdentityEntity.cnpj)
Index(
    "ix_bi_ext_id",
    BusinessIdentityEntity.external_id_type,
    BusinessIdentityEntity.external_id_value,
)
Index("ix_bi_ref_name_norm", BusinessIdentityEntity.reference_name_normalized)
Index("ix_bn_identity_id", BusinessNameEntity.identity_id)
Index("ix_bn_name_norm", BusinessNameEntity.name_normalized)
Index("ix_bn_name_compact", BusinessNameEntity.name_compact)
Index("ix_ba_identity_id", BusinessAliasEntity.identity_id)
Index("ix_ba_alias_norm", BusinessAliasEntity.alias_normalized)
Index("ix_ba_alias_compact", BusinessAliasEntity.alias_compact)
Index("ix_cb_brand_norm", CommercialBrandEntity.brand_name_normalized)
Index("ix_cb_brand_compact", CommercialBrandEntity.brand_name_compact)
Index("ix_bba_brand_id", BrandBusinessAssociationEntity.brand_id)
Index("ix_bba_identity_id", BrandBusinessAssociationEntity.identity_id)
Index("ix_br_source_id", BusinessRelationshipEntity.source_identity_id)
Index("ix_br_target_id", BusinessRelationshipEntity.target_identity_id)
Index("ix_kib_sha256", KnowledgeImportBatchEntity.file_sha256)
