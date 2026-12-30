from typing import Optional

from pydantic import BaseModel, Field

from src.api.medical_device_schemas import DeviceManufacturerSchema


class ConferenceSummaryCountsSchema(BaseModel):
    total_items: int
    quoted_items: int
    quoted_decided: int
    quoted_pending: int
    unquoted_items: int = 0
    official_verified: int
    base_change_alerts: int
    selected_for_search_count: int = 0
    selected_awaiting_search: int = 0
    selected_search_error: int = 0
    in_scope_items: int = 0
    out_of_scope_items: int = 0
    in_scope_decided: int = 0
    in_scope_pending: int = 0
    out_of_scope_decided: int = 0
    in_scope_pending_revision: int = 0
    in_scope_no_candidates: int = 0
    by_search_status: dict[str, int]
    by_review_status: dict[str, int]
    by_decision_type: dict[str, int]
    by_decision_type_quoted: dict[str, int] = Field(default_factory=dict)
    by_decision_type_in_scope: dict[str, int] = Field(default_factory=dict)


class ConferenceSchema(BaseModel):
    id: str
    name: str
    source_filename: str
    source_system: str
    source_sheet_name: Optional[str] = None
    header_row_number: Optional[int] = None
    import_warnings: list[dict] = Field(default_factory=list)
    conference_domain: Optional[str] = "MEDICAL_DEVICES"
    status: str
    total_items: int
    quoted_items: int
    incomplete_items: int
    search_total: int
    search_processed: int
    search_running: bool
    last_base_updated_at: Optional[str] = None
    imported_at: Optional[str] = None
    updated_at: Optional[str] = None
    summary: Optional[ConferenceSummaryCountsSchema] = None


class ConferenceProgressSchema(BaseModel):
    conference_id: str
    status: str
    search_running: bool
    search_total: int
    search_processed: int
    search_pending: int
    summary: ConferenceSummaryCountsSchema


class ConferenceItemSchema(BaseModel):
    id: str
    conference_id: str
    row_order: int
    source_sheet_name: Optional[str] = None
    source_row_number: Optional[int] = None
    item_number: str
    item_number_generated: bool = False
    has_duplicate_item_number: bool = False
    description: str
    unit: Optional[str] = None
    quantity: Optional[str] = None
    offered_brand: Optional[str] = None
    original_offered_brand: Optional[str] = None
    brand_divergence_status: Optional[str] = None
    candidates_brand_warning: Optional[str] = None
    unit_price: Optional[str] = None
    extra_manufacturer: Optional[str] = None
    extra_model: Optional[str] = None
    extra_commercial_code: Optional[str] = None
    is_quoted: bool
    has_incomplete_data: bool
    selected_for_search: bool
    item_domain: Optional[str] = None
    suggested_domain: Optional[str] = None
    domain_manually_set: bool = False
    search_status: str
    search_terms_used: Optional[str] = None
    search_error: Optional[str] = None
    candidate_count: int
    last_searched_at: Optional[str] = None
    review_status: str
    decision_type: str
    decision_source: Optional[str] = None
    selected_registration_number: Optional[str] = None
    selected_process_number: Optional[str] = None
    selected_candidate_id: Optional[str] = None
    selected_commercial_name: Optional[str] = None
    selected_technical_name: Optional[str] = None
    selected_holder_name: Optional[str] = None
    selected_manufacturer_name: Optional[str] = None
    selected_model: Optional[str] = None
    selected_validity: Optional[str] = None
    selected_presentation_registration_number: Optional[str] = None
    selected_presentation_id: Optional[str] = None
    selected_presentation_description: Optional[str] = None
    manual_unverified: bool
    normative_act: Optional[str] = None
    normative_article: Optional[str] = None
    justification: Optional[str] = None
    supporting_link: Optional[str] = None
    notes: Optional[str] = None
    custom_export_text: Optional[str] = None
    export_preview_text: str
    official_verified: bool
    official_verified_at: Optional[str] = None
    base_change_alert: Optional[str] = None
    decided_at: Optional[str] = None
    updated_at: Optional[str] = None
    next_pending_item_id: Optional[str] = None
    operational_memory_capture: Optional[dict] = None


class ConferenceItemListResponseSchema(BaseModel):
    total: int
    page: int
    page_size: int
    count: int
    items: list[ConferenceItemSchema]


class CandidateSchema(BaseModel):
    id: str
    item_id: str
    rank_order: int
    candidate_domain: Optional[str] = None
    extra_details: Optional[dict] = None
    registration_number: str
    process_number: str
    commercial_name: str
    technical_name: str
    risk_class: str
    holder_cnpj: str
    holder_name: str
    manufacturers: list[DeviceManufacturerSchema]
    models: list[str]
    publication_date: Optional[str] = None
    validity_raw: str
    validity_date: Optional[str] = None
    is_indeterminate_validity: bool
    source_updated_at: str
    match_evidences: list[str]
    official_portal_url: str
    official_detail_url: Optional[str] = None
    official_url_verified: bool


class CandidateListResponseSchema(BaseModel):
    item_id: str
    total_found: int
    evaluated_count: Optional[int] = None
    retrieved_count: Optional[int] = None
    stored_candidates: int
    page: int
    page_size: int
    count: int
    candidates: list[CandidateSchema]


class StartSearchRequestSchema(BaseModel):
    item_ids: Optional[list[str]] = None
    only_selected: bool = True
    only_unsearched: bool = False
    run_async: bool = True


class StartSearchResponseSchema(BaseModel):
    conference_id: str
    search_total: int
    search_running: bool


class UpdateSearchSelectionRequestSchema(BaseModel):
    item_ids: list[str] = Field(..., min_length=1)
    selected_for_search: bool


