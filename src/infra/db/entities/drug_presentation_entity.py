# pylint: disable=C0301:line-too-long, R0903:too-few-public-methods, E1102:not-callable

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Engine, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, declarative_base, mapped_column

DrugPresentationBase = declarative_base()


class DrugPresentationEntity(DrugPresentationBase):
    __tablename__ = "drug_presentations"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    presentation_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )
    drug_registration_number: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    presentation_registration_number: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    ggrem_code: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    ean_1: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ean_2: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ean_3: Mapped[str | None] = mapped_column(String(32), nullable=True)
    original_description: Mapped[str] = mapped_column(Text, nullable=False)
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    active_ingredient_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    holder_cnpj: Mapped[str | None] = mapped_column(String(14), nullable=True)
    holder_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    therapeutic_class: Mapped[str | None] = mapped_column(String(255), nullable=True)
    regulatory_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    hospital_restriction: Mapped[str | None] = mapped_column(String(50), nullable=True)
    commercialization_status: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    presentation_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_origin: Mapped[str] = mapped_column(String(64), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    is_historical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    absent_from_latest_source: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    absent_since_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    interpreter_version: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_json: Mapped[str] = mapped_column(Text, nullable=False)
    evidences_json: Mapped[str] = mapped_column(Text, nullable=False)
    ambiguities_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class DrugPresentationHistoryEventEntity(DrugPresentationBase):
    __tablename__ = "drug_presentation_history_events"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    presentation_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )
    presentation_key: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_state_json: Mapped[str] = mapped_column(Text, nullable=False)
    new_state_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DrugPresentationIngestionRunEntity(DrugPresentationBase):
    __tablename__ = "drug_presentation_ingestion_runs"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    source_origin: Mapped[str] = mapped_column(String(64), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    source_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_rows_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_absent_from_source: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    matched_registrations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    invalid_or_missing_registrations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    holder_divergences: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


Index(
    "ix_drug_presentations_drug_registration_number",
    DrugPresentationEntity.drug_registration_number,
)
Index(
    "ix_drug_presentations_pres_registration_number",
    DrugPresentationEntity.presentation_registration_number,
)
Index("ix_drug_presentations_ggrem_code", DrugPresentationEntity.ggrem_code)
Index("ix_drug_presentations_origin", DrugPresentationEntity.source_origin)
Index(
    "ix_dph_presentation_id",
    DrugPresentationHistoryEventEntity.presentation_id,
)


def ensure_drug_presentation_tables(engine: Engine) -> None:
    DrugPresentationEntity.__table__.create(bind=engine, checkfirst=True)
    DrugPresentationHistoryEventEntity.__table__.create(bind=engine, checkfirst=True)
    DrugPresentationIngestionRunEntity.__table__.create(bind=engine, checkfirst=True)
