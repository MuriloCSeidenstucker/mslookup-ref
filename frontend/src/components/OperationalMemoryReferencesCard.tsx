import { useState } from "react";
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  History,
  Info,
} from "lucide-react";
import type {
  ConferenceItemOperationalReference,
  ConferenceItemOperationalReferencesResponse,
} from "../api/types";
import {
  ASSOCIATION_ORIGIN_LABELS,
  COMPATIBILITY_STATUS_LABELS,
  formatOperationalTraitNote,
  MEMORY_CLASSIFICATION_LABELS,
  MISSING_CRITICAL_ATTR_LABELS,
  OFFICIAL_PRESENCE_LABELS,
  officialPresenceBadgeClass,
  REVIEW_STATUS_LABELS,
  reviewStatusBadgeClass,
} from "../utils/operationalMemory";

interface OperationalMemoryReferencesCardProps {
  data: ConferenceItemOperationalReferencesResponse | null;
  loading: boolean;
  onUseReference: (reference: ConferenceItemOperationalReference) => void;
}

type BucketKey =
  | "recommended"
  | "unreviewed"
  | "conflicting"
  | "absent"
  | "pending_revaluation"
  | "insufficient";

function formatMissingAttrLabel(attr: string): string {
  if (MISSING_CRITICAL_ATTR_LABELS[attr]) {
    return MISSING_CRITICAL_ATTR_LABELS[attr];
  }
  if (attr.startsWith("spec[") && attr.endsWith("]")) {
    const unit = attr.slice(5, -1);
    return unit === "_dim" ? "Dimensões" : `Medida (${unit})`;
  }
  return attr;
}

