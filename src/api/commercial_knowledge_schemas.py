from typing import Optional

from pydantic import BaseModel, Field


class CommercialSummaryCountsSchema(BaseModel):
    identities_total: int
    unverified_identities: int
    ambiguous_aliases: int
    unresolved_relationships: int
    relationships_missing_target: int = 0
    relationships_unverified: int = 0
    relationships_unclassified: int = 0
    relationships_unknown_validity: int = 0
    relationships_ended_or_inactive: int = 0
    brands_total: int


class CommercialStatusResponseSchema(BaseModel):
    tables_available: bool
    commercial_integration_enabled: bool
    message: Optional[str] = None
    summary: Optional[CommercialSummaryCountsSchema] = None


class IdentityBriefSchema(BaseModel):
    id: str
    cnpj: Optional[str] = None
    reference_name: str
    country: Optional[str] = None
    source: str
    status: str
    verification_status: str
    is_active: bool
    is_official: bool


class IdentityListItemSchema(BaseModel):
    id: str
    cnpj: Optional[str] = None
    external_id_type: Optional[str] = None
    external_id_value: Optional[str] = None
    reference_name: str
    country: Optional[str] = None
    source: str
    status: str
    verification_status: str
    is_active: bool
    is_official: bool
    names_count: int
    aliases_count: int
    brands_count: int
    unresolved_relationships_count: int
    has_ambiguous_aliases: bool
    aliases_preview: list[str] = Field(default_factory=list)
    brands_preview: list[str] = Field(default_factory=list)
    updated_at: Optional[str] = None


class IdentityListResponseSchema(BaseModel):
    tables_available: bool
    commercial_integration_enabled: bool
    message: Optional[str] = None
    total: int
    page: int
    page_size: int
    count: int
    items: list[IdentityListItemSchema] = Field(default_factory=list)


class IdentityDetailCoreSchema(BaseModel):
    id: str
    cnpj: Optional[str] = None
    external_id_type: Optional[str] = None
    external_id_value: Optional[str] = None
    reference_name: str
    country: Optional[str] = None
    source: str
    status: str
    verification_status: str
    is_active: bool
    is_official: bool
    source_updated_at: Optional[str] = None
    last_official_sync_at: Optional[str] = None
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class BusinessNameItemSchema(BaseModel):
    id: str
    identity_id: str
    name: str
    name_type: str
    source: str
    verification_status: str
    is_primary: bool
    source_reference: Optional[str] = None
    is_active: bool
    is_official: bool
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None
    created_at: Optional[str] = None


class BusinessAliasItemSchema(BaseModel):
    id: str
    identity_id: str
    alias: str
    alias_kind: str
    source: str
    source_reference: Optional[str] = None
    evidence: Optional[str] = None
    verification_status: str
    is_active: bool
    is_official: bool
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None
    is_shared: bool = False
    shared_identities: list[IdentityBriefSchema] = Field(default_factory=list)
    created_at: Optional[str] = None


class BrandAssociationItemSchema(BaseModel):
    id: str
    brand_id: str
    brand_name: str
    identity_id: str
    evidence_type: str
    evidence_detail: Optional[str] = None
    source: str
    verification_status: str
    is_active: bool
    is_official: bool
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None
    is_shared: bool = False
    shared_identities: list[IdentityBriefSchema] = Field(default_factory=list)
    created_at: Optional[str] = None


class ReciprocalRelationshipBriefSchema(BaseModel):
    id: str
    source_identity_id: str
    target_identity_id: Optional[str] = None
    relationship_type: str
    relationship_type_detail: Optional[str] = None
    verification_status: str
    validity_status: str
    evidence_scope: str
    source: str
    evidence: Optional[str] = None


class BusinessRelationshipItemSchema(BaseModel):
    id: str
    source_identity_id: str
    source_identity_name: Optional[str] = None
    source_identity_cnpj: Optional[str] = None
    target_identity_id: Optional[str] = None
    target_identity_name: Optional[str] = None
    target_identity_cnpj: Optional[str] = None
    unresolved_target_name: Optional[str] = None
    relationship_type: str
    relationship_type_detail: Optional[str] = None
    is_symmetric_type: bool = False
    source: str
    evidence: Optional[str] = None
    verification_status: str
    validity_status: str = "UNKNOWN"
    evidence_scope: str = "UNDETERMINED"
    scope_detail: Optional[str] = None
    temporal_reference: Optional[str] = None
    is_event: bool = False
    event_date: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    ended_at: Optional[str] = None
    end_reason: Optional[str] = None
    is_active: bool
    is_official: bool
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None
    reciprocal_relationships: list[ReciprocalRelationshipBriefSchema] = Field(
        default_factory=list
    )
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class CommercialCurationEventSchema(BaseModel):
    id: str
    entity_type: str
    entity_id: str
    identity_id: Optional[str] = None
    action: str
    evidence: Optional[str] = None
    reason: Optional[str] = None
    context_conference_id: Optional[str] = None
    context_item_id: Optional[str] = None
    created_at: Optional[str] = None


