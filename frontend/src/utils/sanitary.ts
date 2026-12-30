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
  AUTOMATED_HIGH_CONFIDENCE: "Seleção automatizada (alta confiança)",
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

const COMMERCIAL_STATUS_LABELS: Record<string, string> = {
  OFFICIAL_OR_CURATED_CNPJ: "Detentor confirmado em vínculo comercial verificado",
  LEGACY_UNVERIFIED_ALIAS_CNPJ: "Vínculo comercial herdado (pendente de validação cadastral)",
  AMBIGUOUS_ALIAS_CNPJ: "Marca associada a múltiplas empresas — conferir detentor",
  HOLDER_TEXT_EXACT: "Detentor oficial corresponde à marca ou laboratório informado",
  HOLDER_TOKEN_OVERLAP: "Termos do laboratório encontrados no detentor oficial",
  EXACT_TEXT_HOLDER_MATCH: "Nome do detentor coincide com a marca informada",
  NOT_PROVIDED: "Nenhuma marca ou laboratório informado na pesquisa",
  NO_BRAND_INFORMED: "Nenhuma marca ou laboratório informado na pesquisa",
  UNMATCHED: "Sem correspondência com a marca ou laboratório informado",
  NO_MATCH: "Sem correspondência direta com a marca informada",
  DISABLED: "Resolução comercial desativada",
};

export function formatCommercialMatchStatus(
  status: string | null | undefined,
  backendLabel?: string | null,
): string {
  if (backendLabel && backendLabel.trim()) return backendLabel.trim();
  const key = (status || "").trim();
  return COMMERCIAL_STATUS_LABELS[key] || "Vínculo comercial sem classificação automática";
}

export function humanizeEvidenceText(raw: string): string {
  if (!raw) return "";
  let text = raw
    .replace(/resolvido via dicionário legado UNVERIFIED/gi, "associado via dicionário legado pendente de verificação")
    .replace(/UNVERIFIED/g, "pendente de verificação")
    .replace(/active_ingredient/g, "princípio ativo")
    .replace(/forma_farmaceutica/g, "forma farmacêutica")
    .replace(/via_administracao/g, "via de administração")
    .replace(/volume_por_recipiente/g, "volume por recipiente")
    .replace(/unidades_por_embalagem/g, "unidades por embalagem")
    .replace(/tipo_liberacao/g, "tipo de liberação");

  text = text.replace(/\['([^'\]]+(?:',\s*'[^'\]]+)*)'\]/g, (_m, inner: string) =>
    inner
      .split(/'\s*,\s*'/)
      .map((s) => s.trim())
      .join(", "),
  );
  return text;
}

const SOURCE_ORIGIN_LABELS: Record<string, string> = {
  ANVISA_DRUGS: "Base aberta oficial ANVISA (Medicamentos)",
  CMED_ANVISA_CSV: "Tabela CMED / ANVISA",
  LEGACY_PDF_CACHE: "Cache histórico legado",
};

export function formatSourceOriginLabel(
  origin: string | null | undefined,
  backendLabel?: string | null,
): string {
  if (backendLabel && backendLabel.trim()) return backendLabel.trim();
  const key = (origin || "").trim();
  return SOURCE_ORIGIN_LABELS[key] || "Base oficial local";
}

export function formatPresentationStatusMessage(details: {
  presentations_table_available?: boolean;
  presentations_available?: boolean;
  presentations_status?: string | null;
  presentations_status_label?: string | null;
}): string {
  if (details.presentations_status_label && details.presentations_status_label.trim()) {
    return details.presentations_status_label.trim();
  }
  const st = details.presentations_status || "";
  if (st === "TABLE_UNAVAILABLE" || details.presentations_table_available === false) {
    return "Base complementar de apresentações indisponível neste ambiente. A conferência segue no nível do registro ANVISA.";
  }
  if (st === "NO_PRESENTATIONS_FOR_REGISTRATION" || !details.presentations_available) {
    return "Base CMED carregada no sistema, porém nenhuma apresentação vinculada a este registro.";
  }
  if (st === "INCOMPATIBLE") {
    return "Apresentações localizadas apresentam divergência técnica frente à descrição consultada.";
  }
  if (st === "INSUFFICIENT_COMPARISON") {
    return "Apresentações localizadas na CMED, mas com atributos insuficientes para comparação conclusiva.";
  }
  return "Apresentação compatível localizada para os atributos comparáveis.";
}

