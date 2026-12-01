from typing import Optional

from pydantic import BaseModel, Field


class DeviceManufacturerSchema(BaseModel):
    manufacturer_name: Optional[str] = None
    manufacturer_country: Optional[str] = None


class MedicalDeviceGroupSchema(BaseModel):
    registration_number: str
    process_number: str
    commercial_name: str
    technical_name: str
    risk_class: str
    holder_cnpj: str
    holder_name: str
    publication_date: Optional[str] = None
    validity_raw: str
    validity_date: Optional[str] = None
    is_indeterminate_validity: bool
    source_updated_at: str
    manufacturers: list[DeviceManufacturerSchema]
    models: list[str]
    match_evidences: list[str]
    official_portal_url: str
    official_detail_url: Optional[str] = None
    official_url_verified: bool


class MedicalDeviceSearchResponseSchema(BaseModel):
    total_registrations: int
    total_rows: int
    page: int
    page_size: int
    count: int
    data: list[MedicalDeviceGroupSchema]


class MedicalDeviceSearchQuerySchema(BaseModel):
    q: Optional[str] = Field(None, min_length=1, max_length=200)
    commercial_name: Optional[str] = Field(None, min_length=1, max_length=200)
    technical_name: Optional[str] = Field(None, min_length=1, max_length=200)
    registration_number: Optional[str] = Field(None, min_length=1, max_length=30)
    holder: Optional[str] = Field(None, min_length=1, max_length=200)
    holder_cnpj: Optional[str] = Field(None, min_length=1, max_length=30)
    manufacturer: Optional[str] = Field(None, min_length=1, max_length=200)
    brand: Optional[str] = Field(None, min_length=1, max_length=100)
    model: Optional[str] = Field(None, min_length=1, max_length=200)
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class DatasetMetadataSchema(BaseModel):
    dataset_key: str
    source_url: str
    source_updated_at: Optional[str] = None
    row_count: int
    distinct_registrations: int
    last_ingested_at: str


class MedicalDevicesMetadataResponseSchema(BaseModel):
    medical_devices: Optional[DatasetMetadataSchema] = None
    medical_device_models: Optional[DatasetMetadataSchema] = None