class IdentityDetailResponseSchema(BaseModel):
    identity: IdentityDetailCoreSchema
    names: list[BusinessNameItemSchema] = Field(default_factory=list)
    aliases: list[BusinessAliasItemSchema] = Field(default_factory=list)
    brands: list[BrandAssociationItemSchema] = Field(default_factory=list)
    relationships_from: list[BusinessRelationshipItemSchema] = Field(
        default_factory=list
    )
    relationships_to: list[BusinessRelationshipItemSchema] = Field(default_factory=list)
    curation_events: list[CommercialCurationEventSchema] = Field(default_factory=list)


class CreateIdentityRequestSchema(BaseModel):
    reference_name: str
    cnpj: Optional[str] = None
    country: Optional[str] = None
    external_id_type: Optional[str] = None
    external_id_value: Optional[str] = None
    verification_status: str = "MANUAL_VERIFIED"
    evidence: Optional[str] = None


class UpdateIdentityRequestSchema(BaseModel):
    reference_name: Optional[str] = None
    cnpj: Optional[str] = None
    country: Optional[str] = None
    external_id_type: Optional[str] = None
    external_id_value: Optional[str] = None
    verification_status: Optional[str] = None
    evidence: Optional[str] = None


class DeactivateRequestSchema(BaseModel):
    reason: str


class ReactivateRequestSchema(BaseModel):
    reason: Optional[str] = None


class AddBusinessNameRequestSchema(BaseModel):
    name: str
    name_type: str = "TRADE_NAME"
    evidence: Optional[str] = None
    is_historical_change_confirmed: bool = False
    verification_status: str = "MANUAL_VERIFIED"


class UpdateBusinessNameRequestSchema(BaseModel):
    name: Optional[str] = None
    name_type: Optional[str] = None
    verification_status: Optional[str] = None
    evidence: Optional[str] = None
    is_historical_change_confirmed: bool = False


class AddAliasRequestSchema(BaseModel):
    alias: str
    alias_kind: str = "ABBREVIATION"
    evidence: Optional[str] = None
    source_reference: Optional[str] = None
    verification_status: str = "MANUAL_VERIFIED"


class UpdateAliasRequestSchema(BaseModel):
    alias: Optional[str] = None
    alias_kind: Optional[str] = None
    verification_status: Optional[str] = None
    evidence: Optional[str] = None
    source_reference: Optional[str] = None


class AliasMutationResponseSchema(BaseModel):
    alias: BusinessAliasItemSchema
    is_shared: bool = False
    shared_identities: list[IdentityBriefSchema] = Field(default_factory=list)


class AddBrandAssociationRequestSchema(BaseModel):
    brand_name: str
    identity_id: str
    evidence_type: str = "CONFERENCE_CURATION"
    evidence_detail: Optional[str] = None
    verification_status: str = "MANUAL_VERIFIED"


class UpdateBrandAssociationRequestSchema(BaseModel):
    evidence_type: Optional[str] = None
    evidence_detail: Optional[str] = None
    verification_status: Optional[str] = None


class BrandAssociationMutationResponseSchema(BaseModel):
    association: BrandAssociationItemSchema
    is_shared: bool = False
    shared_identities: list[IdentityBriefSchema] = Field(default_factory=list)


class CreateRelationshipRequestSchema(BaseModel):
    source_identity_id: str
    target_identity_id: str
    relationship_type: str
    relationship_type_detail: Optional[str] = None
    evidence: str
    registration_number: Optional[str] = None
    product_context: Optional[str] = None
    verification_status: str = "MANUAL_VERIFIED"
    validity_status: str = "UNKNOWN"
    evidence_scope: str = "UNDETERMINED"
    scope_detail: Optional[str] = None
    temporal_reference: Optional[str] = None
    is_event: bool = False
    event_date: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    end_reason: Optional[str] = None


