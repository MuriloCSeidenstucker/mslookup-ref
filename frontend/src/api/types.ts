export type ConferenceStatus = "IMPORTED" | "SEARCHING" | "IN_REVIEW" | "COMPLETED";

export type ConferenceDomain = "MEDICAL_DEVICES" | "MEDICATIONS" | "MIXED";

export type ItemDomain = "MEDICAL_DEVICE" | "MEDICATION" | "INDETERMINATE";

export type ItemSearchStatus =
  | "AWAITING_SEARCH"
  | "SEARCHING"
  | "CANDIDATES_AVAILABLE"
  | "INSUFFICIENT_MATCH"
  | "NOT_FOUND"
  | "SEARCH_ERROR";

export type ItemReviewStatus =
  | "AWAITING_REVIEW"
  | "DECISION_RECORDED"
  | "OFFICIAL_VERIFIED"
  | "PENDING_REVISION";

export type SanitaryDecisionType =
  | "PENDING"
  | "REGISTERED"
  | "NOTIFIED"
  | "NUMBER_PROVIDED"
  | "EXEMPT"
  | "NOT_APPLICABLE"
  | "OTHER";

export type DecisionSource =
  | "CANDIDATE_SELECTION"
  | "MANUAL_ENTRY"
  | "EXTERNAL_SPREADSHEET"
  | "AUTOMATED_HIGH_CONFIDENCE";

export interface ConferenceSummaryCounts {
  total_items: number;
  quoted_items: number;
  quoted_decided: number;
  quoted_pending: number;
  unquoted_items?: number;
  official_verified: number;
  base_change_alerts: number;
  selected_for_search_count?: number;
  selected_awaiting_search?: number;
  selected_search_error?: number;
  in_scope_items?: number;
  out_of_scope_items?: number;
  in_scope_decided?: number;
  in_scope_pending?: number;
  out_of_scope_decided?: number;
  in_scope_pending_revision?: number;
  in_scope_no_candidates?: number;
  by_search_status: Record<string, number>;
  by_review_status: Record<string, number>;
  by_decision_type: Record<string, number>;
  by_decision_type_quoted?: Record<string, number>;
  by_decision_type_in_scope?: Record<string, number>;
}

export interface Conference {
  id: string;
  name: string;
  source_filename: string;
  source_system: string;
  source_sheet_name?: string | null;
  header_row_number?: number | null;
  import_warnings?: Array<Record<string, unknown>>;
  conference_domain?: ConferenceDomain | string | null;
  status: ConferenceStatus | string;
  total_items: number;
  quoted_items: number;
  incomplete_items: number;
  search_total: number;
  search_processed: number;
  search_running: boolean;
  last_base_updated_at: string | null;
  imported_at: string | null;
  updated_at: string | null;
  summary: ConferenceSummaryCounts | null;
}

export interface ConferenceProgress {
  conference_id: string;
  status: ConferenceStatus | string;
  search_running: boolean;
  search_total: number;
  search_processed: number;
  search_pending: number;
  summary: ConferenceSummaryCounts;
}

export interface DeviceManufacturer {
  manufacturer_name: string | null;
  manufacturer_country: string | null;
}

export interface PresentationAttributeDiff {
  attribute: string;
  candidate_value: string | null;
  query_value: string | null;
  reason: string;
}

export interface PresentationMatchDetail {
  presentation_id: string | null;
  presentation_registration_number: string | null;
  ggrem_code: string | null;
  original_description: string;
  source_origin: string;
  source_version: string;
  is_historical: boolean;
  commercialization_status: string | null;
  absent_from_latest_source: boolean;
  compatibility_status: string;
  compatibility_label: string;
  compatible_attributes: PresentationAttributeDiff[];
  incompatible_attributes: PresentationAttributeDiff[];
  ambiguous_attributes: PresentationAttributeDiff[];
  unknown_attributes: PresentationAttributeDiff[];
  requested_unverified_attributes?: PresentationAttributeDiff[];
  unrequested_candidate_attributes?: PresentationAttributeDiff[];
  not_applicable_attributes?: PresentationAttributeDiff[];
  extracted_summary: Record<string, string>;
  evidences: string[];
}

export interface DrugIngredientHypothesisDetail {
  matched_text: string;
  suggested_substance: string;
  evidence: string;
}

