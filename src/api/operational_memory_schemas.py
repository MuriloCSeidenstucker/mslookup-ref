from typing import Optional

from pydantic import BaseModel, Field


class OperationalMemorySummarySchema(BaseModel):
    products_total: int
    observations_total: int
    associations_total: int
    unreviewed_associations: int
    confirmed_associations: int
    pending_revaluation_associations: int
    absent_official_associations: int
    conflicting_products_count: int
    events_total: int


class OperationalMemoryStatusResponseSchema(BaseModel):
    tables_available: bool
    message: Optional[str] = None
    summary: Optional[OperationalMemorySummarySchema] = None


class OperationalAssociationBriefSchema(BaseModel):
    id: str
    product_id: str
    registration_number: str
    sanitary_category: str
    origin: str
    review_status: str
    official_presence_status: str
    official_base: Optional[str] = None
    base_source_updated_at: Optional[str] = None
    revaluation_reason: Optional[str] = None
    conference_id: Optional[str] = None
    conference_item_id: Optional[str] = None
    decision_event_id: Optional[str] = None
    source_observation_id: Optional[str] = None
    brand_divergence_status: Optional[str] = None
    evidence: Optional[str] = None
    notes: Optional[str] = None
    supersedes_association_id: Optional[str] = None
    confirmed_at: Optional[str] = None
    confirmed_by: Optional[str] = None
    is_active: bool
    deactivated_at: Optional[str] = None
    deactivation_reason: Optional[str] = None


class OperationalAssociationDetailSchema(OperationalAssociationBriefSchema):
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    official_snapshot: Optional[dict] = None
    current_official_presence: Optional[str] = None
    current_official_base: Optional[str] = None
    current_official_snapshot: Optional[dict] = None
    current_base_source_updated_at: Optional[str] = None
    snapshot_differs_from_current: bool = False


class OperationalProductListItemSchema(BaseModel):
    id: str
    identity_key: str
    domain: str
    original_description: str
    normalized_description: str
    offered_brand: Optional[str] = None
    normalized_brand: Optional[str] = None
    commercial_identity_id: Optional[str] = None
    commercial_identity_label: Optional[str] = None
    commercial_resolution_status: Optional[str] = None
    technical_fingerprint: str
    comparison_fingerprint: str
    normalization_version: str
    source: str
    source_reference: Optional[str] = None
    is_active: bool
    technical_features: dict = Field(default_factory=dict)
    observations_count: int = 0
    active_associations_count: int = 0
    distinct_registrations_count: int = 0
    has_conflicts: bool = False
    has_pending_revaluation: bool = False
    confirmed_count: int = 0
    unreviewed_count: int = 0
    absent_official_count: int = 0
    associations: list[OperationalAssociationBriefSchema] = Field(default_factory=list)


class OperationalProductListResponseSchema(BaseModel):
    tables_available: bool
    message: Optional[str] = None
    total: int
    page: int
    page_size: int
    count: int
    items: list[OperationalProductListItemSchema] = Field(default_factory=list)


class OperationalProductDetailItemSchema(BaseModel):
    id: str
    identity_key: str
    domain: str
    original_description: str
    normalized_description: str
    offered_brand: Optional[str] = None
    normalized_brand: Optional[str] = None
    commercial_identity_id: Optional[str] = None
    commercial_identity_label: Optional[str] = None
    commercial_resolution_status: Optional[str] = None
    technical_fingerprint: str
    comparison_fingerprint: str
    normalization_version: str
    source: str
    source_reference: Optional[str] = None
    is_active: bool
    technical_features: dict = Field(default_factory=dict)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class OperationalObservationSchema(BaseModel):
    id: str
    product_id: str
    conference_id: Optional[str] = None
    conference_name: Optional[str] = None
    conference_item_id: Optional[str] = None
    item_number: Optional[str] = None
    observed_domain: str
    observed_description: str
    observed_brand: Optional[str] = None
    commercial_identity_id: Optional[str] = None
    brand_divergence_status: Optional[str] = None
    technical_fingerprint: str
    source: str
    source_decision_type: Optional[str] = None
    source_decision_source: Optional[str] = None
    observed_registration_number: Optional[str] = None
    notes: Optional[str] = None
    observed_at: Optional[str] = None


class OperationalMemoryEventSchema(BaseModel):
    id: str
    entity_type: str
    entity_id: str
    product_id: Optional[str] = None
    action: str
    payload_before: Optional[dict] = None
    payload_after: Optional[dict] = None
    reason: Optional[str] = None
    actor: Optional[str] = None
    created_at: Optional[str] = None


