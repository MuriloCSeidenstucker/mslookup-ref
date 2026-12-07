import { apiRequest } from "./client";
import type {
  DrugGroupedResponse,
  DrugResponse,
  PharmaceuticalSpecializedQuery,
  PharmaceuticalSpecializedResponse,
} from "./types";

export interface DrugSearchParams {
  product_name: string;
  active_ingredient?: string;
  registration_holder?: string;
  regulatory_category?: string;
}

export function searchDrugs(paramsInput: DrugSearchParams): Promise<DrugResponse> {
  const params = new URLSearchParams();
  params.set("product_name", paramsInput.product_name.trim());
  if (paramsInput.active_ingredient?.trim()) {
    params.set("active_ingredient", paramsInput.active_ingredient.trim());
  }
  if (paramsInput.registration_holder?.trim()) {
    params.set("registration_holder", paramsInput.registration_holder.trim());
  }
  if (paramsInput.regulatory_category?.trim()) {
    params.set("regulatory_category", paramsInput.regulatory_category.trim());
  }
  return apiRequest<DrugResponse>(`/drugs/?${params.toString()}`);
}

export function searchDrugsGrouped(
  paramsInput: DrugSearchParams & { limit?: number },
): Promise<DrugGroupedResponse> {
  const params = new URLSearchParams();
  params.set("product_name", paramsInput.product_name.trim());
  if (paramsInput.active_ingredient?.trim()) {
    params.set("active_ingredient", paramsInput.active_ingredient.trim());
  }
  if (paramsInput.registration_holder?.trim()) {
    params.set("registration_holder", paramsInput.registration_holder.trim());
  }
  if (paramsInput.regulatory_category?.trim()) {
    params.set("regulatory_category", paramsInput.regulatory_category.trim());
  }
  if (paramsInput.limit && paramsInput.limit > 0) {
    params.set("limit", String(paramsInput.limit));
  }
  return apiRequest<DrugGroupedResponse>(`/drugs/grouped?${params.toString()}`);
}

export function searchDrugsSpecialized(
  paramsInput: PharmaceuticalSpecializedQuery,
): Promise<PharmaceuticalSpecializedResponse> {
  const params = new URLSearchParams();
  params.set("description", paramsInput.description.trim());
  if (paramsInput.brand?.trim()) {
    params.set("brand", paramsInput.brand.trim());
  }
  if (paramsInput.complementary_info?.trim()) {
    params.set("complementary_info", paramsInput.complementary_info.trim());
  }
  if (paramsInput.limit && paramsInput.limit > 0) {
    params.set("limit", String(paramsInput.limit));
  }
  return apiRequest<PharmaceuticalSpecializedResponse>(
    `/drugs/specialized-search?${params.toString()}`,
  );
}
