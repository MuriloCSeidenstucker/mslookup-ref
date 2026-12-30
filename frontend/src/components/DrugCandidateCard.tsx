import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  ExternalLink,
  HelpCircle,
  Info,
  Pill,
  XCircle,
} from "lucide-react";
import { CommercialLinkInline } from "./CommercialLinkInline";
import { CopyRegistrationButton } from "./CopyRegistrationButton";
import type {
  DrugCandidateExtraDetails,
  PresentationMatchDetail,
} from "../api/types";
import {
  formatCnpj,
  formatCommercialMatchStatus,
  formatConcentrationDisplay,
  formatDrugClassificationBadge,
  formatFormLabel,
  formatPresentationStatusMessage,
  formatSourceOriginLabel,
  humanizeAmbiguityReason,
  humanizeEvidenceText,
} from "../utils/sanitary";

export type DrugFramingType = "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED";

export interface DrugCardDisplayModel {
  id?: string;
  registration_number: string;
  product_name: string;
  active_ingredient: string | null;
  regulatory_category: string;
  registration_holder: string;
  holder_cnpj?: string | null;
  registration_status?: string | null;
  match_evidences: string[];
  official_portal_url: string;
  official_detail_url: string | null;
  extra_details: DrugCandidateExtraDetails;
}

interface DrugCandidateCardProps {
  mode: "conference" | "lookup";
  item: DrugCardDisplayModel;
  offeredBrand?: string | null;
  isSelected?: boolean;
  isInspecting?: boolean;
  isOtherCandidateAfterSelection?: boolean;
  selectedPresentationReg?: string | null;
  saving?: boolean;
  defaultDecisionType?: DrugFramingType;
  onInspect?: () => void;
  onToggleSelect?: (presentation?: PresentationMatchDetail) => void;
  onSelectAndAdvance?: (presentation?: PresentationMatchDetail) => void;
  onAdvanceNext?: () => void;
  onSaveWithFraming?: (
    decisionType: DrugFramingType,
    presentation?: PresentationMatchDetail,
  ) => void;
}

const PRESENTATION_COMPAT_STYLES: Record<string, string> = {
  COMPATIBLE: "bg-success-container text-on-success-container",
  PARTIAL_MATCH: "bg-primary-soft text-on-primary-soft",
  INCOMPATIBLE: "bg-error-container text-on-error-container",
  AMBIGUOUS: "bg-warning-container text-on-warning-container",
  UNKNOWN: "bg-surface-container text-on-surface",
};

