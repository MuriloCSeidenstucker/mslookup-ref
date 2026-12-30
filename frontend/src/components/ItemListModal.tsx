import { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import { listConferenceItems } from "../api/conferences";
import type { ConferenceItem } from "../api/types";
import { DECISION_TYPE_LABELS, SEARCH_STATUS_LABELS } from "../utils/sanitary";

export type ItemListFilterKey =
  | "in_scope"
  | "out_of_scope"
  | "all"
  | "pending"
  | "decided"
  | "no_candidates"
  | "quoted"
  | "pending_revision"
  | "incomplete";

interface ItemListModalProps {
  open: boolean;
  conferenceId: string;
  currentItemId?: string;
  initialFilter?: ItemListFilterKey;
  onClose: () => void;
  onSelectItem: (itemId: string, filterKey: ItemListFilterKey) => void;
}

const FILTER_OPTIONS: { key: ItemListFilterKey; label: string }[] = [
  { key: "in_scope", label: "Em escopo" },
  { key: "pending", label: "Pendentes" },
  { key: "decided", label: "Concluídos" },
  { key: "no_candidates", label: "Sem candidatos" },
  { key: "quoted", label: "Apenas cotados" },
  { key: "pending_revision", label: "Pendente de revisão" },
  { key: "incomplete", label: "Dados incompletos" },
  { key: "out_of_scope", label: "Fora do escopo" },
  { key: "all", label: "Todos" },
];

export function ItemListModal({
  open,
  conferenceId,
  currentItemId,
  initialFilter = "in_scope",
  onClose,
  onSelectItem,
}: ItemListModalProps) {
  const [filter, setFilter] = useState<ItemListFilterKey>(initialFilter);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<ConferenceItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pageSize = 25;

  useEffect(() => {
    if (open) {
      setFilter(initialFilter);
      setPage(1);
    }
  }, [open, initialFilter]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await listConferenceItems(conferenceId, {
          only_selected_for_search:
            filter === "in_scope" ||
            filter === "pending" ||
            filter === "decided" ||
            filter === "no_candidates" ||
            filter === "pending_revision"
              ? true
              : filter === "out_of_scope"
                ? false
                : undefined,
          pending_only: filter === "pending" ? true : undefined,
          selected_only: filter === "decided" ? true : undefined,
          no_candidates_only: filter === "no_candidates" ? true : undefined,
          only_quoted: filter === "quoted" ? true : undefined,
          review_status: filter === "pending_revision" ? "PENDING_REVISION" : undefined,
          incomplete_only: filter === "incomplete" ? true : undefined,
          q: query.trim() || undefined,
          page,
          page_size: pageSize,
        });
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Erro ao carregar lista de itens.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [open, conferenceId, filter, query, page]);

  if (!open) return null;

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="item-list-modal-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-outline-variant bg-surface-lowest shadow-xl">
        <div className="flex items-center justify-between border-b border-surface-high px-6 py-4">
          <div>
            <h2 id="item-list-modal-title" className="text-base font-semibold text-on-surface">
              Lista de itens da conferência
            </h2>
            <p className="text-[12px] text-on-surface-variant">
              {total} {total === 1 ? "item encontrado" : "itens encontrados"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar lista de itens"
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-3 border-b border-surface-high bg-surface px-6 py-3.5">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-outline" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Buscar por número do item, descrição, marca ou registro..."
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest py-2 pr-3 pl-9 text-[13px] text-on-surface focus:border-primary focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap gap-1.5">
            {FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => {
                  setFilter(opt.key);
                  setPage(1);
                }}
                className={`rounded-lg px-3 py-1 text-[12px] font-medium transition-colors ${
                  filter === opt.key
                    ? "bg-primary text-white"
                    : "border border-outline-variant/60 bg-surface-lowest text-on-surface-variant hover:bg-surface-low"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {error && (
            <p className="rounded-lg bg-error-container px-3 py-2 text-[13px] text-on-error-container">
              {error}
            </p>
          )}
          {loading ? (
            <p className="py-8 text-center text-[13px] text-on-surface-variant">
              Carregando itens...
            </p>
          ) : items.length === 0 ? (
            <p className="py-8 text-center text-[13px] text-on-surface-variant">
              Nenhum item corresponde aos filtros selecionados.
            </p>
          ) : (
            <div className="divide-y divide-surface-high rounded-lg border border-outline-variant/40">
              {items.map((item) => {
                const isCurrent = item.id === currentItemId;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onSelectItem(item.id, filter);
                      onClose();
                    }}
                    className={`flex w-full items-start justify-between gap-4 px-4 py-3 text-left transition-colors hover:bg-surface-low/60 ${
                      isCurrent ? "bg-surface-low" : "bg-surface-lowest"
                    }`}
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-tabular rounded bg-surface-high px-2 py-0.5 text-[11px] font-semibold text-primary">
                          Item {item.item_number}
                        </span>
                        {!item.selected_for_search && (
                          <span className="rounded border border-warning/40 bg-warning-container/70 px-2 py-0.5 text-[11px] font-semibold text-on-warning-container">
                            Fora do escopo
                          </span>
                        )}
                        {item.is_quoted ? (
                          <span className="rounded bg-surface-container px-2 py-0.5 text-[11px] font-medium text-on-surface">
                            Cotado
                          </span>
                        ) : (
                          <span className="rounded bg-surface-low px-2 py-0.5 text-[11px] text-outline">
                            Não cotado
                          </span>
                        )}
                        {item.offered_brand && (
                          <span className="text-[12px] font-medium text-on-surface-variant">
                            Marca: {item.offered_brand}
                          </span>
                        )}
                      </div>
                      <p className="line-clamp-2 text-[13px] text-on-surface">
                        {item.description}
                      </p>
                    </div>

                    <div className="flex shrink-0 flex-col items-end gap-1 text-right">
                      <span
                        className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                          item.decision_type === "PENDING"
                            ? "bg-amber-100 text-amber-900"
                            : "bg-tertiary-fixed/70 text-tertiary"
                        }`}
                      >
                        {DECISION_TYPE_LABELS[item.decision_type] || item.decision_type}
                      </span>
                      <span className="text-[11px] text-on-surface-variant">
                        {SEARCH_STATUS_LABELS[item.search_status] || item.search_status}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-surface-high bg-surface px-6 py-3 text-[12px] text-on-surface-variant">
          <span>
            Página {page} de {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1 font-medium hover:bg-surface-low disabled:opacity-40"
            >
              Anterior
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1 font-medium hover:bg-surface-low disabled:opacity-40"
            >
              Próxima
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
