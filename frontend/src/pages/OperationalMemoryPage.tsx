import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Archive,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  getOperationalMemoryStatus,
  getOperationalProductDetail,
  listOperationalProducts,
  revaluateOperationalMemory,
} from "../api/operationalMemory";
import type {
  OperationalMemoryStatusResponse,
  OperationalProductDetailResponse,
  OperationalProductListItem,
} from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { OperationalProductDetailDrawer } from "../components/OperationalProductDetailDrawer";
import {
  DOMAIN_LABELS,
  REVIEW_STATUS_LABELS,
  reviewStatusBadgeClass,
} from "../utils/operationalMemory";

type FilterMode =
  | "all"
  | "conflicts"
  | "pending_revaluation"
  | "unreviewed"
  | "confirmed"
  | "absent_official";

const FILTER_OPTIONS: { key: FilterMode; label: string }[] = [
  { key: "all", label: "Todos" },
  { key: "conflicts", label: "Conflitos" },
  { key: "pending_revaluation", label: "Pendentes de reavaliação" },
  { key: "unreviewed", label: "Não revisados" },
  { key: "confirmed", label: "Confirmados" },
  { key: "absent_official", label: "Ausentes da base" },
];

export function OperationalMemoryPage() {
  const [status, setStatus] = useState<OperationalMemoryStatusResponse | null>(
    null,
  );
  const [queryInput, setQueryInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [filterMode, setFilterMode] = useState<FilterMode>("all");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [items, setItems] = useState<OperationalProductListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);
  const [revaluating, setRevaluating] = useState(false);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(
    null,
  );
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [detail, setDetail] = useState<OperationalProductDetailResponse | null>(
    null,
  );

  const loadStatusAndList = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [st, listRes] = await Promise.all([
        getOperationalMemoryStatus(),
        listOperationalProducts({
          q: appliedQuery,
          filter_mode: filterMode,
          include_inactive: includeInactive,
          page,
          page_size: pageSize,
        }),
      ]);
      setStatus(st);
      setItems(listRes.items);
      setTotal(listRes.total);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Erro ao consultar a memória operacional.",
      );
    } finally {
      setLoading(false);
    }
  }, [appliedQuery, filterMode, includeInactive, page]);

  useEffect(() => {
    loadStatusAndList();
  }, [loadStatusAndList]);

  async function openProductDetail(productId: string) {
    setSelectedProductId(productId);
    setDrawerOpen(true);
    setDrawerLoading(true);
    try {
      const res = await getOperationalProductDetail(productId);
      setDetail(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao carregar produto.",
      );
    } finally {
      setDrawerLoading(false);
    }
  }

  async function handleRefreshAfterDrawerMutation() {
    await loadStatusAndList();
    if (selectedProductId) {
      const res = await getOperationalProductDetail(selectedProductId);
      setDetail(res);
    }
  }

  async function handleRevaluateAll() {
    setRevaluating(true);
    setNoticeMsg(null);
    setErrorMsg(null);
    try {
      const res = await revaluateOperationalMemory({});
      setNoticeMsg(
        `Reavaliação concluída: ${res.checked_count} associações verificadas, ${res.flagged_for_revaluation} sinalizadas para reavaliação.`,
      );
      await loadStatusAndList();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao reavaliar catálogo.",
      );
    } finally {
      setRevaluating(false);
    }
  }

  function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    setPage(1);
    setAppliedQuery(queryInput);
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />
      <main className="mx-auto max-w-4xl space-y-5 px-4 py-6 md:px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-on-surface">
              Memória Operacional
            </h1>
            <p className="mt-1 text-[13px] text-on-surface-variant">
              Catálogo acumulado de produtos conferidos e associações sanitárias com rastreabilidade. Não substitui bases oficiais nem revisão humana.
            </p>
          </div>
          {status?.tables_available && (
            <button
              type="button"
              disabled={revaluating}
              onClick={handleRevaluateAll}
              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2 text-[13px] font-medium text-on-surface shadow-xs hover:bg-surface-low disabled:opacity-50"
            >
              <RefreshCw
                className={`h-4 w-4 ${revaluating ? "animate-spin" : ""}`}
              />
              <span>
                {revaluating
                  ? "Reavaliando..."
                  : "Reavaliar contra bases atuais"}
              </span>
            </button>
          )}
        </div>

        {status && !status.tables_available && (
          <div className="flex items-start gap-2.5 rounded-xl border border-outline-variant bg-surface-lowest p-4 text-[13px] text-on-surface-variant shadow-xs">
            <Archive className="mt-0.5 h-5 w-5 shrink-0 text-outline" />
            <div>
              <p className="font-semibold text-on-surface">
                Memória operacional indisponível neste banco
              </p>
              <p className="mt-0.5">
                {status.message ||
                  "As tabelas da memória operacional ainda não foram aplicadas a este banco de dados."}
              </p>
            </div>
          </div>
        )}

        {status?.tables_available && status.summary && (
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            <div className="rounded-xl border border-outline-variant bg-surface-lowest p-3 shadow-xs">
              <span className="block text-[11px] font-medium text-outline uppercase">
                Produtos
              </span>
              <span className="mt-0.5 block text-lg font-bold text-on-surface">
                {status.summary.products_total}
              </span>
            </div>
            <div className="rounded-xl border border-outline-variant bg-surface-lowest p-3 shadow-xs">
              <span className="block text-[11px] font-medium text-outline uppercase">
                Não revisadas
              </span>
              <span className="mt-0.5 block text-lg font-bold text-on-surface">
                {status.summary.unreviewed_associations}
              </span>
            </div>
            <div className="rounded-xl border border-outline-variant bg-surface-lowest p-3 shadow-xs">
              <span className="block text-[11px] font-medium text-outline uppercase">
                Confirmadas
              </span>
              <span className="mt-0.5 block text-lg font-bold text-on-success-container">
                {status.summary.confirmed_associations}
              </span>
            </div>
            <div className="rounded-xl border border-outline-variant bg-surface-lowest p-3 shadow-xs">
              <span className="block text-[11px] font-medium text-outline uppercase">
                Reavaliar
              </span>
              <span className="mt-0.5 block text-lg font-bold text-on-warning-container">
                {status.summary.pending_revaluation_associations}
              </span>
            </div>
            <div className="rounded-xl border border-outline-variant bg-surface-lowest p-3 shadow-xs">
              <span className="block text-[11px] font-medium text-outline uppercase">
                Conflitos
              </span>
              <span className="mt-0.5 block text-lg font-bold text-on-error-container">
                {status.summary.conflicting_products_count}
              </span>
            </div>
          </div>
        )}

        {noticeMsg && (
          <div className="rounded-xl border border-success/30 bg-success-container px-4 py-2.5 text-[13px] text-on-success-container">
            {noticeMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-xl border border-error/30 bg-error-container px-4 py-2.5 text-[13px] text-on-error-container">
            {errorMsg}
          </div>
        )}

        {status?.tables_available && (
          <>
            <section className="space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
              <form
                onSubmit={handleSearchSubmit}
                className="flex flex-wrap items-center gap-2"
              >
                <div className="relative min-w-[220px] flex-1">
                  <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-outline" />
                  <input
                    type="text"
                    value={queryInput}
                    onChange={(e) => setQueryInput(e.target.value)}
                    placeholder="Buscar por descrição, marca ou número de regularização..."
                    className="w-full rounded-lg border border-outline-variant bg-surface-low py-2 pr-3 pl-9 text-[13px] text-on-surface focus:border-primary focus:bg-surface-lowest focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
                >
                  Buscar
                </button>
              </form>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  {FILTER_OPTIONS.map((opt) => (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() => {
                        setFilterMode(opt.key);
                        setPage(1);
                      }}
                      className={`rounded-md border px-2.5 py-1 text-[12px] font-medium transition-colors ${
                        filterMode === opt.key
                          ? "border-primary bg-primary-container/25 text-primary"
                          : "border-outline-variant bg-surface-low text-on-surface-variant hover:bg-surface-container"
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
                <label className="inline-flex items-center gap-1.5 text-[12px] text-on-surface-variant">
                  <input
                    type="checkbox"
                    checked={includeInactive}
                    onChange={(e) => {
                      setIncludeInactive(e.target.checked);
                      setPage(1);
                    }}
                  />
                  <span>Incluir inativos</span>
                </label>
              </div>
            </section>

            <section className="space-y-2.5">
              {loading ? (
                <div className="rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center text-[13px] text-on-surface-variant">
                  Carregando catálogo operacional...
                </div>
              ) : items.length === 0 ? (
                <div className="rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center text-[13px] text-on-surface-variant">
                  Nenhum produto encontrado para os filtros informados.
                </div>
              ) : (
                items.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => openProductDetail(item.id)}
                    className="block w-full rounded-xl border border-outline-variant bg-surface-lowest p-4 text-left shadow-xs transition-colors hover:border-primary"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1 space-y-1">
                        <p className="line-clamp-2 text-[13.5px] font-semibold text-on-surface">
                          {item.original_description}
                        </p>
                        <div className="flex flex-wrap items-center gap-2 text-[12px] text-on-surface-variant">
                          <span>
                            Marca:{" "}
                            <strong className="text-on-surface">
                              {item.offered_brand || "—"}
                            </strong>
                          </span>
                          <span>
                            · {DOMAIN_LABELS[item.domain] || item.domain}
                          </span>
                          <span>· {item.observations_count} observação(ões)</span>
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {item.has_conflicts && (
                          <span className="inline-flex items-center gap-1 rounded border border-warning/30 bg-warning-container px-2 py-0.5 text-[11px] font-medium text-on-warning-container">
                            <AlertTriangle className="h-3 w-3" />
                            Conflito ({item.distinct_registrations_count} reg.)
                          </span>
                        )}
                        {item.has_pending_revaluation && (
                          <span className="rounded border border-warning/30 bg-warning-container px-2 py-0.5 text-[11px] font-medium text-on-warning-container">
                            Reavaliar
                          </span>
                        )}
                      </div>
                    </div>

                    {item.associations.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {item.associations.slice(0, 4).map((assoc) => (
                          <span
                            key={assoc.id}
                            className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[11.5px] ${reviewStatusBadgeClass(
                              assoc.review_status,
                            )}`}
                          >
                            {assoc.registration_number}
                            <span className="font-sans text-[10.5px]">
                              ·{" "}
                              {REVIEW_STATUS_LABELS[assoc.review_status] ||
                                assoc.review_status}
                            </span>
                          </span>
                        ))}
                      </div>
                    )}
                  </button>
                ))
              )}

              {total > pageSize && (
                <div className="flex items-center justify-between pt-2 text-[12.5px] text-on-surface-variant">
                  <span>
                    Página {page} de {totalPages} ({total} produtos)
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 disabled:opacity-40"
                    >
                      <ChevronLeft className="h-4 w-4" />
                      Anterior
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                      className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 disabled:opacity-40"
                    >
                      Próxima
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </main>

      <OperationalProductDetailDrawer
        open={drawerOpen}
        loading={drawerLoading}
        detail={detail}
        onClose={() => setDrawerOpen(false)}
        onUpdated={handleRefreshAfterDrawerMutation}
      />
    </div>
  );
}
