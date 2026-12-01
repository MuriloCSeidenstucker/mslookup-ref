import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, ArrowLeft, ArrowRight, CheckCircle2, Download } from "lucide-react";
import {
  exportConferenceExcel,
  finalizeConference,
  getConference,
  listAllConferenceItems,
} from "../api/conferences";
import type { Conference, ConferenceItem } from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { CONFERENCE_STATUS_LABELS, DECISION_TYPE_LABELS } from "../utils/sanitary";

export function ReviewExportPage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [conference, setConference] = useState<Conference | null>(null);
  const [pendingQuotedItems, setPendingQuotedItems] = useState<ConferenceItem[]>([]);
  const [onlyQuotedExport, setOnlyQuotedExport] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  async function loadData(id: string) {
    setLoading(true);
    setError(null);
    try {
      const [conf, allItems] = await Promise.all([
        getConference(id),
        listAllConferenceItems(id),
      ]);
      setConference(conf);
      setPendingQuotedItems(
        allItems.filter(
          (i) =>
            i.is_quoted &&
            (i.decision_type === "PENDING" ||
              (i.decision_type === "REGISTERED" && !i.selected_registration_number) ||
              (i.decision_type === "NOTIFIED" && !i.selected_registration_number)),
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao carregar resumo da conferência.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (conferenceId) {
      loadData(conferenceId);
    }
  }, [conferenceId]);

  async function triggerDownload(requireComplete: boolean) {
    if (!conferenceId || !conference) return;
    setBusyAction(requireComplete ? "export-complete" : "export-partial");
    setError(null);
    setFeedback(null);
    try {
      const { blob, filename } = await exportConferenceExcel(conferenceId, {
        only_quoted: onlyQuotedExport,
        require_complete: requireComplete,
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
      setError(err instanceof Error ? err.message : "Não foi possível exportar o Excel.");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleFinalize() {
    if (!conferenceId) return;
    setBusyAction("finalize");
    setError(null);
    setFeedback(null);
    try {
      const updated = await finalizeConference(conferenceId);
      setConference(updated);
      setFeedback("Conferência finalizada com todas as decisões cotadas registradas.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Não foi possível finalizar a conferência.",
      );
    } finally {
      setBusyAction(null);
    }
  }

  const summary = conference?.summary;

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] px-4 py-10 md:px-6">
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
          <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-8 text-center text-[14px] text-on-surface-variant">
            Carregando resumo da conferência...
          </div>
        ) : (
          <div className="space-y-6">
            <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-4">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Itens cotados
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-on-surface">
                  {summary.quoted_items}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  de {summary.total_items} na planilha
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-4">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Concluídos
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-tertiary">
                  {summary.quoted_decided}
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-4">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Pendentes (cotados)
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-amber-800">
                  {summary.quoted_pending}
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-4">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Conferidos na Anvisa
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-primary">
                  {summary.official_verified}
                </span>
              </div>
            </section>

            <section className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-5">
              <h2 className="text-[14px] font-semibold text-on-surface">
                Distribuição por enquadramento
              </h2>
              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(summary.by_decision_type).map(([key, count]) => (
                  <span
                    key={key}
                    className="rounded-lg bg-surface-low px-3 py-1.5 text-[12px] font-medium text-on-surface"
                  >
                    {DECISION_TYPE_LABELS[key] || key}:{" "}
                    <strong className="font-mono-tabular">{count}</strong>
                  </span>
                ))}
              </div>
            </section>

            {pendingQuotedItems.length > 0 && (
              <section className="rounded-xl border border-amber-300/70 bg-amber-50/70 p-5">
                <h2 className="text-[14px] font-semibold text-amber-950">
                  Itens cotados ainda pendentes ({pendingQuotedItems.length})
                </h2>
                <p className="mt-1 text-[12px] text-amber-900">
                  A finalização e a exportação completa exigem decisão válida para todos os itens cotados. Itens não cotados não bloqueiam a finalização.
                </p>

                <div className="mt-3 max-h-60 divide-y divide-amber-200/70 overflow-y-auto rounded-lg border border-amber-200 bg-surface-lowest">
                  {pendingQuotedItems.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-3 px-4 py-2.5 text-[13px]"
                    >
                      <div className="min-w-0 flex-1">
                        <span className="font-mono-tabular mr-2 font-semibold text-primary">
                          Item {item.item_number}
                        </span>
                        <span className="line-clamp-1 text-on-surface">
                          {item.description}
                        </span>
                      </div>
                      <Link
                        to={`/conferences/${conferenceId}?item=${item.id}`}
                        className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-primary px-3 py-1 text-[12px] font-semibold text-white hover:bg-primary-container"
                      >
                        <span>Conferir</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <section className="space-y-4 rounded-xl border border-outline-variant/40 bg-surface-lowest p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-on-surface">
                    Exportação da planilha Excel
                  </h2>
                  <p className="mt-0.5 text-[13px] text-on-surface-variant">
                    Preserva os dados originais e adiciona apenas as decisões confirmadas pelo usuário, mantendo números de registro como texto.
                  </p>
                </div>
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

              <p className="rounded-lg bg-surface-low px-3.5 py-2.5 text-[12px] text-on-surface-variant">
                Aviso: a conclusão da conferência registra as escolhas do usuário para preparação da proposta comercial e não representa certificação de conformidade sanitária.
              </p>

              <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => triggerDownload(false)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface hover:bg-surface-low disabled:opacity-50"
                >
                  <Download className="h-4 w-4" />
                  <span>
                    {busyAction === "export-partial"
                      ? "Exportando..."
                      : "Exportar parcial (.xlsx)"}
                  </span>
                </button>

                {conference.status !== "COMPLETED" && (
                  <button
                    type="button"
                    disabled={busyAction !== null}
                    onClick={handleFinalize}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-primary bg-surface-low px-4 py-2 text-[13px] font-semibold text-primary hover:bg-surface-high disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    <span>
                      {busyAction === "finalize" ? "Finalizando..." : "Finalizar conferência"}
                    </span>
                  </button>
                )}

                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => triggerDownload(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                >
                  <Download className="h-4 w-4" />
                  <span>
                    {busyAction === "export-complete"
                      ? "Exportando..."
                      : "Exportar proposta completa (.xlsx)"}
                  </span>
                </button>
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