export interface DrugQueryExtractedDetail {
  active_ingredients: string[];
  ingredient_hypotheses: DrugIngredientHypothesisDetail[];
  concentrations: string[];
  pharmaceutical_form: string | null;
  administration_route: string | null;
  volume_per_container?: string | null;
  container_type?: string | null;
  release_type?: string | null;
  unknown_attributes: string[];
  raw_unknown_attributes?: string[];
  ambiguities: string[];
  is_medication_likely?: boolean;
}

export interface DrugCandidateExtraDetails {
  domain: string;
  classification: string;
  classification_label: string;
  ingredient_match_status: string;
  commercial_match_status: string;
  commercial_match_label?: string | null;
  commercial_group?: string | null;
  commercial_evidence: string[];
  commercial_is_ambiguous: boolean;
  commercial_ambiguity_reason: string | null;
  registration_status: string;
  registration_status_label?: string | null;
  registration_statuses_all: string[];
  has_status_divergence: boolean;
  data_divergences: string[];
  presentations_table_available?: boolean;
  presentations_available: boolean;
  presentations_status?: string | null;
  presentations_status_label?: string | null;
  historical_presentations_only: boolean;
  concentration_summary?: string | null;
  pharmaceutical_form_summary?: string | null;
  summary_presentation_description?: string | null;
  summary_presentation_registration_number?: string | null;
  has_multiple_equally_relevant_presentations?: boolean;
  equally_relevant_presentations_count?: number;
  matched_presentation: PresentationMatchDetail | null;
  presentations: PresentationMatchDetail[];
  query_extracted: DrugQueryExtractedDetail;
  source_origin: string;
  source_origin_label?: string | null;
  requires_human_review: boolean;
  is_regulatory_equivalence: boolean;
  auto_selected: boolean;
}

export interface Candidate {
  id: string;
  item_id: string;
  rank_order: number;
  candidate_domain?: string | null;
  registration_number: string;
  process_number: string;
  commercial_name: string;
  technical_name: string;
  risk_class: string;
  holder_cnpj: string;
  holder_name: string;
  manufacturers: DeviceManufacturer[];
  models: string[];
  publication_date: string | null;
  validity_raw: string;
  validity_date: string | null;
  is_indeterminate_validity: boolean;
  source_updated_at: string;
  match_evidences: string[];
  official_portal_url: string;
  official_detail_url: string | null;
  official_url_verified: boolean;
  extra_details?: DrugCandidateExtraDetails | null;
}

export interface CandidateListResponse {
  item_id: string;
  total_found: number;
  evaluated_count?: number | null;
  retrieved_count?: number | null;
  stored_candidates: number;
  page: number;
  page_size: number;
  count: number;
  candidates: Candidate[];
}

export interface ConferenceItem {
  id: string;
  conference_id: string;
  row_order: number;
  source_sheet_name?: string | null;
  source_row_number?: number | null;
  item_number: string;
  item_number_generated?: boolean;
  has_duplicate_item_number?: boolean;
  description: string;
  unit: string | null;
  quantity: string | null;
  offered_brand: string | null;
  original_offered_brand?: string | null;
  brand_divergence_status?: string | null;
  candidates_brand_warning?: string | null;
  unit_price: string | null;
  extra_manufacturer: string | null;
  extra_model: string | null;
  extra_commercial_code: string | null;
  is_quoted: boolean;
  has_incomplete_data: boolean;
  selected_for_search: boolean;
  item_domain?: ItemDomain | string | null;
  suggested_domain?: string | null;
  domain_manually_set?: boolean;
  search_status: ItemSearchStatus | string;
  search_terms_used: string | null;
  search_error: string | null;
  candidate_count: number;
  last_searched_at: string | null;
  review_status: ItemReviewStatus | string;
  decision_type: SanitaryDecisionType | string;
  decision_source: DecisionSource | string | null;
  selected_registration_number: string | null;
  selected_process_number: string | null;
  selected_candidate_id: string | null;
  selected_commercial_name: string | null;
  selected_technical_name: string | null;
  selected_holder_name: string | null;
  selected_manufacturer_name: string | null;
  selected_model: string | null;
  selected_validity: string | null;
  selected_presentation_registration_number?: string | null;
  selected_presentation_id?: string | null;
  selected_presentation_description?: string | null;
  manual_unverified: boolean;
  normative_act: string | null;
  normative_article: string | null;
  justification: string | null;
  supporting_link: string | null;
  notes: string | null;
  custom_export_text: string | null;
  export_preview_text: string;
  official_verified: boolean;
  official_verified_at: string | null;
  base_change_alert: string | null;
  decided_at: string | null;
  updated_at: string | null;
  next_pending_item_id: string | null;
}