class UpdateSearchSelectionResponseSchema(BaseModel):
    updated: int
    selected_for_search: bool


class ResearchItemRequestSchema(BaseModel):
    q: Optional[str] = None
    commercial_name: Optional[str] = None
    technical_name: Optional[str] = None
    registration_number: Optional[str] = None
    holder: Optional[str] = None
    holder_cnpj: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    search_domain: Optional[str] = None


class UpdateItemDomainRequestSchema(BaseModel):
    item_domain: str
    notes: Optional[str] = None


class ItemDecisionRequestSchema(BaseModel):
    decision_type: str
    candidate_id: Optional[str] = None
    registration_number: Optional[str] = None
    model: Optional[str] = None
    manufacturer_name: Optional[str] = None
    holder_name: Optional[str] = None
    normative_act: Optional[str] = None
    normative_article: Optional[str] = None
    justification: Optional[str] = None
    supporting_link: Optional[str] = None
    notes: Optional[str] = None
    custom_export_text: Optional[str] = None
    official_verified: bool = False
    confirm_in_operational_memory: bool = False
    operational_memory_evidence: Optional[str] = None
    presentation_registration_number: Optional[str] = None
    presentation_id: Optional[str] = None
    presentation_description: Optional[str] = None


class ConferenceItemFilterQuerySchema(BaseModel):
    search_status: Optional[str] = None
    review_status: Optional[str] = None
    decision_type: Optional[str] = None
    only_quoted: Optional[bool] = None
    only_selected_for_search: Optional[bool] = None
    pending_only: Optional[bool] = None
    selected_only: Optional[bool] = None
    no_candidates_only: Optional[bool] = None
    incomplete_only: Optional[bool] = None
    item_number: Optional[str] = None
    q: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=200)


class MarkPendingRevisionRequestSchema(BaseModel):
    notes: Optional[str] = None


class UpdateConferenceRequestSchema(BaseModel):
    name: str


class DeleteConferenceResponseSchema(BaseModel):
    deleted: bool
    id: str


class ResolveBrandDivergenceRequestSchema(BaseModel):
    action: str
    target_brand: Optional[str] = None


class ExternalImportResolutionsSchema(BaseModel):
    brand_divergence_policy: str = "skip"
    description_divergence_policy: str = "skip"
    conflict_policy: str = "skip"
    item_actions: dict[str, str] = Field(default_factory=dict)


class SheetCandidateSchema(BaseModel):
    name: str
    index: int
    is_active: bool
    row_count: int
    col_count: int
    detected_header_row: Optional[int] = None
    score: int
    is_recommended: bool
    source_system_hint: str
    reason: str


class DetectedColumnSchema(BaseModel):
    col_index: int
    column_letter: str
    raw_header: str
    normalized_header: str
    mapped_field: Optional[str] = None
    confidence: str
    ambiguous_candidates: list[str] = Field(default_factory=list)


class PreviewItemSchema(BaseModel):
    row_order: int
    excel_row: int
    source_sheet_name: str
    item_number: str
    item_number_generated: bool
    is_duplicate_item_number: bool
    description: str
    unit: Optional[str] = None
    quantity: Optional[str] = None
    offered_brand: Optional[str] = None
    unit_price: Optional[str] = None
    extra_manufacturer: Optional[str] = None
    extra_model: Optional[str] = None
    extra_commercial_code: Optional[str] = None
    is_quoted: bool
    selected_for_search: bool
    has_incomplete_data: bool
    warnings: list[str] = Field(default_factory=list)


class IgnoredRowSchema(BaseModel):
    excel_row: int
    reason_code: str
    reason: str
    raw_preview: str


class DoubtfulRowSchema(BaseModel):
    excel_row: int
    reason: str
    raw_preview: str
    description_candidate: Optional[str] = None
    included: bool


class ImportIssueSchema(BaseModel):
    code: str
    severity: str
    message: str
    excel_row: Optional[int] = None
    field: Optional[str] = None
    details: Optional[dict] = None


class DuplicateItemNumberSchema(BaseModel):
    item_number: str
    excel_rows: list[int]
    count: int


class ProposalImportPreviewSummarySchema(BaseModel):
    total_items: int
    selected_for_search_items: int
    quoted_items: int
    unquoted_items: int
    incomplete_items: int
    ignored_rows_count: int
    doubtful_rows_count: int
    generated_item_numbers_count: int
    missing_item_numbers_count: int
    duplicate_item_numbers_count: int
    ambiguous_numbers_count: int


class ProposalImportEffectiveConfigSchema(BaseModel):
    sheet_name: str
    header_row: int
    column_mapping: dict[str, Optional[int]]
    search_selection_mode: str
    selected_rows: list[int] = Field(default_factory=list)
    generate_missing_item_numbers: bool
    included_doubtful_rows: list[int] = Field(default_factory=list)
    number_convention: str
    conference_domain: str


class ProposalImportPreviewResponseSchema(BaseModel):
    file_sha256: str
    preview_token: str
    filename: str
    source_system: str
    can_confirm: bool
    requires_manual_intervention: bool
    effective_config: ProposalImportEffectiveConfigSchema
    sheets: list[SheetCandidateSchema]
    header_candidates: list[int]
    columns: list[DetectedColumnSchema]
    summary: ProposalImportPreviewSummarySchema
    sample_items: list[PreviewItemSchema]
    items: list[PreviewItemSchema]
    ignored_rows: list[IgnoredRowSchema]
    doubtful_rows: list[DoubtfulRowSchema]
    ambiguities: list[ImportIssueSchema]
    duplicate_item_numbers: list[DuplicateItemNumberSchema]
