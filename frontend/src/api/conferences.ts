import { apiDownloadFile, apiJson, apiRequest } from "./client";
import type {
  CandidateListResponse,
  Conference,
  ConferenceDomain,
  ConferenceItem,
  ConferenceItemListResponse,
  ConferenceProgress,
  ExternalImportApplyResponse,
  ExternalImportPreviewResponse,
  ExternalImportResolutions,
  ItemDecisionRequest,
  ItemDomain,
  ProposalImportOptions,
  ProposalImportPreviewResponse,
  ResearchItemRequest,
} from "./types";

export interface ListItemsFilters {
  search_status?: string;
  review_status?: string;
  decision_type?: string;
  only_quoted?: boolean;
  only_selected_for_search?: boolean;
  pending_only?: boolean;
  selected_only?: boolean;
  no_candidates_only?: boolean;
  incomplete_only?: boolean;
  item_number?: string;
  q?: string;
  page?: number;
  page_size?: number;
}

export function listConferences(): Promise<Conference[]> {
  return apiRequest<Conference[]>("/conferences/");
}

export function getConference(conferenceId: string): Promise<Conference> {
  return apiRequest<Conference>(`/conferences/${encodeURIComponent(conferenceId)}`);
}

export function renameConference(conferenceId: string, name: string): Promise<Conference> {
  return apiJson<Conference>(`/conferences/${encodeURIComponent(conferenceId)}`, "PATCH", {
    name,
  });
}

export function deleteConference(
  conferenceId: string,
): Promise<{ deleted: boolean; id: string }> {
  return apiJson<{ deleted: boolean; id: string }>(
    `/conferences/${encodeURIComponent(conferenceId)}`,
    "DELETE",
  );
}

export function getConferenceProgress(conferenceId: string): Promise<ConferenceProgress> {
  return apiRequest<ConferenceProgress>(
    `/conferences/${encodeURIComponent(conferenceId)}/progress`,
  );
}

function appendProposalImportOptions(
  form: FormData,
  options?: ProposalImportOptions,
): void {
  if (!options) return;
  if (options.sheet_name) {
    form.append("sheet_name", options.sheet_name);
  }
  if (options.header_row != null) {
    form.append("header_row", String(options.header_row));
  }
  if (options.column_mapping !== undefined && options.column_mapping !== null) {
    form.append("column_mapping_json", JSON.stringify(options.column_mapping));
  }
  if (options.search_selection_mode) {
    form.append("search_selection_mode", options.search_selection_mode);
  }
  if (options.selected_rows !== undefined && options.selected_rows !== null) {
    form.append("selected_rows_json", JSON.stringify(options.selected_rows));
  }
  if (
    options.generate_missing_item_numbers !== undefined &&
    options.generate_missing_item_numbers !== null
  ) {
    form.append(
      "generate_missing_item_numbers",
      String(options.generate_missing_item_numbers),
    );
  }
  if (
    options.included_doubtful_rows !== undefined &&
    options.included_doubtful_rows !== null
  ) {
    form.append(
      "included_doubtful_rows_json",
      JSON.stringify(options.included_doubtful_rows),
    );
  }
  if (options.number_convention) {
    form.append("number_convention", options.number_convention);
  }
  if (options.expected_file_sha256) {
    form.append("expected_file_sha256", options.expected_file_sha256);
  }
  if (options.preview_token) {
    form.append("preview_token", options.preview_token);
  }
}

export function previewConferenceExcel(
  file: File,
  options?: ProposalImportOptions,
): Promise<ProposalImportPreviewResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("conference_domain", options?.conference_domain || "MEDICAL_DEVICES");
  appendProposalImportOptions(form, options);
  return apiRequest<ProposalImportPreviewResponse>("/conferences/import/preview", {
    method: "POST",
    body: form,
  });
}

export function importConferenceExcel(
  file: File,
  name?: string,
  conferenceDomain: ConferenceDomain = "MEDICAL_DEVICES",
  options?: ProposalImportOptions,
): Promise<Conference> {
  const form = new FormData();
  form.append("file", file);
  if (name && name.trim()) {
    form.append("name", name.trim());
  }
  if (conferenceDomain) {
    form.append("conference_domain", conferenceDomain);
  }
  appendProposalImportOptions(form, options);
  return apiRequest<Conference>("/conferences/import", {
    method: "POST",
    body: form,
  });
}