export interface ConferenceItemListResponse {
  total: number;
  page: number;
  page_size: number;
  count: number;
  items: ConferenceItem[];
}

export type ProposalFieldKey =
  | "description"
  | "item_number"
  | "brand"
  | "manufacturer"
  | "quantity"
  | "unit"
  | "price"
  | "model"
  | "commercial_code";

export type SearchSelectionMode = "ALL_ITEMS" | "QUOTED_ONLY" | "MANUAL";
export type NumberConvention = "AUTO" | "BR" | "US";

export interface ProposalImportOptions {
  conference_domain?: ConferenceDomain;
  sheet_name?: string | null;
  header_row?: number | null;
  column_mapping?: Partial<Record<ProposalFieldKey, number | null>> | null;
  search_selection_mode?: SearchSelectionMode | null;
  selected_rows?: number[] | null;
  generate_missing_item_numbers?: boolean | null;
  included_doubtful_rows?: number[] | null;
  number_convention?: NumberConvention;
  expected_file_sha256?: string | null;
  preview_token?: string | null;
}

export interface ProposalSheetCandidate {
  name: string;
  index: number;
  is_active: boolean;
  row_count: number;
  col_count: number;
  detected_header_row: number | null;
  score: number;
  is_recommended: boolean;
  source_system_hint: string;
  reason: string;
}

export interface ProposalDetectedColumn {
  col_index: number;
  column_letter: string;
  raw_header: string;
  normalized_header: string;
  mapped_field: ProposalFieldKey | null;
  confidence: string;
  ambiguous_candidates: string[];
}

export interface ProposalPreviewItem {
  row_order: number;
  excel_row: number;
  source_sheet_name: string;
  item_number: string;
  item_number_generated: boolean;
  is_duplicate_item_number: boolean;
  description: string;
  unit: string | null;
  quantity: string | null;
  offered_brand: string | null;
  unit_price: string | null;
  extra_manufacturer: string | null;
  extra_model: string | null;
  extra_commercial_code: string | null;
  is_quoted: boolean;
  selected_for_search: boolean;
  has_incomplete_data: boolean;
  warnings: string[];
}

export interface ProposalIgnoredRow {
  excel_row: number;
  reason_code: string;
  reason: string;
  raw_preview: string;
}

export interface ProposalDoubtfulRow {
  excel_row: number;
  reason: string;
  raw_preview: string;
  description_candidate: string | null;
  included: boolean;
}

export interface ProposalImportIssue {
  code: string;
  severity: "blocking" | "warning" | "info" | string;
  message: string;
  excel_row?: number | null;
  field?: string | null;
  details?: Record<string, unknown> | null;
}

export interface ProposalDuplicateItemNumber {
  item_number: string;
  excel_rows: number[];
  count: number;
}

export interface ProposalImportPreviewResponse {
  file_sha256: string;
  preview_token: string;
  filename: string;
  source_system: string;
  can_confirm: boolean;
  requires_manual_intervention: boolean;
  effective_config: {
    sheet_name: string;
    header_row: number;
    column_mapping: Record<ProposalFieldKey, number | null>;
    search_selection_mode: SearchSelectionMode;
    selected_rows: number[];
    generate_missing_item_numbers: boolean;
    included_doubtful_rows: number[];
    number_convention: NumberConvention;
    conference_domain: string;
  };
  sheets: ProposalSheetCandidate[];
  header_candidates: number[];
  columns: ProposalDetectedColumn[];
  summary: {
    total_items: number;
    selected_for_search_items: number;
    quoted_items: number;
    unquoted_items: number;
    incomplete_items: number;
    ignored_rows_count: number;
    doubtful_rows_count: number;
    generated_item_numbers_count: number;
    missing_item_numbers_count: number;
    duplicate_item_numbers_count: number;
    ambiguous_numbers_count: number;
  };
  sample_items: ProposalPreviewItem[];
  items: ProposalPreviewItem[];
  ignored_rows: ProposalIgnoredRow[];
  doubtful_rows: ProposalDoubtfulRow[];
  ambiguities: ProposalImportIssue[];
  duplicate_item_numbers: ProposalDuplicateItemNumber[];
}

