import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Download, FileSpreadsheet, Plus } from "lucide-react";
import { listConferences } from "../api/conferences";
import type { Conference } from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { CONFERENCE_STATUS_LABELS, formatDateTimeBr } from "../utils/sanitary";

export function HomePage() {
  const [conferences, setConferences] = useState<Conference[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const list = await listConferences();
        if (active) setConferences(list);
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Não foi possível carregar as conferências.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] px-4 py-10 md:px-6">
        <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-on-surface">
              Conferências sanitárias
            </h1>
            <p className="mt-1 text-[14px] text-on-surface-variant">
              Retome uma conferência em andamento ou importe uma nova planilha do SICP Hub.
            </p>
          </div>

          <Link
            to="/conferences/new"
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-[13px] font-semibold text-white transition-colors hover:bg-primary-container"
          >
            <Plus className="h-4 w-4" />
            <span>Nova conferência</span>
          </Link>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-6 rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
          >
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-8 text-center text-[14px] text-on-surface-variant">
            Carregando conferências salvas...
          </div>
        ) : conferences.length === 0 ? (
          <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-10 text-center">
            <FileSpreadsheet className="mx-auto h-10 w-10 text-outline" />
            <h2 className="mt-3 text-base font-semibold text-on-surface">
              Nenhuma conferência registrada
            </h2>
            <p className="mx-auto mt-1 max-w-md text-[13px] text-on-surface-variant">
              Importe uma planilha Excel exportada pelo SICP Hub (SICP ou DigitaGRP) para iniciar a pesquisa e conferência dos itens.
            </p>
            <Link
              to="/conferences/new"
              className="mt-5 inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
            >
              <Plus className="h-4 w-4" />
              <span>Importar primeira proposta</span>
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {conferences.map((conf) => (
              <article
                key={conf.id}
                className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-5 transition-colors hover:border-outline-variant"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold text-on-surface">
                        {conf.name}
                      </h2>
                      <span className="rounded bg-surface-low px-2 py-0.5 text-[11px] font-semibold text-primary">
                        {CONFERENCE_STATUS_LABELS[conf.status] || conf.status}
                      </span>
                    </div>

                    <p className="text-[13px] text-on-surface-variant">
                      Arquivo: <span className="font-medium text-on-surface">{conf.source_filename}</span>{" "}
                      • Sistema: <span className="uppercase">{conf.source_system}</span>
                    </p>

                    <div className="font-mono-tabular flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-on-surface-variant">
                      <span>{conf.quoted_items} cotados</span>
                      <span>•</span>
                      <span>{conf.total_items} itens no total</span>
                      {conf.imported_at && (
                        <>
                          <span>•</span>
                          <span>Importada em {formatDateTimeBr(conf.imported_at)}</span>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/conferences/${conf.id}/review`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
                    >
                      <Download className="h-4 w-4" />
                      <span>Revisar e exportar</span>
                    </Link>

                    <Link
                      to={`/conferences/${conf.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
                    >
                      <span>Continuar conferência</span>
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
