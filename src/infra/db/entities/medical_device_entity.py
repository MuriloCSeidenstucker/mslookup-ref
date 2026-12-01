# pylint: disable=E1102:not-callable

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infra.db.settings.base import Base


class MedicalDeviceEntity(Base):
    __tablename__ = "medical_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    registration_number: Mapped[str] = mapped_column(String, nullable=False)
    process_number: Mapped[str] = mapped_column(String, nullable=False)
    technical_name: Mapped[str] = mapped_column(String, nullable=False)
    technical_name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    risk_class: Mapped[str] = mapped_column(String, nullable=False)
    commercial_name: Mapped[str] = mapped_column(String, nullable=False)
    commercial_name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    holder_cnpj: Mapped[str] = mapped_column(String, nullable=False)
    holder_name: Mapped[str] = mapped_column(String, nullable=False)
    holder_name_normalized: Mapped[str] = mapped_column(String, nullable=False)
    manufacturer_name: Mapped[str | None] = mapped_column(String, nullable=True)
    manufacturer_name_normalized: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    manufacturer_country: Mapped[str | None] = mapped_column(String, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    validity_raw: Mapped[str] = mapped_column(String, nullable=False)
    validity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_indeterminate_validity: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_updated_at: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MedicalDeviceModelEntity(Base):
    __tablename__ = "medical_device_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    registration_number: Mapped[str] = mapped_column(String, nullable=False)
    model_description: Mapped[str] = mapped_column(String, nullable=False)
    model_description_normalized: Mapped[str] = mapped_column(String, nullable=False)
    manufacturer_name: Mapped[str | None] = mapped_column(String, nullable=True)
    manufacturer_country: Mapped[str | None] = mapped_column(String, nullable=True)


class IngestionMetadataEntity(Base):
    __tablename__ = "ingestion_metadata"

    dataset_key: Mapped[str] = mapped_column(String, primary_key=True)
    source_url: Mapped[str] = mapped_column(String, nullable=False)
    source_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    distinct_registrations: Mapped[int] = mapped_column(Integer, nullable=False)
    last_ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


Index("ix_md_registration_number", MedicalDeviceEntity.registration_number)
Index("ix_md_process_number", MedicalDeviceEntity.process_number)
Index("ix_md_commercial_name_norm", MedicalDeviceEntity.commercial_name_normalized)
Index("ix_md_technical_name_norm", MedicalDeviceEntity.technical_name_normalized)
Index("ix_md_holder_cnpj", MedicalDeviceEntity.holder_cnpj)
Index("ix_md_holder_name_norm", MedicalDeviceEntity.holder_name_normalized)
Index("ix_md_manufacturer_name_norm", MedicalDeviceEntity.manufacturer_name_normalized)
Index("ix_md_risk_class", MedicalDeviceEntity.risk_class)
Index("ix_mdm_registration_number", MedicalDeviceModelEntity.registration_number)
Index("ix_mdm_model_desc_norm", MedicalDeviceModelEntity.model_description_normalized)
