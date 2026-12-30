import { apiJson, apiRequest } from "./client";
import type {
  CommercialBrandAssociation,
  CommercialBusinessAlias,
  CommercialBusinessName,
  CommercialIdentityBrief,
  CommercialIdentityDetailResponse,
  CommercialIdentityListResponse,
  CommercialLinkContextResponse,
  CommercialPendingRelationshipsResponse,
  CommercialPreviewResponse,
  CommercialRelationship,
  CommercialStatusResponse,
  ContextualCreateRequest,
  ContextualCreateResponse,
} from "./types";

export function getCommercialStatus(): Promise<CommercialStatusResponse> {
  return apiRequest<CommercialStatusResponse>("/commercial-knowledge/status");
}

export function listCommercialIdentities(params: {
  q?: string;
  search_type?: string;
  source?: string;
  verification_status?: string;
  pending_filter?: string;
  include_inactive?: boolean;
  page?: number;
  page_size?: number;
}): Promise<CommercialIdentityListResponse> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.search_type) qs.set("search_type", params.search_type);
  if (params.source) qs.set("source", params.source);
  if (params.verification_status) {
    qs.set("verification_status", params.verification_status);
  }
  if (params.pending_filter) qs.set("pending_filter", params.pending_filter);
  if (params.include_inactive !== undefined) {
    qs.set("include_inactive", String(params.include_inactive));
  }
  if (params.page !== undefined) qs.set("page", String(params.page));
  if (params.page_size !== undefined) qs.set("page_size", String(params.page_size));
  return apiRequest<CommercialIdentityListResponse>(
    `/commercial-knowledge/identities?${qs.toString()}`,
  );
}

export function getCommercialIdentityDetail(
  identityId: string,
  includeInactive = false,
): Promise<CommercialIdentityDetailResponse> {
  const qs = includeInactive ? "?include_inactive=true" : "";
  return apiRequest<CommercialIdentityDetailResponse>(
    `/commercial-knowledge/identities/${identityId}${qs}`,
  );
}

export function createCommercialIdentity(payload: {
  reference_name: string;
  cnpj?: string | null;
  country?: string | null;
  verification_status?: string;
  evidence?: string | null;
}): Promise<CommercialIdentityBrief> {
  return apiJson<CommercialIdentityBrief>(
    "/commercial-knowledge/identities",
    "POST",
    payload,
  );
}

export function updateCommercialIdentity(
  identityId: string,
  payload: {
    reference_name?: string;
    cnpj?: string | null;
    country?: string | null;
    verification_status?: string;
    evidence?: string | null;
  },
): Promise<CommercialIdentityBrief> {
  return apiJson<CommercialIdentityBrief>(
    `/commercial-knowledge/identities/${identityId}`,
    "PATCH",
    payload,
  );
}

export function deactivateCommercialIdentity(
  identityId: string,
  reason: string,
): Promise<CommercialIdentityBrief> {
  return apiJson<CommercialIdentityBrief>(
    `/commercial-knowledge/identities/${identityId}/deactivate`,
    "POST",
    { reason },
  );
}

export function reactivateCommercialIdentity(
  identityId: string,
  reason?: string,
): Promise<CommercialIdentityBrief> {
  return apiJson<CommercialIdentityBrief>(
    `/commercial-knowledge/identities/${identityId}/reactivate`,
    "POST",
    reason ? { reason } : {},
  );
}

export function addCommercialName(
  identityId: string,
  payload: {
    name: string;
    name_type: string;
    evidence?: string | null;
    is_historical_change_confirmed?: boolean;
    verification_status?: string;
  },
): Promise<CommercialBusinessName> {
  return apiJson<CommercialBusinessName>(
    `/commercial-knowledge/identities/${identityId}/names`,
    "POST",
    payload,
  );
}

export function updateCommercialName(
  nameId: string,
  payload: {
    name?: string;
    name_type?: string;
    verification_status?: string;
    evidence?: string | null;
    is_historical_change_confirmed?: boolean;
  },
): Promise<CommercialBusinessName> {
  return apiJson<CommercialBusinessName>(
    `/commercial-knowledge/names/${nameId}`,
    "PATCH",
    payload,
  );
}

export function deactivateCommercialName(
  nameId: string,
  reason: string,
): Promise<CommercialBusinessName> {
  return apiJson<CommercialBusinessName>(
    `/commercial-knowledge/names/${nameId}/deactivate`,
    "POST",
    { reason },
  );
}

export function addCommercialAlias(
  identityId: string,
  payload: {
    alias: string;
    alias_kind: string;
    evidence?: string | null;
    source_reference?: string | null;
    verification_status?: string;
  },
): Promise<{
  alias: CommercialBusinessAlias;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
}> {
  return apiJson(
    `/commercial-knowledge/identities/${identityId}/aliases`,
    "POST",
    payload,
  );
}

export function updateCommercialAlias(
  aliasId: string,
  payload: {
    alias?: string;
    alias_kind?: string;
    verification_status?: string;
    evidence?: string | null;
    source_reference?: string | null;
  },
): Promise<{
  alias: CommercialBusinessAlias;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
}> {
  return apiJson(`/commercial-knowledge/aliases/${aliasId}`, "PATCH", payload);
}

export function deactivateCommercialAlias(
  aliasId: string,
  reason: string,
): Promise<CommercialBusinessAlias> {
  return apiJson<CommercialBusinessAlias>(
    `/commercial-knowledge/aliases/${aliasId}/deactivate`,
    "POST",
    { reason },
  );
}

