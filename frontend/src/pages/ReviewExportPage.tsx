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
import { exportConferenceExcel, getConference } from "../api/conferences";
import type { Conference } from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { ExternalImportModal } from "../components/ExternalImportModal";
import { CONFERENCE_STATUS_LABELS, DECISION_TYPE_LABELS } from "../utils/sanitary";

export function ReviewExportPage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [conference, setConference] = useState<Conference | null>(null);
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
      const conf = await getConference(conferenceId);
      setConference(conf);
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
  const quotedDistribution =
    summary?.by_decision_type_quoted ?? summary?.by_decision_type ?? {};
  const unquotedCount =
    summary?.unquoted_items ??
    (summary ? Math.max(0, summary.total_items - summary.quoted_items) : 0);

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
                  Itens cotados
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-on-surface">
                  {summary.quoted_items}
                </span>
                <span className="text-[11px] text-on-surface-variant">
                  {unquotedCount} não cotados • {summary.total_items} total
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Cotados concluídos
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-tertiary">
                  {summary.quoted_decided}
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Cotados pendentes
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-amber-800">
                  {summary.quoted_pending}
                </span>
              </div>

              <div className="rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
                <span className="block text-[11px] font-semibold text-outline uppercase">
                  Conferidos na Anvisa
                </span>
                <span className="font-mono-tabular mt-1 block text-xl font-semibold text-primary">
                  {summary.official_verified}
                </span>
              </div>
            </section>

            <section className="rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[14px] font-semibold text-on-surface">
                  Distribuição por enquadramento (itens cotados)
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
                {Object.entries(quotedDistribution).map(([key, count]) => (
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

            {summary.quoted_pending > 0 && (
              <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-5">
                <p className="text-[13px] font-medium text-amber-950">
                  Existem {summary.quoted_pending} itens cotados pendentes. O relatório será gerado com as informações preenchidas até o momento.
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