export function DrugCandidateCard({
  mode,
  item,
  offeredBrand = null,
  isSelected = false,
  isInspecting = false,
  isOtherCandidateAfterSelection = false,
  selectedPresentationReg = null,
  saving = false,
  defaultDecisionType = "REGISTERED",
  onInspect,
  onToggleSelect,
  onSelectAndAdvance,
  onAdvanceNext,
  onSaveWithFraming,
}: DrugCandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [showAllPresentations, setShowAllPresentations] = useState(false);
  const [decisionType, setDecisionType] = useState<DrugFramingType>(defaultDecisionType);

  useEffect(() => {
    setDecisionType(defaultDecisionType);
  }, [defaultDecisionType, item.id, item.registration_number]);

  const details = item.extra_details;
  const classStyle = formatDrugClassificationBadge(
    details.classification,
    details.classification_label,
  );
  const presentations = details.presentations || [];
  const visiblePresentations = showAllPresentations
    ? presentations
    : presentations.slice(0, 4);

  const topPres = details.matched_presentation;
  const concSummary =
    details.concentration_summary ||
    topPres?.extracted_summary?.concentration_and_dose ||
    null;
  const formSummary =
    details.pharmaceutical_form_summary ||
    topPres?.extracted_summary?.pharmaceutical_form ||
    null;
  const presDescSummary =
    details.summary_presentation_description ||
    topPres?.original_description ||
    null;
  const presRegSummary =
    details.summary_presentation_registration_number ||
    topPres?.presentation_registration_number ||
    null;

  const findAttrState = (keyword: string): {
    status: "match" | "warn" | "error" | "neutral";
    queryVal?: string | null;
    candVal?: string | null;
    reason?: string | null;
  } => {
    if (!topPres) return { status: "neutral" };
    const kw = keyword.toLowerCase();
    const inc = topPres.incompatible_attributes?.find((a) =>
      a.attribute.toLowerCase().includes(kw),
    );
    if (inc) {
      return {
        status: "error",
        queryVal: inc.query_value,
        candVal: inc.candidate_value,
        reason: inc.reason,
      };
    }
    const amb = topPres.ambiguous_attributes?.find((a) =>
      a.attribute.toLowerCase().includes(kw),
    );
    if (amb) {
      return {
        status: "warn",
        queryVal: amb.query_value,
        candVal: amb.candidate_value,
        reason: amb.reason,
      };
    }
    const comp = topPres.compatible_attributes?.find((a) =>
      a.attribute.toLowerCase().includes(kw),
    );
    if (comp) {
      return {
        status: "match",
        queryVal: comp.query_value,
        candVal: comp.candidate_value,
        reason: comp.reason,
      };
    }
    const reqUnv = topPres.requested_unverified_attributes?.find((a) =>
      a.attribute.toLowerCase().includes(kw),
    );
    if (reqUnv) {
      return {
        status: "warn",
        queryVal: reqUnv.query_value,
        candVal: reqUnv.candidate_value,
        reason: reqUnv.reason,
      };
    }
    return { status: "neutral" };
  };

  const ingAttr = findAttrState("princípio");
  const concAttr = findAttrState("concentra");
  const formAttr = findAttrState("forma");
  const volAttr = findAttrState("volume");

  const concDisplay = formatConcentrationDisplay(
    concAttr.candVal || concSummary,
    concAttr.status === "match" ? concAttr.queryVal : null,
  );
  const holderClean = item.registration_holder
    ? item.registration_holder.replace(/^\d{14}\s*-\s*/, "").trim()
    : "Não informado";

  const statusDisplay = details.has_status_divergence
    ? `Divergente na base (${details.registration_statuses_all.join(" / ")})`
    : details.registration_status_label ||
      details.registration_status ||
      item.registration_status ||
      "Não informada";

  const statusLower = (
    details.registration_status ||
    item.registration_status ||
    ""
  ).toLowerCase();
  const isPureActive =
    !details.has_status_divergence &&
    statusLower.includes("ativo") &&
    !statusLower.includes("inativo");
  const isInactive =
    !details.has_status_divergence && statusLower.includes("inativo");

  const commercialLabel = formatCommercialMatchStatus(
    details.commercial_match_status,
    details.commercial_match_label,
  );
  const presStatusMessage = formatPresentationStatusMessage(details);

  const rawEvidences = Array.from(
    new Set([
      ...(details.commercial_evidence || []),
      ...(item.match_evidences || []),
    ]),
  ).filter((ev) => !details.data_divergences.includes(ev));

  const humanEvidences = Array.from(
    new Set(rawEvidences.map((ev) => humanizeEvidenceText(ev)).filter(Boolean)),
  );

  const criticalAlert = details.has_status_divergence
    ? "Registro com situações múltiplas na base local. Confirmar situação vigente diretamente no portal da Anvisa."
    : details.classification === "INCOMPATIBLE_CANDIDATE"
      ? formAttr.status === "error" && concAttr.status === "match"
        ? `Forma farmacêutica divergente (${formatFormLabel(formAttr.candVal)} vs ${formatFormLabel(formAttr.queryVal)}). Concentração equivalente.`
        : "Divergência técnica crítica identificada frente à descrição do item."
      : details.commercial_is_ambiguous
        ? `Ambiguidade comercial: ${humanizeAmbiguityReason(details.commercial_ambiguity_reason, offeredBrand)}`
        : null;

  const anvisaUrl = item.official_detail_url || item.official_portal_url;
  const concAndForm = [concSummary, formSummary].filter(Boolean).join(" · ");

  const canSelectInCard = mode === "conference" && Boolean(onToggleSelect);
  const useDrawerMode = mode === "conference" && Boolean(onInspect);

  const attrIcon = (st: "match" | "warn" | "error" | "neutral") => {
    if (st === "match") {
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" />;
    }
    if (st === "error") {
      return <XCircle className="h-3.5 w-3.5 shrink-0 text-error" />;
    }
    if (st === "warn") {
      return <HelpCircle className="h-3.5 w-3.5 shrink-0 text-warning" />;
    }
    return null;
  };

  const attrBoxCls = (st: "match" | "warn" | "error" | "neutral") => {
    if (st === "error") {
      return "rounded border border-error/40 bg-error-container/40 px-2.5 py-1.5";
    }
    if (st === "warn") {
      return "rounded border border-warning/40 bg-warning-container/45 px-2.5 py-1.5";
    }
    return "px-0.5 py-1";
  };

  if (useDrawerMode) {
    return (
      <article
        data-testid={`drug-candidate-card-${item.registration_number}`}
        className={`overflow-hidden rounded-lg border transition-colors ${
          isSelected
            ? "border-success bg-selected-surface/50 ring-1 ring-success/30"
            : isInspecting
              ? "border-primary bg-selected-surface/35 ring-1 ring-primary/30"
              : details.has_status_divergence || criticalAlert
                ? "border-warning/60 bg-surface-lowest"
                : "border-outline-variant bg-surface-lowest hover:border-outline"
        }`}
      >
        <div className="space-y-2.5 p-3.5 sm:px-4 sm:py-3.5">
          <header className="flex flex-wrap items-start justify-between gap-2.5">
            <div className="flex min-w-0 flex-1 items-start gap-2.5">
              {canSelectInCard && onToggleSelect && (
                <button
                  type="button"
                  disabled={saving}
                  aria-pressed={isSelected}
                  data-testid={`candidate-select-circle-${item.registration_number}`}
                  aria-label={
                    isSelected
                      ? `Remover seleção do registro ${item.registration_number}`
                      : `Selecionar registro ${item.registration_number}`
                  }
                  onClick={() => onToggleSelect()}
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors disabled:opacity-50 ${
                    isSelected
                      ? "border-success bg-success text-on-success"
                      : "border-outline bg-surface-lowest text-transparent hover:border-primary"
                  }`}
                >
                  <Check className="h-3 w-3" />
                </button>
              )}

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-[14.5px] leading-snug font-bold text-on-surface break-words">
                    {item.product_name}
                  </h3>
                  {isSelected && (
                    <span className="rounded-sm bg-success px-1.5 py-0.5 text-[10.5px] font-semibold text-on-success">
                      Selecionado
                      {selectedPresentationReg ? ` · ${selectedPresentationReg}` : ""}
                    </span>
                  )}
                  {isInspecting && (
                    <span className="inline-flex items-center gap-1 rounded-sm bg-primary-soft px-1.5 py-0.5 text-[10.5px] font-semibold text-primary">
                      <Eye className="h-3 w-3" />
                      Em inspeção
                    </span>
                  )}
                </div>
                <p className="truncate text-[12px] text-on-surface-variant">
                  {holderClean}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-1.5 text-[11px]">
              {item.regulatory_category && (
                <span className="rounded-sm bg-surface-container px-2 py-0.5 font-semibold text-on-surface-variant">
                  {item.regulatory_category}
                </span>
              )}
              <span
                className={`rounded-sm px-2 py-0.5 font-semibold ${
                  details.has_status_divergence
                    ? "bg-warning-container text-on-warning-container"
                    : isPureActive
                      ? "bg-success-container text-on-success-container"
                      : isInactive
                        ? "bg-error-container text-on-error-container"
                        : "bg-surface-low text-on-surface-variant"
                }`}
              >
                {details.has_status_divergence ? "Divergente na base" : statusDisplay}
              </span>
            </div>
          </header>

          <div className="grid grid-cols-1 gap-2 border-t border-outline-variant/60 pt-2.5 text-[12px] sm:grid-cols-2 xl:grid-cols-4">
            <div className={attrBoxCls(ingAttr.status)}>
              <span className="flex items-center gap-1 text-[10.5px] font-semibold text-on-surface-variant">
                {attrIcon(ingAttr.status)}
                <span>1. Princípio ativo</span>
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {item.active_ingredient || "Não informado na base"}
              </p>
            </div>

            <div className={attrBoxCls(concAttr.status)}>
              <span className="flex items-center gap-1 text-[10.5px] font-semibold text-on-surface-variant">
                {attrIcon(concAttr.status)}
                <span>2. Concentração</span>
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {concDisplay !== "Não informado" ? concDisplay : "Não especificada"}
              </p>
            </div>

            <div className={attrBoxCls(formAttr.status)}>
              <span className="flex items-center gap-1 text-[10.5px] font-semibold text-on-surface-variant">
                {attrIcon(formAttr.status)}
                <span>3. Forma farmacêutica</span>
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {formSummary ? formatFormLabel(formSummary) : "Não especificada"}
                {formAttr.status === "error" && formAttr.queryVal && (
                  <span className="block text-[10.5px] text-error">
                    Solicitado: {formatFormLabel(formAttr.queryVal)}
                  </span>
                )}
              </p>
            </div>

            <div className={attrBoxCls(volAttr.status)}>
              <span className="flex items-center gap-1 text-[10.5px] font-semibold text-on-surface-variant">
                {attrIcon(volAttr.status)}
                <span>4. Volume / Apres.</span>
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {presDescSummary || presStatusMessage}
              </p>
            </div>
          </div>

          {criticalAlert && (
            <div className="flex items-start gap-1.5 rounded border border-warning/40 bg-warning-container/65 px-2.5 py-1.5 text-[11.5px] text-on-warning-container">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{criticalAlert}</span>
            </div>
          )}

          <CommercialLinkInline
            offeredBrand={offeredBrand}
            holderName={item.registration_holder}
            holderCnpj={item.holder_cnpj}
            commercialMatchStatus={details.commercial_match_status}
            commercialIsAmbiguous={details.commercial_is_ambiguous}
            commercialEvidences={details.commercial_evidence || []}
          />

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-outline-variant/60 pt-2.5">
            <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-on-surface-variant">
              <span className="inline-flex items-center gap-1">
                <span>Reg. Base:</span>
                <strong className="font-mono-tabular font-semibold text-on-surface">
                  {item.registration_number}
                </strong>
                <CopyRegistrationButton
                  value={item.registration_number}
                  label=""
                  compact
                  ariaLabel={`Copiar número ${item.registration_number}`}
                />
              </span>

              {presRegSummary && (
                <span className="inline-flex items-center gap-1">
                  <span>Reg. Apres.:</span>
                  <strong className="font-mono-tabular font-semibold text-on-surface">
                    {presRegSummary}
                  </strong>
                  <CopyRegistrationButton
                    value={presRegSummary}
                    label=""
                    compact
                    ariaLabel={`Copiar apresentação ${presRegSummary}`}
                  />
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <a
                href={anvisaUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-on-surface hover:bg-surface-low hover:text-primary"
              >
                <ExternalLink className="h-3 w-3" />
                <span>Consultar na Anvisa</span>
              </a>

              <button
                type="button"
                aria-expanded={isInspecting}
                onClick={onInspect}
                className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 text-[11.5px] font-semibold transition-colors ${
                  isInspecting
                    ? "border-primary bg-primary-soft text-primary"
                    : "border-outline-variant bg-surface-lowest text-on-surface hover:bg-surface-low"
                }`}
              >
                <span>{isInspecting ? "Painel aberto" : "Ver detalhes"}</span>
              </button>

              {canSelectInCard && onToggleSelect && !isSelected && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onToggleSelect()}
                  className="inline-flex items-center gap-1 rounded border border-primary bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-primary hover:bg-primary-soft disabled:opacity-40"
                >
                  <span>
                    {isOtherCandidateAfterSelection
                      ? "Trocar para este"
                      : "Selecionar registro"}
                  </span>
                </button>
              )}

              {canSelectInCard && isSelected && onAdvanceNext && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={onAdvanceNext}
                  className="inline-flex items-center gap-1 rounded bg-primary px-3 py-1 text-[11.5px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-40"
                >
                  <span>Próximo item</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}

              {canSelectInCard && !isSelected && onSelectAndAdvance && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onSelectAndAdvance()}
                  className="inline-flex items-center gap-1 rounded bg-primary px-3 py-1 text-[11.5px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-40"
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>Selecionar e avançar</span>
                </button>
              )}
            </div>
          </footer>
        </div>
      </article>
    );
  }

  return (
    <article
      data-testid={`drug-candidate-card-${item.registration_number}`}
      className={`overflow-hidden rounded-lg border transition-colors ${
        isSelected
          ? "border-primary bg-selected-surface ring-1 ring-primary/25"
          : "border-outline-variant bg-surface-lowest hover:border-outline"
      }`}
    >
      <div className="p-4 sm:px-5 sm:py-4">
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-outline-variant/70 pb-3">
          <div className="flex min-w-0 flex-1 items-start gap-3">
            {canSelectInCard && onToggleSelect && (
              <button
                type="button"
                disabled={saving}
                aria-pressed={isSelected}
                data-testid={`candidate-select-circle-${item.registration_number}`}
                aria-label={
                  isSelected
                    ? `Remover seleção do registro ${item.registration_number}`
                    : `Selecionar registro ${item.registration_number}`
                }
                onClick={() => onToggleSelect()}
                className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors disabled:opacity-50 ${
                  isSelected
                    ? "border-primary bg-primary text-on-primary"
                    : "border-outline bg-surface-lowest text-transparent hover:border-primary"
                }`}
              >
                <Check className="h-3 w-3" />
              </button>
            )}

            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-sm bg-primary-soft px-2 py-0.5 text-[11px] font-semibold text-on-primary-soft">
                  <Pill className="h-3 w-3" />
                  Medicamento
                </span>

                {canSelectInCard && onToggleSelect ? (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => onToggleSelect()}
                    aria-label={
                      isSelected
                        ? `Candidato selecionado: ${item.product_name}. Clique para remover seleção`
                        : `Selecionar ${item.product_name} (${item.registration_number})`
                    }
                    className="text-left disabled:opacity-70"
                  >
                    <h3 className="text-[16px] leading-snug font-semibold text-on-surface break-words">
                      {item.product_name}
                    </h3>
                  </button>
                ) : (
                  <h3 className="text-[16px] leading-snug font-semibold text-on-surface break-words">
                    {item.product_name}
                  </h3>
                )}

                <span className="rounded border border-outline-variant/80 bg-surface-low px-2 py-0.5 text-[13px] text-on-surface-variant">
                  Reg. Anvisa:{" "}
                  <strong className="font-mono-tabular font-semibold text-primary">
                    {item.registration_number}
                  </strong>
                </span>

                <CopyRegistrationButton value={item.registration_number} />

                {item.regulatory_category && (
                  <span className="rounded-sm bg-primary-soft px-2 py-0.5 text-[11px] font-semibold text-on-primary-soft">
                    {item.regulatory_category}
                  </span>
                )}
                <span
                  className={`rounded-sm px-2 py-0.5 text-[11px] font-semibold ${
                    details.has_status_divergence
                      ? "bg-warning-container text-on-warning-container"
                      : isPureActive
                        ? "bg-success-container text-on-success-container"
                        : isInactive
                          ? "bg-error-container text-on-error-container"
                          : "bg-surface-low text-on-surface-variant"
                  }`}
                >
                  Situação: {statusDisplay}
                </span>
                <span
                  className={`rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${classStyle.cls}`}
                >
                  {classStyle.label}
                </span>
                {isSelected && (
                  <span className="rounded-sm bg-success-container px-2 py-0.5 text-[11px] font-semibold text-on-success-container">
                    Selecionado
                    {selectedPresentationReg
                      ? ` • Apres. ${selectedPresentationReg}`
                      : ""}
                  </span>
                )}
              </div>

              {criticalAlert && (
                <div className="flex items-start gap-1.5 rounded border border-warning/30 bg-warning-container/70 px-2.5 py-1.5 text-[12px] text-on-warning-container">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{criticalAlert}</span>
                </div>
              )}
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <a
              href={anvisaUrl}
              target="_blank"
              rel="noopener noreferrer"
              title="Abrir consulta no portal da Anvisa (nova aba)"
              className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] font-semibold text-on-surface transition-colors hover:bg-surface-low hover:text-primary"
            >
              <span>Consultar na Anvisa</span>
              <ExternalLink className="h-3.5 w-3.5" />
            </a>

            <button
              type="button"
              aria-expanded={expanded}
              aria-label={
                expanded
                  ? `Recolher detalhes de ${item.product_name}`
                  : `Expandir detalhes de ${item.product_name}`
              }
              onClick={() => setExpanded((prev) => !prev)}
              className={`inline-flex items-center gap-1 rounded border px-2.5 py-1.5 text-[12px] font-semibold transition-colors ${
                expanded
                  ? "border-primary bg-primary-soft text-primary"
                  : "border-outline-variant bg-surface-lowest text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
              }`}
            >
              <span>{expanded ? "Ocultar detalhes" : "Ver detalhes"}</span>
              {expanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>

            {canSelectInCard && onToggleSelect && (
              <button
                type="button"
                disabled={saving}
                onClick={() => onToggleSelect()}
                title="Grava este registro no item para exportação da planilha"
                className={`inline-flex items-center gap-1 rounded px-3 py-1.5 text-[12px] font-semibold transition-colors disabled:opacity-50 ${
                  isSelected && !selectedPresentationReg
                    ? "bg-primary text-on-primary"
                    : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-on-primary"
                }`}
              >
                <Check className="h-3.5 w-3.5" />
                <span>
                  {isSelected && !selectedPresentationReg
                    ? "Selecionado"
                    : "Selecionar registro"}
                </span>
              </button>
            )}
          </div>
        </header>

        <div className="grid grid-cols-1 gap-3 pt-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Laboratório / Detentor
            </span>
            <p className="mt-0.5 text-[13px] font-medium text-on-surface break-words">
              {item.registration_holder || "Não informado"}
            </p>
            {item.holder_cnpj && (
              <p className="font-mono-tabular text-[11px] text-on-surface-variant">
                CNPJ {formatCnpj(item.holder_cnpj)}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Princípio ativo
            </span>
            <p className="mt-0.5 text-[13px] text-on-surface break-words">
              {item.active_ingredient || "Não informado na base oficial"}
            </p>
          </div>

          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Concentração e forma
            </span>
            <p className="mt-0.5 text-[13px] text-on-surface break-words">
              {concAndForm || "Não especificada"}
            </p>
          </div>

          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Apresentação mais relevante
            </span>
            {presDescSummary ? (
              <>
                <p className="mt-0.5 text-[13px] text-on-surface break-words">
                  {presDescSummary}
                  {presRegSummary && (
                    <span className="font-mono-tabular ml-1 text-[11px] text-outline">
                      (Apres. {presRegSummary})
                    </span>
                  )}
                </p>
                {details.has_multiple_equally_relevant_presentations && (
                  <p className="mt-0.5 text-[11px] font-medium text-primary">
                    Há {details.equally_relevant_presentations_count} apresentações igualmente relevantes — consulte Ver detalhes.
                  </p>
                )}
              </>
            ) : (
              <p className="mt-0.5 text-[12px] text-on-surface-variant">
                {presStatusMessage}
              </p>
            )}
          </div>
        </div>
      </div>

      {expanded && (
        <div className="space-y-5 border-t border-outline-variant bg-complementary-surface px-5 py-4">
          <section aria-label="Apresentações farmacêuticas" className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h4 className="text-[14px] font-semibold text-on-surface">
                  Apresentações farmacêuticas ({presentations.length})
                </h4>
                <p className="text-[12px] text-on-surface-variant">
                  {mode === "conference"
                    ? "Nenhuma apresentação é escolhida automaticamente. Selecione o registro-base ou uma apresentação específica."
                    : presStatusMessage}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {details.historical_presentations_only && (
                  <span className="rounded bg-warning-container px-2 py-0.5 text-[11px] font-medium text-on-warning-container">
                    Somente registros históricos
                  </span>
                )}
                {mode === "conference" && onToggleSelect && (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => onToggleSelect()}
                    className="inline-flex items-center gap-1 rounded bg-primary px-3 py-1.5 text-[12px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-50"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>Selecionar registro-base ({item.registration_number})</span>
                  </button>
                )}
              </div>
            </div>

            {mode === "conference" && (
              <div className="flex items-start gap-2 rounded border border-outline-variant/70 bg-surface-lowest px-3 py-2 text-[12px] text-on-surface-variant">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                <span>{presStatusMessage}</span>
              </div>
            )}

            {presentations.length > 0 && (
              <div className="overflow-x-auto rounded-md border border-outline-variant bg-surface-lowest">
                <table className="w-full border-collapse text-left">
                  <thead className="border-b border-outline-variant bg-surface-container/60 text-[11px] font-semibold text-on-surface-variant">
                    <tr>
                      <th className="px-3 py-2">Identificador (13 dígitos)</th>
                      <th className="px-3 py-2">Descrição da apresentação e compatibilidade</th>
                      <th className="px-3 py-2">Situação CMED</th>
                      {mode === "conference" && onSaveWithFraming && (
                        <th className="px-3 py-2 text-right">Ação explícita</th>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-variant/70 text-[12px]">
                    {visiblePresentations.map((pres, idx) => {
                      const presReg = pres.presentation_registration_number;
                      const presSelected =
                        mode === "conference" &&
                        isSelected &&
                        Boolean(presReg) &&
                        selectedPresentationReg === presReg;
                      const compatCls =
                        PRESENTATION_COMPAT_STYLES[pres.compatibility_status] ||
                        "bg-surface-container text-on-surface";
                      const reqUnverified =
                        pres.requested_unverified_attributes || [];
                      const unreqCand =
                        pres.unrequested_candidate_attributes || [];

                      return (
                        <tr
                          key={`${pres.presentation_id || presReg || idx}`}
                          className={
                            presSelected
                              ? "bg-selected-surface/75"
                              : "hover:bg-surface-low/60"
                          }
                        >
                          <td className="px-3 py-2.5 align-top whitespace-nowrap">
                            {presReg ? (
                              <div className="flex flex-col gap-1">
                                <span className="font-mono-tabular font-semibold text-primary">
                                  {presReg}
                                </span>
                                <CopyRegistrationButton
                                  value={presReg}
                                  label="Copiar 13 dígitos"
                                  ariaLabel={`Copiar apresentação ${presReg}`}
                                  compact
                                />
                              </div>
                            ) : (
                              <span className="text-on-surface-variant">—</span>
                            )}
                          </td>

                          <td className="px-3 py-2.5 align-top space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={`rounded-sm px-2 py-0.5 text-[11px] font-semibold ${compatCls}`}
                              >
                                {pres.compatibility_label ||
                                  pres.compatibility_status}
                              </span>
                              <span className="font-medium text-on-surface break-words">
                                {pres.original_description}
                              </span>
                            </div>

                            {pres.compatible_attributes.length > 0 && (
                              <p className="text-[11px] text-on-success-container">
                                Atributos correspondentes:{" "}
                                {pres.compatible_attributes
                                  .map((a) => `${a.attribute} (${a.candidate_value})`)
                                  .join(" • ")}
                              </p>
                            )}
                            {pres.incompatible_attributes.length > 0 && (
                              <p className="text-[11px] text-on-error-container">
                                Atributos divergentes:{" "}
                                {pres.incompatible_attributes
                                  .map(
                                    (a) =>
                                      `${a.attribute}: ${a.candidate_value} vs solicitado ${a.query_value}`,
                                  )
                                  .join(" • ")}
                              </p>
                            )}
                            {reqUnverified.length > 0 && (
                              <p className="text-[11px] text-on-warning-container">
                                Solicitados sem verificação nesta apresentação:{" "}
                                {reqUnverified
                                  .map(
                                    (a) =>
                                      `${a.attribute} (solicitado ${a.query_value})`,
                                  )
                                  .join(" • ")}
                              </p>
                            )}
                            {pres.ambiguous_attributes.length > 0 && (
                              <p className="text-[11px] text-on-warning-container">
                                Atributos que requerem confirmação:{" "}
                                {pres.ambiguous_attributes
                                  .map((a) => a.reason)
                                  .join(" • ")}
                              </p>
                            )}
                            {unreqCand.length > 0 && (
                              <p className="text-[11px] text-on-surface-variant">
                                Atributos adicionais da apresentação:{" "}
                                {unreqCand
                                  .map((a) => `${a.attribute} (${a.candidate_value})`)
                                  .join(" • ")}
                              </p>
                            )}
                          </td>

                          <td className="px-3 py-2.5 align-top space-y-1 whitespace-nowrap">
                            {pres.commercialization_status && (
                              <span className="block text-[11px] text-on-surface-variant">
                                Comercialização: {pres.commercialization_status}
                              </span>
                            )}
                            {pres.absent_from_latest_source && (
                              <span className="inline-block rounded-sm bg-warning-container px-1.5 py-0.5 text-[10px] font-medium text-on-warning-container">
                                Ausente na extração CMED mais recente
                              </span>
                            )}
                            {pres.is_historical && (
                              <span className="inline-block rounded-sm bg-warning-container px-1.5 py-0.5 text-[10px] font-medium text-on-warning-container">
                                Registro histórico
                              </span>
                            )}
                          </td>

                          {mode === "conference" && onSaveWithFraming && (
                            <td className="px-3 py-2.5 align-top text-right whitespace-nowrap">
                              <button
                                type="button"
                                disabled={saving}
                                onClick={() => onSaveWithFraming(decisionType, pres)}
                                className={`rounded px-2.5 py-1 text-[11px] font-semibold transition-colors disabled:opacity-50 ${
                                  presSelected
                                    ? "bg-primary text-on-primary"
                                    : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-on-primary"
                                }`}
                              >
                                {presSelected
                                  ? "Apresentação selecionada"
                                  : "Usar esta apresentação"}
                              </button>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {presentations.length > 4 && (
              <button
                type="button"
                onClick={() => setShowAllPresentations((prev) => !prev)}
                className="text-[12px] font-medium text-secondary hover:text-primary"
              >
                {showAllPresentations
                  ? "Mostrar menos apresentações"
                  : `Exibir todas as ${presentations.length} apresentações`}
              </button>
            )}
          </section>

          {topPres && (
            <section aria-label="Comparação com o produto solicitado" className="space-y-2">
              <h4 className="text-[14px] font-semibold text-on-surface">
                Comparação com o produto solicitado
              </h4>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded border border-outline-variant bg-surface-lowest p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 text-on-success-container">
                    <CheckCircle2 className="h-4 w-4" />
                    <span className="text-[12px] font-semibold">
                      Atributos correspondentes
                    </span>
                  </div>
                  {topPres.compatible_attributes.length > 0 ? (
                    <ul className="space-y-1 text-[12px] text-on-surface">
                      {topPres.compatible_attributes.map((a, i) => (
                        <li key={`${a.attribute}-${i}`}>
                          • {a.attribute}: {a.candidate_value}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhum atributo estruturado confirmado nesta apresentação.
                    </p>
                  )}
                </div>

                <div className="rounded border border-outline-variant bg-surface-lowest p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 text-on-warning-container">
                    <AlertTriangle className="h-4 w-4" />
                    <span className="text-[12px] font-semibold">
                      Atributos divergentes
                    </span>
                  </div>
                  {topPres.incompatible_attributes.length > 0 ? (
                    <ul className="space-y-1 text-[12px] text-on-surface">
                      {topPres.incompatible_attributes.map((a, i) => (
                        <li key={`${a.attribute}-${i}`}>
                          • {a.attribute}: {a.candidate_value} (solicitado{" "}
                          {a.query_value})
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhum conflito crítico de dosagem ou forma identificado.
                    </p>
                  )}
                </div>

                <div className="rounded border border-outline-variant bg-surface-lowest p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 text-on-surface-variant">
                    <HelpCircle className="h-4 w-4" />
                    <span className="text-[12px] font-semibold">
                      Não verificados na descrição
                    </span>
                  </div>
                  {(topPres.requested_unverified_attributes?.length || 0) > 0 ||
                  details.query_extracted.unknown_attributes.length > 0 ? (
                    <ul className="space-y-1 text-[12px] text-on-surface">
                      {(topPres.requested_unverified_attributes || []).map((a, i) => (
                        <li key={`req-${a.attribute}-${i}`}>
                          • {a.attribute} (solicitado {a.query_value})
                        </li>
                      ))}
                      {details.query_extracted.unknown_attributes.map((u, i) => (
                        <li key={`unk-${u}-${i}`}>
                          • {humanizeEvidenceText(u)}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhuma lacuna relevante sinalizada.
                    </p>
                  )}
                </div>
              </div>
            </section>
          )}

          {details.data_divergences.length > 0 && (
            <div className="rounded-md border border-warning/40 bg-warning-container/60 p-3 text-[12px] text-on-warning-container">
              <span className="block font-semibold">
                Divergências encontradas na base oficial
              </span>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {details.data_divergences.map((div, idx) => (
                  <li key={`${div}-${idx}`}>{div}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3 text-[12px] text-on-surface-variant space-y-1.5">
            <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
              Características interpretadas na descrição pesquisada
            </span>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <span className="font-semibold text-on-surface">Substâncias: </span>
                {details.query_extracted.active_ingredients.length > 0
                  ? details.query_extracted.active_ingredients.join(", ")
                  : "Nenhuma identificada exatamente"}
              </div>
              <div>
                <span className="font-semibold text-on-surface">Concentrações: </span>
                {details.query_extracted.concentrations.length > 0
                  ? details.query_extracted.concentrations.join(", ")
                  : "Não especificadas"}
              </div>
              {(details.query_extracted.pharmaceutical_form ||
                details.query_extracted.administration_route) && (
                <div>
                  <span className="font-semibold text-on-surface">Forma / Via: </span>
                  {[
                    details.query_extracted.pharmaceutical_form,
                    details.query_extracted.administration_route,
                  ]
                    .filter(Boolean)
                    .join(" • ")}
                </div>
              )}
              {(details.query_extracted.container_type ||
                details.query_extracted.volume_per_container ||
                details.query_extracted.release_type) && (
                <div>
                  <span className="font-semibold text-on-surface">
                    Recipiente / Volume / Liberação:{" "}
                  </span>
                  {[
                    details.query_extracted.container_type,
                    details.query_extracted.volume_per_container,
                    details.query_extracted.release_type,
                  ]
                    .filter(Boolean)
                    .join(" • ")}
                </div>
              )}
            </div>

            {details.query_extracted.ingredient_hypotheses.length > 0 && (
              <div className="rounded border border-warning/40 bg-warning-container/60 p-2 text-on-warning-container">
                <span className="font-semibold">Hipóteses ortográficas sugeridas: </span>
                {details.query_extracted.ingredient_hypotheses
                  .map(
                    (h) =>
                      `'${h.matched_text}' → ${h.suggested_substance} (${h.evidence})`,
                  )
                  .join(" • ")}
              </div>
            )}

            {details.query_extracted.unknown_attributes.length > 0 && (
              <div>
                <span className="font-semibold text-on-surface">
                  Atributos não identificados na descrição:{" "}
                </span>
                {details.query_extracted.unknown_attributes
                  .map((a) => humanizeEvidenceText(a))
                  .join(", ")}
              </div>
            )}

            {details.query_extracted.ambiguities.length > 0 && (
              <div>
                <span className="font-semibold text-on-surface">
                  Ambiguidades da descrição:{" "}
                </span>
                {details.query_extracted.ambiguities.join(" • ")}
              </div>
            )}
          </div>

          <section className="grid grid-cols-1 gap-4 border-t border-outline-variant/70 pt-3 md:grid-cols-2">
            <div className="space-y-2 rounded-md border border-outline-variant/80 bg-surface-lowest p-3 text-[12px]">
              <h4 className="text-[12px] font-semibold text-on-surface">
                Características técnicas do registro
              </h4>
              <dl className="grid grid-cols-2 gap-2">
                <div>
                  <dt className="text-on-surface-variant">Detentor</dt>
                  <dd className="font-medium text-on-surface">
                    {item.registration_holder || "Não informado"}
                  </dd>
                </div>
                <div>
                  <dt className="text-on-surface-variant">CNPJ</dt>
                  <dd className="font-mono-tabular text-on-surface">
                    {item.holder_cnpj ? formatCnpj(item.holder_cnpj) : "Não informado"}
                  </dd>
                </div>
                <div>
                  <dt className="text-on-surface-variant">Princípio ativo</dt>
                  <dd className="font-medium text-on-surface">
                    {item.active_ingredient || "Não informado na base oficial"}
                  </dd>
                </div>
                <div>
                  <dt className="text-on-surface-variant">Categoria regulatória</dt>
                  <dd className="font-medium text-on-surface">
                    {item.regulatory_category || "Não informada"}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="space-y-2 rounded-md border border-outline-variant/80 bg-surface-lowest p-3 text-[12px]">
              <h4 className="text-[12px] font-semibold text-on-surface">
                Evidências comerciais e origem
              </h4>
              <p className="text-on-surface-variant">{commercialLabel}</p>
              <p className="text-on-surface-variant">
                {formatSourceOriginLabel(
                  details.source_origin,
                  details.source_origin_label,
                )}
              </p>
              {humanEvidences.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {humanEvidences.map((ev, idx) => (
                    <span
                      key={`${ev}-${idx}`}
                      className="rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11px] text-on-surface-variant"
                    >
                      {ev}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-outline-variant/70 pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={anvisaUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-medium text-secondary transition-colors hover:bg-surface-container hover:text-primary"
              >
                <span>Consultar na Anvisa</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>

              <CopyRegistrationButton
                value={item.registration_number}
                ariaLabel={`Copiar registro expandido ${item.registration_number}`}
              />
            </div>

            {mode === "conference" && onSaveWithFraming && (
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label={`Enquadramento para registro ${item.registration_number}`}
                  value={decisionType}
                  disabled={saving}
                  onChange={(e) =>
                    setDecisionType(e.target.value as DrugFramingType)
                  }
                  className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] text-on-surface focus:border-primary focus:outline-none"
                >
                  <option value="REGISTERED">Registrado na Anvisa</option>
                  <option value="NUMBER_PROVIDED">Número informado</option>
                  <option value="NOTIFIED">Notificado na Anvisa</option>
                </select>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onSaveWithFraming(decisionType)}
                  className="inline-flex items-center gap-1.5 rounded bg-primary px-4 py-1.5 text-[13px] font-semibold text-on-primary transition-colors hover:bg-primary-container disabled:opacity-50"
                >
                  <Check className="h-4 w-4" />
                  <span>{saving ? "Salvando..." : "Salvar seleção"}</span>
                </button>
              </div>
            )}
          </div>

          <details className="rounded border border-outline-variant/60 bg-surface-lowest px-3 py-2 text-[11px] text-on-surface-variant">
            <summary className="cursor-pointer font-medium text-on-surface">
              Detalhes técnicos e computacionais (opcional)
            </summary>
            <div className="mt-2 space-y-1.5 font-mono-tabular">
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {item.id && <div>ID candidato: {item.id}</div>}
                <div>Classificação interna: {details.classification}</div>
                <div>Status ingrediente: {details.ingredient_match_status}</div>
                <div>Status comercial: {details.commercial_match_status}</div>
                <div>Grupo comercial: {details.commercial_group || "N/A"}</div>
                <div>Status apresentações: {details.presentations_status || "N/A"}</div>
                <div>Origem técnica: {details.source_origin}</div>
                {topPres?.ggrem_code && (
                  <div>GGREM principal: {topPres.ggrem_code}</div>
                )}
                {topPres?.source_version && (
                  <div>Versão CMED: {topPres.source_version}</div>
                )}
                <div>
                  Revisão humana obrigatória:{" "}
                  {details.requires_human_review ? "Sim" : "Não"}
                </div>
                <div>
                  Equivalência regulatória:{" "}
                  {details.is_regulatory_equivalence ? "Sim" : "Não"}
                </div>
              </div>
              {rawEvidences.length > 0 && (
                <div>Evidências brutas: {rawEvidences.join(" | ")}</div>
              )}
              {details.query_extracted.raw_unknown_attributes &&
                details.query_extracted.raw_unknown_attributes.length > 0 && (
                  <div>
                    Campos ausentes na consulta:{" "}
                    {details.query_extracted.raw_unknown_attributes.join(", ")}
                  </div>
                )}
            </div>
          </details>

          <p className="text-[11px] text-on-surface-variant">
            Apoio à conferência humana — não equivale a intercambiabilidade ou confirmação regulatória.
          </p>
        </div>
      )}
    </article>
  );
}
