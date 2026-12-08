export const DOMAIN_LABELS: Record<string, string> = {
  MEDICAL_DEVICE: "Dispositivo médico",
  DRUG: "Medicamento",
  UNDETERMINED: "Indeterminado",
};

export const ASSOCIATION_ORIGIN_LABELS: Record<string, string> = {
  EXTERNAL_SPREADSHEET: "Planilha externa",
  CONFERENCE_SELECTION: "Seleção em conferência",
  MANUAL_ENTRY: "Entrada manual",
  OPERATOR_REVIEW: "Revisão do operador",
  CORRECTION: "Correção registrada",
};

export const REVIEW_STATUS_LABELS: Record<string, string> = {
  UNREVIEWED_REFERENCE: "Referência não revisada",
  OPERATIONAL_CONFIRMED: "Referência histórica revisada",
  PENDING_REVALUATION: "Necessita reavaliação",
  CORRECTED: "Corrigida",
  DEACTIVATED: "Desativada",
};

export const COMPATIBILITY_STATUS_LABELS: Record<string, string> = {
  COMPATIBLE: "Compatível pelos dados disponíveis",
  INCOMPATIBLE: "Divergência técnica",
  INSUFFICIENT_INFO: "Informação insuficiente",
  NOT_APPLICABLE: "Não aplicável",
};

export const MISSING_CRITICAL_ATTR_LABELS: Record<string, string> = {
  materials: "Material",
  dosage_forms: "Forma farmacêutica",
  nominal_sizes: "Tamanho nominal",
  concentrations: "Concentração",
  volume_or_dose: "Volume ou dose",
  sterility: "Esterilidade",
  latex: "Presença/ausência de látex",
  powder: "Presença/ausência de pó",
  surgical_scope: "Uso cirúrgico",
  patient_group: "Faixa etária",
  reusability: "Reuso/descarte",
  needle: "Agulha",
  connector: "Conector",
};

export const OFFICIAL_PRESENCE_LABELS: Record<string, string> = {
  PRESENT_SINGLE: "Presente na base local",
  PRESENT_AMBIGUOUS: "Ambíguo na base local",
  ABSENT: "Ausente da base local",
  NOT_CHECKED: "Não verificado",
};

export function reviewStatusBadgeClass(status: string): string {
  switch (status) {
    case "OPERATIONAL_CONFIRMED":
      return "border-success/30 bg-success-container text-on-success-container";
    case "PENDING_REVALUATION":
      return "border-warning/30 bg-warning-container text-on-warning-container";
    case "UNREVIEWED_REFERENCE":
      return "border-outline-variant bg-surface-high text-on-surface-variant";
    default:
      return "border-error/30 bg-error-container text-on-error-container";
  }
}

export function officialPresenceBadgeClass(status: string): string {
  switch (status) {
    case "PRESENT_SINGLE":
      return "border-primary/30 bg-primary-container/30 text-primary";
    case "PRESENT_AMBIGUOUS":
      return "border-warning/30 bg-warning-container text-on-warning-container";
    case "ABSENT":
      return "border-outline-variant bg-surface-low text-outline";
    default:
      return "border-outline-variant bg-surface-low text-on-surface-variant";
  }
}

export const MATERIAL_LABELS: Record<string, string> = {
  aco_inox: "Aço inox",
  silicone: "Silicone",
  latex: "Látex",
  vinil: "Vinil",
  nitrilo: "Nitrilo",
  pvc: "PVC",
  polipropileno: "Polipropileno",
  polietileno: "Polietileno",
  poliamida: "Poliamida / Nylon",
  algodao: "Algodão",
  viscose: "Viscose",
  poliisopreno: "Poliisopreno",
  policloropreno: "Policloropreno",
  vidro: "Vidro",
  aluminio: "Alumínio",
  titanio: "Titânio",
  tnt: "TNT / Não tecido",
};

export const DOSAGE_FORM_LABELS: Record<string, string> = {
  comprimido: "Comprimido",
  capsula: "Cápsula",
  ampola: "Ampola",
  frasco_ampola: "Frasco-ampola",
  solucao_injetavel: "Solução injetável",
  solucao_oral: "Solução oral",
  xarope: "Xarope",
  suspensao: "Suspensão",
  pomada: "Pomada",
  creme: "Creme",
  gel: "Gel",
  colirio: "Colírio",
  gotas: "Gotas",
  po_liofilizado: "Pó liofilizado",
};

export const TRAIT_VALUE_LABELS: Record<string, string> = {
  sterile: "Estéril",
  non_sterile: "Não estéril",
  latex: "Com látex",
  latex_free: "Sem látex (latex-free)",
  powdered: "Com pó",
  powder_free: "Sem pó (powder-free)",
  surgical: "Cirúrgico",
  non_surgical: "Não cirúrgico",
  pediatric: "Pediátrico / Neonatal",
  adult: "Adulto",
  disposable: "Descartável / Uso único",
  reusable: "Reutilizável / Autoclavável",
  with_needle: "Com agulha",
  without_needle: "Sem agulha",
  luer_lock: "Conector Luer Lock",
  luer_slip: "Conector Luer Slip / Bico simples",
};

export type TechnicalCharacteristicStatus =
  | "identified"
  | "unknown"
  | "conflicting";

export interface TechnicalCharacteristicDisplay {
  key: string;
  label: string;
  status: TechnicalCharacteristicStatus;
  value: string;
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string" && item.trim().length > 0)
    : [];
}

function asOptionalString(value: unknown): string | null {
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : null;
}