export interface ItemDecisionRequest {
  decision_type: SanitaryDecisionType;
  candidate_id?: string | null;
  registration_number?: string | null;
  presentation_registration_number?: string | null;
  presentation_id?: string | null;
  presentation_description?: string | null;
  model?: string | null;
  manufacturer_name?: string | null;
  holder_name?: string | null;
  normative_act?: string | null;
  normative_article?: string | null;
  justification?: string | null;
  supporting_link?: string | null;
  notes?: string | null;
  custom_export_text?: string | null;
  official_verified: boolean;
  confirm_in_operational_memory?: boolean;
  operational_memory_evidence?: string | null;
}

export interface ResearchItemRequest {
  q?: string | null;
  commercial_name?: string | null;
  technical_name?: string | null;
  registration_number?: string | null;
  holder?: string | null;
  holder_cnpj?: string | null;
  manufacturer?: string | null;
  brand?: string | null;
  model?: string | null;
  search_domain?: ItemDomain | string | null;
}

export interface MedicalDeviceGroup {
  registration_number: string;
  process_number: string;
  commercial_name: string;
  technical_name: string;
  risk_class: string;
  holder_cnpj: string;
  holder_name: string;
  publication_date: string | null;
  validity_raw: string;
  validity_date: string | null;
  is_indeterminate_validity: boolean;
  source_updated_at: string;
  manufacturers: DeviceManufacturer[];
  models: string[];
  match_evidences: string[];
  official_portal_url: string;
  official_detail_url: string | null;
  official_url_verified: boolean;
}

export interface MedicalDeviceSearchResponse {
  total_registrations: number;
  total_rows: number;
  page: number;
  page_size: number;
  count: number;
  data: MedicalDeviceGroup[];
}

export interface DatasetMetadata {
  dataset_key: string;
  source_url: string;
  source_updated_at: string | null;
  row_count: number;
  distinct_registrations: number;
  last_ingested_at: string;
}

export interface MedicalDevicesMetadataResponse {
  medical_devices: DatasetMetadata | null;
  medical_device_models: DatasetMetadata | null;
}

export interface DrugAttributes {
  registration_number: string;
  product_name: string;
  active_ingredient: string | null;
  registration_holder: string;
  regulatory_category: string;
  expiration_date: string | null;
}

export interface DrugResponse {
  count: number;
  data: DrugAttributes[];
}

export interface DrugGroupedAttributes {
  registration_number: string;
  product_name: string;
  product_names: string[];
  active_ingredient: string | null;
  active_ingredients: string[];
  registration_holder: string;
  registration_holders: string[];
  regulatory_category: string;
  regulatory_categories: string[];
  registration_statuses: string[];
  registration_status_label: string;
  has_status_divergence: boolean;
  has_data_divergence: boolean;
  data_divergences: string[];
  expiration_date: string | null;
  expiration_dates: string[];
  occurrence_count: number;
}

export interface DrugGroupedResponse {
  distinct_registrations_count: number;
  raw_rows_count: number;
  returned_count: number;
  truncated_by_limit: boolean;
  data: DrugGroupedAttributes[];
}

export interface PharmaceuticalSpecializedQuery {
  description: string;
  brand?: string;
  complementary_info?: string;
  limit?: number;
}

export interface PharmaceuticalSpecializedCandidate {
  registration_number: string;
  product_name: string;
  active_ingredient: string | null;
  regulatory_category: string;
  registration_holder: string;
  holder_cnpj: string | null;
  registration_status: string;
  match_evidences: string[];
  official_portal_url: string;
  official_detail_url: string | null;
  official_url_verified: boolean;
  extra_details: DrugCandidateExtraDetails;
}

export interface PharmaceuticalSpecializedResponse {
  query_description: string;
  brand_or_lab: string | null;
  total_candidates_evaluated: number;
  count: number;
  presentations_table_available: boolean;
  warnings: string[];
  query_extracted: DrugQueryExtractedDetail;
  candidates: PharmaceuticalSpecializedCandidate[];
}

