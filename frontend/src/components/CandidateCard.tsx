import { useState } from "react";
import { Check, ChevronDown, ChevronUp, Copy, ExternalLink } from "lucide-react";
import type { Candidate } from "../api/types";
import { formatCnpj, formatEvidenceLabel } from "../utils/sanitary";

interface CandidateCardProps {
  candidate: Candidate;
  isSelected: boolean;
  saving?: boolean;
  defaultDecisionType?: "REGISTERED" | "NOTIFIED";
  onSelectAndAdvance: (
    candidate: Candidate,
    decisionType: "REGISTERED" | "NOTIFIED",
  ) => void;
}

export function CandidateCard({
  candidate,
  isSelected,
  saving = false,
  defaultDecisionType = "REGISTERED",
  onSelectAndAdvance,
}: CandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);
  const [decisionType, setDecisionType] = useState<"REGISTERED" | "NOTIFIED">(
    defaultDecisionType,
  );

  const primaryEntityLabel = candidate.holder_name
    ? `Detentor: ${candidate.holder_name}`
    : candidate.manufacturers[0]?.manufacturer_name
      ? `Fabricante: ${candidate.manufacturers[0].manufacturer_name}`
      : null;

  async function handleCopyNumber() {
    try {
      await navigator.clipboard.writeText(candidate.registration_number);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  }

  const anvisaUrl = candidate.official_detail_url || candidate.official_portal_url;

  return (
    <article
      data-testid={`candidate-card-${candidate.registration_number}`}
      className={`overflow-hidden rounded-xl border transition-all ${
        isSelected
          ? "border-primary bg-surface-lowest shadow-xs ring-1 ring-primary/20"
          : "border-outline-variant bg-surface-lowest shadow-xs hover:border-outline"
      }`}
    >
      <div className="flex items-start justify-between gap-3 p-5">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <span
            aria-hidden="true"
            className={`mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border transition-colors ${
              isSelected
                ? "border-primary bg-primary text-white"
                : "border-outline-variant bg-surface-low text-transparent"
            }`}
          >
            <Check className="h-2.5 w-2.5" />
          </span>

          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-[15px] leading-snug font-semibold text-on-surface">
                {candidate.commercial_name}
              </h3>
              {isSelected && (
                <span className="rounded bg-tertiary-fixed px-2 py-0.5 text-[11px] font-semibold text-tertiary">
                  Selecionado
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[13px] text-on-surface-variant">
              <span>
                Reg. Anvisa:{" "}
                <strong className="font-mono-tabular font-semibold text-on-surface">
                  {candidate.registration_number}
                </strong>
              </span>
              {primaryEntityLabel && (
                <>
                  <span className="text-outline-variant">•</span>
                  <span className="break-words">{primaryEntityLabel}</span>
                </>
              )}
            </div>
          </div>
        </div>

        <button
          type="button"
          aria-expanded={expanded}
          aria-label={
            expanded
              ? `Recolher detalhes de ${candidate.commercial_name}`
              : `Expandir detalhes de ${candidate.commercial_name}`
          }
          onClick={() => setExpanded((prev) => !prev)}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-outline-variant/60 px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
        >
          <span>{expanded ? "Recolher" : "Detalhes"}</span>
          {expanded ? (
            <ChevronUp className="h-4 w-4" />
          ) : (
            <ChevronDown className="h-4 w-4" />
          )}
        </button>
      </div>

      {expanded && (
        <div className="space-y-4 border-t border-outline-variant bg-surface-low px-5 py-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Nome técnico
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                {candidate.technical_name}
              </span>
            </div>

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Classe de risco e validade
              </span>
              <span className="mt-0.5 block text-[13px] font-medium text-on-surface">
                Classe {candidate.risk_class} • {candidate.validity_raw}
                {candidate.validity_date ? ` (${candidate.validity_date})` : ""}
              </span>
            </div>

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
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

            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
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
            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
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
            <div className="rounded-lg border border-outline-variant/60 bg-surface-lowest p-3">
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
                className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-medium text-secondary transition-colors hover:bg-surface-container hover:text-primary"
              >
                <span>Consultar na Anvisa</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>

              <button
                type="button"
                onClick={handleCopyNumber}
                className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-tertiary" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copied ? "Número copiado" : "Copiar número"}</span>
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                role="group"
                aria-label="Tipo de regularização"
                className="inline-flex rounded-lg border border-outline-variant bg-surface-lowest p-0.5"
              >
                {(
                  [
                    { value: "REGISTERED", label: "Registro" },
                    { value: "NOTIFIED", label: "Notificação" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={saving}
                    onClick={() => setDecisionType(opt.value)}
                    className={`rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors ${
                      decisionType === opt.value
                        ? "bg-primary text-white"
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
                onClick={() => onSelectAndAdvance(candidate, decisionType)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-1.5 text-[13px] font-semibold text-white transition-colors hover:bg-primary-container disabled:opacity-50"
              >
                <Check className="h-4 w-4" />
                <span>{saving ? "Salvando..." : "Selecionar e avançar"}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
