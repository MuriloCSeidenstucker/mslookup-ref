export type ConferenceStatus = "IMPORTED" | "SEARCHING" | "IN_REVIEW" | "COMPLETED";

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
  | "EXTERNAL_SPREADSHEET";

export interface ConferenceSummaryCounts {
  total_items: number;
  quoted_items: number;
  quoted_decided: number;
  quoted_pending: number;
  unquoted_items?: number;
  official_verified: number;
  base_change_alerts: number;
  selected_awaiting_search?: number;
  selected_search_error?: number;
  by_search_status: Record<string, number>;
  by_review_status: Record<string, number>;
  by_decision_type: Record<string, number>;
  by_decision_type_quoted?: Record<string, number>;
}

export interface Conference {
  id: string;
  name: string;
  source_filename: string;
  source_system: string;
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

export interface Candidate {
  id: string;
  item_id: string;
  rank_order: number;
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
}

export interface CandidateListResponse {
  item_id: string;
  total_found: number;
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
  item_number: string;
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

export interface ItemDecisionRequest {
  decision_type: SanitaryDecisionType;
  candidate_id?: string | null;
  registration_number?: string | null;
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
