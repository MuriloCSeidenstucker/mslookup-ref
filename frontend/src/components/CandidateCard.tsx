import { useEffect, useState } from "react";
import { ArrowRight, Check, ChevronDown, ChevronUp, Eye, ExternalLink } from "lucide-react";
import type { Candidate, PresentationMatchDetail } from "../api/types";
import { formatCnpj, formatEvidenceLabel } from "../utils/sanitary";
import { CopyRegistrationButton } from "./CopyRegistrationButton";
import { DrugCandidateCard } from "./DrugCandidateCard";

interface CandidateCardProps {
  candidate: Candidate;
  offeredBrand?: string | null;
  isSelected: boolean;
  isInspecting?: boolean;
  isOtherCandidateAfterSelection?: boolean;
  selectedPresentationReg?: string | null;
  saving?: boolean;
  defaultDecisionType?: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED";
  onInspect?: (candidate: Candidate) => void;
  onToggleSelect: (
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) => void;
  onSelectAndAdvance?: (
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) => void;
  onAdvanceNext?: () => void;
  onSaveWithFraming: (
    candidate: Candidate,
    decisionType: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED",
    presentation?: PresentationMatchDetail,
  ) => void;
}

export function CandidateCard({
  candidate,
  offeredBrand = null,
  isSelected,
  isInspecting = false,
  isOtherCandidateAfterSelection = false,
  selectedPresentationReg = null,
  saving = false,
  defaultDecisionType = "NUMBER_PROVIDED",
  onInspect,
  onToggleSelect,
  onSelectAndAdvance,
  onAdvanceNext,
  onSaveWithFraming,
}: CandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [decisionType, setDecisionType] = useState<
    "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED"
  >(defaultDecisionType);

  useEffect(() => {
    setDecisionType(defaultDecisionType);
  }, [defaultDecisionType, candidate.id]);

  if (candidate.candidate_domain === "MEDICATION" && candidate.extra_details) {
    return (
      <DrugCandidateCard
        mode="conference"
        offeredBrand={offeredBrand}
        item={{
          id: candidate.id,
          registration_number: candidate.registration_number,
          product_name: candidate.commercial_name,
          active_ingredient: candidate.technical_name || null,
          regulatory_category: candidate.risk_class || "",
          registration_holder: candidate.holder_name,
          holder_cnpj: candidate.holder_cnpj || null,
          registration_status: candidate.validity_raw,
          match_evidences: candidate.match_evidences,
          official_portal_url: candidate.official_portal_url,
          official_detail_url: candidate.official_detail_url,
          extra_details: candidate.extra_details,
        }}
        isSelected={isSelected}
        isInspecting={isInspecting}
        isOtherCandidateAfterSelection={isOtherCandidateAfterSelection}
        selectedPresentationReg={selectedPresentationReg}
        saving={saving}
        defaultDecisionType={isSelected ? defaultDecisionType : "REGISTERED"}
        onInspect={onInspect ? () => onInspect(candidate) : undefined}
        onToggleSelect={(presentation) => onToggleSelect(candidate, presentation)}
        onSelectAndAdvance={
          onSelectAndAdvance
            ? (presentation) => onSelectAndAdvance(candidate, presentation)
            : undefined
        }
        onAdvanceNext={onAdvanceNext}
        onSaveWithFraming={(framing, presentation) =>
          onSaveWithFraming(candidate, framing, presentation)
        }
      />
    );
  }

  const anvisaUrl = candidate.official_detail_url || candidate.official_portal_url;
  const firstManufacturer = candidate.manufacturers[0];
  const manufacturerText = firstManufacturer?.manufacturer_name
    ? `${firstManufacturer.manufacturer_name}${
        firstManufacturer.manufacturer_country
          ? ` (${firstManufacturer.manufacturer_country})`
          : ""
      }${
        candidate.manufacturers.length > 1
          ? ` (+${candidate.manufacturers.length - 1})`
          : ""
      }`
    : "Não informado";

  if (onInspect) {
    const firstModel = candidate.models[0] || null;
    return (
      <article
        data-testid={`candidate-card-${candidate.registration_number}`}
        className={`overflow-hidden rounded-lg border transition-colors ${
          isSelected
            ? "border-success bg-selected-surface/50 ring-1 ring-success/30"
            : isInspecting
              ? "border-primary bg-selected-surface/35 ring-1 ring-primary/30"
              : "border-outline-variant bg-surface-lowest hover:border-outline"
        }`}
      >
        <div className="space-y-2.5 p-3.5 sm:px-4 sm:py-3.5">
          <header className="flex flex-wrap items-start justify-between gap-2.5">
            <div className="flex min-w-0 flex-1 items-start gap-2.5">
              <button
                type="button"
                disabled={saving}
                aria-pressed={isSelected}
                aria-label={
                  isSelected
                    ? `Remover seleção do registro ${candidate.registration_number}`
                    : `Selecionar registro ${candidate.registration_number}`
                }
                data-testid={`candidate-select-circle-${candidate.registration_number}`}
                onClick={() => onToggleSelect(candidate)}
                className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors disabled:opacity-50 ${
                  isSelected
                    ? "border-success bg-success text-on-success"
                    : "border-outline bg-surface-lowest text-transparent hover:border-primary"
                }`}
              >
                <Check className="h-3 w-3" />
              </button>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-[14.5px] leading-snug font-bold text-on-surface break-words">
                    {candidate.commercial_name}
                  </h3>
                  {isSelected && (
                    <span className="rounded-sm bg-success px-1.5 py-0.5 text-[10.5px] font-semibold text-on-success">
                      Selecionado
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
                  {candidate.holder_name || "Detentor não informado"}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-1.5 text-[11px]">
              <span className="rounded-sm bg-surface-container px-2 py-0.5 font-semibold text-on-surface-variant">
                Classe {candidate.risk_class}
              </span>
              <span
                className={`rounded-sm px-2 py-0.5 font-semibold ${
                  candidate.validity_raw.toLowerCase().includes("vigente") ||
                  candidate.validity_raw.toLowerCase().includes("ativo")
                    ? "bg-success-container text-on-success-container"
                    : "bg-surface-low text-on-surface-variant"
                }`}
              >
                {candidate.validity_raw}
              </span>
            </div>
          </header>

          <div className="grid grid-cols-1 gap-2 border-t border-outline-variant/60 pt-2.5 text-[12px] sm:grid-cols-2 xl:grid-cols-4">
            <div className="px-0.5 py-1">
              <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                1. Produto / Tipo
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {candidate.technical_name || "Não informado"}
              </p>
            </div>
            <div className="px-0.5 py-1">
              <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                2. Fabricante
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {manufacturerText}
              </p>
            </div>
            <div className="px-0.5 py-1">
              <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                3. Validade
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {candidate.validity_raw}
                {candidate.validity_date ? ` (${candidate.validity_date})` : ""}
              </p>
            </div>
            <div className="px-0.5 py-1">
              <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                4. Modelos na base
              </span>
              <p className="mt-0.5 font-medium text-on-surface break-words">
                {candidate.models.length > 0
                  ? `${candidate.models.length} ${candidate.models.length === 1 ? "modelo" : "modelos"}`
                  : "Não informado na base"}
              </p>
            </div>
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-outline-variant/60 pt-2.5">
            <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-on-surface-variant">
              <span className="inline-flex items-center gap-1">
                <span>Reg. Base:</span>
                <strong className="font-mono-tabular font-semibold text-on-surface">
                  {candidate.registration_number}
                </strong>
                <CopyRegistrationButton
                  value={candidate.registration_number}
                  label=""
                  compact
                  ariaLabel={`Copiar número ${candidate.registration_number}`}
                />
              </span>

              {firstModel && (
                <span className="inline-flex items-center gap-1">
                  <span>Modelo:</span>
                  <strong className="font-mono-tabular max-w-[160px] truncate font-semibold text-on-surface">
                    {firstModel}
                  </strong>
                  <CopyRegistrationButton
                    value={firstModel}
                    label=""
                    compact
                    ariaLabel={`Copiar modelo ${firstModel}`}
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
                onClick={() => onInspect(candidate)}
                className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 text-[11.5px] font-semibold transition-colors ${
                  isInspecting
                    ? "border-primary bg-primary-soft text-primary"
                    : "border-outline-variant bg-surface-lowest text-on-surface hover:bg-surface-low"
                }`}
              >
                <span>{isInspecting ? "Painel aberto" : "Ver detalhes"}</span>
              </button>

              {!isSelected && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onToggleSelect(candidate)}
                  className="inline-flex items-center gap-1 rounded border border-primary bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-primary hover:bg-primary-soft disabled:opacity-40"
                >
                  <span>
                    {isOtherCandidateAfterSelection
                      ? "Trocar para este"
                      : "Selecionar registro"}
                  </span>
                </button>
              )}

              {isSelected && onAdvanceNext && (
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

              {!isSelected && onSelectAndAdvance && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onSelectAndAdvance(candidate)}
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
      data-testid={`candidate-card-${candidate.registration_number}`}
      className={`overflow-hidden rounded-lg border transition-colors ${
        isSelected
          ? "border-primary bg-selected-surface ring-1 ring-primary/25"
          : "border-outline-variant bg-surface-lowest hover:border-outline"
      }`}
    >
      <div className="p-4 sm:px-5 sm:py-4">
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-outline-variant/70 pb-3">
          <div className="flex min-w-0 flex-1 items-start gap-3">
            <button
              type="button"
              disabled={saving}
              aria-pressed={isSelected}
              aria-label={
                isSelected
                  ? `Remover seleção do registro ${candidate.registration_number}`
                  : `Selecionar registro ${candidate.registration_number}`
              }
              data-testid={`candidate-select-circle-${candidate.registration_number}`}
              onClick={() => onToggleSelect(candidate)}
              className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors disabled:opacity-50 ${
                isSelected
                  ? "border-primary bg-primary text-on-primary"
                  : "border-outline bg-surface-lowest text-transparent hover:border-primary"
              }`}
            >
              <Check className="h-3 w-3" />
            </button>

            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => onToggleSelect(candidate)}
                  aria-label={
                    isSelected
                      ? `Candidato selecionado: ${candidate.commercial_name}. Clique para remover seleção`
                      : `Selecionar ${candidate.commercial_name} (${candidate.registration_number})`
                  }
                  className="text-left disabled:opacity-70"
                >
                  <h3 className="text-[16px] leading-snug font-semibold text-on-surface break-words">
                    {candidate.commercial_name}
                  </h3>
                </button>

                <span className="rounded border border-outline-variant/80 bg-surface-low px-2 py-0.5 text-[13px] text-on-surface-variant">
                  Reg. Anvisa:{" "}
                  <strong className="font-mono-tabular font-semibold text-primary">
                    {candidate.registration_number}
                  </strong>
                </span>

                <CopyRegistrationButton value={candidate.registration_number} />

                <span className="rounded bg-primary-soft px-2 py-0.5 text-[11px] font-semibold text-on-primary-soft">
                  Classe {candidate.risk_class}
                </span>
                <span className="rounded bg-surface-low px-2 py-0.5 text-[11px] font-semibold text-on-surface-variant">
                  Situação: {candidate.validity_raw}
                </span>
                {isSelected && (
                  <span className="rounded bg-success-container px-2 py-0.5 text-[11px] font-semibold text-on-success-container">
                    Selecionado
                  </span>
                )}
              </div>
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
                  ? `Recolher detalhes de ${candidate.commercial_name}`
                  : `Expandir detalhes de ${candidate.commercial_name}`
              }
              onClick={() => setExpanded((prev) => !prev)}
              className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] font-semibold text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
            >
              <span>{expanded ? "Ocultar detalhes" : "Ver detalhes"}</span>
              {expanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>

            <button
              type="button"
              disabled={saving}
              onClick={() => onToggleSelect(candidate)}
              title="Grava este registro no item para exportação da planilha"
              className={`inline-flex items-center gap-1 rounded px-3 py-1.5 text-[12px] font-semibold transition-colors disabled:opacity-50 ${
                isSelected
                  ? "bg-primary text-on-primary"
                  : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-on-primary"
              }`}
            >
              <Check className="h-3.5 w-3.5" />
              <span>{isSelected ? "Selecionado" : "Selecionar registro"}</span>
            </button>
          </div>
        </header>

        <div className="grid grid-cols-1 gap-3 pt-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Detentor
            </span>
            <p className="mt-0.5 text-[13px] font-medium text-on-surface break-words">
              {candidate.holder_name || "Não informado"}
            </p>
          </div>
          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Nome técnico
            </span>
            <p className="mt-0.5 text-[13px] text-on-surface break-words">
              {candidate.technical_name}
            </p>
          </div>
          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Fabricante
            </span>
            <p className="mt-0.5 text-[13px] text-on-surface break-words">
              {manufacturerText}
            </p>
          </div>
          <div className="min-w-0">
            <span className="block text-[11px] font-semibold text-on-surface-variant">
              Validade e modelos
            </span>
            <p className="mt-0.5 text-[13px] text-on-surface break-words">
              {candidate.validity_raw}
              {candidate.validity_date ? ` (${candidate.validity_date})` : ""}
              {candidate.models.length > 0
                ? ` · ${candidate.models.length} ${
                    candidate.models.length === 1 ? "modelo" : "modelos"
                  }`
                : ""}
            </p>
          </div>
        </div>
      </div>

      {expanded && (
        <div className="space-y-4 border-t border-outline-variant bg-complementary-surface px-5 py-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Nome técnico
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {candidate.technical_name}
              </span>
            </div>

            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Classe de risco e validade
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                Classe {candidate.risk_class} • {candidate.validity_raw}
                {candidate.validity_date ? ` (${candidate.validity_date})` : ""}
              </span>
            </div>

            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Detentor e CNPJ
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {candidate.holder_name}
              </span>
              <span className="font-mono-tabular mt-0.5 block text-[12px] text-on-surface-variant">
                CNPJ: {formatCnpj(candidate.holder_cnpj)}
              </span>
            </div>

            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Origem e atualização da base
              </span>
              <span className="mt-0.5 block text-[13px] text-on-surface">
                Base aberta ANVISA
              </span>
              <span className="font-mono-tabular mt-0.5 block text-[12px] text-on-surface-variant">
                Atualização: {candidate.source_updated_at}
              </span>
            </div>
          </div>

          {candidate.manufacturers.length > 0 && (
            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Fabricantes e países
              </span>
              <ul className="mt-1.5 space-y-1 text-[13px] text-on-surface">
                {candidate.manufacturers.map((mfg, idx) => (
                  <li key={`${mfg.manufacturer_name || "mfg"}-${idx}`}>
                    {mfg.manufacturer_name || "Fabricante não informado"}
                    {mfg.manufacturer_country ? ` (${mfg.manufacturer_country})` : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {candidate.models.length > 0 && (
            <div className="rounded-md border border-outline-variant/80 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Modelos cadastrados
              </span>
              <p className="mt-1 text-[13px] text-on-surface">
                {candidate.models.join("; ")}
              </p>
            </div>
          )}

          {candidate.match_evidences.length > 0 && (
            <div className="space-y-1.5">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Evidências da correspondência textual
              </span>
              <div className="flex flex-wrap gap-1.5">
                {candidate.match_evidences.map((ev) => (
                  <span
                    key={ev}
                    className="rounded border border-outline-variant bg-surface-lowest px-2 py-0.5 text-[12px] text-on-surface-variant"
                  >
                    {formatEvidenceLabel(ev)}
                  </span>
                ))}
              </div>
            </div>
          )}

          {!candidate.official_url_verified && (
            <p className="text-[12px] text-on-surface-variant">
              Link direto de detalhe ainda não validado automaticamente; se necessário, utilize o{" "}
              <a
                href={candidate.official_portal_url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-secondary underline hover:text-primary"
              >
                portal oficial de consultas da Anvisa
              </a>{" "}
              com o número copiado.
            </p>
          )}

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
                value={candidate.registration_number}
                label="Copiar número"
                ariaLabel={`Copiar número expandido ${candidate.registration_number}`}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                role="group"
                aria-label="Tipo de regularização"
                className="inline-flex rounded border border-outline-variant bg-surface-lowest p-0.5"
              >
                {(
                  [
                    { value: "NUMBER_PROVIDED", label: "Número" },
                    { value: "REGISTERED", label: "Registro" },
                    { value: "NOTIFIED", label: "Notificação" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={saving}
                    onClick={() => setDecisionType(opt.value)}
                    className={`rounded-sm px-2.5 py-1 text-[12px] font-medium transition-colors ${
                      decisionType === opt.value
                        ? "bg-primary text-on-primary"
                        : "text-on-surface-variant hover:text-on-surface"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                disabled={saving}
                onClick={() => onSaveWithFraming(candidate, decisionType)}
                className="inline-flex items-center gap-1.5 rounded bg-primary px-4 py-1.5 text-[13px] font-semibold text-on-primary transition-colors hover:bg-primary-container disabled:opacity-50"
              >
                <Check className="h-4 w-4" />
                <span>
                  {saving
                    ? "Salvando..."
                    : isSelected
                      ? "Atualizar seleção"
                      : "Salvar seleção"}
                </span>
              </button>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