export function addCommercialBrandAssociation(payload: {
  brand_name: string;
  identity_id: string;
  evidence_type: string;
  evidence_detail?: string | null;
  verification_status?: string;
}): Promise<{
  association: CommercialBrandAssociation;
  is_shared: boolean;
  shared_identities: CommercialIdentityBrief[];
}> {
  return apiJson("/commercial-knowledge/brands/associations", "POST", payload);
}

export function updateCommercialBrandAssociation(
  associationId: string,
  payload: {
    evidence_type?: string;
    evidence_detail?: string | null;
    verification_status?: string;
  },
): Promise<CommercialBrandAssociation> {
  return apiJson<CommercialBrandAssociation>(
    `/commercial-knowledge/brands/associations/${associationId}`,
    "PATCH",
    payload,
  );
}

export function deactivateCommercialBrandAssociation(
  associationId: string,
  reason: string,
): Promise<CommercialBrandAssociation> {
  return apiJson<CommercialBrandAssociation>(
    `/commercial-knowledge/brands/associations/${associationId}/deactivate`,
    "POST",
    { reason },
  );
}

export function listPendingCommercialRelationships(
  page = 1,
  pageSize = 20,
  reviewFilter = "all_reviewable",
  q?: string,
): Promise<CommercialPendingRelationshipsResponse> {
  const qs = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
    review_filter: reviewFilter,
  });
  if (q?.trim()) qs.set("q", q.trim());
  return apiRequest<CommercialPendingRelationshipsResponse>(
    `/commercial-knowledge/pending-relationships?${qs.toString()}`,
  );
}

export function createCommercialRelationship(payload: {
  source_identity_id: string;
  target_identity_id: string;
  relationship_type: string;
  relationship_type_detail?: string | null;
  evidence: string;
  registration_number?: string | null;
  product_context?: string | null;
  verification_status?: string;
  validity_status?: string;
  evidence_scope?: string;
  scope_detail?: string | null;
  temporal_reference?: string | null;
  is_event?: boolean;
  event_date?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  end_reason?: string | null;
}): Promise<CommercialRelationship> {
  return apiJson<CommercialRelationship>(
    "/commercial-knowledge/relationships",
    "POST",
    payload,
  );
}

export function resolveCommercialRelationship(
  relationshipId: string,
  payload: {
    target_identity_id?: string | null;
    evidence?: string | null;
    reclassified_type?: string | null;
    relationship_type_detail?: string | null;
    registration_number?: string | null;
    product_context?: string | null;
    verification_status?: string | null;
    validity_status?: string | null;
    evidence_scope?: string | null;
    scope_detail?: string | null;
    temporal_reference?: string | null;
    is_event?: boolean | null;
    event_date?: string | null;
    valid_from?: string | null;
    valid_until?: string | null;
    end_reason?: string | null;
    apply_to_reciprocal_id?: string | null;
    reciprocal_relationship_type?: string | null;
    reciprocal_relationship_type_detail?: string | null;
  },
): Promise<CommercialRelationship> {
  return apiJson<CommercialRelationship>(
    `/commercial-knowledge/relationships/${relationshipId}/review`,
    "POST",
    payload,
  );
}

export function endCommercialRelationship(
  relationshipId: string,
  payload: {
    end_reason: string;
    valid_until?: string | null;
    temporal_reference?: string | null;
    apply_to_reciprocal_id?: string | null;
  },
): Promise<CommercialRelationship> {
  return apiJson<CommercialRelationship>(
    `/commercial-knowledge/relationships/${relationshipId}/end`,
    "POST",
    payload,
  );
}

export function updateCommercialRelationship(
  relationshipId: string,
  payload: {
    verification_status?: string;
    evidence?: string | null;
  },
): Promise<CommercialRelationship> {
  return apiJson<CommercialRelationship>(
    `/commercial-knowledge/relationships/${relationshipId}`,
    "PATCH",
    payload,
  );
}

export function deactivateCommercialRelationship(
  relationshipId: string,
  reason: string,
): Promise<CommercialRelationship> {
  return apiJson<CommercialRelationship>(
    `/commercial-knowledge/relationships/${relationshipId}/deactivate`,
    "POST",
    { reason },
  );
}

export function getCommercialLinkContext(params: {
  term: string;
  holder_cnpj?: string | null;
  holder_name?: string | null;
}): Promise<CommercialLinkContextResponse> {
  const qs = new URLSearchParams({ term: params.term.trim() });
  if (params.holder_cnpj?.trim()) qs.set("holder_cnpj", params.holder_cnpj.trim());
  if (params.holder_name?.trim()) qs.set("holder_name", params.holder_name.trim());
  return apiRequest<CommercialLinkContextResponse>(
    `/commercial-knowledge/link-context?${qs.toString()}`,
  );
}

export function previewCommercialResolution(params: {
  term?: string;
  cnpj?: string;
}): Promise<CommercialPreviewResponse> {
  const qs = new URLSearchParams();
  if (params.term?.trim()) qs.set("term", params.term.trim());
  if (params.cnpj?.trim()) qs.set("cnpj", params.cnpj.trim());
  return apiRequest<CommercialPreviewResponse>(
    `/commercial-knowledge/preview?${qs.toString()}`,
  );
}

export function createContextualCommercialAssociation(
  payload: ContextualCreateRequest,
): Promise<ContextualCreateResponse> {
  return apiJson<ContextualCreateResponse>(
    "/commercial-knowledge/contextual",
    "POST",
    payload,
  );
}
