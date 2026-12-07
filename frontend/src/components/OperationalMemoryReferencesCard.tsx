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

function ReferenceRow({
  reference,
  onUseReference,
}: {
  reference: ConferenceItemOperationalReference;
  onUseReference: (ref: ConferenceItemOperationalReference) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-lg border border-outline-variant bg-surface-lowest p-3.5 text-[13px]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-sm font-semibold text-on-surface">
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
              className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium ${officialPresenceBadgeClass(
                reference.current_official_presence,
              )}`}
            >
              {OFFICIAL_PRESENCE_LABELS[reference.current_official_presence] ||
                reference.current_official_presence}
            </span>
            <span className="rounded border border-outline-variant bg-surface-low px-1.5 py-0.5 text-[11px] text-on-surface-variant">
              {ASSOCIATION_ORIGIN_LABELS[reference.origin] || reference.origin}
            </span>
            {reference.is_same_conference && (
              <span className="rounded border border-primary/30 bg-primary-container/25 px-1.5 py-0.5 text-[11px] font-medium text-primary">
                Mesma conferência (Item {reference.source_item_number || "—"})
              </span>
            )}
          </div>

          <p className="line-clamp-2 text-[12.5px] text-on-surface">
            {reference.source_description}
          </p>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-on-surface-variant">
            <span>
              Marca:{" "}
              <strong className="font-medium text-on-surface">
                {reference.source_brand || "—"}
              </strong>
            </span>
            <span>
              Origem:{" "}
              {reference.source_conference_name ||
                (reference.source_conference_id
                  ? `Conf. ${reference.source_conference_id.slice(0, 8)}`
                  : "Catálogo")}
              {reference.source_item_number
                ? ` · Item ${reference.source_item_number}`
                : ""}
            </span>
            {reference.current_base_source_updated_at && (
              <span>Base local: {reference.current_base_source_updated_at}</span>
            )}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-md border border-outline-variant bg-surface-low px-2 py-1 text-[11.5px] font-medium text-on-surface-variant hover:bg-surface-container"
          >
            <span>Detalhes</span>
            {expanded ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>

          <button
            type="button"
            disabled={!reference.can_direct_reuse}
            title={
              reference.reuse_block_reason ||
              "Abrir fluxo de decisão com este número preenchido para confirmação explícita"
            }
            onClick={() => onUseReference(reference)}
            className="inline-flex items-center gap-1 rounded-md border border-primary/40 bg-primary px-2.5 py-1 text-[12px] font-medium text-white hover:bg-primary-container disabled:cursor-not-allowed disabled:border-outline-variant disabled:bg-surface-high disabled:text-on-surface-variant"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>Revisar e aplicar</span>
          </button>
        </div>
      </div>

      {reference.reuse_block_reason && (
        <p className="mt-2 flex items-start gap-1.5 rounded bg-warning-container/40 px-2.5 py-1.5 text-[12px] text-on-warning-container">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{reference.reuse_block_reason}</span>
        </p>
      )}

      {reference.missing_technical_attributes_warning && (
        <p className="mt-1.5 flex items-start gap-1.5 rounded bg-surface-low px-2.5 py-1.5 text-[12px] text-on-surface-variant">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-outline" />
          <span>{reference.missing_technical_attributes_warning}</span>
        </p>
      )}

      {expanded && (
        <div className="mt-2.5 space-y-1.5 border-t border-outline-variant/60 pt-2.5 text-[12px] text-on-surface-variant">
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
          {reference.technical_matches.length > 0 && (
            <p>
              <strong className="text-on-surface">Traços compatíveis:</strong>{" "}
              {reference.technical_matches.join(", ")}
            </p>
          )}
          {reference.technical_conflicts.length > 0 && (
            <p className="text-on-error-container">
              <strong>Conflitos técnicos:</strong>{" "}
              {reference.technical_conflicts.join(", ")}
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

  if (loading) {
    return (
      <section className="rounded-xl border border-outline-variant bg-surface-lowest p-4 text-[13px] text-on-surface-variant shadow-xs">
        Consultando referências anteriores na memória operacional...
      </section>
    );
  }

  if (!data) return null;

  if (!data.tables_available) {
    return (
      <section className="rounded-xl border border-outline-variant bg-surface-low px-4 py-3 text-[12.5px] text-on-surface-variant">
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

  const buckets: {
    key: BucketKey;
    label: string;
    items: ConferenceItemOperationalReference[];
  }[] = [
    {
      key: "recommended",
      label: "Prioritárias",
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
      label: "Reavaliar",
      items: data.pending_revaluation_references,
    },
    {
      key: "insufficient",
      label: "Incompatíveis / insuf.",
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
      className="space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-primary" />
          <h3 className="text-[14px] font-semibold text-on-surface">
            Memória operacional ({data.total_references})
          </h3>
        </div>
        <span className="text-[11.5px] text-on-surface-variant">
          Sugestões históricas independentes dos candidatos da busca; aplicação exige confirmação explícita.
        </span>
      </div>

      {data.blocked_by_brand_divergence && (
        <div className="flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-container/40 px-3 py-2 text-[12px] text-on-warning-container">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Este item possui divergência comercial não resolvida (UNRESOLVED). Resolva a divergência antes de reutilizar ou consolidar referências.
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
                className={`rounded-md border px-2.5 py-1 text-[12px] font-medium transition-colors ${
                  effectiveBucket.key === bucket.key
                    ? "border-primary bg-primary-container/25 text-primary"
                    : "border-outline-variant bg-surface-low text-on-surface-variant hover:bg-surface-container"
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
                onUseReference={onUseReference}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}
