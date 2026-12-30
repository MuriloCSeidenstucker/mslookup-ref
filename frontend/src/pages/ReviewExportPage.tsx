import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  Upload,
} from "lucide-react";
import {
  exportConferenceExcel,
  getConference,
  listAllConferenceItems,
} from "../api/conferences";
import type { Conference, ConferenceItem } from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { ExternalImportModal } from "../components/ExternalImportModal";
import { CONFERENCE_STATUS_LABELS, DECISION_TYPE_LABELS } from "../utils/sanitary";

type ReviewFilterKey = "all" | "pending_revision" | "divergences" | "no_results";

export function ReviewExportPage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [conference, setConference] = useState<Conference | null>(null);
  const [allItems, setAllItems] = useState<ConferenceItem[]>([]);
  const [reviewFilter, setReviewFilter] = useState<ReviewFilterKey>("all");
  const [onlyQuotedExport, setOnlyQuotedExport] = useState(false);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadConference = useCallback(async () => {
    if (!conferenceId) return;
    setLoading(true);
    setError(null);
    try {
      const [conf, items] = await Promise.all([
        getConference(conferenceId),
        listAllConferenceItems(conferenceId),
      ]);
      setConference(conf);
      setAllItems(items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao carregar resumo da conferência.",
      );
    } finally {
      setLoading(false);
    }
  }, [conferenceId]);

  useEffect(() => {
    loadConference();
  }, [loadConference]);

  useEffect(() => {
    if (searchParams.get("importExternal") === "1") {
      setImportModalOpen(true);
    }
  }, [searchParams]);

  async function handleGenerateExcel() {
    if (!conferenceId || !conference || exporting) return;
    setExporting(true);
    setError(null);
    setFeedback(null);
    try {
      const { blob, filename } = await exportConferenceExcel(conferenceId, {
        only_quoted: onlyQuotedExport,
        require_complete: false,
        conferenceName: conference.name,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setFeedback(`Planilha ${filename} gerada e baixada.`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Não foi possível gerar o relatório Excel.",
      );
    } finally {
      setExporting(false);
    }
  }

  const summary = conference?.summary;
  const scopeTotal = summary?.in_scope_items ?? summary?.quoted_items ?? 0;
  const scopeDecided = summary?.in_scope_decided ?? summary?.quoted_decided ?? 0;
  const scopePending = summary?.in_scope_pending ?? summary?.quoted_pending ?? 0;
  const outOfScopeCount =
    summary?.out_of_scope_items ??
    (summary ? Math.max(0, summary.total_items - scopeTotal) : 0);
  const outOfScopeDecided = summary?.out_of_scope_decided ?? 0;
  const scopeDistribution =
    summary?.by_decision_type_in_scope ??
    summary?.by_decision_type_quoted ??
    summary?.by_decision_type ??
    {};
  const scopeMatchesQuoted =
    summary !== undefined && summary !== null && scopeTotal === summary.quoted_items;

  const inScopeItems = allItems.filter((i) => i.selected_for_search);
  const reviewPendingItems = inScopeItems.filter(
    (i) => i.review_status === "PENDING_REVISION",
  );
  const divergenceItems = inScopeItems.filter(
    (i) => Boolean(i.base_change_alert) || i.brand_divergence_status === "UNRESOLVED",
  );
  const noResultItems = inScopeItems.filter(
    (i) => i.search_status === "NOT_FOUND" || i.search_status === "SEARCH_ERROR",
  );
  const attentionMap = new Map<string, ConferenceItem>();
  for (const row of [...reviewPendingItems, ...divergenceItems, ...noResultItems]) {
    attentionMap.set(row.id, row);
  }
  const allAttentionItems = Array.from(attentionMap.values()).sort(
    (a, b) => a.row_order - b.row_order,
  );
  const visibleAttentionItems =
    reviewFilter === "pending_revision"
      ? reviewPendingItems
      : reviewFilter === "divergences"
        ? divergenceItems
        : reviewFilter === "no_results"
          ? noResultItems
          : allAttentionItems;

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[1040px] px-4 py-8 md:px-6">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link
              to={`/conferences/${conferenceId}`}
              className="inline-flex items-center gap-1.5 text-[13px] font-medium text-secondary hover:text-primary"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Voltar para a conferência</span>
            </Link>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-on-surface">
              Revisão e exportação
            </h1>
            {conference && (
              <p className="mt-0.5 text-[13px] text-on-surface-variant">
                {conference.name} • Status:{" "}
                <strong className="text-on-surface">
                  {CONFERENCE_STATUS_LABELS[conference.status] || conference.status}
                </strong>
              </p>
            )}
          </div>

          {conferenceId && (
            <button
              type="button"
              onClick={() => setImportModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2 text-[13px] font-medium text-on-surface hover:bg-surface-low"
            >
              <Upload className="h-4 w-4 text-primary" />
              <span>Importar resultados</span>
            </button>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="mb-5 flex items-start gap-2 rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {feedback && (
          <div className="mb-5 flex items-start gap-2 rounded-xl border border-tertiary/20 bg-tertiary-fixed/50 p-4 text-[13px] text-tertiary">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{feedback}</span>
          </div>
        )}

        {loading || !conference || !summary ? (
          <div className="rounded-xl border border-outline-variant bg-surface-lowest p-8 text-center text-[14px] text-on-surface-variant">
            Carregando resumo da conferência...
          </div>
        ) : (
          <div className="space-y-6">
            <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Prontos para exportação
                </span>
                <span className="font-mono-tabular mt-1 block text-2xl font-bold text-success">
                  {scopeDecided}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  de {scopeTotal} em escopo ({outOfScopeCount} fora)
                  {outOfScopeDecided > 0 ? ` · +${outOfScopeDecided} preservados` : ""}
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Marcados para revisão
                </span>
                <span className="font-mono-tabular mt-1 block text-2xl font-bold text-warning">
                  {reviewPendingItems.length}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  {scopePending} pendentes no escopo
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Divergências na base
                </span>
                <span className="font-mono-tabular mt-1 block text-2xl font-bold text-warning">
                  {divergenceItems.length}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  Alterações ou marca pendente
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Sem resultados / falha
                </span>
                <span className="font-mono-tabular mt-1 block text-2xl font-bold text-error">
                  {noResultItems.length}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  Conferidos na Anvisa: {summary.official_verified}
                </span>
              </div>
            </section>

            <section className="space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-semibold text-on-surface">
                    Fila de revisão individual
                  </h2>
                  <p className="text-[12px] text-on-surface-variant">
                    Aprovação coletiva irrestrita desabilitada por segurança regulatória: revise e decida cada item individualmente preservando incompatibilidades e rastreabilidade.
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { key: "all", label: `Todos em revisão (${allAttentionItems.length})` },
                      {
                        key: "pending_revision",
                        label: `Marcados para revisão (${reviewPendingItems.length})`,
                      },
                      {
                        key: "divergences",
                        label: `Divergências (${divergenceItems.length})`,
                      },
                      {
                        key: "no_results",
                        label: `Sem resultados (${noResultItems.length})`,
                      },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.key}
                      type="button"
                      onClick={() => setReviewFilter(tab.key)}
                      className={`rounded-md px-3 py-1 text-[12px] font-semibold transition-colors ${
                        reviewFilter === tab.key
                          ? "bg-primary text-on-primary"
                          : "border border-outline-variant bg-surface-low text-on-surface-variant hover:text-on-surface"
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </div>

              {visibleAttentionItems.length === 0 ? (
                <p className="rounded-lg border border-outline-variant/60 bg-complementary-surface px-4 py-6 text-center text-[13px] text-on-surface-variant">
                  Nenhum item nesta categoria de revisão.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-outline-variant/80">
                  <table className="w-full border-collapse text-left text-[12.5px]">
                    <thead className="border-b border-outline-variant bg-surface-low text-[11px] font-bold tracking-wide text-outline uppercase">
                      <tr>
                        <th className="px-3 py-2.5">Item</th>
                        <th className="px-3 py-2.5">Descrição e marca</th>
                        <th className="px-3 py-2.5">Motivo da revisão</th>
                        <th className="px-3 py-2.5">Registro vinculado</th>
                        <th className="px-3 py-2.5 text-right">Ações</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline-variant/60">
                      {visibleAttentionItems.slice(0, 100).map((item) => {
                        const isNoRes =
                          item.search_status === "NOT_FOUND" ||
                          item.search_status === "SEARCH_ERROR";
                        const reason = item.base_change_alert
                          ? "Alteração na base oficial"
                          : item.brand_divergence_status === "UNRESOLVED"
                            ? "Divergência de marca pendente"
                            : item.search_status === "SEARCH_ERROR"
                              ? "Falha na busca automática"
                              : item.search_status === "NOT_FOUND"
                                ? "Sem resultados automáticos"
                                : "Marcado para revisão";
                        const badgeCls =
                          isNoRes
                            ? "bg-error-container text-on-error-container"
                            : "bg-warning-container text-on-warning-container";
                        return (
                          <tr key={item.id} className="bg-surface-lowest hover:bg-surface-low/40">
                            <td className="px-3 py-2.5 font-mono-tabular font-semibold whitespace-nowrap text-on-surface">
                              ITEM {item.item_number}
                            </td>
                            <td className="px-3 py-2.5">
                              <p className="font-semibold text-on-surface line-clamp-1">
                                {item.description}
                              </p>
                              <p className="text-[11px] text-on-surface-variant">
                                {item.offered_brand ? `Marca: ${item.offered_brand}` : "Sem marca"}
                                {item.quantity ? ` · ${item.quantity} ${item.unit || ""}` : ""}
                              </p>
                            </td>
                            <td className="px-3 py-2.5">
                              <span className={`inline-block rounded-sm px-2 py-0.5 text-[11px] font-semibold ${badgeCls}`}>
                                {reason}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 font-mono-tabular text-[12px] text-on-surface">
                              {item.selected_presentation_registration_number ||
                                item.selected_registration_number || (
                                  <span className="font-sans text-on-surface-variant">
                                    Aguardando decisão manual
                                  </span>
                                )}
                            </td>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap">
                              <Link
                                to={`/conferences/${conferenceId}?item=${item.id}`}
                                className="inline-flex items-center rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-on-surface hover:border-primary hover:text-primary"
                              >
                                {isNoRes ? "Resolver" : "Abrir item"}
                              </Link>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  {visibleAttentionItems.length > 100 && (
                    <p className="border-t border-outline-variant bg-surface-low px-3 py-2 text-[11.5px] text-on-surface-variant">
                      Exibindo os primeiros 100 de {visibleAttentionItems.length} itens. Utilize os filtros ou a conferência para navegar aos demais.
                    </p>
                  )}
                </div>
              )}
            </section>

            <section className="rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[14px] font-semibold text-on-surface">
                  {scopeMatchesQuoted
                    ? "Distribuição por enquadramento (itens cotados)"
                    : "Distribuição por enquadramento (itens em escopo)"}
                </h2>
                {conference.incomplete_items > 0 && (
                  <Link
                    to={`/conferences/${conferenceId}?list=incomplete`}
                    className="inline-flex items-center gap-1 text-[12px] font-medium text-secondary hover:text-primary"
                  >
                    <span>
                      {conference.incomplete_items}{" "}
                      {conference.incomplete_items === 1
                        ? "item com dados incompletos"
                        : "itens com dados incompletos"}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                )}
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(scopeDistribution).map(([key, count]) => (
                  <span
                    key={key}
                    className="rounded-lg border border-outline-variant/60 bg-surface-low px-3 py-1.5 text-[12px] font-medium text-on-surface"
                  >
                    {DECISION_TYPE_LABELS[key] || key}:{" "}
                    <strong className="font-mono-tabular">{count}</strong>
                  </span>
                ))}
              </div>
            </section>

            {scopePending > 0 && (
              <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-5">
                <p className="text-[13px] font-medium text-amber-950">
                  Existem {scopePending}{" "}
                  {scopeMatchesQuoted ? "itens cotados pendentes" : "itens no escopo pendentes"}. O relatório será gerado com as informações preenchidas até o momento.
                </p>
                <Link
                  to={`/conferences/${conferenceId}?list=pending`}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-amber-400 bg-surface-lowest px-3.5 py-1.5 text-[12px] font-semibold text-amber-950 hover:bg-amber-100"
                >
                  <span>Ver itens pendentes</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </section>
            )}

            <section className="space-y-4 rounded-xl border border-outline-variant bg-surface-lowest p-6 shadow-xs">
              <div>
                <h2 className="text-base font-semibold text-on-surface">
                  Relatório Excel da proposta
                </h2>
                <p className="mt-0.5 text-[13px] text-on-surface-variant">
                  Preserva os dados originais da planilha e inclui todas as decisões sanitárias salvas até o momento, mantendo números de registro como texto. Itens sem decisão permanecem marcados como pendentes.
                </p>
              </div>

              <label className="flex items-center gap-2 text-[13px] text-on-surface">
                <input
                  type="checkbox"
                  checked={onlyQuotedExport}
                  onChange={(e) => setOnlyQuotedExport(e.target.checked)}
                  className="h-4 w-4 rounded border-outline-variant text-primary"
                />
                <span>Exportar somente itens cotados</span>
              </label>

              <p className="rounded-lg border border-outline-variant/70 bg-surface-low px-3.5 py-2.5 text-[12px] text-on-surface-variant">
                Aviso: a geração do relatório reúne as definições registradas pelo usuário para a proposta comercial e não substitui a verificação oficial na Anvisa.
              </p>

              <div className="flex justify-end pt-1">
                <button
                  type="button"
                  disabled={exporting}
                  onClick={handleGenerateExcel}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-5 py-2.5 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                >
                  <Download className="h-4 w-4" />
                  <span>{exporting ? "Gerando relatório..." : "Gerar relatório Excel"}</span>
                </button>
              </div>
            </section>
          </div>
        )}
      </main>

      {conferenceId && (
        <ExternalImportModal
          open={importModalOpen}
          conferenceId={conferenceId}
          onClose={() => {
            setImportModalOpen(false);
            if (searchParams.get("importExternal")) {
              const next = new URLSearchParams(searchParams);
              next.delete("importExternal");
              setSearchParams(next, { replace: true });
            }
          }}
          onApplied={async (result) => {
            await loadConference();
            setFeedback(
              `Importação externa concluída: ${result.applied_count} decisões aplicadas.`,
            );
          }}
        />
      )}
    </div>
  );
}
