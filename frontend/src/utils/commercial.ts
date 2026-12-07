export const SOURCE_LABELS: Record<string, string> = {
  ANVISA_DRUGS: "Oficial ANVISA (Medicamentos)",
  ANVISA_MEDICAL_DEVICES: "Oficial ANVISA (Dispositivos)",
  LEGACY_DICTIONARY: "Dicionário legado",
  OPERATOR_CURATION: "Curadoria operacional",
  CONFERENCE_HISTORY: "Histórico de conferência",
};

export const VERIFICATION_LABELS: Record<string, string> = {
  OFFICIAL_MATCH: "Oficial ANVISA",
  MANUAL_VERIFIED: "Verificado manualmente",
  UNVERIFIED: "Não verificado",
  AMBIGUOUS: "Ambíguo",
};

export const NAME_TYPE_LABELS: Record<string, string> = {
  LEGAL_NAME: "Razão social",
  TRADE_NAME: "Nome fantasia / comercial",
  PREVIOUS_NAME: "Razão social anterior",
  OFFICIAL_VARIANT: "Variante oficial",
  LEGACY_INDETERMINATE: "Divergência legada",
};

export const ALIAS_KIND_LABELS: Record<string, string> = {
  ABBREVIATION: "Abreviação",
  SPELLING_VARIANT: "Variante ortográfica",
  PUNCTUATION_VARIANT: "Variante de pontuação",
  QUOTATION_NAME: "Nome em cotação",
  LEGACY_ABBREVIATION: "Abreviação legada",
};

export const RELATIONSHIP_TYPE_LABELS: Record<string, string> = {
  LEGACY_UNTYPED: "Relacionamento legado de natureza indeterminada",
  CORPORATE_CONTROL: "Controle societário e participação empresarial",
  ECONOMIC_GROUP: "Empresas do mesmo grupo econômico",
  CORPORATE_ACQUISITION: "Aquisição empresarial",
  CORPORATE_MERGER_SUCCESSION: "Incorporação e sucessão empresarial",
  CORPORATE_SPIN_OFF: "Separação societária",
  PORTFOLIO_ASSET_TRANSFER: "Aquisição ou transferência de ativos, marcas e portfólios",
  COMMERCIAL_PARTNERSHIP: "Parceria comercial e desenvolvimento conjunto",
  COMMERCIAL_REPRESENTATION: "Representação comercial",
  HOLDER_MANUFACTURER: "Detentor ↔ Fabricante (contextual)",
  OTHER: "Outra natureza",
};

export const MANUAL_RELATIONSHIP_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: "ECONOMIC_GROUP", label: "Empresas do mesmo grupo econômico" },
  { value: "CORPORATE_CONTROL", label: "Controle societário e participação empresarial" },
  { value: "CORPORATE_ACQUISITION", label: "Aquisição empresarial" },
  { value: "CORPORATE_MERGER_SUCCESSION", label: "Incorporação e sucessão empresarial" },
  { value: "CORPORATE_SPIN_OFF", label: "Separação societária" },
  {
    value: "PORTFOLIO_ASSET_TRANSFER",
    label: "Aquisição ou transferência de ativos, marcas e portfólios",
  },
  {
    value: "COMMERCIAL_PARTNERSHIP",
    label: "Parceria comercial e desenvolvimento conjunto",
  },
  { value: "COMMERCIAL_REPRESENTATION", label: "Representação comercial" },
  { value: "HOLDER_MANUFACTURER", label: "Detentor ↔ Fabricante (contextual)" },
  { value: "OTHER", label: "Outra natureza" },
];

export const SYMMETRIC_RELATIONSHIP_TYPES = new Set<string>([
  "ECONOMIC_GROUP",
  "CORPORATE_SPIN_OFF",
  "COMMERCIAL_PARTNERSHIP",
  "LEGACY_UNTYPED",
  "OTHER",
]);

export const VALIDITY_STATUS_LABELS: Record<string, string> = {
  UNKNOWN: "Vigência desconhecida",
  ACTIVE: "Vigente",
  ENDED: "Encerrada historicamente",
};

export const EVIDENCE_SCOPE_LABELS: Record<string, string> = {
  UNDETERMINED: "Abrangência não determinada",
  GLOBAL_GROUP: "Grupo econômico / contexto internacional",
  NATIONAL_OPERATION: "Operação nacional",
  BRAZILIAN_LEGAL_ENTITIES: "Pessoas jurídicas brasileiras (CNPJs específicos)",
  SPECIFIC_BRANDS: "Marcas específicas",
  SPECIFIC_PRODUCTS: "Produtos específicos",
  SANITARY_REGISTRATIONS: "Registros sanitários específicos",
};

export function validityBadgeClass(status: string): string {
  if (status === "ACTIVE") {
    return "border border-tertiary/25 bg-tertiary-fixed/70 text-tertiary";
  }
  if (status === "ENDED") {
    return "border border-outline-variant bg-surface-container text-on-surface-variant";
  }
  return "border border-amber-300 bg-amber-50 text-amber-950";
}

export const BRAND_EVIDENCE_LABELS: Record<string, string> = {
  CONFERENCE_CURATION: "Curadoria em conferência",
  CATALOG_EVIDENCE: "Catálogo / ficha técnica",
  HOLDER_BRAND: "Marca associada ao detentor",
  MANUFACTURER_BRAND: "Marca associada ao fabricante",
  DOCUMENTAL_EVIDENCE: "Evidência documental",
};

export function verificationBadgeClass(status: string): string {
  if (status === "OFFICIAL_MATCH") {
    return "border border-primary/25 bg-primary-fixed/80 text-primary";
  }
  if (status === "MANUAL_VERIFIED") {
    return "border border-tertiary/25 bg-tertiary-fixed text-tertiary";
  }
  if (status === "AMBIGUOUS") {
    return "border border-amber-300 bg-amber-100 text-amber-950";
  }
  return "border border-outline-variant bg-surface-container text-on-surface-variant";
}

export function sourceBadgeClass(isOfficial: boolean): string {
  if (isOfficial) {
    return "border border-primary/25 bg-primary-fixed/50 text-primary";
  }
  return "border border-outline-variant bg-surface-low text-on-surface-variant";
}
