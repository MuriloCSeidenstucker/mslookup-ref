import { apiRequest } from "./client";
import type { DrugResponse } from "./types";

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