export function formatDrugClassificationBadge(
  classification: string,
  backendLabel?: string | null,
): { label: string; cls: string } {
  if (classification === "COMPATIBLE_PRESENTATION" || classification === "COMPATIBLE") {
    return {
      label: backendLabel || "Compatível nos atributos informados",
      cls: "bg-emerald-100 text-emerald-900 border-emerald-200",
    };
  }
  if (
    classification === "PARTIAL_MATCH_REQUIRES_REVIEW" ||
    classification === "PARTIAL_MATCH"
  ) {
    return {
      label: backendLabel || "Correspondência parcial",
      cls: "bg-sky-100 text-sky-900 border-sky-200",
    };
  }
  if (
    classification === "INCOMPATIBLE_CANDIDATE" ||
    classification === "TECHNICAL_INCOMPATIBILITY"
  ) {
    return {
      label: backendLabel || "Incompatibilidade técnica identificada",
      cls: "bg-rose-100 text-rose-900 border-rose-200",
    };
  }
  if (classification === "HYPOTHESIS_CANDIDATE" || classification === "SPELLING_HYPOTHESIS") {
    return {
      label: backendLabel || "Hipótese ortográfica / variante",
      cls: "bg-amber-100 text-amber-900 border-amber-200",
    };
  }
  return {
    label: "Sem apresentação CMED vinculada",
    cls: "bg-slate-100 text-slate-800 border-slate-200",
  };
}

function normalizeConcToken(value: string | null | undefined): string {
  return (value || "").toLowerCase().replace(/,/g, ".").replace(/\s+/g, "").replace(/;/g, "");
}

export function formatConcentrationDisplay(
  candidateValue: string | null | undefined,
  queryValue?: string | null | undefined,
): string {
  const cand = (candidateValue || "").trim();
  const qry = (queryValue || "").trim();
  if (!cand || cand === "Não informado") return "Não informado";
  if (
    qry &&
    qry !== "Não informado" &&
    normalizeConcToken(cand) !== normalizeConcToken(qry)
  ) {
    return `${cand} — equivalente a ${qry}`;
  }
  return cand;
}

export function formatFormLabel(value: string | null | undefined): string {
  const clean = (value || "").trim();
  if (!clean) return "Não informada";
  return clean.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}

const COMMERCIAL_RELATIONSHIP_TYPE_LABELS: Record<string, string> = {
  LEGACY_UNTYPED: "Vínculo comercial herdado (natureza ainda não detalhada)",
  CORPORATE_CONTROL: "Controle societário",
  ECONOMIC_GROUP: "Mesmo grupo econômico",
  CORPORATE_ACQUISITION: "Aquisição societária",
  CORPORATE_MERGER_SUCCESSION: "Fusão ou sucessão empresarial",
  CORPORATE_SPIN_OFF: "Cisão empresarial",
  PORTFOLIO_ASSET_TRANSFER: "Transferência de portfólio ou registro",
  COMMERCIAL_PARTNERSHIP: "Parceria comercial",
  COMMERCIAL_REPRESENTATION: "Representação comercial",
  HOLDER_MANUFACTURER: "Relação detentor e fabricante",
  OTHER: "Outro tipo de vínculo comercial",
};

const COMMERCIAL_SOURCE_LABELS: Record<string, string> = {
  LEGACY_DICTIONARY: "Dicionário comercial histórico",
  ANVISA_DRUGS: "Base oficial da Anvisa (Medicamentos)",
  ANVISA_MEDICAL_DEVICES: "Base oficial da Anvisa (Dispositivos Médicos)",
  OPERATOR_CURATION: "Curadoria do operador",
  CONFERENCE_HISTORY: "Histórico de conferências",
};

const COMMERCIAL_VERIFICATION_LABELS: Record<string, string> = {
  OFFICIAL_MATCH: "Confirmado na base oficial",
  MANUAL_VERIFIED: "Verificado manualmente",
  UNVERIFIED: "Pendente de verificação",
  AMBIGUOUS: "Identidade ambígua",
};

const COMMERCIAL_VALIDITY_LABELS: Record<string, string> = {
  ACTIVE: "Vigente",
  ENDED: "Encerrado",
  UNKNOWN: "Não informada",
};

const COMMERCIAL_SCOPE_LABELS: Record<string, string> = {
  GLOBAL_GROUP: "Grupo empresarial (escopo global)",
  NATIONAL_OPERATION: "Operação nacional",
  BRAZILIAN_LEGAL_ENTITIES: "Entidades jurídicas brasileiras",
  SPECIFIC_BRANDS: "Marcas específicas",
  SPECIFIC_PRODUCTS: "Produtos específicos",
  SANITARY_REGISTRATIONS: "Registros sanitários específicos",
  UNDETERMINED: "Ainda não determinado",
};

const COMMERCIAL_ALIAS_KIND_LABELS: Record<string, string> = {
  ABBREVIATION: "Abreviação comercial",
  LEGACY_ABBREVIATION: "Sigla ou abreviação herdada",
  SPELLING_VARIANT: "Variação de grafia",
  PUNCTUATION_VARIANT: "Variação de pontuação",
  QUOTATION_NAME: "Nome utilizado em cotações",
};

