from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional


@dataclass
class MedicalDeviceRow:
    registration_number: str
    process_number: str
    technical_name: str
    technical_name_normalized: str
    risk_class: str
    commercial_name: str
    commercial_name_normalized: str
    holder_cnpj: str
    holder_name: str
    holder_name_normalized: str
    manufacturer_name: Optional[str]
    manufacturer_name_normalized: Optional[str]
    manufacturer_country: Optional[str]
    publication_date: Optional[date]
    validity_raw: str
    validity_date: Optional[date]
    is_indeterminate_validity: bool
    source_updated_at: str


@dataclass
class DeviceManufacturer:
    manufacturer_name: Optional[str]
    manufacturer_country: Optional[str]


@dataclass
class MedicalDeviceGroup:
    registration_number: str
    process_number: str
    commercial_name: str
    technical_name: str
    risk_class: str
    holder_cnpj: str
    holder_name: str
    publication_date: Optional[str]
    validity_raw: str
    validity_date: Optional[str]
    is_indeterminate_validity: bool
    source_updated_at: str
    manufacturers: list[DeviceManufacturer] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    match_evidences: list[str] = field(default_factory=list)
    official_portal_url: str = "https://consultas.anvisa.gov.br/#/saude/"
    official_detail_url: Optional[str] = None
    official_url_verified: bool = False


@dataclass
class IngestionSummary:
    dataset_key: str
    source_url: str
    source_updated_at: Optional[str]
    row_count: int
    distinct_registrations: int
    last_ingested_at: datetime