export interface ExternalImportIssue {
  excel_row: number;
  item_number: string;
  item_id: string | null;
  match_status: string;
  external_kind: string;
  base_match: string | null;
  raw_sanitary: string;
  normalized_sanitary: string;
  had_invisible_chars: boolean;
  stored_as_text?: boolean;
  stored_as_numeric: boolean;
  numeric_warning: string | null;
  spreadsheet_description: string;
  conference_description: string | null;
  spreadsheet_brand: string | null;
  conference_brand: string | null;
  original_offered_brand?: string | null;
  brand_divergence_status?: string | null;
  base_commercial_name?: string | null;
  base_holder_name?: string | null;
  existing_decision_type: string | null;
  existing_registration_number: string | null;
  existing_decision_source: string | null;
  target_decision_type: string | null;
  already_applied: boolean;
}

export interface ExternalImportPreviewSummary {
  total_spreadsheet_rows: number;
  matched_items: number;
  exact_matches: number;
  unmatched_items: number;
  duplicate_items: number;
  brand_divergences: number;
  description_divergences: number;
  decision_conflicts: number;
  numbered_items: number;
  in_medical_devices: number;
  in_drugs: number;
  absent_from_bases: number;
  exempt_declarations: number;
  other_text_items: number;
  empty_sanitary_items: number;
  invisible_char_occurrences: number;
  numeric_storage_warnings: number;
  already_applied_items: number;
  ready_to_apply_directly: number;
}

export interface ExternalImportPreviewResponse {
  conference_id: string;
  conference_name: string;
  filename: string;
  sheet_name: string;
  summary: ExternalImportPreviewSummary;
  brand_divergences: ExternalImportIssue[];
  description_divergences: ExternalImportIssue[];
  decision_conflicts: ExternalImportIssue[];
  unmatched_items: ExternalImportIssue[];
  duplicate_items: ExternalImportIssue[];
  numeric_warnings: ExternalImportIssue[];
}

export type ExternalItemAction =
  | "skip"
  | "apply"
  | "apply_keep_brand"
  | "update_brand_and_apply";

export interface ExternalImportResolutions {
  brand_divergence_policy: "skip" | "apply" | "apply_keep_brand" | "update_brand_and_apply";
  description_divergence_policy: "skip" | "apply";
  conflict_policy: "skip" | "overwrite";
  item_actions: Record<string, ExternalItemAction>;
}

export interface ExternalImportApplyResponse {
  import_id: string;
  conference_id: string;
  filename: string;
  imported_at: string;
  applied_count: number;
  updated_brands_count?: number;
  skipped_unchanged: number;
  skipped_empty: number;
  skipped_conflict_or_divergence: number;
  skipped_unmatched: number;
  skipped_duplicate: number;
  summary: ConferenceSummaryCounts;
}

export interface CommercialSummaryCounts {
  identities_total: number;
  unverified_identities: number;
  ambiguous_aliases: number;
  unresolved_relationships: number;
  relationships_missing_target?: number;
  relationships_unverified?: number;
  relationships_unclassified?: number;
  relationships_unknown_validity?: number;
  relationships_ended_or_inactive?: number;
  brands_total: number;
}

export interface CommercialStatusResponse {
  tables_available: boolean;
  commercial_integration_enabled: boolean;
  message: string | null;
  summary: CommercialSummaryCounts | null;
}

export interface CommercialIdentityBrief {
  id: string;
  cnpj: string | null;
  reference_name: string;
  country: string | null;
  source: string;
  status: string;
  verification_status: string;
  is_active: boolean;
  is_official: boolean;
}

export interface CommercialIdentityListItem {
  id: string;
  cnpj: string | null;
  external_id_type: string | null;
  external_id_value: string | null;
  reference_name: string;
  country: string | null;
  source: string;
  status: string;
  verification_status: string;
  is_active: boolean;
  is_official: boolean;
  names_count: number;
  aliases_count: number;
  brands_count: number;
  unresolved_relationships_count: number;
  has_ambiguous_aliases: boolean;
  aliases_preview: string[];
  brands_preview: string[];
  updated_at: string | null;
}

