import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  ExternalLink,
  FileCheck2,
  ListChecks,
  SkipForward,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import {
  clearItemDecision,
  getConference,
  getConferenceItem,
  getConferenceProgress,
  listAllConferenceItems,
  listItemCandidates,
  markItemPendingRevision,
  researchConferenceItem,
  saveItemDecision,
} from "../api/conferences";
import type {
  Candidate,
  Conference,
  ConferenceItem,
  ConferenceProgress,
  ItemDecisionRequest,
  ResearchItemRequest,
} from "../api/types";
import { CandidateCard } from "../components/CandidateCard";
import { ComplementarySearchBox } from "../components/ComplementarySearchBox";
import { ItemListModal, type ItemListFilterKey } from "../components/ItemListModal";
import { ManualDecisionModal } from "../components/ManualDecisionModal";
import {
  DECISION_TYPE_LABELS,
  REVIEW_STATUS_LABELS,
  SEARCH_STATUS_LABELS,
} from "../utils/sanitary";

export function ConferenceWorkspacePage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [conference, setConference] = useState<Conference | null>(null);
  const [progress, setProgress] = useState<ConferenceProgress | null>(null);
  const [orderedItems, setOrderedItems] = useState<ConferenceItem[]>([]);
  const [currentItem, setCurrentItem] = useState<ConferenceItem | null>(null);

  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [totalFound, setTotalFound] = useState(0);
  const [storedCandidates, setStoredCandidates] = useState(0);
  const [candidatePage, setCandidatePage] = useState(1);
  const [loadingMoreCandidates, setLoadingMoreCandidates] = useState(false);

  const [showSecondaryDetails, setShowSecondaryDetails] = useState(false);

  const [loadingPage, setLoadingPage] = useState(true);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [researching, setResearching] = useState(false);
  const [saving, setSaving] = useState(false);

  const [pageError, setPageError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const [itemListOpen, setItemListOpen] = useState(false);
  const [itemListInitialFilter, setItemListInitialFilter] =
    useState<ItemListFilterKey>("all");
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [manualModalError, setManualModalError] = useState<string | null>(null);

  const currentItemRef = useRef<ConferenceItem | null>(null);
  currentItemRef.current = currentItem;
  const selectionEpochRef = useRef(0);
  const savingRef = useRef(false);

  const loadCandidatesForItem = useCallback(
    async (confId: string, itemId: string, page = 1, append = false) => {
      if (append) {
        setLoadingMoreCandidates(true);
      } else {
        setLoadingCandidates(true);
      }
      try {
        const res = await listItemCandidates(confId, itemId, page, 20);
        setTotalFound(res.total_found);
        setStoredCandidates(res.stored_candidates);
        setCandidatePage(res.page);
        setCandidates((prev) => (append ? [...prev, ...res.candidates] : res.candidates));
      } catch (err) {
        setPageError(
          err instanceof Error ? err.message : "Erro ao carregar candidatos do item.",
        );
      } finally {
        setLoadingCandidates(false);
        setLoadingMoreCandidates(false);
      }
    },
    [],
  );

  const selectAndLoadItem = useCallback(
    async (confId: string, itemId: string) => {
      selectionEpochRef.current += 1;
      const epoch = selectionEpochRef.current;

      setSaveError(null);
      setActionNotice(null);
      setShowSecondaryDetails(false);
      setCandidates([]);
      setTotalFound(0);
      setStoredCandidates(0);
      setSearchParams({ item: itemId }, { replace: true });

      try {
        const detail = await getConferenceItem(confId, itemId);
        if (selectionEpochRef.current !== epoch) return;
        setCurrentItem(detail);
        setOrderedItems((prev) =>
          prev.map((row) => (row.id === detail.id ? detail : row)),
        );
        await loadCandidatesForItem(confId, itemId, 1, false);
      } catch (err) {
        if (selectionEpochRef.current !== epoch) return;
        setPageError(
          err instanceof Error ? err.message : "Erro ao carregar dados do item.",
        );
      }
    },
    [loadCandidatesForItem, setSearchParams],
  );

  const loadConferenceInitial = useCallback(async () => {
    if (!conferenceId) return;
    const epoch = selectionEpochRef.current;
    setLoadingPage(true);
    setPageError(null);
    try {
      const [conf, prog, allItems] = await Promise.all([
        getConference(conferenceId),
        getConferenceProgress(conferenceId),
        listAllConferenceItems(conferenceId),
      ]);
      setConference(conf);
      setProgress(prog);
      setOrderedItems(allItems);

      if (selectionEpochRef.current !== epoch) {
        return;
      }

      const listParam = searchParams.get("list");
      if (listParam === "pending" || listParam === "incomplete") {
        setItemListInitialFilter(listParam);
        setItemListOpen(true);
      }

      if (allItems.length === 0) {
        setCurrentItem(null);
        setLoadingPage(false);
        return;
      }

      const requestedItemId = searchParams.get("item");
      const target =
        allItems.find((i) => i.id === requestedItemId) ||
        allItems.find((i) => i.is_quoted && i.decision_type === "PENDING") ||
        allItems.find((i) => i.decision_type === "PENDING") ||
        allItems[0];

      setSearchParams({ item: target.id }, { replace: true });
      const detail = await getConferenceItem(conferenceId, target.id);
      if (selectionEpochRef.current !== epoch) {
        return;
      }
      setCurrentItem(detail);
      await loadCandidatesForItem(conferenceId, target.id, 1, false);
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Erro ao carregar a conferência.",
      );
    } finally {
      setLoadingPage(false);
    }
  }, [conferenceId, loadCandidatesForItem, searchParams, setSearchParams]);

  useEffect(() => {
    loadConferenceInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conferenceId]);

  useEffect(() => {
    if (!conferenceId || !progress?.search_running) return;
    const timer = window.setInterval(async () => {
      try {
        const nextProg = await getConferenceProgress(conferenceId);
        setProgress(nextProg);

        const activeItem = currentItemRef.current;
        if (
          activeItem &&
          (activeItem.search_status === "AWAITING_SEARCH" ||
            activeItem.search_status === "SEARCHING")
        ) {
          const refreshed = await getConferenceItem(conferenceId, activeItem.id);
          if (refreshed.search_status !== activeItem.search_status) {
            setCurrentItem(refreshed);
            setOrderedItems((prev) =>
              prev.map((row) => (row.id === refreshed.id ? refreshed : row)),
            );
            await loadCandidatesForItem(conferenceId, refreshed.id, 1, false);
          }
        }

        if (!nextProg.search_running) {
          const all = await listAllConferenceItems(conferenceId);
          setOrderedItems(all);
        }
      } catch {
        // Ignore transient polling failures
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [conferenceId, progress?.search_running, loadCandidatesForItem]);

  const currentIndex = useMemo(() => {
    if (!currentItem) return -1;
    return orderedItems.findIndex((i) => i.id === currentItem.id);
  }, [orderedItems, currentItem]);

  const prevItem = currentIndex > 0 ? orderedItems[currentIndex - 1] : null;
  const nextItem =
    currentIndex >= 0 && currentIndex < orderedItems.length - 1
      ? orderedItems[currentIndex + 1]
      : null;

  const nextPendingItem = useMemo(() => {
    if (orderedItems.length === 0 || currentIndex < 0) return null;
    for (let offset = 1; offset < orderedItems.length; offset += 1) {
      const idx = (currentIndex + offset) % orderedItems.length;
      const cand = orderedItems[idx];
      if (cand.decision_type === "PENDING" || cand.review_status === "PENDING_REVISION") {
        return cand;
      }
    }
    return null;
  }, [orderedItems, currentIndex]);

  async function refreshProgressAndSyncItem(updatedItem: ConferenceItem) {
    setCurrentItem(updatedItem);
    setOrderedItems((prev) =>
      prev.map((row) => (row.id === updatedItem.id ? updatedItem : row)),
    );
    if (conferenceId) {
      const nextProg = await getConferenceProgress(conferenceId);
      setProgress(nextProg);
    }
  }

  async function handleSelectAndAdvance(
    candidate: Candidate,
    decisionType: "REGISTERED" | "NOTIFIED",
  ) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    try {
      const updated = await saveItemDecision(conferenceId, currentItem.id, {
        decision_type: decisionType,
        candidate_id: candidate.id,
        model: candidate.models[0] || null,
        official_verified: false,
      });
      await refreshProgressAndSyncItem(updated);

      const targetNextId =
        updated.next_pending_item_id || nextPendingItem?.id || nextItem?.id || null;
      if (targetNextId && targetNextId !== updated.id) {
        await selectAndLoadItem(conferenceId, targetNextId);
        return;
      }
      setActionNotice("Decisão salva. Não há outros itens pendentes na sequência.");
    } catch (err) {
      setSaveError(
        err instanceof Error
          ? err.message
          : "Falha ao salvar a decisão. Tente novamente.",
      );
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleSaveManualDecision(payload: ItemDecisionRequest) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setManualModalError(null);
    setActionNotice(null);
    try {
      const updated = await saveItemDecision(conferenceId, currentItem.id, payload);
      setManualModalOpen(false);
      await refreshProgressAndSyncItem(updated);
      setActionNotice("Decisão manual salva com sucesso.");
    } catch (err) {
      setManualModalError(
        err instanceof Error
          ? err.message
          : "Falha ao salvar decisão manual. Os dados preenchidos foram mantidos.",
      );
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleSkipItem() {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    try {
      const updated = await markItemPendingRevision(conferenceId, currentItem.id);
      await refreshProgressAndSyncItem(updated);
      const targetId = updated.next_pending_item_id || nextItem?.id || null;
      if (targetId && targetId !== updated.id) {
        await selectAndLoadItem(conferenceId, targetId);
      } else {
        setActionNotice("Item marcado como pendente de revisão.");
      }
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Erro ao pular item.");
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleClearDecision() {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    try {
      const updated = await clearItemDecision(conferenceId, currentItem.id);
      await refreshProgressAndSyncItem(updated);
      setActionNotice("Decisão removida. Item retornou para pendente.");
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Erro ao limpar decisão.");
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleComplementaryResearch(payload: ResearchItemRequest) {
    if (!conferenceId || !currentItem) return;
    setResearching(true);
    setPageError(null);
    setActionNotice(null);
    try {
      const updated = await researchConferenceItem(conferenceId, currentItem.id, payload);
      await refreshProgressAndSyncItem(updated);
      await loadCandidatesForItem(conferenceId, currentItem.id, 1, false);
      setActionNotice("Pesquisa complementar concluída.");
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Erro ao executar pesquisa complementar.",
      );
    } finally {
      setResearching(false);
    }
  }

  const summary = progress?.summary;
  const totalDenominator =
    summary && summary.quoted_items > 0
      ? summary.quoted_items
      : summary?.total_items ?? orderedItems.length;
  const decidedNumerator =
    summary && summary.quoted_items > 0
      ? summary.quoted_decided
      : orderedItems.filter((i) => i.decision_type !== "PENDING").length;
  const completionPct =
    totalDenominator > 0 ? Math.round((decidedNumerator / totalDenominator) * 100) : 0;

  const hasExtraProposalMetadata = Boolean(
    currentItem?.extra_manufacturer ||
      currentItem?.extra_model ||
      currentItem?.extra_commercial_code,
  );

  return (
    <div className="min-h-screen bg-surface pb-16">
      <header className="sticky top-0 z-40 border-b border-outline-variant bg-surface-lowest/95 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-3 px-4 md:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => navigate("/")}
              className="shrink-0 text-base font-semibold tracking-tight text-primary hover:text-primary-container"
            >
              MSLookup
            </button>
            <span className="hidden rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11px] font-semibold tracking-wider text-outline uppercase sm:inline-block">
              Conferência
            </span>
            {conference && (
              <span className="hidden truncate text-[13px] font-medium text-on-surface-variant md:inline-block">
                {conference.name}
              </span>
            )}
          </div>

          <div
            data-testid="completion-progress"
            className="font-mono-tabular flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-low px-3 py-1 text-[12px] text-on-surface-variant"
          >
            <strong className="text-on-surface">{decidedNumerator}</strong>
            <span>de {totalDenominator}</span>
            <span className="hidden sm:inline">
              {summary && summary.quoted_items > 0 ? "cotados concluídos" : "concluídos"}
            </span>
            <span className="font-semibold text-primary">({completionPct}%)</span>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setItemListInitialFilter("all");
                setItemListOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
            >
              <ClipboardList className="h-4 w-4" />
              <span>Ver lista de itens</span>
            </button>

            <Link
              to={`/conferences/${conferenceId}/review`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[13px] font-medium text-on-surface hover:bg-surface-low"
            >
              <FileCheck2 className="h-4 w-4 text-primary" />
              <span className="hidden sm:inline">Revisão e exportação</span>
            </Link>
          </div>
        </div>
      </header>

      {progress?.search_running && (
        <div
          role="status"
          aria-live="polite"
          className="border-b border-outline-variant bg-surface-lowest px-4 py-2"
        >
          <div className="mx-auto flex max-w-[780px] flex-wrap items-center justify-between gap-3 text-[12px]">
            <span className="font-medium text-on-surface">
              Pesquisando base ANVISA:{" "}
              <strong className="font-mono-tabular">
                {progress.search_processed} / {progress.search_total}
              </strong>
            </span>
            <div className="h-1.5 w-44 overflow-hidden rounded-full bg-surface-container">
              <div
                className="h-full bg-primary transition-all"
                style={{
                  width: `${
                    progress.search_total > 0
                      ? Math.min(
                          100,
                          Math.round(
                            (progress.search_processed / progress.search_total) * 100,
                          ),
                        )
                      : 0
                  }%`,
                }}
              />
            </div>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-[780px] px-4 py-7 md:px-6">
        {pageError && (
          <div
            role="alert"
            className="mb-5 flex items-start gap-2 rounded-xl border border-error/30 bg-error-container/70 p-4 text-[13px] text-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{pageError}</span>
          </div>
        )}

        {saveError && (
          <div
            role="alert"
            className="mb-5 flex items-start gap-2 rounded-xl border border-error/30 bg-error-container/70 p-4 text-[13px] text-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{saveError}</span>
          </div>
        )}

        {actionNotice && (
          <div className="mb-5 flex items-start gap-2 rounded-xl border border-tertiary/25 bg-tertiary-fixed/70 p-3.5 text-[13px] text-tertiary">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{actionNotice}</span>
          </div>
        )}

        {loadingPage ? (
          <div className="rounded-xl border border-outline-variant bg-surface-lowest p-10 text-center text-[14px] text-on-surface-variant shadow-xs">
            Carregando conferência...
          </div>
        ) : !currentItem ? (
          <div className="rounded-xl border border-outline-variant bg-surface-lowest p-10 text-center text-[14px] text-on-surface-variant shadow-xs">
            Nenhum item encontrado nesta conferência.
          </div>
        ) : (
          <div className="space-y-6">
            <nav
              aria-label="Navegação entre itens"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-outline-variant bg-surface-lowest px-4 py-2.5 text-[13px] text-on-surface-variant shadow-xs"
            >
              <button
                type="button"
                disabled={!prevItem || saving}
                onClick={() =>
                  prevItem && conferenceId && selectAndLoadItem(conferenceId, prevItem.id)
                }
                className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium transition-colors hover:bg-surface-low hover:text-primary disabled:opacity-40"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Item anterior</span>
              </button>

              <div
                data-testid="sequence-position"
                className="font-mono-tabular rounded-full border border-outline-variant bg-surface-low px-3 py-1 text-[12px] text-on-surface-variant"
              >
                Posição{" "}
                <strong className="text-on-surface">{currentIndex + 1}</strong> /{" "}
                {orderedItems.length}
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleSkipItem}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface disabled:opacity-40"
                >
                  <SkipForward className="h-4 w-4" />
                  <span>Pular item</span>
                </button>

                <button
                  type="button"
                  disabled={!nextItem || saving}
                  onClick={() =>
                    nextItem && conferenceId && selectAndLoadItem(conferenceId, nextItem.id)
                  }
                  className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 font-medium transition-colors hover:bg-surface-low hover:text-primary disabled:opacity-40"
                >
                  <span>Próximo</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </nav>

            <section className="rounded-xl border border-outline-variant bg-surface-lowest p-7 shadow-xs">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    data-testid="hero-item-number"
                    className="font-mono-tabular rounded border border-primary/20 bg-primary-fixed/60 px-2.5 py-0.5 text-[12px] font-semibold tracking-wider text-primary uppercase"
                  >
                    Item {currentItem.item_number}
                  </span>

                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                      currentItem.is_quoted
                        ? "bg-surface-container text-on-surface"
                        : "bg-surface-low text-outline"
                    }`}
                  >
                    {currentItem.is_quoted ? "Cotado" : "Não cotado"}
                  </span>

                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                      currentItem.decision_type === "PENDING"
                        ? "bg-amber-100 text-amber-900"
                        : "bg-tertiary-fixed text-tertiary"
                    }`}
                  >
                    {DECISION_TYPE_LABELS[currentItem.decision_type] ||
                      currentItem.decision_type}
                  </span>

                  {currentItem.review_status === "PENDING_REVISION" && (
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                      {REVIEW_STATUS_LABELS.PENDING_REVISION}
                    </span>
                  )}
                </div>

                {currentItem.base_change_alert && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-950">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                    <span>{currentItem.base_change_alert}</span>
                  </div>
                )}

                <h1 className="text-[22px] leading-snug font-semibold tracking-tight text-on-surface break-words">
                  {currentItem.description}
                </h1>

                <div className="flex flex-wrap items-baseline gap-2 rounded-lg border border-outline-variant/70 bg-surface-low px-4 py-2.5">
                  <span className="text-[13px] font-medium text-on-surface-variant">
                    Marca ofertada:
                  </span>
                  <span className="text-[16px] font-semibold text-on-surface">
                    {currentItem.offered_brand || "Não informada"}
                  </span>
                </div>

                {(currentItem.quantity ||
                  currentItem.unit ||
                  currentItem.unit_price ||
                  hasExtraProposalMetadata) && (
                  <div className="border-t border-outline-variant/70 pt-3">
                    <div className="font-mono-tabular flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-on-surface-variant">
                      {currentItem.quantity && <span>Qtd: {currentItem.quantity}</span>}
                      {currentItem.unit && <span>Unidade: {currentItem.unit}</span>}
                      {currentItem.unit_price && (
                        <span>Valor unitário: R$ {currentItem.unit_price}</span>
                      )}

                      {hasExtraProposalMetadata && (
                        <button
                          type="button"
                          onClick={() => setShowSecondaryDetails((prev) => !prev)}
                          className="inline-flex items-center gap-1 font-sans text-[12px] font-medium text-secondary hover:text-primary"
                        >
                          <span>
                            {showSecondaryDetails
                              ? "Ocultar detalhes da planilha"
                              : "Detalhes da planilha"}
                          </span>
                          {showSecondaryDetails ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>
                      )}
                    </div>

                    {showSecondaryDetails && hasExtraProposalMetadata && (
                      <div className="mt-2.5 grid grid-cols-1 gap-2 rounded-lg border border-outline-variant/60 bg-surface-low p-3 text-[12px] text-on-surface-variant sm:grid-cols-3">
                        {currentItem.extra_manufacturer && (
                          <div>
                            <span className="block text-[10px] font-semibold text-outline uppercase">
                              Fabricante informado
                            </span>
                            <span className="text-on-surface">
                              {currentItem.extra_manufacturer}
                            </span>
                          </div>
                        )}
                        {currentItem.extra_model && (
                          <div>
                            <span className="block text-[10px] font-semibold text-outline uppercase">
                              Modelo informado
                            </span>
                            <span className="text-on-surface">{currentItem.extra_model}</span>
                          </div>
                        )}
                        {currentItem.extra_commercial_code && (
                          <div>
                            <span className="block text-[10px] font-semibold text-outline uppercase">
                              Código comercial
                            </span>
                            <span className="font-mono-tabular text-on-surface">
                              {currentItem.extra_commercial_code}
                            </span>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </section>

            {currentItem.decision_type !== "PENDING" && (
              <section
                data-testid="saved-decision-banner"
                className="space-y-3 rounded-xl border border-tertiary/35 bg-surface-lowest p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-tertiary-fixed px-2 py-0.5 text-[11px] font-semibold text-tertiary">
                        Decisão salva:{" "}
                        {DECISION_TYPE_LABELS[currentItem.decision_type] ||
                          currentItem.decision_type}
                      </span>
                      {currentItem.official_verified && (
                        <span className="rounded bg-primary-fixed px-2 py-0.5 text-[11px] font-semibold text-primary">
                          Consulta oficial confirmada
                        </span>
                      )}
                      {currentItem.manual_unverified && (
                        <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                          Registro manual não localizado na base local
                        </span>
                      )}
                    </div>
                    <p className="font-mono-tabular text-[13px] text-on-surface">
                      {currentItem.export_preview_text}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleClearDecision}
                      className="inline-flex items-center gap-1 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Limpar</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setManualModalError(null);
                        setManualModalOpen(true);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-primary bg-surface-lowest px-3 py-1.5 text-[12px] font-semibold text-primary hover:bg-surface-low"
                    >
                      <span>Corrigir decisão</span>
                    </button>
                  </div>
                </div>
              </section>
            )}

            <section className="space-y-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2 px-1">
                <div>
                  <h2 className="text-base font-semibold tracking-tight text-on-surface">
                    {totalFound === 0
                      ? "Nenhum candidato encontrado."
                      : totalFound === 1
                        ? "1 registro encontrado para este produto"
                        : `${totalFound} registros encontrados para este produto`}
                  </h2>
                  <p className="mt-0.5 text-[13px] text-on-surface-variant">
                    {totalFound > 0
                      ? `Expanda um candidato e clique em "Selecionar e avançar" para registrar diretamente.${
                          totalFound > candidates.length
                            ? ` Exibindo ${candidates.length} de ${totalFound} encontrados.`
                            : ""
                        }`
                      : `Estado da pesquisa: ${
                          SEARCH_STATUS_LABELS[currentItem.search_status] ||
                          currentItem.search_status
                        }.`}
                  </p>
                </div>
              </div>

              {loadingCandidates ? (
                <div className="rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center text-[13px] text-on-surface-variant shadow-xs">
                  Carregando registros candidatos...
                </div>
              ) : candidates.length > 0 ? (
                <div className="space-y-3">
                  {candidates.map((cand) => {
                    const isSelected = currentItem.selected_candidate_id === cand.id;
                    const defaultDecisionType: "REGISTERED" | "NOTIFIED" =
                      currentItem.selected_candidate_id === cand.id &&
                      currentItem.decision_type === "NOTIFIED"
                        ? "NOTIFIED"
                        : "REGISTERED";
                    return (
                      <CandidateCard
                        key={cand.id}
                        candidate={cand}
                        isSelected={isSelected}
                        saving={saving}
                        defaultDecisionType={defaultDecisionType}
                        onSelectAndAdvance={handleSelectAndAdvance}
                      />
                    );
                  })}

                  {candidates.length < storedCandidates && (
                    <div className="flex justify-center pt-1">
                      <button
                        type="button"
                        disabled={loadingMoreCandidates}
                        onClick={() =>
                          conferenceId &&
                          loadCandidatesForItem(
                            conferenceId,
                            currentItem.id,
                            candidatePage + 1,
                            true,
                          )
                        }
                        className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface shadow-xs hover:bg-surface-low disabled:opacity-50"
                      >
                        {loadingMoreCandidates
                          ? "Carregando mais..."
                          : `Carregar mais registros (${candidates.length} de ${storedCandidates})`}
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="space-y-4 rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center shadow-xs">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-surface-low text-primary">
                    <ListChecks className="h-5 w-5" />
                  </div>
                  <div className="space-y-1.5">
                    <h3 className="text-[15px] font-semibold text-on-surface">
                      Nenhum candidato encontrado.
                    </h3>
                    <p className="mx-auto max-w-lg text-[13px] text-on-surface-variant">
                      A ausência de candidatos na base local não significa isenção nem irregularidade sanitária. Utilize a pesquisa complementar, consulte diretamente o portal da Anvisa ou defina o enquadramento manualmente.
                    </p>
                  </div>
                  <div className="flex justify-center">
                    <a
                      href="https://consultas.anvisa.gov.br/#/saude/"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2 text-[13px] font-medium text-secondary hover:bg-surface-low hover:text-primary"
                    >
                      <span>Consultar na Anvisa</span>
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </div>
                </div>
              )}

              <ComplementarySearchBox
                key={currentItem.id}
                defaultExpanded={currentItem.candidate_count === 0}
                loading={researching}
                onSearch={handleComplementaryResearch}
              />

              <button
                type="button"
                onClick={() => {
                  setManualModalError(null);
                  setManualModalOpen(true);
                }}
                className="group flex w-full items-center justify-between gap-4 rounded-xl border border-outline-variant bg-surface-lowest p-5 text-left shadow-xs transition-colors hover:border-primary"
              >
                <div className="flex items-start gap-3.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-outline-variant bg-surface-low text-on-surface-variant group-hover:text-primary">
                    <SlidersHorizontal className="h-4 w-4" />
                  </div>
                  <div>
                    <span className="block text-[15px] font-semibold text-on-surface group-hover:text-primary">
                      Definir manualmente
                    </span>
                    <span className="mt-0.5 block text-[13px] text-on-surface-variant">
                      Informe registro, notificação, isenção, não aplicabilidade ou outra informação para o relatório.
                    </span>
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 shrink-0 text-outline group-hover:text-primary" />
              </button>
            </section>
          </div>
        )}
      </main>

      {conferenceId && currentItem && (
        <ManualDecisionModal
          open={manualModalOpen}
          item={currentItem}
          saving={saving}
          errorMessage={manualModalError}
          onClose={() => setManualModalOpen(false)}
          onSubmit={handleSaveManualDecision}
        />
      )}

      {conferenceId && (
        <ItemListModal
          open={itemListOpen}
          conferenceId={conferenceId}
          currentItemId={currentItem?.id}
          initialFilter={itemListInitialFilter}
          onClose={() => {
            setItemListOpen(false);
            if (searchParams.get("list")) {
              const nextParams = new URLSearchParams(searchParams);
              nextParams.delete("list");
              setSearchParams(nextParams, { replace: true });
            }
          }}
          onSelectItem={(itemId) => selectAndLoadItem(conferenceId, itemId)}
        />
      )}
    </div>
  );
}
