from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.api.operational_memory_schemas import (
    ConferenceItemOperationalReferencesResponseSchema,
    ConfirmOperationalAssociationRequestSchema,
    CorrectOperationalAssociationRequestSchema,
    CorrectOperationalAssociationResponseSchema,
    DeactivateOperationalAssociationRequestSchema,
    OperationalAssociationBriefSchema,
    OperationalMemoryStatusResponseSchema,
    OperationalProductDetailResponseSchema,
    OperationalProductListResponseSchema,
    RevaluateOperationalMemoryRequestSchema,
    RevaluateOperationalMemoryResponseSchema,
)
from src.infra.db.settings.connection import get_session
from src.services.operational_memory_service import (
    OperationalMemoryService,
    _serialize_association,
)


def get_operational_memory_service(
    session: Annotated[Session, Depends(get_session)],
) -> OperationalMemoryService:
    return OperationalMemoryService(session)


operational_memory_router = APIRouter(
    prefix="/operational-memory", tags=["operational-memory"]
)
OperationalMemoryServiceDep = Annotated[
    OperationalMemoryService, Depends(get_operational_memory_service)
]


@operational_memory_router.get(
    "/status", response_model=OperationalMemoryStatusResponseSchema
)
def get_operational_memory_status(service: OperationalMemoryServiceDep):
    return service.get_status()


@operational_memory_router.get(
    "/products", response_model=OperationalProductListResponseSchema
)
def list_operational_products(
    service: OperationalMemoryServiceDep,
    q: Optional[str] = None,
    filter_mode: str = "all",
    domain: Optional[str] = None,
    include_inactive: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.list_products(
        q=q,
        filter_mode=filter_mode,
        domain=domain,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )


@operational_memory_router.get(
    "/products/{product_id}",
    response_model=OperationalProductDetailResponseSchema,
)
def get_operational_product_detail(
    product_id: str,
    service: OperationalMemoryServiceDep,
):
    return service.get_product_detail(product_id)


@operational_memory_router.get("/conflicts")
def get_operational_memory_conflicts(service: OperationalMemoryServiceDep):
    return service.detect_duplicates_and_conflicts()


@operational_memory_router.get(
    "/conferences/{conference_id}/items/{item_id}/references",
    response_model=ConferenceItemOperationalReferencesResponseSchema,
)
def get_conference_item_operational_references(
    conference_id: str,
    item_id: str,
    service: OperationalMemoryServiceDep,
):
    return service.get_references_for_conference_item(conference_id, item_id)


@operational_memory_router.post(
    "/associations/{association_id}/confirm",
    response_model=OperationalAssociationBriefSchema,
)
def confirm_operational_association(
    association_id: str,
    payload: ConfirmOperationalAssociationRequestSchema,
    service: OperationalMemoryServiceDep,
):
    assoc = service.confirm_association(
        association_id=association_id,
        evidence=payload.evidence,
        actor=payload.actor,
        notes=payload.notes,
    )
    return _serialize_association(assoc)


@operational_memory_router.post(
    "/associations/{association_id}/correct",
    response_model=CorrectOperationalAssociationResponseSchema,
)
def correct_operational_association(
    association_id: str,
    payload: CorrectOperationalAssociationRequestSchema,
    service: OperationalMemoryServiceDep,
):
    old_assoc, new_assoc = service.correct_association(
        association_id=association_id,
        new_registration_number=payload.new_registration_number,
        reason=payload.reason,
        actor=payload.actor,
        new_sanitary_category=payload.new_sanitary_category,
        evidence=payload.evidence,
        confirm_new=payload.confirm_new,
    )
    return {
        "superseded_association": _serialize_association(old_assoc),
        "new_association": _serialize_association(new_assoc),
    }


@operational_memory_router.post(
    "/associations/{association_id}/deactivate",
    response_model=OperationalAssociationBriefSchema,
)
def deactivate_operational_association(
    association_id: str,
    payload: DeactivateOperationalAssociationRequestSchema,
    service: OperationalMemoryServiceDep,
):
    assoc = service.deactivate_association(
        association_id=association_id,
        reason=payload.reason,
        actor=payload.actor,
    )
    return _serialize_association(assoc)


@operational_memory_router.post(
    "/revaluate",
    response_model=RevaluateOperationalMemoryResponseSchema,
)
def revaluate_operational_memory(
    service: OperationalMemoryServiceDep,
    payload: Optional[RevaluateOperationalMemoryRequestSchema] = None,
):
    req = payload or RevaluateOperationalMemoryRequestSchema()
    return service.revaluate_against_official_bases(
        product_id=req.product_id,
        actor=req.actor,
    )
