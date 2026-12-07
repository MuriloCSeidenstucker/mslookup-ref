from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    String,
    Text,
    inspect,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.core.models.operational_memory import OPERATIONAL_NORMALIZATION_VERSION
from src.infra.db.settings.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OperationalProductEntity(Base):
    __tablename__ = "operational_products"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    identity_key: Mapped[str] = mapped_column(String, nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String, nullable=False, index=True)
    original_description: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_description: Mapped[str] = mapped_column(
        Text, nullable=False, index=True
    )
    offered_brand: Mapped[str | None] = mapped_column(String, nullable=True)
    normalized_brand: Mapped[str | None] = mapped_column(
        String, nullable=True, index=True
    )
    commercial_identity_id: Mapped[str | None] = mapped_column(
        String, nullable=True, index=True
    )
    commercial_identity_label: Mapped[str | None] = mapped_column(String, nullable=True)
    commercial_resolution_status: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    technical_features_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}"
    )
    technical_fingerprint: Mapped[str] = mapped_column(
        String, nullable=False, default="none", index=True
    )
    normalization_version: Mapped[str] = mapped_column(
        String, nullable=False, default=OPERATIONAL_NORMALIZATION_VERSION
    )
    source: Mapped[str] = mapped_column(String, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class OperationalProductObservationEntity(Base):
    __tablename__ = "operational_product_observations"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("operational_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True
    )
    conference_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    conference_name: Mapped[str | None] = mapped_column(String, nullable=True)
    conference_item_id: Mapped[str | None] = mapped_column(
        String, nullable=True, index=True
    )
    item_number: Mapped[str | None] = mapped_column(String, nullable=True)
    observed_domain: Mapped[str] = mapped_column(String, nullable=False)
    observed_description: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_description: Mapped[str] = mapped_column(Text, nullable=False)
    observed_brand: Mapped[str | None] = mapped_column(String, nullable=True)
    normalized_brand: Mapped[str | None] = mapped_column(String, nullable=True)
    commercial_identity_id: Mapped[str | None] = mapped_column(String, nullable=True)
    brand_divergence_status: Mapped[str | None] = mapped_column(String, nullable=True)
    observed_technical_features_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}"
    )
    technical_fingerprint: Mapped[str] = mapped_column(
        String, nullable=False, default="none"
    )
    normalization_version: Mapped[str] = mapped_column(
        String, nullable=False, default=OPERATIONAL_NORMALIZATION_VERSION
    )
    source: Mapped[str] = mapped_column(String, nullable=False)
    source_decision_type: Mapped[str | None] = mapped_column(String, nullable=True)
    source_decision_source: Mapped[str | None] = mapped_column(String, nullable=True)
    observed_registration_number: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class OperationalSanitaryAssociationEntity(Base):
    __tablename__ = "operational_sanitary_associations"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("operational_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    registration_number: Mapped[str] = mapped_column(String, nullable=False, index=True)
    sanitary_category: Mapped[str] = mapped_column(String, nullable=False)
    origin: Mapped[str] = mapped_column(String, nullable=False)
    review_status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    official_presence_status: Mapped[str] = mapped_column(
        String, nullable=False, index=True
    )
    official_base: Mapped[str | None] = mapped_column(String, nullable=True)
    official_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    base_source_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    revaluation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    conference_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    conference_item_id: Mapped[str | None] = mapped_column(
        String, nullable=True, index=True
    )
    decision_event_id: Mapped[str | None] = mapped_column(
        String, nullable=True, index=True
    )
    source_observation_id: Mapped[str | None] = mapped_column(String, nullable=True)
    related_presentation_registration: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    related_presentation_description: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    sanitary_domain: Mapped[str | None] = mapped_column(String, nullable=True)
    brand_divergence_status: Mapped[str | None] = mapped_column(String, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_association_id: Mapped[str | None] = mapped_column(String, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmed_by: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deactivation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class OperationalMemoryEventEntity(Base):
    __tablename__ = "operational_memory_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String, nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    product_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String, nullable=False, index=True)
    payload_before_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_after_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


Index(
    "ix_op_prod_desc_brand",
    OperationalProductEntity.normalized_description,
    OperationalProductEntity.normalized_brand,
)
Index(
    "ix_op_assoc_prod_reg_active",
    OperationalSanitaryAssociationEntity.product_id,
    OperationalSanitaryAssociationEntity.registration_number,
    OperationalSanitaryAssociationEntity.is_active,
)

OPERATIONAL_MEMORY_TABLES = (
    OperationalProductEntity.__table__,
    OperationalProductObservationEntity.__table__,
    OperationalSanitaryAssociationEntity.__table__,
    OperationalMemoryEventEntity.__table__,
)


def ensure_operational_memory_tables(engine: Engine) -> None:
    Base.metadata.create_all(bind=engine, tables=list(OPERATIONAL_MEMORY_TABLES))
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            for tbl in ("operational_products", "operational_product_observations"):
                cols = {
                    row[1]
                    for row in conn.execute(
                        text(f"PRAGMA table_info({tbl})")
                    ).fetchall()
                }
                if cols and "normalization_version" not in cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE {tbl} ADD COLUMN normalization_version VARCHAR "
                            f"NOT NULL DEFAULT '{OPERATIONAL_NORMALIZATION_VERSION}'"
                        )
                    )


def has_operational_memory_tables(bind_or_session) -> bool:
    target = (
        bind_or_session.connection()
        if hasattr(bind_or_session, "connection")
        else bind_or_session
    )
    insp = inspect(target)
    return all(insp.has_table(table.name) for table in OPERATIONAL_MEMORY_TABLES)
