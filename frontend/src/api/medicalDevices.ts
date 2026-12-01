import { apiRequest } from "./client";
import type {
  MedicalDeviceGroup,
  MedicalDeviceSearchResponse,
  MedicalDevicesMetadataResponse,
} from "./types";

export interface MedicalDeviceSearchParams {
  q?: string;
  commercial_name?: string;
  technical_name?: string;
  registration_number?: string;
  holder?: string;
  holder_cnpj?: string;
  manufacturer?: string;
  brand?: string;
  model?: string;
  page?: number;
  page_size?: number;
}

export function searchMedicalDevices(
  paramsInput: MedicalDeviceSearchParams,
): Promise<MedicalDeviceSearchResponse> {
  const params = new URLSearchParams();
  Object.entries(paramsInput).forEach(([key, val]) => {
    if (val !== undefined && val !== null && String(val).trim() !== "") {
      params.set(key, String(val).trim());
    }
  });
  return apiRequest<MedicalDeviceSearchResponse>(
    `/medical-devices/search?${params.toString()}`,
  );
}

export function getMedicalDevicesMetadata(): Promise<MedicalDevicesMetadataResponse> {
  return apiRequest<MedicalDevicesMetadataResponse>("/medical-devices/metadata");
}

export function getMedicalDeviceByRegistration(
  registrationNumber: string,
): Promise<MedicalDeviceGroup> {
  return apiRequest<MedicalDeviceGroup>(
    `/medical-devices/${encodeURIComponent(registrationNumber)}`,
  );
}
