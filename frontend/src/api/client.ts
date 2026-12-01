export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:5000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  title: string;

  constructor(status: number, title: string, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.title = title;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let title = `Erro ${response.status}`;
  let detail = response.statusText || "Não foi possível concluir a requisição.";
  try {
    const data = await response.json();
    if (Array.isArray(data?.errors) && data.errors.length > 0) {
      title = data.errors[0].title || title;
      detail = data.errors[0].detail || detail;
    } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
      detail = data.detail
        .map((item: { msg?: string; loc?: unknown[] }) => item.msg || "Dados inválidos.")
        .join("; ");
    } else if (typeof data?.detail === "string") {
      detail = data.detail;
    }
  } catch {
    // Fallback to HTTP status text when body is not JSON
  }
  return new ApiError(response.status, title, detail);
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(
      0,
      "Falha de comunicação",
      "Não foi possível conectar ao servidor do MSLookup. Verifique se a API local está em execução.",
    );
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function apiJson<T>(
  path: string,
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  body?: unknown,
): Promise<T> {
  return apiRequest<T>(path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

export function extractFilenameFromDisposition(
  disposition: string | null,
  fallback: string,
): string {
  if (!disposition) return fallback;
  const utfMatch = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  if (utfMatch?.[1]) {
    return decodeURIComponent(utfMatch[1].replace(/["']/g, ""));
  }
  const match = disposition.match(/filename="?([^";]+)"?/i);
  return match?.[1] ? match[1].trim() : fallback;
}

export async function apiDownloadFile(
  path: string,
  fallbackFilename: string,
): Promise<{ blob: Blob; filename: string }> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, { method: "GET" });
  } catch {
    throw new ApiError(
      0,
      "Falha de comunicação",
      "Não foi possível conectar ao servidor do MSLookup para exportar a planilha.",
    );
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const blob = await response.blob();
  const filename = extractFilenameFromDisposition(
    response.headers.get("Content-Disposition"),
    fallbackFilename,
  );
  return { blob, filename };
}