class OperationalProductDetailResponseSchema(BaseModel):
    product: OperationalProductDetailItemSchema
    has_conflicts: bool
    observations: list[OperationalObservationSchema] = Field(default_factory=list)
    associations: list[OperationalAssociationDetailSchema] = Field(default_factory=list)
    history: list[OperationalMemoryEventSchema] = Field(default_factory=list)


class ConfirmOperationalAssociationRequestSchema(BaseModel):
    evidence: str = Field(..., min_length=1)
    actor: str = "operador"
    notes: Optional[str] = None


class CorrectOperationalAssociationRequestSchema(BaseModel):
    new_registration_number: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    actor: str = "operador"
    new_sanitary_category: Optional[str] = None
    evidence: Optional[str] = None
    confirm_new: bool = False


class CorrectOperationalAssociationResponseSchema(BaseModel):
    superseded_association: OperationalAssociationBriefSchema
    new_association: OperationalAssociationBriefSchema


class DeactivateOperationalAssociationRequestSchema(BaseModel):
    reason: str = Field(..., min_length=1)
    actor: str = "operador"


class RevaluateOperationalMemoryRequestSchema(BaseModel):
    product_id: Optional[str] = None
    actor: str = "operador"


class RevaluateOperationalMemoryResponseSchema(BaseModel):
    checked_count: int
    flagged_for_revaluation: int
    unchanged_count: int
    message: Optional[str] = None


class ConferenceItemOperationalReferenceSchema(BaseModel):
    association_id: str
    product_id: str
    registration_number: str
    sanitary_category: str
    origin: str
    review_status: str
    classification: str
    match_score: float
    is_definitive_equivalence: bool = False
    comparison_profile_version: str = "op_mem_cmp_v2"
    retrieval_strategy: str = "TOKEN_OVERLAP"
    retrieval_reason: Optional[str] = None
    technical_compatibility_status: str = "COMPATIBLE"
    eligibility_status: str = "REQUIRES_HUMAN_REVIEW"
    source_conference_id: Optional[str] = None
    source_conference_name: Optional[str] = None
    source_item_id: Optional[str] = None
    source_item_number: Optional[str] = None
    is_same_conference: bool = False
    source_description: str
    source_brand: Optional[str] = None
    historical_official_presence: str
    historical_official_base: Optional[str] = None
    historical_base_source_updated_at: Optional[str] = None
    current_official_presence: str
    current_official_base: Optional[str] = None
    current_base_source_updated_at: Optional[str] = None
    current_commercial_name: Optional[str] = None
    current_holder_name: Optional[str] = None
    evidence: Optional[str] = None
    notes: Optional[str] = None
    confirmed_by: Optional[str] = None
    confirmed_at: Optional[str] = None
    technical_matches: list[str] = Field(default_factory=list)
    technical_conflicts: list[str] = Field(default_factory=list)
    missing_critical_attributes: list[str] = Field(default_factory=list)
    unrequested_historical_attributes: list[str] = Field(default_factory=list)
    missing_technical_attributes_warning: Optional[str] = None
    brand_compatible: Optional[bool] = None
    commercial_identity_compatible: bool = False
    has_product_reg_conflict: bool = False
    can_direct_reuse: bool = False
    reuse_block_reason: Optional[str] = None


class ConferenceItemOperationalReferencesResponseSchema(BaseModel):
    tables_available: bool
    message: Optional[str] = None
    conference_id: str
    item_id: str
    blocked_by_brand_divergence: bool = False
    excluded_self_references_count: int = 0
    total_references: int = 0
    recommended_references: list[ConferenceItemOperationalReferenceSchema] = Field(
        default_factory=list
    )
    unreviewed_references: list[ConferenceItemOperationalReferenceSchema] = Field(
        default_factory=list
    )
    conflicting_references: list[ConferenceItemOperationalReferenceSchema] = Field(
        default_factory=list
    )
    absent_from_official_references: list[ConferenceItemOperationalReferenceSchema] = (
        Field(default_factory=list)
    )
    pending_revaluation_references: list[ConferenceItemOperationalReferenceSchema] = (
        Field(default_factory=list)
    )
    insufficient_or_incompatible_references: list[
        ConferenceItemOperationalReferenceSchema
    ] = Field(default_factory=list)
