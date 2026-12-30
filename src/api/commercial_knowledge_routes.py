from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.api.commercial_knowledge_schemas import (
    AddAliasRequestSchema,
    AddBrandAssociationRequestSchema,
    AddBusinessNameRequestSchema,
    AliasMutationResponseSchema,
    BrandAssociationItemSchema,
    BrandAssociationMutationResponseSchema,
    BusinessAliasItemSchema,
    BusinessNameItemSchema,
    BusinessRelationshipItemSchema,
    CommercialLinkContextResponseSchema,
    CommercialStatusResponseSchema,
    ContextualCreateRequestSchema,
    ContextualCreateResponseSchema,
    CreateIdentityRequestSchema,
    CreateRelationshipRequestSchema,
    DeactivateRequestSchema,
    EndRelationshipRequestSchema,
    IdentityBriefSchema,
    IdentityDetailResponseSchema,
    IdentityListResponseSchema,
    PendingRelationshipListResponseSchema,
    PreviewResolutionResponseSchema,
    ReactivateRequestSchema,
    ResolveRelationshipRequestSchema,
    UpdateAliasRequestSchema,
    UpdateBrandAssociationRequestSchema,
    UpdateBusinessNameRequestSchema,
    UpdateIdentityRequestSchema,
    UpdateRelationshipRequestSchema,
)
from src.infra.db.settings.connection import get_session
from src.services.commercial_curation_service import (
    CommercialCurationService,
    _format_dt,
    _is_official_identity,
    _is_official_record,
)


def get_commercial_curation_service(
    session: Annotated[Session, Depends(get_session)],
) -> CommercialCurationService:
    return CommercialCurationService(session)


commercial_knowledge_router = APIRouter(
    prefix="/commercial-knowledge", tags=["commercial-knowledge"]
)
CurationServiceDep = Annotated[
    CommercialCurationService, Depends(get_commercial_curation_service)
]


def _brief(identity) -> IdentityBriefSchema:
    return IdentityBriefSchema(
        id=identity.id,
        cnpj=identity.cnpj,
        reference_name=identity.reference_name,
        country=identity.country,
        source=identity.source,
        status=identity.status,
        verification_status=identity.verification_status,
        is_active=identity.is_active,
        is_official=_is_official_identity(identity),
    )


def _name_schema(n) -> BusinessNameItemSchema:
    return BusinessNameItemSchema(
        id=n.id,
        identity_id=n.identity_id,
        name=n.name,
        name_type=n.name_type,
        source=n.source,
        verification_status=n.verification_status,
        is_primary=n.is_primary,
        source_reference=n.source_reference,
        is_active=n.is_active,
        is_official=_is_official_record(n.source, n.verification_status),
        deactivated_at=_format_dt(n.deactivated_at),
        deactivation_reason=n.deactivation_reason,
        created_at=_format_dt(n.created_at),
    )


def _alias_schema(a, is_shared: bool = False, shared=None) -> BusinessAliasItemSchema:
    return BusinessAliasItemSchema(
        id=a.id,
        identity_id=a.identity_id,
        alias=a.alias,
        alias_kind=a.alias_kind,
        source=a.source,
        source_reference=a.source_reference,
        evidence=a.evidence,
        verification_status=a.verification_status,
        is_active=a.is_active,
        is_official=_is_official_record(a.source, a.verification_status),
        deactivated_at=_format_dt(a.deactivated_at),
        deactivation_reason=a.deactivation_reason,
        is_shared=is_shared,
        shared_identities=shared or [],
        created_at=_format_dt(a.created_at),
    )


@commercial_knowledge_router.get(
    "/status", response_model=CommercialStatusResponseSchema
)
def get_commercial_status(service: CurationServiceDep):
    return service.get_status()


