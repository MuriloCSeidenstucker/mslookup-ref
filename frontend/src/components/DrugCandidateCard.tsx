import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  Info,
  Pill,
} from "lucide-react";
import type {
  DrugCandidateExtraDetails,
  PresentationMatchDetail,
} from "../api/types";
import {
  formatCnpj,
  formatCommercialMatchStatus,
  formatDrugClassificationBadge,
  formatPresentationStatusMessage,
  formatSourceOriginLabel,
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
  isSelected?: boolean;
  selectedPresentationReg?: string | null;
  saving?: boolean;
  defaultDecisionType?: DrugFramingType;
  onToggleSelect?: (presentation?: PresentationMatchDetail) => void;
  onSaveWithFraming?: (
    decisionType: DrugFramingType,
    presentation?: PresentationMatchDetail,
  ) => void;
}

const PRESENTATION_COMPAT_STYLES: Record<string, string> = {
  COMPATIBLE: "bg-emerald-100 text-emerald-900",
  PARTIAL_MATCH: "bg-sky-100 text-sky-900",
  INCOMPATIBLE: "bg-rose-100 text-rose-900",
  AMBIGUOUS: "bg-amber-100 text-amber-900",
  UNKNOWN: "bg-slate-100 text-slate-800",
};

export function DrugCandidateCard({
  mode,
  item,
  isSelected = false,
  selectedPresentationReg = null,
  saving = false,
  defaultDecisionType = "REGISTERED",
  onToggleSelect,
  onSaveWithFraming,
}: DrugCandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [showAllPresentations, setShowAllPresentations] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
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

  const criticalAlert =
    details.classification === "INCOMPATIBLE_CANDIDATE"
      ? "Divergência técnica crítica identificada frente à descrição do item."
      : details.commercial_is_ambiguous
        ? `Ambiguidade comercial: ${details.commercial_ambiguity_reason || "marca associada a múltiplas empresas"}.`
        : details.has_status_divergence
          ? "Conferir situação vigente diretamente no portal da Anvisa."
          : null;

  const anvisaUrl = item.official_detail_url || item.official_portal_url;

  async function handleCopy(text: string, key: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 1600);
    } catch {
      setCopiedKey(null);
    }
  }

  return (
    <article
      data-testid={`drug-candidate-card-${item.registration_number}`}
      className={`overflow-hidden rounded-xl border transition-all ${
        isSelected
          ? "border-primary bg-primary-fixed/20 shadow-xs ring-1 ring-primary/25"
          : "border-outline-variant bg-surface-lowest shadow-xs hover:border-outline"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3 p-4 sm:p-5">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          {mode === "conference" && onToggleSelect && (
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
                  ? "border-primary bg-primary text-white"
                  : "border-outline bg-surface-lowest text-transparent hover:border-primary"
              }`}
            >
              <Check className="h-3 w-3" />
            </button>
          )}

          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-800">
                <Pill className="h-3 w-3" />
                Medicamento
              </span>
              <h3 className="text-[15px] leading-snug font-semibold text-on-surface break-words">
                {item.product_name}
              </h3>
              {mode === "conference" && isSelected && (
                <span className="rounded bg-tertiary-fixed px-2 py-0.5 text-[11px] font-semibold text-tertiary">
                  Selecionado
                  {selectedPresentationReg ? ` • Apres. ${selectedPresentationReg}` : ""}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[13px] text-on-surface-variant">
              <span>
                Reg. Anvisa:{" "}
                <strong className="font-mono-tabular font-semibold text-on-surface">
                  {item.registration_number}
                </strong>
              </span>
              <span className="text-outline-variant">•</span>
              <span className="break-words">
                Detentor / Lab: {item.registration_holder || "Não informado"}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-on-surface-variant">
              {item.regulatory_category && (
                <span>
                  Categoria: <strong className="font-medium text-on-surface">{item.regulatory_category}</strong>
                </span>
              )}
              {item.active_ingredient && (
                <>
                  {item.regulatory_category && <span className="text-outline-variant">•</span>}
                  <span className="break-words">
                    Princípio ativo: <strong className="font-medium text-on-surface">{item.active_ingredient}</strong>
                  </span>
                </>
              )}
              {concSummary && (
                <>
                  <span className="text-outline-variant">•</span>
                  <span>
                    Concentração: <strong className="font-medium text-on-surface">{concSummary}</strong>
                  </span>
                </>
              )}
              {formSummary && (
                <>
                  <span className="text-outline-variant">•</span>
                  <span>
                    Forma: <strong className="font-medium text-on-surface">{formSummary}</strong>
                  </span>
                </>
              )}
            </div>

            {presDescSummary && (
              <div className="rounded-lg border border-outline-variant/50 bg-surface-low/60 px-2.5 py-1.5 text-[12px] text-on-surface-variant">
                <span className="font-medium text-on-surface">Apresentação mais relevante: </span>
                <span className="break-words">{presDescSummary}</span>
                {presRegSummary && (
                  <span className="font-mono-tabular ml-1.5 text-[11px] text-outline">
                    (Apres. {presRegSummary})
                  </span>
                )}
                {details.has_multiple_equally_relevant_presentations && (
                  <div className="mt-0.5 text-[11px] text-secondary">
                    Há {details.equally_relevant_presentations_count} apresentações igualmente relevantes — consulte as alternativas em Ver detalhes.
                  </div>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${classStyle.cls}`}
              >
                {classStyle.label}
              </span>
              <span
                className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                  details.has_status_divergence
                    ? "bg-amber-100 text-amber-900"
                    : isPureActive
                      ? "bg-tertiary-fixed text-tertiary"
                      : "bg-surface-low text-on-surface-variant"
                }`}
              >
                Situação: {statusDisplay}
              </span>
            </div>

            {criticalAlert && (
              <div className="flex items-start gap-1.5 rounded-lg border border-amber-300/80 bg-amber-50 px-2.5 py-1.5 text-[12px] text-amber-950">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" />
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
            className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-secondary transition-colors hover:bg-surface-low hover:text-primary"
          >
            <span>Consultar na Anvisa</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </a>

          <button
            type="button"
            onClick={() => handleCopy(item.registration_number, "reg")}
            aria-label={`Copiar número ${item.registration_number}`}
            className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
          >
            {copiedKey === "reg" ? (
              <Check className="h-3.5 w-3.5 text-tertiary" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )}
            <span>{copiedKey === "reg" ? "Copiado" : "Copiar registro"}</span>
          </button>

          <button
            type="button"
            aria-expanded={expanded}
            aria-label={
              expanded
                ? `Recolher detalhes de ${item.product_name}`
                : `Expandir detalhes de ${item.product_name}`
            }
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
          >
            <span>{expanded ? "Ocultar detalhes" : "Ver detalhes"}</span>
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>

          {mode === "conference" && onToggleSelect && (
            <button
              type="button"
              disabled={saving}
              onClick={() => onToggleSelect()}
              title="Grava este registro no item para exportação da planilha"
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition-colors disabled:opacity-50 ${
                isSelected && !selectedPresentationReg
                  ? "bg-primary text-white"
                  : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-white"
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
      </div>

      {expanded && (
        <div className="space-y-4 border-t border-outline-variant bg-surface-low px-5 py-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Princípio ativo
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {item.active_ingredient || "Não informado na base oficial"}
              </span>
            </div>

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Categoria regulatória
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {item.regulatory_category || "Não informada"}
              </span>
            </div>

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Detentor e CNPJ
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {item.registration_holder || "Não informado"}
              </span>
              {item.holder_cnpj && (
                <span className="font-mono-tabular mt-0.5 block text-[12px] text-on-surface-variant">
                  CNPJ: {formatCnpj(item.holder_cnpj)}
                </span>
              )}
            </div>

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Origem dos dados e correspondência comercial
              </span>
              <span className="mt-0.5 block text-[13px] text-on-surface">
                {formatSourceOriginLabel(details.source_origin, details.source_origin_label)}
              </span>
              <span className="mt-0.5 block text-[12px] text-on-surface-variant">
                {commercialLabel}
              </span>
            </div>
          </div>

          {details.data_divergences.length > 0 && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-[12px] text-amber-950">
              <span className="block font-semibold">Divergências encontradas na base oficial</span>
              <ul className="mt-1 list-disc pl-4 space-y-0.5">
                {details.data_divergences.map((div, idx) => (
                  <li key={`${div}-${idx}`}>{div}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-2 rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[12px] font-semibold text-on-surface">
                Apresentações farmacêuticas ({presentations.length})
              </span>
              {details.historical_presentations_only && (
                <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                  Somente registros históricos
                </span>
              )}
            </div>

            <div className="flex items-start gap-2 rounded-md bg-surface-low px-3 py-2 text-[12px] text-on-surface-variant">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
              <span>{presStatusMessage}</span>
            </div>

            {presentations.length > 0 && (
              <div className="space-y-2 pt-1">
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

                  const reqUnverified = pres.requested_unverified_attributes || [];
                  const unreqCand = pres.unrequested_candidate_attributes || [];

                  return (
                    <div
                      key={`${pres.presentation_id || presReg || idx}`}
                      className={`rounded-lg border p-2.5 text-[12px] ${
                        presSelected
                          ? "border-primary bg-primary-fixed/20"
                          : "border-outline-variant/60 bg-surface-low/40"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`rounded px-2 py-0.5 text-[11px] font-semibold ${compatCls}`}>
                              {pres.compatibility_label || pres.compatibility_status}
                            </span>
                            {presReg && (
                              <span className="font-mono-tabular rounded bg-surface-lowest px-2 py-0.5 text-[11px] font-medium text-on-surface border border-outline-variant/60">
                                Apresentação (13 dígitos): {presReg}
                              </span>
                            )}
                            {presReg && (
                              <button
                                type="button"
                                onClick={() => handleCopy(presReg, `pres-${presReg}`)}
                                className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-1.5 py-0.5 text-[10px] text-on-surface-variant hover:text-primary"
                              >
                                {copiedKey === `pres-${presReg}` ? (
                                  <Check className="h-2.5 w-2.5 text-tertiary" />
                                ) : (
                                  <Copy className="h-2.5 w-2.5" />
                                )}
                                <span>
                                  {copiedKey === `pres-${presReg}` ? "Copiado" : "Copiar 13 dígitos"}
                                </span>
                              </button>
                            )}
                            {pres.commercialization_status && (
                              <span className="rounded bg-surface-lowest px-1.5 py-0.5 text-[10px] text-on-surface-variant">
                                Comercialização declarada: {pres.commercialization_status}
                              </span>
                            )}
                            {pres.absent_from_latest_source && (
                              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
                                Ausente na extração CMED mais recente
                              </span>
                            )}
                            {pres.is_historical && (
                              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
                                Registro histórico
                              </span>
                            )}
                          </div>

                          <p className="font-medium text-on-surface break-words">
                            {pres.original_description}
                          </p>

                          {pres.compatible_attributes.length > 0 && (
                            <p className="text-[11px] text-emerald-900">
                              Atributos correspondentes:{" "}
                              {pres.compatible_attributes
                                .map((a) => `${a.attribute} (${a.candidate_value})`)
                                .join(" • ")}
                            </p>
                          )}

                          {pres.incompatible_attributes.length > 0 && (
                            <p className="text-[11px] text-rose-800">
                              Atributos divergentes:{" "}
                              {pres.incompatible_attributes
                                .map((a) => `${a.attribute}: ${a.candidate_value} vs solicitado ${a.query_value}`)
                                .join(" • ")}
                            </p>
                          )}

                          {reqUnverified.length > 0 && (
                            <p className="text-[11px] text-amber-900">
                              Solicitados sem verificação nesta apresentação:{" "}
                              {reqUnverified
                                .map((a) => `${a.attribute} (solicitado ${a.query_value})`)
                                .join(" • ")}
                            </p>
                          )}

                          {pres.ambiguous_attributes.length > 0 && (
                            <p className="text-[11px] text-amber-900">
                              Atributos que requerem confirmação:{" "}
                              {pres.ambiguous_attributes.map((a) => a.reason).join(" • ")}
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
                        </div>

                        {mode === "conference" && onSaveWithFraming && (
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => onSaveWithFraming(decisionType, pres)}
                            className={`shrink-0 rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-colors disabled:opacity-50 ${
                              presSelected
                                ? "bg-primary text-white"
                                : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-white"
                            }`}
                          >
                            {presSelected
                              ? "Apresentação selecionada"
                              : "Usar esta apresentação"}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}

                {presentations.length > 4 && (
                  <button
                    type="button"
                    onClick={() => setShowAllPresentations((prev) => !prev)}
                    className="text-[11px] font-medium text-secondary hover:text-primary"
                  >
                    {showAllPresentations
                      ? "Mostrar menos apresentações"
                      : `Exibir todas as ${presentations.length} apresentações`}
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3 text-[12px] text-on-surface-variant space-y-1.5">
            <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
              Características interpretadas na descrição pesquisada
            </span>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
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
              { (details.query_extracted.pharmaceutical_form || details.query_extracted.administration_route) && (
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
                  <span className="font-semibold text-on-surface">Recipiente / Volume / Liberação: </span>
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
              <div className="rounded border border-amber-300 bg-amber-50 p-2 text-amber-950">
                <span className="font-semibold">Hipóteses ortográficas sugeridas: </span>
                {details.query_extracted.ingredient_hypotheses
                  .map((h) => `'${h.matched_text}' → ${h.suggested_substance} (${h.evidence})`)
                  .join(" • ")}
              </div>
            )}

            {details.query_extracted.unknown_attributes.length > 0 && (
              <div>
                <span className="font-semibold text-on-surface">Atributos não identificados na descrição: </span>
                {details.query_extracted.unknown_attributes.map((a) => humanizeEvidenceText(a)).join(", ")}
              </div>
            )}

            {details.query_extracted.ambiguities.length > 0 && (
              <div>
                <span className="font-semibold text-on-surface">Ambiguidades da descrição: </span>
                {details.query_extracted.ambiguities.join(" • ")}
              </div>
            )}
          </div>

          {humanEvidences.length > 0 && (
            <div className="space-y-1.5">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Evidências da correspondência
              </span>
              <div className="flex flex-wrap gap-1.5">
                {humanEvidences.map((ev, idx) => (
                  <span
                    key={`${ev}-${idx}`}
                    className="rounded border border-outline-variant bg-surface-lowest px-2 py-0.5 text-[12px] text-on-surface-variant"
                  >
                    {ev}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-outline-variant/70 pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={anvisaUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-medium text-secondary transition-colors hover:bg-surface-container hover:text-primary"
              >
                <span>Consultar na Anvisa</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>

              <button
                type="button"
                onClick={() => handleCopy(item.registration_number, "reg")}
                className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface"
              >
                {copiedKey === "reg" ? (
                  <Check className="h-3.5 w-3.5 text-tertiary" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
                <span>{copiedKey === "reg" ? "Número copiado" : "Copiar registro"}</span>
              </button>
            </div>

            {mode === "conference" && onSaveWithFraming && (
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label={`Enquadramento para registro ${item.registration_number}`}
                  value={decisionType}
                  disabled={saving}
                  onChange={(e) => setDecisionType(e.target.value as DrugFramingType)}
                  className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] text-on-surface focus:border-primary focus:outline-none"
                >
                  <option value="REGISTERED">Registrado na Anvisa</option>
                  <option value="NUMBER_PROVIDED">Número informado</option>
                  <option value="NOTIFIED">Notificado na Anvisa</option>
                </select>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onSaveWithFraming(decisionType)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-1.5 text-[13px] font-semibold text-white transition-colors hover:bg-primary-container disabled:opacity-50"
                >
                  <Check className="h-4 w-4" />
                  <span>{saving ? "Salvando..." : "Salvar seleção"}</span>
                </button>
              </div>
            )}
          </div>

          <details className="rounded-lg border border-outline-variant/50 bg-surface-lowest px-3 py-2 text-[11px] text-on-surface-variant">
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
                {topPres?.ggrem_code && <div>GGREM principal: {topPres.ggrem_code}</div>}
                {topPres?.source_version && <div>Versão CMED: {topPres.source_version}</div>}
                <div>Revisão humana obrigatória: {details.requires_human_review ? "Sim" : "Não"}</div>
                <div>Equivalência regulatória: {details.is_regulatory_equivalence ? "Sim" : "Não"}</div>
              </div>
              {rawEvidences.length > 0 && (
                <div>Evidências brutas: {rawEvidences.join(" | ")}</div>
              )}
              {details.query_extracted.raw_unknown_attributes &&
                details.query_extracted.raw_unknown_attributes.length > 0 && (
                  <div>
                    Campos ausentes na consulta: {details.query_extracted.raw_unknown_attributes.join(", ")}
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
