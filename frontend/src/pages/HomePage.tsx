import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Download,
  ExternalLink,
  FileSpreadsheet,
  MoreVertical,
  Pencil,
  Play,
  Plus,
  Trash2,
  Upload,
} from "lucide-react";
import {
  deleteConference,
  listConferences,
  renameConference,
  startConferenceSearch,
} from "../api/conferences";
import type { Conference } from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { CONFERENCE_STATUS_LABELS, formatDateTimeBr } from "../utils/sanitary";

export function HomePage() {
  const navigate = useNavigate();
  const [conferences, setConferences] = useState<Conference[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [renameTarget, setRenameTarget] = useState<Conference | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [renameError, setRenameError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Conference | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [startingSearchId, setStartingSearchId] = useState<string | null>(null);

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

  useEffect(() => {
    if (!openMenuId) return;
    function handleOutsideClick(event: MouseEvent) {
      const target = event.target as HTMLElement | null;
      if (target?.closest("[data-conference-menu]")) return;
      setOpenMenuId(null);
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpenMenuId(null);
    }
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [openMenuId]);

  function openRenameDialog(conf: Conference) {
    setOpenMenuId(null);
    setRenameTarget(conf);
    setRenameValue(conf.name);
    setRenameError(null);
  }

  function openDeleteDialog(conf: Conference) {
    setOpenMenuId(null);
    setDeleteTarget(conf);
    setDeleteError(null);
  }

  async function handleConfirmRename(e: React.FormEvent) {
    e.preventDefault();
    if (!renameTarget) return;
    const trimmed = renameValue.trim();
    if (!trimmed) {
      setRenameError("Informe um nome válido para a conferência.");
      return;
    }
    setRenaming(true);
    setRenameError(null);
    try {
      const updated = await renameConference(renameTarget.id, trimmed);
      setConferences((prev) =>
        prev.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)),
      );
      setRenameTarget(null);
    } catch (err) {
      setRenameError(
        err instanceof Error ? err.message : "Não foi possível renomear a conferência.",
      );
    } finally {
      setRenaming(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteConference(deleteTarget.id);
      const removedId = deleteTarget.id;
      setConferences((prev) => prev.filter((item) => item.id !== removedId));
      setDeleteTarget(null);
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Não foi possível excluir a conferência.",
      );
    } finally {
      setDeleting(false);
    }
  }

  async function handleStartPendingSearch(conf: Conference) {
    if (startingSearchId || conf.search_running) return;
    setStartingSearchId(conf.id);
    setError(null);
    try {
      await startConferenceSearch(conf.id, {
        only_selected: true,
        only_unsearched: true,
        run_async: true,
      });
      navigate(`/conferences/${conf.id}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível iniciar a pesquisa em lote.",
      );
      setStartingSearchId(null);
    }
  }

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
          <div className="rounded-xl border border-outline-variant bg-surface-lowest p-8 text-center text-[14px] text-on-surface-variant shadow-xs">
            Carregando conferências salvas...
          </div>
        ) : conferences.length === 0 ? (
          <div className="rounded-xl border border-outline-variant bg-surface-lowest p-10 text-center shadow-xs">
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
            {conferences.map((conf) => {
              const menuOpen = openMenuId === conf.id;
              const bySearch = conf.summary?.by_search_status || {};
              const awaitingSearch =
                conf.summary?.selected_awaiting_search ?? bySearch.AWAITING_SEARCH ?? 0;
              const searchErrors =
                conf.summary?.selected_search_error ?? bySearch.SEARCH_ERROR ?? 0;
              const searchedCount =
                (bySearch.CANDIDATES_AVAILABLE ?? 0) +
                (bySearch.INSUFFICIENT_MATCH ?? 0) +
                (bySearch.NOT_FOUND ?? 0);
              const pendingDecisionCount = conf.summary?.quoted_pending;
              const canResumeSearch =
                !conf.search_running && (awaitingSearch > 0 || searchErrors > 0);
              return (
                <article
                  key={conf.id}
                  className="rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs transition-colors hover:border-outline"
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

                      {conf.summary && (
                        <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                          {conf.search_running ? (
                            <span className="rounded bg-primary-fixed/70 px-2 py-0.5 font-semibold text-primary">
                              Pesquisa em andamento ({conf.search_processed}/{conf.search_total})
                            </span>
                          ) : (
                            <>
                              {awaitingSearch > 0 && (
                                <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                                  {awaitingSearch} não pesquisados
                                </span>
                              )}
                              {searchedCount > 0 && (
                                <span className="rounded bg-surface-low px-2 py-0.5 text-on-surface-variant">
                                  {searchedCount} pesquisados
                                </span>
                              )}
                              {searchErrors > 0 && (
                                <span className="rounded bg-error-container px-2 py-0.5 font-semibold text-on-error-container">
                                  {searchErrors} com falha
                                </span>
                              )}
                            </>
                          )}
                          {pendingDecisionCount !== undefined && (
                            <span className="rounded bg-surface-low px-2 py-0.5 text-on-surface-variant">
                              {pendingDecisionCount} pendentes de decisão
                            </span>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {canResumeSearch && (
                        <button
                          type="button"
                          disabled={startingSearchId === conf.id}
                          onClick={() => handleStartPendingSearch(conf)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-primary/40 bg-primary-fixed/50 px-3 py-2 text-[13px] font-semibold text-primary hover:bg-primary-fixed disabled:opacity-50"
                        >
                          <Play className="h-3.5 w-3.5" />
                          <span>
                            {startingSearchId === conf.id
                              ? "Iniciando..."
                              : awaitingSearch > 0 && searchedCount === 0
                                ? "Iniciar pesquisa"
                                : "Retomar pesquisa"}
                          </span>
                        </button>
                      )}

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

                      <div className="relative" data-conference-menu>
                        <button
                          type="button"
                          onClick={() => setOpenMenuId(menuOpen ? null : conf.id)}
                          aria-label={`Ações da conferência ${conf.name}`}
                          aria-haspopup="menu"
                          aria-expanded={menuOpen}
                          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-outline-variant bg-surface-lowest text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
                        >
                          <MoreVertical className="h-4 w-4" />
                        </button>

                        {menuOpen && (
                          <div
                            role="menu"
                            aria-label={`Menu de ações de ${conf.name}`}
                            className="absolute right-0 z-20 mt-1.5 w-52 rounded-xl border border-outline-variant bg-surface-lowest p-1.5 shadow-lg"
                          >
                            <button
                              type="button"
                              role="menuitem"
                              onClick={() => {
                                setOpenMenuId(null);
                                navigate(`/conferences/${conf.id}`);
                              }}
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px] font-medium text-on-surface hover:bg-surface-low"
                            >
                              <ExternalLink className="h-4 w-4 text-on-surface-variant" />
                              <span>Abrir conferência</span>
                            </button>

                            <button
                              type="button"
                              role="menuitem"
                              onClick={() => {
                                setOpenMenuId(null);
                                navigate(`/conferences/${conf.id}/review?importExternal=1`);
                              }}
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px] font-medium text-on-surface hover:bg-surface-low"
                            >
                              <Upload className="h-4 w-4 text-on-surface-variant" />
                              <span>Importar resultados</span>
                            </button>

                            <button
                              type="button"
                              role="menuitem"
                              onClick={() => openRenameDialog(conf)}
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px] font-medium text-on-surface hover:bg-surface-low"
                            >
                              <Pencil className="h-4 w-4 text-on-surface-variant" />
                              <span>Renomear conferência</span>
                            </button>

                            <button
                              type="button"
                              role="menuitem"
                              onClick={() => openDeleteDialog(conf)}
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px] font-medium text-error hover:bg-error-container/50"
                            >
                              <Trash2 className="h-4 w-4" />
                              <span>Excluir conferência</span>
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </main>

      {renameTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="rename-conference-title"
        >
          <form
            onSubmit={handleConfirmRename}
            className="w-full max-w-md rounded-2xl border border-outline-variant bg-surface-lowest p-6 shadow-xl"
          >
            <h2 id="rename-conference-title" className="text-base font-semibold text-on-surface">
              Renomear conferência
            </h2>
            <p className="mt-1 text-[13px] text-on-surface-variant">
              Informe o novo nome exibido para esta conferência na listagem e nos relatórios.
            </p>

            <label className="mt-4 block text-[13px] font-medium text-on-surface">
              Nome da conferência
              <input
                type="text"
                autoFocus
                value={renameValue}
                onChange={(e) => setRenameValue(e.target.value)}
                disabled={renaming}
                className="mt-1.5 w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[14px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            {renameError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-error/30 bg-error-container/60 p-3 text-[13px] text-on-error-container"
              >
                {renameError}
              </div>
            )}

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRenameTarget(null)}
                disabled={renaming}
                className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low hover:text-on-surface disabled:opacity-50"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={renaming}
                className="rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
              >
                {renaming ? "Salvando..." : "Salvar nome"}
              </button>
            </div>
          </form>
        </div>
      )}

      {deleteTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-conference-title"
        >
          <div className="w-full max-w-md rounded-2xl border border-outline-variant bg-surface-lowest p-6 shadow-xl">
            <h2 id="delete-conference-title" className="text-base font-semibold text-on-surface">
              Excluir conferência
            </h2>
            <p className="mt-2 text-[13px] text-on-surface-variant">
              Confirma a exclusão da conferência{" "}
              <strong className="font-semibold text-on-surface">{deleteTarget.name}</strong>?
            </p>
            <p className="mt-2 rounded-lg border border-error/25 bg-error-container/50 p-3 text-[13px] text-on-error-container">
              Esta exclusão é permanente e removerá os itens, candidatos, pesquisas e eventos históricos desta conferência.
            </p>

            {deleteError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-error/40 bg-error-container p-3 text-[13px] text-on-error-container"
              >
                {deleteError}
              </div>
            )}

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                disabled={deleting}
                className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low hover:text-on-surface disabled:opacity-50"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={deleting}
                className="rounded-lg bg-error px-4 py-2 text-[13px] font-semibold text-white hover:opacity-90 disabled:opacity-50"
              >
                {deleting ? "Excluindo..." : "Excluir conferência"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