function ReferenceRow({
  reference,
  blockedByBrandDivergence,
  onUseReference,
}: {
  reference: ConferenceItemOperationalReference;
  blockedByBrandDivergence: boolean;
  onUseReference: (ref: ConferenceItemOperationalReference) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  const retrievalReason =
    reference.retrieval_reason ||
    MEMORY_CLASSIFICATION_LABELS[reference.classification] ||
    reference.classification;
  const formattedMatches = reference.technical_matches.map(
    formatOperationalTraitNote,
  );
  const formattedConflicts = reference.technical_conflicts.map(
    formatOperationalTraitNote,
  );
  const formattedUnrequested = (
    reference.unrequested_historical_attributes || []
  ).map(formatOperationalTraitNote);
  const missingCriticalLabels = (
    reference.missing_critical_attributes || []
  ).map(formatMissingAttrLabel);

  const compatStatus =
    reference.technical_compatibility_status ||
    (reference.technical_conflicts.length > 0
      ? "INCOMPATIBLE"
      : missingCriticalLabels.length > 0
        ? "INSUFFICIENT_INFO"
        : "COMPATIBLE");

  const hasBrandMismatch =
    blockedByBrandDivergence || reference.brand_compatible === false;
  const canOpenForManualReview =
    !reference.can_direct_reuse &&
    !blockedByBrandDivergence &&
    reference.review_status === "UNREVIEWED_REFERENCE" &&
    compatStatus === "COMPATIBLE" &&
    reference.brand_compatible !== false &&
    reference.current_official_presence !== "ABSENT" &&
    !reference.has_product_reg_conflict;

  const compatBadgeCls =
    compatStatus === "INCOMPATIBLE"
      ? "border-error/30 bg-error-container text-on-error-container"
      : compatStatus === "INSUFFICIENT_INFO"
        ? "border-warning/30 bg-warning-container text-on-warning-container"
        : "border-success/30 bg-success-container text-on-success-container";

  return (
    <div className="rounded-lg border border-memory-border bg-surface-lowest p-3.5 text-[13px]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono-tabular rounded border border-memory-border bg-memory-surface px-2 py-0.5 text-sm font-semibold text-memory-accent">
              {reference.registration_number}
            </span>
            <span
              className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium ${reviewStatusBadgeClass(
                reference.review_status,
              )}`}
            >
              {REVIEW_STATUS_LABELS[reference.review_status] ||
                reference.review_status}
            </span>
            <span
              className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium ${compatBadgeCls}`}
            >
              {COMPATIBILITY_STATUS_LABELS[compatStatus] || compatStatus}
            </span>
            {hasBrandMismatch && (
              <span className="inline-flex items-center rounded border border-warning/30 bg-warning-container px-1.5 py-0.5 text-[11px] font-medium text-on-warning-container">
                Divergência comercial
              </span>
            )}
            <span
              className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium ${officialPresenceBadgeClass(
                reference.current_official_presence,
              )}`}
            >
              {OFFICIAL_PRESENCE_LABELS[reference.current_official_presence] ||
                reference.current_official_presence}
            </span>
            <span className="rounded border border-outline-variant bg-complementary-surface px-1.5 py-0.5 text-[11px] text-on-surface-variant">
              {ASSOCIATION_ORIGIN_LABELS[reference.origin] || reference.origin}
            </span>
            {reference.is_same_conference && (
              <span className="rounded border border-memory-border bg-memory-soft px-1.5 py-0.5 text-[11px] font-medium text-memory-accent">
                Mesma conferência (Item {reference.source_item_number || "—"})
              </span>
            )}
          </div>

          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant">
              Produto conferido anteriormente
            </span>
            <p className="mt-0.5 text-[12.5px] font-medium text-on-surface break-words">
              {reference.source_description}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-on-surface-variant">
            <span>
              Marca:{" "}
              <strong className="font-semibold text-on-surface">
                {reference.source_brand || "Não informada"}
              </strong>
            </span>
            <span>
              Origem:{" "}
              <strong className="font-medium text-on-surface">
                {reference.source_conference_name ||
                  (reference.source_conference_id
                    ? `Conf. ${reference.source_conference_id.slice(0, 8)}`
                    : "Catálogo")}
                {reference.source_item_number
                  ? ` · Item ${reference.source_item_number}`
                  : ""}
              </strong>
            </span>
            {reference.current_base_source_updated_at && (
              <span>Base local: {reference.current_base_source_updated_at}</span>
            )}
          </div>

          <p className="text-[11.5px] text-on-surface-variant">
            <strong className="font-semibold text-memory-accent">
              Motivo da recuperação:
            </strong>{" "}
            {retrievalReason}
          </p>

          {formattedMatches.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
              <span className="text-[11px] font-semibold text-on-surface-variant">
                Atributos compatíveis:
              </span>
              {formattedMatches.map((itemText) => (
                <span
                  key={itemText}
                  className="rounded border border-memory-border bg-memory-surface px-1.5 py-0.5 text-[11px] text-on-surface"
                >
                  {itemText}
                </span>
              ))}
            </div>
          )}

          {missingCriticalLabels.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
              <span className="text-[11px] font-semibold text-on-warning-container">
                Informação insuficiente no histórico para:
              </span>
              {missingCriticalLabels.map((attrText) => (
                <span
                  key={attrText}
                  className="rounded border border-warning/30 bg-warning-container/60 px-1.5 py-0.5 text-[11px] text-on-warning-container"
                >
                  {attrText}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-md border border-outline-variant bg-complementary-surface px-2.5 py-1 text-[11.5px] font-semibold text-on-surface-variant hover:bg-surface-container"
          >
            <span>{expanded ? "Ocultar detalhes" : "Detalhes"}</span>
            {expanded ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>

          {reference.can_direct_reuse ? (
            <button
              type="button"
              title="Abrir fluxo de decisão com este número preenchido para confirmação explícita"
              onClick={() => onUseReference(reference)}
              className="inline-flex items-center gap-1 rounded-md border border-primary/40 bg-primary px-2.5 py-1 text-[12px] font-semibold text-on-primary hover:bg-primary-container"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Revisar e aplicar</span>
            </button>
          ) : canOpenForManualReview ? (
            <button
              type="button"
              title="Referência histórica não revisada — abrir no fluxo manual para conferência no portal oficial"
              onClick={() => onUseReference(reference)}
              className="inline-flex items-center gap-1 rounded-md border border-memory-border bg-memory-soft px-2.5 py-1 text-[12px] font-semibold text-memory-accent hover:bg-memory-surface"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Abrir para revisão manual</span>
            </button>
          ) : (
            <button
              type="button"
              disabled
              title={
                reference.reuse_block_reason ||
                "Referência bloqueada para reutilização direta"
              }
              className="inline-flex cursor-not-allowed items-center gap-1 rounded-md border border-outline-variant bg-surface-high px-2.5 py-1 text-[12px] font-semibold text-on-surface-variant"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Bloqueada para reuso</span>
            </button>
          )}
        </div>
      </div>

      {reference.reuse_block_reason && (
        <p className="mt-2 flex items-start gap-1.5 rounded border border-warning/30 bg-warning-container/60 px-2.5 py-1.5 text-[12px] text-on-warning-container">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{reference.reuse_block_reason}</span>
        </p>
      )}

      {formattedConflicts.length > 0 && !reference.reuse_block_reason && (
        <p className="mt-2 flex items-start gap-1.5 rounded border border-error/30 bg-error-container/60 px-2.5 py-1.5 text-[12px] text-on-error-container">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>Divergência técnica: {formattedConflicts.join(" · ")}</span>
        </p>
      )}

      {reference.missing_technical_attributes_warning &&
        !reference.reuse_block_reason && (
          <p className="mt-1.5 flex items-start gap-1.5 rounded border border-outline-variant bg-complementary-surface px-2.5 py-1.5 text-[12px] text-on-surface-variant">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-outline" />
            <span>{reference.missing_technical_attributes_warning}</span>
          </p>
        )}

      {expanded && (
        <div className="mt-2.5 space-y-1.5 border-t border-memory-border pt-2.5 text-[12px] text-on-surface-variant">
          {reference.current_commercial_name && (
            <p>
              <strong className="text-on-surface">Produto na base atual:</strong>{" "}
              {reference.current_commercial_name}
              {reference.current_holder_name
                ? ` (${reference.current_holder_name})`
                : ""}
            </p>
          )}
          <p>
            <strong className="text-on-surface">Snapshot histórico:</strong>{" "}
            {OFFICIAL_PRESENCE_LABELS[reference.historical_official_presence] ||
              reference.historical_official_presence}
            {reference.historical_official_base
              ? ` · ${reference.historical_official_base}`
              : ""}
            {reference.historical_base_source_updated_at
              ? ` · Base: ${reference.historical_base_source_updated_at}`
              : ""}
          </p>
          {formattedUnrequested.length > 0 && (
            <p>
              <strong className="text-on-surface">
                Atributos adicionais do histórico (não solicitados no edital):
              </strong>{" "}
              {formattedUnrequested.join(" · ")}
            </p>
          )}
          {formattedConflicts.length > 0 && (
            <p className="text-on-error-container">
              <strong>Divergência técnica detalhada:</strong>{" "}
              {formattedConflicts.join(" · ")}
            </p>
          )}
          {reference.evidence && (
            <p>
              <strong className="text-on-surface">Evidência:</strong>{" "}
              {reference.evidence}
            </p>
          )}
          {reference.confirmed_by && (
            <p>
              <strong className="text-on-surface">Confirmado por:</strong>{" "}
              {reference.confirmed_by}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function OperationalMemoryReferencesCard({
  data,
  loading,
  onUseReference,
}: OperationalMemoryReferencesCardProps) {
  const [selectedBucket, setSelectedBucket] = useState<BucketKey>("recommended");
  const [expandedWhenEmpty, setExpandedWhenEmpty] = useState(false);

  if (loading) {
    return (
      <section className="rounded-lg border border-memory-border bg-memory-surface px-4 py-3 text-[13px] text-on-surface-variant">
        Consultando referências anteriores na memória operacional...
      </section>
    );
  }

  if (!data) return null;

  if (!data.tables_available) {
    return (
      <section className="rounded-lg border border-outline-variant bg-complementary-surface px-4 py-2.5 text-[12.5px] text-on-surface-variant">
        <div className="flex items-center gap-2">
          <Archive className="h-4 w-4 shrink-0 text-outline" />
          <span>
            {data.message ||
              "Memória operacional não aplicada a este banco. A conferência sanitária segue normalmente."}
          </span>
        </div>
      </section>
    );
  }

  if (data.total_references === 0 && !data.blocked_by_brand_divergence) {
    return (
      <section
        aria-label="Memória operacional do produto"
        className="rounded-lg border border-memory-border bg-memory-surface px-4 py-2.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 shrink-0 text-memory-accent" />
            <h3 className="text-[13px] font-semibold text-on-surface">
              Memória operacional (0)
            </h3>
            <span className="text-[12px] text-on-surface-variant">
              Nenhuma referência histórica independente encontrada para este item.
            </span>
          </div>
          <button
            type="button"
            aria-expanded={expandedWhenEmpty}
            onClick={() => setExpandedWhenEmpty((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded border border-memory-border bg-surface-lowest px-2 py-0.5 text-[11px] font-semibold text-memory-accent hover:bg-memory-soft"
          >
            <span>{expandedWhenEmpty ? "Ocultar" : "Detalhes"}</span>
            {expandedWhenEmpty ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        </div>
        {expandedWhenEmpty && (
          <p className="mt-2 border-t border-memory-border pt-2 text-[12px] text-on-surface-variant">
            Nenhuma referência histórica independente encontrada para este produto
            {data.excluded_self_references_count > 0
              ? " (decisão atual do próprio item omitida)."
              : ". Decisões confirmadas neste ou em outros processos passam a compor o catálogo histórico."}
          </p>
        )}
      </section>
    );
  }

  const buckets: {
    key: BucketKey;
    label: string;
    items: ConferenceItemOperationalReference[];
  }[] = [
    {
      key: "recommended",
      label: "Revisadas elegíveis",
      items: data.recommended_references,
    },
    {
      key: "unreviewed",
      label: "Não revisadas",
      items: data.unreviewed_references,
    },
    {
      key: "conflicting",
      label: "Conflitantes",
      items: data.conflicting_references,
    },
    {
      key: "absent",
      label: "Ausentes da base",
      items: data.absent_from_official_references,
    },
    {
      key: "pending_revaluation",
      label: "Necessitam reavaliação",
      items: data.pending_revaluation_references,
    },
    {
      key: "insufficient",
      label: "Divergência / insuficientes",
      items: data.insufficient_or_incompatible_references,
    },
  ];

  const nonEmptyBuckets = buckets.filter((b) => b.items.length > 0);
  const effectiveBucket =
    buckets.find((b) => b.key === selectedBucket && b.items.length > 0) ||
    nonEmptyBuckets[0] ||
    buckets[0];

  return (
    <section
      aria-label="Memória operacional do produto"
      className="space-y-3 rounded-lg border border-memory-border bg-memory-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-memory-accent" />
          <h3 className="text-[14px] font-semibold text-on-surface">
            Memória operacional ({data.total_references})
          </h3>
          <span className="rounded border border-memory-border bg-memory-soft px-1.5 py-0.5 text-[10.5px] font-semibold text-memory-accent">
            Referência histórica
          </span>
        </div>
        <span className="text-[11.5px] text-on-surface-variant">
          Não substitui consulta oficial; aplicação exige confirmação explícita.
        </span>
      </div>

      {data.blocked_by_brand_divergence && (
        <div className="flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-container/60 px-3 py-2 text-[12px] text-on-warning-container">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Divergência comercial não resolvida (UNRESOLVED) neste item. Resolva a divergência antes de reutilizar ou consolidar referências.
          </span>
        </div>
      )}

      {data.total_references === 0 ? (
        <p className="text-[12.5px] text-on-surface-variant">
          Nenhuma referência histórica independente encontrada para este produto
          {data.excluded_self_references_count > 0
            ? " (decisão atual do próprio item omitida)."
            : "."}
        </p>
      ) : (
        <>
          <div className="flex flex-wrap gap-1.5">
            {nonEmptyBuckets.map((bucket) => (
              <button
                key={bucket.key}
                type="button"
                onClick={() => setSelectedBucket(bucket.key)}
                className={`rounded-md border px-2.5 py-1 text-[12px] font-semibold transition-colors ${
                  effectiveBucket.key === bucket.key
                    ? "border-memory-accent bg-memory-soft text-memory-accent"
                    : "border-memory-border bg-surface-lowest text-on-surface-variant hover:bg-memory-soft/50"
                }`}
              >
                {bucket.label} ({bucket.items.length})
              </button>
            ))}
          </div>

          <div className="space-y-2">
            {effectiveBucket.items.map((refItem) => (
              <ReferenceRow
                key={refItem.association_id}
                reference={refItem}
                blockedByBrandDivergence={data.blocked_by_brand_divergence}
                onUseReference={onUseReference}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}