export function buildTechnicalCharacteristics(
  technicalFeatures: Record<string, unknown> | undefined | null,
): TechnicalCharacteristicDisplay[] {
  const tf = technicalFeatures || {};
  const materials = asStringArray(tf.materials).map(
    (m) => MATERIAL_LABELS[m] || m,
  );
  const concentrations = asStringArray(tf.concentrations);
  const specs = asStringArray(tf.specs);
  const dosageForms = asStringArray(tf.dosage_forms).map(
    (d) => DOSAGE_FORM_LABELS[d] || d,
  );
  const extraTraits = asStringArray(tf.extra_traits);

  const rawHasOpposingMaterial =
    asStringArray(tf.materials).length > 1 &&
    asStringArray(tf.materials).includes("latex") &&
    asStringArray(tf.materials).some((m) => m !== "latex");

  const rawHasOpposingNeedle =
    extraTraits.includes("with_needle") && extraTraits.includes("without_needle");
  const rawHasOpposingConnector =
    extraTraits.includes("luer_lock") && extraTraits.includes("luer_slip");

  const extraDisplay = extraTraits.map((t) => TRAIT_VALUE_LABELS[t] || t);

  const singleField = (
    key: string,
    label: string,
    rawVal: unknown,
  ): TechnicalCharacteristicDisplay => {
    const val = asOptionalString(rawVal);
    if (!val) {
      return {
        key,
        label,
        status: "unknown",
        value: "Não identificada na descrição",
      };
    }
    return {
      key,
      label,
      status: "identified",
      value: TRAIT_VALUE_LABELS[val] || val,
    };
  };

  return [
    {
      key: "materials",
      label: "Material",
      status:
        materials.length === 0
          ? "unknown"
          : rawHasOpposingMaterial
            ? "conflicting"
            : "identified",
      value:
        materials.length > 0
          ? materials.join(", ")
          : "Não identificado na descrição",
    },
    {
      key: "specs",
      label: "Especificações / medidas",
      status: specs.length > 0 ? "identified" : "unknown",
      value:
        specs.length > 0
          ? specs.join(", ")
          : "Não identificadas (tamanhos sem unidade, como 8,5, ficam no texto)",
    },
    {
      key: "concentrations",
      label: "Concentração",
      status: concentrations.length > 0 ? "identified" : "unknown",
      value:
        concentrations.length > 0
          ? concentrations.join(", ")
          : "Não identificada na descrição",
    },
    {
      key: "dosage_forms",
      label: "Forma farmacêutica",
      status: dosageForms.length > 0 ? "identified" : "unknown",
      value:
        dosageForms.length > 0
          ? dosageForms.join(", ")
          : "Não identificada na descrição",
    },
    singleField("sterility", "Esterilidade", tf.sterility),
    singleField("latex", "Látex", tf.latex),
    singleField("powder", "Pó / talco", tf.powder),
    singleField("surgical_scope", "Uso / finalidade", tf.surgical_scope),
    singleField("patient_group", "Faixa etária", tf.patient_group),
    singleField("reusability", "Reuso / descarte", tf.reusability),
    {
      key: "extra_traits",
      label: "Componentes / conector",
      status:
        extraDisplay.length === 0
          ? "unknown"
          : rawHasOpposingNeedle || rawHasOpposingConnector
            ? "conflicting"
            : "identified",
      value:
        extraDisplay.length > 0
          ? extraDisplay.join(", ")
          : "Não identificados na descrição",
    },
  ];
}

export const MEMORY_CLASSIFICATION_LABELS: Record<string, string> = {
  EXACT_FINGERPRINT: "Descrição normalizada, marca e perfil técnico equivalentes",
  HYPOTHESIS_TEXTUAL_AND_TRAITS:
    "Sobreposição textual relevante com atributos técnicos ou marca compatíveis",
  HYPOTHESIS_DESCRIPTION_ONLY:
    "Sobreposição textual parcial na descrição (hipótese histórica)",
  TECHNICAL_CONFLICT: "Semelhança textual na descrição, porém com conflito técnico",
  BRAND_CONFLICT: "Semelhança textual na descrição, porém com marca divergente",
};

const TRAIT_CATEGORY_LABELS: Record<string, string> = {
  sterility: "Esterilidade",
  latex: "Látex",
  powder: "Pó / talco",
  surgical_scope: "Uso cirúrgico",
  patient_group: "Faixa etária",
  reusability: "Reuso",
  material: "Material",
  concentration: "Concentração",
  dosage_form: "Forma farmacêutica",
  nominal_size: "Tamanho nominal",
  needle: "Agulha",
  connector: "Conector",
};

export function formatOperationalTraitNote(raw: string): string {
  const colonIdx = raw.indexOf(":");
  if (colonIdx <= 0) return raw;
  const key = raw.slice(0, colonIdx).trim();
  const val = raw.slice(colonIdx + 1).trim();

  if (key.startsWith("spec[") && key.endsWith("]")) {
    const unit = key.slice(5, -1);
    const unitLabel =
      unit === "_dim"
        ? "dimensões"
        : unit === "mass_mg"
          ? "massa equivalente"
          : unit === "volume_ml"
            ? "volume equivalente"
            : unit;
    return `Medida (${unitLabel}): ${val.replace(/!=/g, " ≠ ")}`;
  }

  const label = TRAIT_CATEGORY_LABELS[key] || key;
  const translateToken = (tok: string): string =>
    tok
      .split(",")
      .map(
        (part) =>
          MATERIAL_LABELS[part] ||
          DOSAGE_FORM_LABELS[part] ||
          TRAIT_VALUE_LABELS[part] ||
          part,
      )
      .join(", ");

  if (val.includes("!=")) {
    const [left, right] = val.split("!=", 2);
    return `${label}: solicitado ${translateToken(left)} ≠ histórico ${translateToken(right)}`;
  }
  return `${label}: ${translateToken(val)}`;
}