export interface CommercialIdentityListResponse {
  tables_available: boolean;
  commercial_integration_enabled: boolean;
  message: string | null;
  total: number;
  page: number;
  page_size: number;
  count: number;
  items: CommercialIdentityListItem[];
}

export interface CommercialBusinessName {
  id: string;
  identity_id: string;
  name: string;
  name_type: string;
  source: string;
  verification_status: string;
  is_primary: boolean;
  source_reference: string | null;
  is_active: boolean;
  is_official: boolean;
  deactivated_at: string | null;
  deactivation_reason: string | null;
  created_at: string | null;
}

export interface CommercialBusinessAlias {
  id: string;
  identity_id: string;
  alias: string;
  alias_kind: string;
  source: string;
  source_reference: string | null;
  evidence: string | null;
  verification_status: string;
  is_active: boolean;
  is_official: boolean;
  deactivated_at: string | null;
  deactivation_reason: string | null;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
  created_at: string | null;
}

export interface CommercialBrandAssociation {
  id: string;
  brand_id: string;
  brand_name: string;
  identity_id: string;
  evidence_type: string;
  evidence_detail: string | null;
  source: string;
  verification_status: string;
  is_active: boolean;
  is_official: boolean;
  deactivated_at: string | null;
  deactivation_reason: string | null;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
  created_at: string | null;
}

export interface ReciprocalRelationshipBrief {
  id: string;
  source_identity_id: string;
  target_identity_id: string | null;
  relationship_type: string;
  relationship_type_detail: string | null;
  verification_status: string;
  validity_status: string;
  evidence_scope: string;
  source: string;
  evidence: string | null;
}

export interface CommercialRelationship {
  id: string;
  source_identity_id: string;
  source_identity_name: string | null;
  source_identity_cnpj: string | null;
  target_identity_id: string | null;
  target_identity_name: string | null;
  target_identity_cnpj: string | null;
  unresolved_target_name: string | null;
  relationship_type: string;
  relationship_type_detail: string | null;
  is_symmetric_type: boolean;
  source: string;
  evidence: string | null;
  verification_status: string;
  validity_status: string;
  evidence_scope: string;
  scope_detail: string | null;
  temporal_reference: string | null;
  is_event: boolean;
  event_date: string | null;
  valid_from: string | null;
  valid_until: string | null;
  ended_at: string | null;
  end_reason: string | null;
  is_active: boolean;
  is_official: boolean;
  deactivated_at: string | null;
  deactivation_reason: string | null;
  reciprocal_relationships: ReciprocalRelationshipBrief[];
  created_at: string | null;
  updated_at: string | null;
}

export interface CommercialCurationEvent {
  id: string;
  entity_type: string;
  entity_id: string;
  identity_id: string | null;
  action: string;
  evidence: string | null;
  reason: string | null;
  context_conference_id: string | null;
  context_item_id: string | null;
  created_at: string | null;
}

export interface CommercialIdentityDetailResponse {
  identity: CommercialIdentityBrief & {
    external_id_type: string | null;
    external_id_value: string | null;
    source_updated_at: string | null;
    last_official_sync_at: string | null;
    deactivated_at: string | null;
    deactivation_reason: string | null;
    created_at: string | null;
    updated_at: string | null;
  };
  names: CommercialBusinessName[];
  aliases: CommercialBusinessAlias[];
  brands: CommercialBrandAssociation[];
  relationships_from: CommercialRelationship[];
  relationships_to: CommercialRelationship[];
  curation_events: CommercialCurationEvent[];
}

export interface CommercialPendingRelationshipsResponse {
  total: number;
  page: number;
  page_size: number;
  count: number;
  items: CommercialRelationship[];
}

export interface CommercialPreviewCandidate {
  identity_id: string;
  cnpj: string | null;
  reference_name: string;
  country: string | null;
  status: string;
  match_type: string;
  matched_value: string;
  evidence_source: string;
  verification_status: string;
  brand_name: string | null;
  brand_evidence: string | null;
}

export interface CommercialPreviewResponse {
  query_term: string | null;
  query_cnpj: string | null;
  resolved: boolean;
  is_ambiguous: boolean;
  ambiguity_reason: string | null;
  candidates: CommercialPreviewCandidate[];
  shared_alias_identities: CommercialIdentityBrief[];
  shared_brand_identities: CommercialIdentityBrief[];
}

