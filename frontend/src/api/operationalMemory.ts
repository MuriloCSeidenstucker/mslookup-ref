import { apiJson, apiRequest } from "./client";
import type {
  ConferenceItemOperationalReferencesResponse,
  OperationalAssociationBrief,
  OperationalMemoryStatusResponse,
  OperationalProductDetailResponse,
  OperationalProductListResponse,
} from "./types";

export function getOperationalMemoryStatus(): Promise<OperationalMemoryStatusResponse> {
  return apiRequest<OperationalMemoryStatusResponse>("/operational-memory/status");
}

export function listOperationalProducts(params: {
  q?: string;
  filter_mode?: string;
  domain?: string;
  include_inactive?: boolean;
  page?: number;
  page_size?: number;
}): Promise<OperationalProductListResponse> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.filter_mode) qs.set("filter_mode", params.filter_mode);
  if (params.domain) qs.set("domain", params.domain);
  if (params.include_inactive !== undefined) {
    qs.set("include_inactive", String(params.include_inactive));
  }
  if (params.page !== undefined) qs.set("page", String(params.page));
  if (params.page_size !== undefined) qs.set("page_size", String(params.page_size));
  return apiRequest<OperationalProductListResponse>(
    `/operational-memory/products?${qs.toString()}`,
  );
}

export function getOperationalProductDetail(
  productId: string,
): Promise<OperationalProductDetailResponse> {
  return apiRequest<OperationalProductDetailResponse>(
    `/operational-memory/products/${productId}`,
  );
}

export function getConferenceItemOperationalReferences(
  conferenceId: string,
  itemId: string,
): Promise<ConferenceItemOperationalReferencesResponse> {
  return apiRequest<ConferenceItemOperationalReferencesResponse>(
    `/operational-memory/conferences/${conferenceId}/items/${itemId}/references`,
  );
}

export function confirmOperationalAssociation(
  associationId: string,
  payload: { evidence: string; actor?: string; notes?: string | null },
): Promise<OperationalAssociationBrief> {
  return apiJson<OperationalAssociationBrief>(
    `/operational-memory/associations/${associationId}/confirm`,
    "POST",
    { actor: "operador", ...payload },
  );
}

export function correctOperationalAssociation(
  associationId: string,
  payload: {
    new_registration_number: string;
    reason: string;
    actor?: string;
    new_sanitary_category?: string | null;
    evidence?: string | null;
    confirm_new?: boolean;
  },
): Promise<{
  superseded_association: OperationalAssociationBrief;
  new_association: OperationalAssociationBrief;
}> {
  return apiJson(
    `/operational-memory/associations/${associationId}/correct`,
    "POST",
    { actor: "operador", ...payload },
  );
}

export function deactivateOperationalAssociation(
  associationId: string,
  payload: { reason: string; actor?: string },
): Promise<OperationalAssociationBrief> {
  return apiJson<OperationalAssociationBrief>(
    `/operational-memory/associations/${associationId}/deactivate`,
    "POST",
    { actor: "operador", ...payload },
  );
}

export function revaluateOperationalMemory(payload?: {
  product_id?: string | null;
  actor?: string;
}): Promise<{
  checked_count: number;
  flagged_for_revaluation: number;
  unchanged_count: number;
  message?: string | null;
}> {
  return apiJson("/operational-memory/revaluate", "POST", {
    actor: "operador",
    ...(payload || {}),
  });
}
