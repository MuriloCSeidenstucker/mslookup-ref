from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.medical_device_schemas import (
    MedicalDeviceGroupSchema,
    MedicalDeviceSearchQuerySchema,
    MedicalDeviceSearchResponseSchema,
    MedicalDevicesMetadataResponseSchema,
)
from src.infra.db.settings.connection import get_session
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.medical_device_search_service import MedicalDeviceSearchService


def get_medical_device_search_service(
    session: Annotated[Session, Depends(get_session)],
) -> MedicalDeviceSearchService:
    repository = MedicalDevicesRepository(session)
    return MedicalDeviceSearchService(repository)


medical_devices_router = APIRouter(prefix="/medical-devices", tags=["medical-devices"])
DeviceSearchServiceDep = Annotated[
    MedicalDeviceSearchService, Depends(get_medical_device_search_service)
]


@medical_devices_router.get("/search", response_model=MedicalDeviceSearchResponseSchema)
def search_medical_devices(
    service: DeviceSearchServiceDep,
    query: MedicalDeviceSearchQuerySchema = Depends(),
):
    return service.search(
        query_text=query.q,
        commercial_name=query.commercial_name,
        technical_name=query.technical_name,
        registration_number=query.registration_number,
        holder=query.holder,
        holder_cnpj=query.holder_cnpj,
        manufacturer=query.manufacturer,
        brand=query.brand,
        model=query.model,
        page=query.page,
        page_size=query.page_size,
    )


@medical_devices_router.get(
    "/metadata", response_model=MedicalDevicesMetadataResponseSchema
)
def get_medical_devices_metadata(service: DeviceSearchServiceDep):
    return service.get_metadata()


@medical_devices_router.get(
    "/{registration_number}", response_model=MedicalDeviceGroupSchema
)
def get_medical_device_by_registration(
    registration_number: str,
    service: DeviceSearchServiceDep,
):
    return service.get_by_registration_number(registration_number)