export function translateCommercialRelationshipType(
  relationshipType: string | null | undefined,
  detail?: string | null,
): string {
  const cleanDetail = (detail || "").trim();
  const base =
    COMMERCIAL_RELATIONSHIP_TYPE_LABELS[(relationshipType || "").trim()] ||
    "Vínculo comercial cadastrado";
  if (cleanDetail && !/^[A-Z0-9_]+$/.test(cleanDetail)) {
    return `${base} — ${cleanDetail}`;
  }
  return base;
}

export function translateCommercialSource(source: string | null | undefined): string {
  const key = (source || "").trim();
  return COMMERCIAL_SOURCE_LABELS[key] || "Base comercial local";
}

export function translateVerificationStatusPt(status: string | null | undefined): string {
  const key = (status || "").trim();
  return COMMERCIAL_VERIFICATION_LABELS[key] || "Situação não informada";
}

export function translateValidityStatusPt(status: string | null | undefined): string {
  const key = (status || "").trim();
  return COMMERCIAL_VALIDITY_LABELS[key] || "Não informada";
}

export function translateEvidenceScopePt(scope: string | null | undefined): string {
  const key = (scope || "").trim();
  return COMMERCIAL_SCOPE_LABELS[key] || "Ainda não determinado";
}

export function translateAliasKindPt(kind: string | null | undefined): string {
  const key = (kind || "").trim();
  return COMMERCIAL_ALIAS_KIND_LABELS[key] || "Identificação comercial";
}

export function formatSourceReferenceHuman(
  ref: string | null | undefined,
): string | null {
  const clean = (ref || "").trim();
  if (!clean) return null;
  if (
    /^(legacy_)?[a-z0-9_.-]+\.(json|csv|xlsx)#/i.test(clean) ||
    clean.startsWith("legacy_linked:") ||
    clean.startsWith("legacy_alias:")
  ) {
    return null;
  }
  return clean;
}

export function parseCommercialEvidence(
  raw: string | null | undefined,
): { text: string; urls: string[] } {
  const original = (raw || "").trim();
  if (!original) return { text: "", urls: [] };

  let text = original;
  if (text.includes("|")) {
    const parts = text.split("|").map((p) => p.trim());
    const kept = parts.filter(
      (p) =>
        p &&
        !/^(legacy_linked|legacy_alias|legacy_brand):/i.test(p) &&
        !/^[a-z0-9_.-]+\.(json|csv|xlsx)#/i.test(p),
    );
    text = kept.join(" · ");
  } else if (
    /^(legacy_linked|legacy_alias|legacy_brand):/i.test(text) ||
    /^[a-z0-9_.-]+\.(json|csv|xlsx)#/i.test(text)
  ) {
    return { text: "", urls: [] };
  }

  const urls = Array.from(new Set(text.match(/https?:\/\/[^\s<>")]+/gi) || []));
  const cleaned = text
    .replace(/\bUNVERIFIED\b/g, "pendente de verificação")
    .replace(/\bMANUAL_VERIFIED\b/g, "verificado manualmente")
    .replace(/\bOFFICIAL_MATCH\b/g, "confirmado na base oficial")
    .replace(/\bAMBIGUOUS\b/g, "ambíguo")
    .replace(/\bLEGACY_DICTIONARY\b/g, "dicionário comercial histórico")
    .replace(/\bHOLDER_TOKEN_OVERLAP\b/g, "semelhança parcial no nome")
    .trim();

  return { text: cleaned, urls };
}

export function humanizeAmbiguityReason(
  raw: string | null | undefined,
  brand?: string | null,
): string {
  const cleanBrand = (brand || "").trim();
  const text = (raw || "").trim();
  if (!text) {
    return cleanBrand
      ? `O termo "${cleanBrand}" está associado a mais de uma empresa cadastrada. Confira o detentor oficial antes de decidir.`
      : "Marca associada a múltiplas empresas cadastradas. Confira o detentor oficial antes de decidir.";
  }

  const multiMatch = text.match(/Matched\s+(\d+)\s+distinct\s+business\s+identities/i);
  if (multiMatch) {
    const count = multiMatch[1];
    return cleanBrand
      ? `O termo "${cleanBrand}" corresponde a ${count} empresas distintas sem desempate automático. Confira o detentor oficial antes de decidir.`
      : `Termo associado a ${count} empresas distintas sem desempate automático. Confira o detentor oficial antes de decidir.`;
  }

  if (/flagged\s+as\s+AMBIGUOUS/i.test(text)) {
    return cleanBrand
      ? `O vínculo cadastrado para "${cleanBrand}" está marcado como ambíguo. Confira o detentor oficial antes de decidir.`
      : "Vínculo comercial marcado como ambíguo na base. Confira o detentor oficial antes de decidir.";
  }

  if (/^[A-Za-z\s_0-9-]+$/.test(text) && !/[áéíóúãõç]/i.test(text)) {
    return "Marca associada a múltiplas empresas cadastradas. Confira o detentor oficial antes de decidir.";
  }

  return text;
}