export function updateItemDomain(
  conferenceId: string,
  itemId: string,
  itemDomain: ItemDomain,
  notes?: string,
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/domain`,
    "PATCH",
    { item_domain: itemDomain, notes: notes ?? null },
  );
}

export function startConferenceSearch(
  conferenceId: string,
  options: {
    item_ids?: string[] | null;
    only_selected?: boolean;
    only_unsearched?: boolean;
    run_async?: boolean;
  } = {},
): Promise<{ conference_id: string; search_total: number; search_running: boolean }> {
  return apiJson(`/conferences/${encodeURIComponent(conferenceId)}/search`, "POST", {
    item_ids: options.item_ids ?? null,
    only_selected: options.only_selected ?? true,
    only_unsearched: options.only_unsearched ?? false,
    run_async: options.run_async ?? true,
  });
}

export function listConferenceItems(
  conferenceId: string,
  filters: ListItemsFilters = {},
): Promise<ConferenceItemListResponse> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== "") {
      params.set(key, String(val));
    }
  });
  const qs = params.toString();
  return apiRequest<ConferenceItemListResponse>(
    `/conferences/${encodeURIComponent(conferenceId)}/items${qs ? `?${qs}` : ""}`,
  );
}

export async function listAllConferenceItems(conferenceId: string): Promise<ConferenceItem[]> {
  const pageSize = 200;
  let page = 1;
  const collected: ConferenceItem[] = [];
  while (true) {
    const res = await listConferenceItems(conferenceId, { page, page_size: pageSize });
    collected.push(...res.items);
    if (collected.length >= res.total || res.items.length === 0) {
      break;
    }
    page += 1;
  }
  return collected;
}

export function updateItemsSearchSelection(
  conferenceId: string,
  itemIds: string[],
  selectedForSearch: boolean,
): Promise<{ updated: number; selected_for_search: boolean }> {
  return apiJson(
    `/conferences/${encodeURIComponent(conferenceId)}/items/selection`,
    "PATCH",
    {
      item_ids: itemIds,
      selected_for_search: selectedForSearch,
    },
  );
}

export function getConferenceItem(
  conferenceId: string,
  itemId: string,
): Promise<ConferenceItem> {
  return apiRequest<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}`,
  );
}

export function listItemCandidates(
  conferenceId: string,
  itemId: string,
  page = 1,
  pageSize = 20,
): Promise<CandidateListResponse> {
  return apiRequest<CandidateListResponse>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/candidates?page=${page}&page_size=${pageSize}`,
  );
}

export function researchConferenceItem(
  conferenceId: string,
  itemId: string,
  payload: ResearchItemRequest = {},
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/research`,
    "POST",
    payload,
  );
}

export function saveItemDecision(
  conferenceId: string,
  itemId: string,
  payload: ItemDecisionRequest,
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/decision`,
    "PUT",
    payload,
  );
}

export function clearItemDecision(
  conferenceId: string,
  itemId: string,
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/decision`,
    "DELETE",
  );
}

export function markItemPendingRevision(
  conferenceId: string,
  itemId: string,
  notes?: string,
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/mark-pending`,
    "POST",
    notes ? { notes } : {},
  );
}

export function resolveItemBrandDivergence(
  conferenceId: string,
  itemId: string,
  action: "update_brand" | "keep_brand",
  targetBrand?: string | null,
): Promise<ConferenceItem> {
  return apiJson<ConferenceItem>(
    `/conferences/${encodeURIComponent(conferenceId)}/items/${encodeURIComponent(itemId)}/resolve-brand`,
    "POST",
    { action, target_brand: targetBrand ?? null },
  );
}

export function finalizeConference(conferenceId: string): Promise<Conference> {
  return apiJson<Conference>(
    `/conferences/${encodeURIComponent(conferenceId)}/finalize`,
    "POST",
  );
}

export function exportConferenceExcel(
  conferenceId: string,
  options: { only_quoted?: boolean; require_complete?: boolean; conferenceName?: string } = {},
): Promise<{ blob: Blob; filename: string }> {
  const params = new URLSearchParams();
  if (options.only_quoted) params.set("only_quoted", "true");
  if (options.require_complete) params.set("require_complete", "true");
  const qs = params.toString();
  const safeBase = (options.conferenceName || "conferencia").replace(/\s+/g, "_").slice(0, 40);
  return apiDownloadFile(
    `/conferences/${encodeURIComponent(conferenceId)}/export${qs ? `?${qs}` : ""}`,
    `Conferencia_${safeBase}.xlsx`,
  );
}

export function previewExternalResultsImport(
  conferenceId: string,
  file: File,
): Promise<ExternalImportPreviewResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<ExternalImportPreviewResponse>(
    `/conferences/${encodeURIComponent(conferenceId)}/external-import/preview`,
    {
      method: "POST",
      body: form,
    },
  );
}

export function applyExternalResultsImport(
  conferenceId: string,
  file: File,
  resolutions: ExternalImportResolutions,
): Promise<ExternalImportApplyResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("resolutions_json", JSON.stringify(resolutions));
  return apiRequest<ExternalImportApplyResponse>(
    `/conferences/${encodeURIComponent(conferenceId)}/external-import/apply`,
    {
      method: "POST",
      body: form,
    },
  );
}