class ResolveRelationshipRequestSchema(BaseModel):
    target_identity_id: Optional[str] = None
    evidence: Optional[str] = None
    reclassified_type: Optional[str] = None
    relationship_type_detail: Optional[str] = None
    registration_number: Optional[str] = None
    product_context: Optional[str] = None
    verification_status: Optional[str] = None
    validity_status: Optional[str] = None
    evidence_scope: Optional[str] = None
    scope_detail: Optional[str] = None
    temporal_reference: Optional[str] = None
    is_event: Optional[bool] = None
    event_date: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    end_reason: Optional[str] = None
    apply_to_reciprocal_id: Optional[str] = None
    reciprocal_relationship_type: Optional[str] = None
    reciprocal_relationship_type_detail: Optional[str] = None


class EndRelationshipRequestSchema(BaseModel):
    end_reason: str
    valid_until: Optional[str] = None
    temporal_reference: Optional[str] = None
    apply_to_reciprocal_id: Optional[str] = None


class UpdateRelationshipRequestSchema(BaseModel):
    verification_status: Optional[str] = None
    evidence: Optional[str] = None


class PendingRelationshipListResponseSchema(BaseModel):
    total: int
    page: int
    page_size: int
    count: int
    items: list[BusinessRelationshipItemSchema] = Field(default_factory=list)


class PreviewCandidateSchema(BaseModel):
    identity_id: str
    cnpj: Optional[str] = None
    reference_name: str
    country: Optional[str] = None
    status: str
    match_type: str
    matched_value: str
    evidence_source: str
    verification_status: str
    brand_name: Optional[str] = None
    brand_evidence: Optional[str] = None


class PreviewResolutionResponseSchema(BaseModel):
    query_term: Optional[str] = None
    query_cnpj: Optional[str] = None
    resolved: bool
    is_ambiguous: bool
    ambiguity_reason: Optional[str] = None
    candidates: list[PreviewCandidateSchema] = Field(default_factory=list)
    shared_alias_identities: list[IdentityBriefSchema] = Field(default_factory=list)
    shared_brand_identities: list[IdentityBriefSchema] = Field(default_factory=list)


class ContextualNewIdentitySchema(BaseModel):
    reference_name: str
    cnpj: Optional[str] = None
    country: Optional[str] = None


class ContextualCreateRequestSchema(BaseModel):
    conference_id: str
    item_id: str
    association_kind: str
    term: str
    identity_id: Optional[str] = None
    new_identity: Optional[ContextualNewIdentitySchema] = None
    alias_kind: str = "QUOTATION_NAME"
    evidence_type: str = "CONFERENCE_CURATION"
    evidence: str
    verification_status: str = "MANUAL_VERIFIED"


class ContextualCreateResponseSchema(BaseModel):
    association_kind: str
    identity: IdentityBriefSchema
    created_identity: bool
    record_id: str
    term: str
    is_shared: bool = False
    shared_identities: list[IdentityBriefSchema] = Field(default_factory=list)


class CommercialLinkEvidenceItemSchema(BaseModel):
    link_kind: str
    label: str
    detail_kind: Optional[str] = None
    source: str
    source_reference: Optional[str] = None
    evidence: Optional[str] = None
    verification_status: str
    is_shared: bool = False
    shared_count: int = 1
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ConsolidatedCommercialRelationshipSchema(BaseModel):
    relationship_type: str
    relationship_type_detail: Optional[str] = None
    verification_status: str
    validity_status: str
    evidence_scope: str
    scope_detail: Optional[str] = None
    temporal_reference: Optional[str] = None
    event_date: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    source: str
    source_label: str
    source_identity_name: str
    source_identity_cnpj: Optional[str] = None
    target_identity_name: str
    target_identity_cnpj: Optional[str] = None
    is_bidirectional: bool = False
    direction_count: int = 1
    evidences: list[str] = Field(default_factory=list)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class CommercialLinkContextResponseSchema(BaseModel):
    tables_available: bool
    term: str
    holder_cnpj: Optional[str] = None
    holder_name: Optional[str] = None
    matched: bool
    match_classification: str = "NO_LINK"
    term_is_ambiguous: bool = False
    term_identity_count: int = 0
    term_resolved_identities: list[IdentityBriefSchema] = Field(default_factory=list)
    identity: Optional[IdentityBriefSchema] = None
    links: list[CommercialLinkEvidenceItemSchema] = Field(default_factory=list)
    consolidated_relationships: list[ConsolidatedCommercialRelationshipSchema] = Field(
        default_factory=list
    )
    relationships: list[BusinessRelationshipItemSchema] = Field(default_factory=list)