export interface ContextualCreateRequest {
  conference_id: string;
  item_id: string;
  association_kind: "ALIAS" | "BRAND";
  term: string;
  identity_id?: string | null;
  new_identity?: {
    reference_name: string;
    cnpj?: string | null;
    country?: string | null;
  } | null;
  alias_kind?: string;
  evidence_type?: string;
  evidence: string;
  verification_status?: string;
}

export interface ContextualCreateResponse {
  association_kind: "ALIAS" | "BRAND";
  identity: CommercialIdentityBrief;
  created_identity: boolean;
  record_id: string;
  term: string;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
}

export interface OperationalMemorySummary {
  products_total: number;
  observations_total: number;
  associations_total: number;
  unreviewed_associations: number;
  confirmed_associations: number;
  pending_revaluation_associations: number;
  absent_official_associations: number;
  conflicting_products_count: number;
  events_total: number;
}

export interface OperationalMemoryStatusResponse {
  tables_available: boolean;
  message: string | null;
  summary: OperationalMemorySummary | null;
}

export interface OperationalAssociationBrief {
  id: string;
  product_id: string;
  registration_number: string;
  sanitary_category: string;
  origin: string;
  review_status: string;
  official_presence_status: string;
  official_base: string | null;
  base_source_updated_at: string | null;
  revaluation_reason: string | null;
  conference_id: string | null;
  conference_item_id: string | null;
  decision_event_id: string | null;
  source_observation_id: string | null;
  brand_divergence_status: string | null;
  evidence: string | null;
  notes: string | null;
  supersedes_association_id: string | null;
  confirmed_at: string | null;
  confirmed_by: string | null;
  is_active: boolean;
  deactivated_at: string | null;
  deactivation_reason: string | null;
}

export interface OperationalAssociationDetail extends OperationalAssociationBrief {
  created_at: string | null;
  updated_at: string | null;
  official_snapshot: Record<string, unknown> | null;
  current_official_presence: string | null;
  current_official_base: string | null;
  current_official_snapshot: Record<string, unknown> | null;
  current_base_source_updated_at: string | null;
  snapshot_differs_from_current: boolean;
}

export interface OperationalProductListItem {
  id: string;
  identity_key: string;
  domain: string;
  original_description: string;
  normalized_description: string;
  offered_brand: string | null;
  normalized_brand: string | null;
  commercial_identity_id: string | null;
  commercial_identity_label: string | null;
  commercial_resolution_status: string | null;
  technical_fingerprint: string;
  comparison_fingerprint: string;
  normalization_version: string;
  source: string;
  source_reference: string | null;
  is_active: boolean;
  technical_features: Record<string, unknown>;
  observations_count: number;
  active_associations_count: number;
  distinct_registrations_count: number;
  has_conflicts: boolean;
  has_pending_revaluation: boolean;
  confirmed_count: number;
  unreviewed_count: number;
  absent_official_count: number;
  associations: OperationalAssociationBrief[];
}

export interface OperationalProductListResponse {
  tables_available: boolean;
  message: string | null;
  total: number;
  page: number;
  page_size: number;
  count: number;
  items: OperationalProductListItem[];
}

export interface OperationalObservation {
  id: string;
  product_id: string;
  conference_id: string | null;
  conference_name: string | null;
  conference_item_id: string | null;
  item_number: string | null;
  observed_domain: string;
  observed_description: string;
  observed_brand: string | null;
  commercial_identity_id: string | null;
  brand_divergence_status: string | null;
  technical_fingerprint: string;
  source: string;
  source_decision_type: string | null;
  source_decision_source: string | null;
  observed_registration_number: string | null;
  notes: string | null;
  observed_at: string | null;
}

export interface OperationalMemoryEvent {
  id: string;
  entity_type: string;
  entity_id: string;
  product_id: string | null;
  action: string;
  payload_before: Record<string, unknown> | null;
  payload_after: Record<string, unknown> | null;
  reason: string | null;
  actor: string | null;
  created_at: string | null;
}

