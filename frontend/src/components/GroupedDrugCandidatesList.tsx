import { useState, type ReactNode } from "react";
import { AlertCircle, ChevronDown, ChevronUp } from "lucide-react";
import type { DrugCandidateExtraDetails } from "../api/types";

interface WithDrugExtraDetails {
  extra_details?: DrugCandidateExtraDetails | null;
}

interface GroupedDrugCandidatesListProps<T extends WithDrugExtraDetails> {
  candidates: T[];
  brandOrLab?: string | null;
  renderCandidate: (candidate: T, index: number) => ReactNode;
  footerAction?: ReactNode;
}

export function GroupedDrugCandidatesList<T extends WithDrugExtraDetails>({
  candidates,
  brandOrLab,
  renderCandidate,
  footerAction,
}: GroupedDrugCandidatesListProps<T>) {
  const [showPossibleMatches, setShowPossibleMatches] = useState(true);
  const [showOtherLabs, setShowOtherLabs] = useState(false);

  const cleanBrand = (brandOrLab || "").trim();
  const hasGroupMetadata = candidates.some(
    (c) =>
      c.extra_details?.commercial_group &&
      c.extra_details.commercial_group !== "UNGROUPED",
  );

  if (!cleanBrand || !hasGroupMetadata) {
    return (
      <div className="space-y-3">
        {candidates.map((cand, idx) => renderCandidate(cand, idx))}
        {footerAction}
      </div>
    );
  }

  const group1: T[] = [];
  const group2: T[] = [];
  const group3: T[] = [];

  for (const cand of candidates) {
    const grp = cand.extra_details?.commercial_group || "OTHER_LABS";
    if (grp === "MATCHED_LAB_OR_BRAND") {
      group1.push(cand);
    } else if (grp === "POSSIBLE_COMMERCIAL_MATCH") {
      group2.push(cand);
    } else {
      group3.push(cand);
    }
  }

  const noCommercialMatch = group1.length === 0 && group2.length === 0;
  const expandPossible = group1.length === 0 || showPossibleMatches;

  return (
    <div className="space-y-4">
      {noCommercialMatch && (
        <div
          data-testid="no-commercial-match-banner"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-warning/40 bg-warning-container/70 p-3.5 text-[12px] text-on-warning-container"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Candidatos encontrados na base local, mas sem correspondência comercial direta para{" "}
              <strong>{cleanBrand}</strong>. Confira os registros de outros laboratórios ou marcas disponíveis abaixo.
            </span>
          </div>
          {group3.length > 0 && !showOtherLabs && (
            <button
              type="button"
              onClick={() => setShowOtherLabs(true)}
              className="rounded bg-warning px-3 py-1.5 text-[12px] font-semibold text-on-warning hover:opacity-90"
            >
              Ver outros laboratórios ({group3.length})
            </button>
          )}
        </div>
      )}

      {group1.length > 0 && (
        <section
          aria-label="Laboratório ou marca correspondente"
          data-testid="drug-group-matched"
          className="space-y-2.5 border-l-4 border-primary pl-3"
        >
          <div className="flex items-center gap-2 px-0.5">
            <h3 className="text-[14px] font-semibold text-on-surface">
              Laboratório ou marca correspondente ({group1.length})
            </h3>
            <span className="rounded-full bg-selected-surface px-2 py-0.5 text-[11px] font-semibold text-on-primary-fixed">
              {group1.length}
            </span>
          </div>
          <div className="space-y-3">
            {group1.map((cand, idx) => renderCandidate(cand, idx))}
          </div>
        </section>
      )}

      {group2.length > 0 && (
        <section
          aria-label="Possíveis correspondências comerciais"
          data-testid="drug-group-possible"
          className="space-y-2.5 rounded-md border border-copy-border/70 bg-complementary-surface p-3.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[14px] font-semibold text-on-surface">
                Possíveis correspondências comerciais ({group2.length})
              </h3>
              <p className="text-[12px] text-on-surface-variant">
                Vínculos herdados não verificados ou apelidos comerciais compartilhados — confirme o detentor oficial.
              </p>
            </div>
            {group1.length > 0 && (
              <button
                type="button"
                aria-expanded={expandPossible}
                onClick={() => setShowPossibleMatches((prev) => !prev)}
                className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-semibold text-on-surface hover:bg-surface-low"
              >
                <span>
                  {expandPossible
                    ? `Ocultar (${group2.length})`
                    : `Exibir (${group2.length})`}
                </span>
                {expandPossible ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </button>
            )}
          </div>
          {expandPossible && (
            <div className="space-y-3 pt-1">
              {group2.map((cand, idx) => renderCandidate(cand, idx))}
            </div>
          )}
        </section>
      )}

      {group3.length > 0 && (
        <section
          aria-label="Outros laboratórios ou marcas"
          data-testid="drug-group-others"
          className="space-y-3 rounded-md border border-outline-variant bg-complementary-surface p-3.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[14px] font-semibold text-on-surface">
                Outros laboratórios ou marcas ({group3.length})
              </h3>
              <p className="text-[12px] text-on-surface-variant">
                Demais registros encontrados sem vínculo direto com &ldquo;{cleanBrand}&rdquo;.
              </p>
            </div>
            <button
              type="button"
              aria-expanded={showOtherLabs}
              onClick={() => setShowOtherLabs((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-semibold text-on-surface hover:bg-surface-low"
            >
              <span>
                {showOtherLabs
                  ? `Ocultar outros laboratórios (${group3.length})`
                  : `Exibir outros laboratórios ou marcas (${group3.length})`}
              </span>
              {showOtherLabs ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>
          </div>

          {showOtherLabs && (
            <div className="space-y-3 pt-1">
              {group3.map((cand, idx) => renderCandidate(cand, idx))}
              {footerAction}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
