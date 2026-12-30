import { useEffect } from "react";
import { AlertTriangle, Check, ExternalLink, Info, X } from "lucide-react";
import type { Candidate, PresentationMatchDetail } from "../api/types";
import {
  formatCnpj,
  formatConcentrationDisplay,
  formatPresentationStatusMessage,
  humanizeAmbiguityReason,
} from "../utils/sanitary";
import { CopyRegistrationButton } from "./CopyRegistrationButton";

interface CandidateDetailDrawerProps {
  candidate: Candidate | null;
  position: number;
  total: number;
  isSelected: boolean;
  selectedPresentationReg?: string | null;
  saving?: boolean;
  selectionDisabled?: boolean;
  onClose: () => void;
  onSelect: (
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) => void;
  onSelectAndAdvance: (
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) => void;
}

const PRES_STATUS_BADGE: Record<string, string> = {
  COMPATIBLE: "bg-success-container text-on-success-container",
  PARTIAL_MATCH: "bg-primary-soft text-on-primary-soft",
  INCOMPATIBLE: "bg-error-container text-on-error-container",
  AMBIGUOUS: "bg-warning-container text-on-warning-container",
  UNKNOWN: "bg-surface-container text-on-surface-variant",
};

export function CandidateDetailDrawer({
  candidate,
  position,
  total,
  isSelected,
  selectedPresentationReg = null,
  saving = false,
  selectionDisabled = false,
  onClose,
  onSelect,
  onSelectAndAdvance,
}: CandidateDetailDrawerProps) {
  useEffect(() => {
    if (!candidate) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [candidate, onClose]);

  if (!candidate) return null;

  const isMedication = candidate.candidate_domain === "MEDICATION" && Boolean(candidate.extra_details);
  const details = candidate.extra_details;
  const anvisaUrl = candidate.official_detail_url || candidate.official_portal_url;
  const presentations = details?.presentations || [];
  const models = candidate.models || [];
  const manufacturers = candidate.manufacturers || [];

  const statusDivergence = Boolean(details?.has_status_divergence);
  const statusText = details
    ? statusDivergence
      ? `Divergente na base (${details.registration_statuses_all.join(" / ")})`
      : details.registration_status_label || details.registration_status || candidate.validity_raw
    : candidate.validity_raw || "Não informado";

  const alerts: string[] = [];
  if (details?.has_status_divergence) {
    alerts.push(
      `Registro possui situações múltiplas na base local (${details.registration_statuses_all.join(" / ")}). Confira a situação vigente diretamente no portal da Anvisa.`,
    );
  }
  if (details?.data_divergences?.length) {
    alerts.push(...details.data_divergences);
  }
  if (details?.matched_presentation?.incompatible_attributes?.length) {
    for (const inc of details.matched_presentation.incompatible_attributes) {
      alerts.push(`${inc.attribute}: ${inc.reason}`);
    }
  }
  if (details?.commercial_is_ambiguous) {
    alerts.push(
      `Ambiguidade comercial: ${humanizeAmbiguityReason(details.commercial_ambiguity_reason)}`,
    );
  }

  return (
    <aside
      data-testid="candidate-detail-drawer"
      aria-label={`Detalhes de ${candidate.commercial_name}`}
      className="flex h-full w-full max-w-[440px] shrink-0 flex-col border-l border-outline-variant bg-surface-lowest shadow-xl"
    >
      <header className="shrink-0 bg-nav px-4 py-3.5 text-on-nav">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-[11px]">
              <span className="rounded-sm bg-primary px-1.5 py-0.5 font-semibold text-on-primary">
                Em inspeção
              </span>
              <span className="font-mono-tabular text-white/85">
                Reg. Base {candidate.registration_number}
              </span>
            </div>
            <h2 className="text-[15px] leading-snug font-bold text-on-nav break-words">
              {candidate.commercial_name}
              {candidate.risk_class ? ` · ${candidate.risk_class}` : ""}
            </h2>
            <p className="text-[11.5px] text-white/80">
              Candidato {position} de {total} ·{" "}
              {isSelected ? (
                <strong className="text-success-container">Selecionado</strong>
              ) : (
                "Não selecionado"
              )}
            </p>
          </div>

          <button
            type="button"
            aria-label="Fechar painel de detalhes"
            onClick={onClose}
            className="rounded p-1 text-white/80 hover:bg-white/15 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </header>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-[12.5px]">
        {alerts.length > 0 && (
          <section className="space-y-1.5 rounded-md border border-warning/50 bg-warning-container/80 p-3 text-on-warning-container">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>Alerta regulatório / técnico</span>
            </div>
            <ul className="space-y-1 text-[12px]">
              {Array.from(new Set(alerts)).map((alert, idx) => (
                <li key={idx}>{alert}</li>
              ))}
            </ul>
          </section>
        )}

        <section className="space-y-2">
          <h3 className="text-[11px] font-bold tracking-wide text-outline uppercase">
            Dados regulatórios
          </h3>
          <div className="divide-y divide-outline-variant/60 rounded-md border border-outline-variant bg-complementary-surface px-3">
            <div className="flex items-center justify-between gap-2 py-2">
              <span className="text-on-surface-variant">Registro Base</span>
              <span className="inline-flex items-center gap-1.5 font-mono-tabular font-semibold text-on-surface">
                {candidate.registration_number}
                <CopyRegistrationButton
                  value={candidate.registration_number}
                  label=""
                  compact
                  ariaLabel={`Copiar número ${candidate.registration_number}`}
                />
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 py-2">
              <span className="text-on-surface-variant">Situação / Validade</span>
              <span className="text-right font-medium text-on-surface">
                {statusText}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 py-2">
              <span className="text-on-surface-variant">Processo</span>
              <span className="font-mono-tabular text-right text-on-surface">
                {candidate.process_number || "Não informado na base"}
              </span>
            </div>
            {candidate.publication_date && (
              <div className="flex items-center justify-between gap-2 py-2">
                <span className="text-on-surface-variant">Publicação</span>
                <span className="font-mono-tabular text-on-surface">
                  {candidate.publication_date}
                </span>
              </div>
            )}
          </div>
        </section>

        <section className="space-y-2">
          <h3 className="text-[11px] font-bold tracking-wide text-outline uppercase">
            Detentor do registro
          </h3>
          <div className="rounded-md border border-outline-variant bg-complementary-surface p-3 space-y-0.5">
            <p className="font-semibold text-on-surface break-words">
              {candidate.holder_name || "Não informado"}
            </p>
            <p className="font-mono-tabular text-[11.5px] text-on-surface-variant">
              {candidate.holder_cnpj
                ? `CNPJ ${formatCnpj(candidate.holder_cnpj)}`
                : "CNPJ não informado"}
            </p>
          </div>
        </section>

        {!isMedication && (
          <section className="space-y-2">
            <h3 className="text-[11px] font-bold tracking-wide text-outline uppercase">
              Fabricante(s)
            </h3>
            {manufacturers.length > 0 ? (
              <ul className="space-y-1.5 rounded-md border border-outline-variant bg-complementary-surface p-3">
                {manufacturers.map((m, idx) => (
                  <li key={idx} className="text-[12px] text-on-surface">
                    {m.manufacturer_name || "Não informado"}
                    {m.manufacturer_country ? ` (${m.manufacturer_country})` : ""}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="rounded-md border border-outline-variant bg-complementary-surface p-3 text-[12px] text-on-surface-variant">
                Fabricante não informado na base local.
              </p>
            )}
          </section>
        )}

        {isMedication && details ? (
          <section className="space-y-2">
            <h3 className="text-[11px] font-bold tracking-wide text-outline uppercase">
              Apresentações farmacêuticas ({presentations.length})
            </h3>
            <p className="flex items-start gap-1.5 text-[11.5px] text-on-surface-variant">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
              <span>{formatPresentationStatusMessage(details)}</span>
            </p>
            {presentations.length > 0 && (
              <div className="space-y-2">
                {presentations.map((pres, idx) => {
                  const presReg = pres.presentation_registration_number;
                  const isThisPresSelected =
                    isSelected &&
                    Boolean(presReg) &&
                    selectedPresentationReg === presReg;
                  const concCompat = pres.compatible_attributes?.find((a) =>
                    a.attribute.toLowerCase().includes("concentra"),
                  );
                  const concNote = concCompat
                    ? formatConcentrationDisplay(
                        concCompat.candidate_value,
                        concCompat.query_value,
                      )
                    : null;
                  return (
                    <div
                      key={pres.presentation_id || presReg || idx}
                      className={`rounded-md border p-3 space-y-1.5 ${
                        isThisPresSelected
                          ? "border-primary bg-selected-surface"
                          : pres.compatibility_status === "INCOMPATIBLE"
                            ? "border-error/40 bg-error-container/25"
                            : "border-outline-variant bg-surface-lowest"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 font-mono-tabular text-[11.5px] font-semibold text-on-surface">
                          {presReg || "Sem nº 13 dígitos"}
                          {presReg && <CopyRegistrationButton value={presReg} />}
                        </span>
                        <span
                          className={`rounded-sm px-1.5 py-0.5 text-[10.5px] font-semibold ${
                            PRES_STATUS_BADGE[pres.compatibility_status] ||
                            "bg-surface-container text-on-surface-variant"
                          }`}
                        >
                          {pres.compatibility_label}
                        </span>
                      </div>
                      <p className="text-[12px] text-on-surface break-words">
                        {pres.original_description}
                      </p>
                      {concNote && concNote.includes("equivalente a") && (
                        <p className="text-[11px] font-medium text-success">
                          {concNote}
                        </p>
                      )}
                      {pres.incompatible_attributes?.length > 0 && (
                        <ul className="space-y-0.5 text-[11px] text-error">
                          {pres.incompatible_attributes.map((inc, i) => (
                            <li key={i}>
                              {inc.attribute}: {inc.reason}
                            </li>
                          ))}
                        </ul>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-on-surface-variant">
                        <span>
                          {pres.absent_from_latest_source
                            ? "Ausente na extração CMED mais recente"
                            : pres.commercialization_status || "Status CMED não informado"}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={saving || selectionDisabled}
                            onClick={() => onSelect(candidate, pres)}
                            className={`rounded px-2 py-1 text-[11px] font-semibold disabled:opacity-40 ${
                              isThisPresSelected
                                ? "bg-primary text-on-primary"
                                : "border border-primary bg-surface-lowest text-primary hover:bg-primary hover:text-on-primary"
                            }`}
                          >
                            {isThisPresSelected ? "Selecionada" : "Selecionar apres."}
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        ) : (
          <section className="space-y-2">
            <h3 className="text-[11px] font-bold tracking-wide text-outline uppercase">
              Modelos vinculados ({models.length})
            </h3>
            {models.length > 0 ? (
              <div className="space-y-1.5 rounded-md border border-outline-variant bg-complementary-surface p-3">
                <p className="text-[11px] text-on-surface-variant">
                  A base local pode não conter todos os modelos publicados pela Anvisa.
                </p>
                {models.slice(0, 30).map((mod, idx) => (
                  <div
                    key={`${mod}-${idx}`}
                    className="flex items-center justify-between gap-2 text-[12px] text-on-surface"
                  >
                    <span className="font-mono-tabular break-words">{mod}</span>
                    <CopyRegistrationButton value={mod} label="Copiar modelo" />
                  </div>
                ))}
                {models.length > 30 && (
                  <p className="text-[11px] text-outline">
                    +{models.length - 30} modelos disponíveis na consulta oficial da Anvisa.
                  </p>
                )}
              </div>
            ) : (
              <p className="rounded-md border border-outline-variant bg-complementary-surface p-3 text-[12px] text-on-surface-variant">
                Modelos não disponíveis na base local. Confira diretamente no portal oficial da Anvisa.
              </p>
            )}
          </section>
        )}
      </div>

      <footer className="shrink-0 space-y-2 border-t border-outline-variant bg-surface-lowest p-3.5">
        <div className="grid grid-cols-2 gap-2">
          <a
            href={anvisaUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center justify-center gap-1.5 rounded border border-outline-variant bg-surface-lowest px-3 py-2 text-[12px] font-semibold text-on-surface hover:bg-surface-low hover:text-primary"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            <span>Consultar na Anvisa</span>
          </a>
          <button
            type="button"
            disabled={saving || selectionDisabled}
            onClick={() => onSelect(candidate)}
            className="inline-flex items-center justify-center gap-1.5 rounded border border-primary bg-surface-lowest px-3 py-2 text-[12px] font-semibold text-primary hover:bg-primary-soft disabled:opacity-40"
          >
            <span>{isSelected ? "Selecionado" : "Selecionar registro"}</span>
          </button>
        </div>
        <button
          type="button"
          disabled={saving || selectionDisabled}
          onClick={() => onSelectAndAdvance(candidate)}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded bg-primary px-4 py-2 text-[12.5px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-40"
        >
          <Check className="h-4 w-4" />
          <span>Selecionar e avançar</span>
        </button>
      </footer>
    </aside>
  );
}