export interface OperationalProductDetailResponse {
  product: {
    id: string;
    identity_key: string;
    domain: string;
    original_description: string;
    normalized_description: string;
    offered_brand: string | null;
    normalized_brand: string | null;
    commercial_identity_id: string | null;
    commercial_identity_label: string | null;
    commercial_resolution_status: string | null;
    technical_fingerprint: string;
    comparison_fingerprint: string;
    normalization_version: string;
    source: string;
    source_reference: string | null;
    is_active: boolean;
    technical_features: Record<string, unknown>;
    created_at: string | null;
    updated_at: string | null;
  };
  has_conflicts: boolean;
  observations: OperationalObservation[];
  associations: OperationalAssociationDetail[];
  history: OperationalMemoryEvent[];
}

export interface ConferenceItemOperationalReference {
  association_id: string;
  product_id: string;
  registration_number: string;
  sanitary_category: string;
  origin: string;
  review_status: string;
  classification: string;
  match_score: number;
  is_definitive_equivalence: boolean;
  comparison_profile_version?: string;
  retrieval_strategy?: string;
  retrieval_reason?: string | null;
  technical_compatibility_status?: string;
  eligibility_status?: string;
  source_conference_id: string | null;
  source_conference_name: string | null;
  source_item_id: string | null;
  source_item_number: string | null;
  is_same_conference: boolean;
  source_description: string;
  source_brand: string | null;
  historical_official_presence: string;
  historical_official_base: string | null;
  historical_base_source_updated_at: string | null;
  current_official_presence: string;
  current_official_base: string | null;
  current_base_source_updated_at: string | null;
  current_commercial_name: string | null;
  current_holder_name: string | null;
  evidence: string | null;
  notes: string | null;
  confirmed_by: string | null;
  confirmed_at: string | null;
  technical_matches: string[];
  technical_conflicts: string[];
  missing_critical_attributes?: string[];
  unrequested_historical_attributes?: string[];
  missing_technical_attributes_warning: string | null;
  brand_compatible: boolean | null;
  commercial_identity_compatible: boolean;
  has_product_reg_conflict: boolean;
  can_direct_reuse: boolean;
  reuse_block_reason: string | null;
}

export interface ConferenceItemOperationalReferencesResponse {
  tables_available: boolean;
  message: string | null;
  conference_id: string;
  item_id: string;
  blocked_by_brand_divergence: boolean;
  excluded_self_references_count: number;
  total_references: number;
  recommended_references: ConferenceItemOperationalReference[];
  unreviewed_references: ConferenceItemOperationalReference[];
  conflicting_references: ConferenceItemOperationalReference[];
  absent_from_official_references: ConferenceItemOperationalReference[];
  pending_revaluation_references: ConferenceItemOperationalReference[];
  insufficient_or_incompatible_references: ConferenceItemOperationalReference[];
}


export interface CommercialLinkEvidenceItem {
  link_kind: string;
  label: string;
  detail_kind: string | null;
  source: string;
  source_reference: string | null;
  evidence: string | null;
  verification_status: string;
  is_shared: boolean;
  shared_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface ConsolidatedCommercialRelationship {
  relationship_type: string;
  relationship_type_detail: string | null;
  verification_status: string;
  validity_status: string;
  evidence_scope: string;
  scope_detail: string | null;
  temporal_reference: string | null;
  event_date: string | null;
  valid_from: string | null;
  valid_until: string | null;
  source: string;
  source_label: string;
  source_identity_name: string;
  source_identity_cnpj: string | null;
  target_identity_name: string;
  target_identity_cnpj: string | null;
  is_bidirectional: boolean;
  direction_count: number;
  evidences: string[];
  created_at: string | null;
  updated_at: string | null;
}

export interface CommercialLinkContextResponse {
  tables_available: boolean;
  term: string;
  holder_cnpj: string | null;
  holder_name: string | null;
  matched: boolean;
  match_classification?:
    | "CONFIRMED_LINK"
    | "UNVERIFIED_LINK"
    | "AMBIGUOUS_IDENTITY"
    | "TEXT_HYPOTHESIS_ONLY"
    | "NO_LINK"
    | string;
  term_is_ambiguous?: boolean;
  term_identity_count?: number;
  term_resolved_identities?: CommercialIdentityBrief[];
  identity: CommercialIdentityBrief | null;
  links: CommercialLinkEvidenceItem[];
  consolidated_relationships?: ConsolidatedCommercialRelationship[];
  relationships: CommercialRelationship[];
}
