import type { SanitaryDecisionType } from "../api/types";

export const CONFERENCE_STATUS_LABELS: Record<string, string> = {
  IMPORTED: "Importada",
  SEARCHING: "Pesquisando",
  IN_REVIEW: "Em conferência",
  COMPLETED: "Finalizada",
};

export const SEARCH_STATUS_LABELS: Record<string, string> = {
  AWAITING_SEARCH: "Aguardando pesquisa",
  SEARCHING: "Pesquisando",
  CANDIDATES_AVAILABLE: "Candidatos localizados",
  INSUFFICIENT_MATCH: "Correspondência limitada",
  NOT_FOUND: "Nenhum candidato",
  SEARCH_ERROR: "Erro na pesquisa",
};

export const REVIEW_STATUS_LABELS: Record<string, string> = {
  AWAITING_REVIEW: "Pendente",
  DECISION_RECORDED: "Decisão salva",
  OFFICIAL_VERIFIED: "Conferido na Anvisa",
  PENDING_REVISION: "Pendente de revisão",
};

export const DECISION_TYPE_LABELS: Record<string, string> = {
  PENDING: "Pendente",
  REGISTERED: "Registrado na Anvisa",
  NOTIFIED: "Notificado na Anvisa",
  NUMBER_PROVIDED: "Número informado (a classificar)",
  EXEMPT: "Isento / Dispensado",
  NOT_APPLICABLE: "Não aplicável",
  OTHER: "Outra condição",
};

export const DECISION_SOURCE_LABELS: Record<string, string> = {
  CANDIDATE_SELECTION: "Seleção de candidato",
  MANUAL_ENTRY: "Definição manual",
  EXTERNAL_SPREADSHEET: "Planilha externa",
};

export interface PreviewInput {
  decision_type: SanitaryDecisionType | string;
  registration_number?: string | null;
  model?: string | null;
  normative_act?: string | null;
  normative_article?: string | null;
  justification?: string | null;
  custom_export_text?: string | null;
  manual_unverified?: boolean;
  is_quoted?: boolean;
}

export function buildExportPreviewText(input: PreviewInput): string {
  const custom = (input.custom_export_text || "").trim();
  if (custom) return custom;

  const reg = (input.registration_number || "").replace(/\D/g, "");
  const model = (input.model || "").trim();
  const act = (input.normative_act || "").trim();
  const article = (input.normative_article || "").trim();
  const justification = (input.justification || "").trim();

  if (
    input.decision_type === "REGISTERED" ||
    input.decision_type === "NOTIFIED" ||
    input.decision_type === "NUMBER_PROVIDED"
  ) {
    const label =
      input.decision_type === "REGISTERED"
        ? "Registro ANVISA"
        : input.decision_type === "NOTIFIED"
          ? "Notificação ANVISA"
          : "Regularização ANVISA";
    let base = `${label} nº ${reg}`.trim();
    if (model) base += ` | Modelo: ${model}`;
    if (input.manual_unverified) {
      base += " (informação manual pendente de verificação na base)";
    }
    return base;
  }

  if (input.decision_type === "EXEMPT") {
    if (act) {
      return `ISENTO — ${article ? `${act} (${article})` : act}`;
    }
    return "ISENTO";
  }

  if (input.decision_type === "NOT_APPLICABLE") {
    return "NÃO APLICÁVEL";
  }

  if (input.decision_type === "OTHER") {
    return justification || act || "";
  }

  return input.is_quoted === false ? "Item não cotado" : "Pendente de conferência sanitária";
}

export function formatEvidenceLabel(raw: string): string {
  if (raw === "numero_regularizacao_exato") return "Número de regularização exato";
  if (raw === "cnpj_detentor_exato") return "CNPJ do detentor exato";
  if (raw === "frase_exata_nome_comercial") return "Frase exata no nome comercial";
  if (raw === "frase_exata_nome_tecnico") return "Frase exata no nome técnico";
  if (raw === "fabricante_correspondente") return "Fabricante correspondente";
  if (raw === "detentor_correspondente") return "Detentor correspondente";
  if (raw === "modelo_em_base_modelos") return "Modelo encontrado na base auxiliar";
  if (raw === "modelo_em_nome_comercial") return "Modelo encontrado no nome comercial";
  if (raw === "criterio_correspondente") return "Critério correspondente";
  if (raw.startsWith("tokens_produto(") && raw.endsWith(")")) {
    const inside = raw.slice("tokens_produto(".length, -1);
    return `Termos do produto: ${inside}`;
  }
  if (raw.startsWith("marca_em:")) {
    const places = raw
      .slice("marca_em:".length)
      .split("+")
      .map((p) => {
        if (p === "nome_comercial") return "nome comercial";
        if (p === "detentor") return "detentor";
        if (p === "fabricante") return "fabricante";
        return p;
      });
    return `Marca em ${places.join(", ")}`;
  }
  return raw;
}

export function formatCnpj(raw: string | null | undefined): string {
  if (!raw) return "";
  const digits = raw.replace(/\D/g, "");
  if (digits.length !== 14) return raw;
  return `${digits.slice(0, 2)}.${digits.slice(2, 5)}.${digits.slice(5, 8)}/${digits.slice(8, 12)}-${digits.slice(12)}`;
}

export function formatDateTimeBr(iso: string | null | undefined): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}
