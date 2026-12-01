from dataclasses import asdict
from typing import Optional

from src.core.errors.domain_errors import InvalidFilterError, MedicalDeviceNotFoundError
from src.core.models.medical_devices import IngestionSummary, MedicalDeviceGroup
from src.repositories.medical_devices_repository import (
    DeviceSearchCriteria,
    MedicalDevicesRepository,
)


class MedicalDeviceSearchService:
    def __init__(self, repository: MedicalDevicesRepository):
        self.__repository = repository

    def search(
        self,
        *,
        query_text: Optional[str] = None,
        commercial_name: Optional[str] = None,
        technical_name: Optional[str] = None,
        registration_number: Optional[str] = None,
        holder: Optional[str] = None,
        holder_cnpj: Optional[str] = None,
        manufacturer: Optional[str] = None,
        brand: Optional[str] = None,
        model: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        if not any(
            [
                query_text,
                commercial_name,
                technical_name,
                registration_number,
                holder,
                holder_cnpj,
                manufacturer,
                brand,
                model,
            ]
        ):
            raise InvalidFilterError(
                "Informe ao menos um critério de pesquisa para dispositivos médicos."
            )

        page_result = self.__repository.search(
            DeviceSearchCriteria(
                query_text=query_text,
                commercial_name=commercial_name,
                technical_name=technical_name,
                registration_number=registration_number,
                holder=holder,
                holder_cnpj=holder_cnpj,
                manufacturer=manufacturer,
                brand=brand,
                model=model,
                page=page,
                page_size=page_size,
            )
        )
        return {
            "total_registrations": page_result.total_registrations,
            "total_rows": page_result.total_rows,
            "page": page_result.page,
            "page_size": page_result.page_size,
            "count": len(page_result.items),
            "data": [self.serialize_group(item) for item in page_result.items],
        }

    def get_by_registration_number(self, registration_number: str) -> dict:
        group = self.__repository.get_by_registration_number(registration_number)
        if not group:
            raise MedicalDeviceNotFoundError(
                f"Nenhum dispositivo médico encontrado para o registro {registration_number}."
            )
        return self.serialize_group(group)

    def get_metadata(self) -> dict:
        devices_meta = self.__repository.get_metadata("medical_devices")
        models_meta = self.__repository.get_metadata("medical_device_models")
        return {
            "medical_devices": (
                self._serialize_meta(devices_meta) if devices_meta else None
            ),
            "medical_device_models": (
                self._serialize_meta(models_meta) if models_meta else None
            ),
        }

    @staticmethod
    def _serialize_meta(meta: IngestionSummary) -> dict:
        return {
            "dataset_key": meta.dataset_key,
            "source_url": meta.source_url,
            "source_updated_at": meta.source_updated_at,
            "row_count": meta.row_count,
            "distinct_registrations": meta.distinct_registrations,
            "last_ingested_at": meta.last_ingested_at.isoformat(),
        }

    @staticmethod
    def serialize_group(group: MedicalDeviceGroup) -> dict:
        return asdict(group)