@commercial_knowledge_router.get(
    "/identities", response_model=IdentityListResponseSchema
)
def list_identities(
    service: CurationServiceDep,
    q: Optional[str] = Query(None),
    search_type: str = Query("all"),
    source: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    pending_filter: str = Query("all"),
    include_inactive: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.list_identities(
        q=q,
        search_type=search_type,
        source=source,
        verification_status=verification_status,
        pending_filter=pending_filter,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )


@commercial_knowledge_router.get(
    "/identities/{identity_id}", response_model=IdentityDetailResponseSchema
)
def get_identity_detail(
    identity_id: str,
    service: CurationServiceDep,
    include_inactive: bool = Query(False),
):
    return service.get_identity_detail(identity_id, include_inactive=include_inactive)


@commercial_knowledge_router.post(
    "/identities", response_model=IdentityBriefSchema, status_code=201
)
def create_identity(
    payload: CreateIdentityRequestSchema,
    service: CurationServiceDep,
):
    identity = service.create_identity(
        reference_name=payload.reference_name,
        cnpj=payload.cnpj,
        country=payload.country,
        external_id_type=payload.external_id_type,
        external_id_value=payload.external_id_value,
        verification_status=payload.verification_status,
        evidence=payload.evidence,
    )
    return _brief(identity)


@commercial_knowledge_router.patch(
    "/identities/{identity_id}", response_model=IdentityBriefSchema
)
def update_identity(
    identity_id: str,
    payload: UpdateIdentityRequestSchema,
    service: CurationServiceDep,
):
    identity = service.update_identity(
        identity_id,
        reference_name=payload.reference_name,
        cnpj=payload.cnpj,
        country=payload.country,
        external_id_type=payload.external_id_type,
        external_id_value=payload.external_id_value,
        verification_status=payload.verification_status,
        evidence=payload.evidence,
    )
    return _brief(identity)


@commercial_knowledge_router.post(
    "/identities/{identity_id}/deactivate", response_model=IdentityBriefSchema
)
def deactivate_identity(
    identity_id: str,
    payload: DeactivateRequestSchema,
    service: CurationServiceDep,
):
    return _brief(service.deactivate_identity(identity_id, reason=payload.reason))


@commercial_knowledge_router.post(
    "/identities/{identity_id}/reactivate", response_model=IdentityBriefSchema
)
def reactivate_identity(
    identity_id: str,
    service: CurationServiceDep,
    payload: Optional[ReactivateRequestSchema] = None,
):
    return _brief(
        service.reactivate_identity(
            identity_id, reason=payload.reason if payload else None
        )
    )


@commercial_knowledge_router.post(
    "/identities/{identity_id}/names",
    response_model=BusinessNameItemSchema,
    status_code=201,
)
def add_business_name(
    identity_id: str,
    payload: AddBusinessNameRequestSchema,
    service: CurationServiceDep,
):
    ent = service.add_name(
        identity_id,
        name=payload.name,
        name_type=payload.name_type,
        evidence=payload.evidence,
        is_historical_change_confirmed=payload.is_historical_change_confirmed,
        verification_status=payload.verification_status,
    )
    return _name_schema(ent)


@commercial_knowledge_router.patch(
    "/names/{name_id}", response_model=BusinessNameItemSchema
)
def update_business_name(
    name_id: str,
    payload: UpdateBusinessNameRequestSchema,
    service: CurationServiceDep,
):
    ent = service.update_name(
        name_id,
        name=payload.name,
        name_type=payload.name_type,
        verification_status=payload.verification_status,
        evidence=payload.evidence,
        is_historical_change_confirmed=payload.is_historical_change_confirmed,
    )
    return _name_schema(ent)


@commercial_knowledge_router.post(
    "/names/{name_id}/deactivate", response_model=BusinessNameItemSchema
)
def deactivate_business_name(
    name_id: str,
    payload: DeactivateRequestSchema,
    service: CurationServiceDep,
):
    return _name_schema(service.deactivate_name(name_id, reason=payload.reason))


@commercial_knowledge_router.post(
    "/identities/{identity_id}/aliases",
    response_model=AliasMutationResponseSchema,
    status_code=201,
)
def add_alias(
    identity_id: str,
    payload: AddAliasRequestSchema,
    service: CurationServiceDep,
):
    res = service.add_alias(
        identity_id,
        alias=payload.alias,
        alias_kind=payload.alias_kind,
        evidence=payload.evidence,
        source_reference=payload.source_reference,
        verification_status=payload.verification_status,
    )
    return {
        "alias": _alias_schema(
            res["alias"],
            is_shared=res["is_shared"],
            shared=res["shared_identities"],
        ),
        "is_shared": res["is_shared"],
        "shared_identities": res["shared_identities"],
    }


@commercial_knowledge_router.patch(
    "/aliases/{alias_id}", response_model=AliasMutationResponseSchema
)
def update_alias(
    alias_id: str,
    payload: UpdateAliasRequestSchema,
    service: CurationServiceDep,
):
    res = service.update_alias(
        alias_id,
        alias=payload.alias,
        alias_kind=payload.alias_kind,
        verification_status=payload.verification_status,
        evidence=payload.evidence,
        source_reference=payload.source_reference,
    )
    return {
        "alias": _alias_schema(
            res["alias"],
            is_shared=res["is_shared"],
            shared=res["shared_identities"],
        ),
        "is_shared": res["is_shared"],
        "shared_identities": res["shared_identities"],
    }


@commercial_knowledge_router.post(
    "/aliases/{alias_id}/deactivate", response_model=BusinessAliasItemSchema
)
def deactivate_alias(
    alias_id: str,
    payload: DeactivateRequestSchema,
    service: CurationServiceDep,
):
    return _alias_schema(service.deactivate_alias(alias_id, reason=payload.reason))


@commercial_knowledge_router.post(
    "/brands/associations",
    response_model=BrandAssociationMutationResponseSchema,
    status_code=201,
)
def add_brand_association(
    payload: AddBrandAssociationRequestSchema,
    service: CurationServiceDep,
):
    res = service.add_brand_association(
        brand_name=payload.brand_name,
        identity_id=payload.identity_id,
        evidence_type=payload.evidence_type,
        evidence_detail=payload.evidence_detail,
        verification_status=payload.verification_status,
    )
    assoc = res["association"]
    brand = res["brand"]
    return {
        "association": BrandAssociationItemSchema(
            id=assoc.id,
            brand_id=brand.id,
            brand_name=brand.brand_name,
            identity_id=assoc.identity_id,
            evidence_type=assoc.evidence_type,
            evidence_detail=assoc.evidence_detail,
            source=assoc.source,
            verification_status=assoc.verification_status,
            is_active=assoc.is_active,
            is_official=_is_official_record(assoc.source, assoc.verification_status),
            deactivated_at=_format_dt(assoc.deactivated_at),
            deactivation_reason=assoc.deactivation_reason,
            is_shared=res["is_shared"],
            shared_identities=res["shared_identities"],
            created_at=_format_dt(assoc.created_at),
        ),
        "is_shared": res["is_shared"],
        "shared_identities": res["shared_identities"],
    }


@commercial_knowledge_router.patch(
    "/brands/associations/{association_id}",
    response_model=BrandAssociationItemSchema,
)
def update_brand_association(
    association_id: str,
    payload: UpdateBrandAssociationRequestSchema,
    service: CurationServiceDep,
):
    assoc = service.update_brand_association(
        association_id,
        evidence_type=payload.evidence_type,
        evidence_detail=payload.evidence_detail,
        verification_status=payload.verification_status,
    )
    detail = service.get_identity_detail(assoc.identity_id, include_inactive=True)
    for item in detail["brands"]:
        if item["id"] == assoc.id:
            return item
    return detail["brands"][0]


@commercial_knowledge_router.post(
    "/brands/associations/{association_id}/deactivate",
    response_model=BrandAssociationItemSchema,
)
def deactivate_brand_association(
    association_id: str,
    payload: DeactivateRequestSchema,
    service: CurationServiceDep,
):
    assoc = service.deactivate_brand_association(association_id, reason=payload.reason)
    detail = service.get_identity_detail(assoc.identity_id, include_inactive=True)
    for item in detail["brands"]:
        if item["id"] == assoc.id:
            return item
    return detail["brands"][0]


@commercial_knowledge_router.get(
    "/pending-relationships", response_model=PendingRelationshipListResponseSchema
)
def list_pending_relationships(
    service: CurationServiceDep,
    review_filter: str = Query("all_reviewable"),
    q: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    include_inactive: bool = Query(False),
):
    return service.list_pending_relationships(
        review_filter=review_filter,
        q=q,
        page=page,
        page_size=page_size,
        include_inactive=include_inactive,
    )


@commercial_knowledge_router.post(
    "/relationships", response_model=BusinessRelationshipItemSchema, status_code=201
)
def create_relationship(
    payload: CreateRelationshipRequestSchema,
    service: CurationServiceDep,
):
    rel = service.create_relationship(
        source_identity_id=payload.source_identity_id,
        target_identity_id=payload.target_identity_id,
        relationship_type=payload.relationship_type,
        relationship_type_detail=payload.relationship_type_detail,
        evidence=payload.evidence,
        registration_number=payload.registration_number,
        product_context=payload.product_context,
        verification_status=payload.verification_status,
        validity_status=payload.validity_status,
        evidence_scope=payload.evidence_scope,
        scope_detail=payload.scope_detail,
        temporal_reference=payload.temporal_reference,
        is_event=payload.is_event,
        event_date=payload.event_date,
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        end_reason=payload.end_reason,
    )
    return service.serialize_relationship(rel)


@commercial_knowledge_router.post(
    "/relationships/{relationship_id}/resolve",
    response_model=BusinessRelationshipItemSchema,
)
@commercial_knowledge_router.post(
    "/relationships/{relationship_id}/review",
    response_model=BusinessRelationshipItemSchema,
)
def resolve_relationship(
    relationship_id: str,
    payload: ResolveRelationshipRequestSchema,
    service: CurationServiceDep,
):
    rel = service.resolve_relationship(
        relationship_id,
        target_identity_id=payload.target_identity_id,
        evidence=payload.evidence,
        reclassified_type=payload.reclassified_type,
        relationship_type_detail=payload.relationship_type_detail,
        registration_number=payload.registration_number,
        product_context=payload.product_context,
        verification_status=payload.verification_status,
        validity_status=payload.validity_status,
        evidence_scope=payload.evidence_scope,
        scope_detail=payload.scope_detail,
        temporal_reference=payload.temporal_reference,
        is_event=payload.is_event,
        event_date=payload.event_date,
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        end_reason=payload.end_reason,
        apply_to_reciprocal_id=payload.apply_to_reciprocal_id,
        reciprocal_relationship_type=payload.reciprocal_relationship_type,
        reciprocal_relationship_type_detail=payload.reciprocal_relationship_type_detail,
    )
    return service.serialize_relationship(rel)


@commercial_knowledge_router.post(
    "/relationships/{relationship_id}/end",
    response_model=BusinessRelationshipItemSchema,
)
def end_relationship(
    relationship_id: str,
    payload: EndRelationshipRequestSchema,
    service: CurationServiceDep,
):
    rel = service.end_relationship(
        relationship_id,
        end_reason=payload.end_reason,
        valid_until=payload.valid_until,
        temporal_reference=payload.temporal_reference,
        apply_to_reciprocal_id=payload.apply_to_reciprocal_id,
    )
    return service.serialize_relationship(rel)


@commercial_knowledge_router.patch(
    "/relationships/{relationship_id}",
    response_model=BusinessRelationshipItemSchema,
)
def update_relationship(
    relationship_id: str,
    payload: UpdateRelationshipRequestSchema,
    service: CurationServiceDep,
):
    rel = service.update_relationship(
        relationship_id,
        verification_status=payload.verification_status,
        evidence=payload.evidence,
    )
    return service.serialize_relationship(rel)


@commercial_knowledge_router.post(
    "/relationships/{relationship_id}/deactivate",
    response_model=BusinessRelationshipItemSchema,
)
def deactivate_relationship(
    relationship_id: str,
    payload: DeactivateRequestSchema,
    service: CurationServiceDep,
):
    rel = service.deactivate_relationship(relationship_id, reason=payload.reason)
    return service.serialize_relationship(rel)


@commercial_knowledge_router.get(
    "/link-context", response_model=CommercialLinkContextResponseSchema
)
def get_commercial_link_context(
    service: CurationServiceDep,
    term: str = Query(..., min_length=1),
    holder_cnpj: Optional[str] = Query(None),
    holder_name: Optional[str] = Query(None),
):
    return service.get_link_context(
        term=term,
        holder_cnpj=holder_cnpj,
        holder_name=holder_name,
    )


@commercial_knowledge_router.get(
    "/preview", response_model=PreviewResolutionResponseSchema
)
def preview_resolution(
    service: CurationServiceDep,
    term: Optional[str] = Query(None),
    cnpj: Optional[str] = Query(None),
):
    return service.preview_resolution(term=term, cnpj=cnpj)


@commercial_knowledge_router.post(
    "/contextual", response_model=ContextualCreateResponseSchema, status_code=201
)
def create_contextual_association(
    payload: ContextualCreateRequestSchema,
    service: CurationServiceDep,
):
    return service.create_contextual_association(
        conference_id=payload.conference_id,
        item_id=payload.item_id,
        association_kind=payload.association_kind,
        term=payload.term,
        identity_id=payload.identity_id,
        new_identity=(
            payload.new_identity.model_dump() if payload.new_identity else None
        ),
        alias_kind=payload.alias_kind,
        evidence_type=payload.evidence_type,
        evidence=payload.evidence,
        verification_status=payload.verification_status,
    )
