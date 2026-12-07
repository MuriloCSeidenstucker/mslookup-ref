import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Download,
  FileCheck2,
  Flag,
  ListChecks,
  Play,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";
import {
  clearItemDecision,
  exportConferenceExcel,
  getConference,
  getConferenceItem,
  getConferenceProgress,
  listAllConferenceItems,
  listConferenceItems,
  listItemCandidates,
  markItemPendingRevision,
  researchConferenceItem,
  saveItemDecision,
  startConferenceSearch,
  updateItemDomain,
} from "../api/conferences";
import { getConferenceItemOperationalReferences } from "../api/operationalMemory";
import type {
  Candidate,
  Conference,
  ConferenceItem,
  ConferenceItemOperationalReference,
  ConferenceItemOperationalReferencesResponse,
  ConferenceProgress,
  ItemDecisionRequest,
  ItemDomain,
  PresentationMatchDetail,
  ResearchItemRequest,
  SanitaryDecisionType,
} from "../api/types";
import { CandidateCard } from "../components/CandidateCard";
import {
  ComplementarySearchBox,
  extractEditableSearchDefaults,
} from "../components/ComplementarySearchBox";
import { ContextualCommercialModal } from "../components/ContextualCommercialModal";
import { GroupedDrugCandidatesList } from "../components/GroupedDrugCandidatesList";
import { ItemListModal, type ItemListFilterKey } from "../components/ItemListModal";
import {
  ManualDecisionModal,
  type ManualDecisionPrefill,
} from "../components/ManualDecisionModal";
import { OperationalMemoryReferencesCard } from "../components/OperationalMemoryReferencesCard";
import {
  DECISION_SOURCE_LABELS,
  DECISION_TYPE_LABELS,
  REVIEW_STATUS_LABELS,
  SEARCH_STATUS_LABELS,
} from "../utils/sanitary";

const FILTER_LABELS: Record<ItemListFilterKey, string> = {
  all: "Todos",
  pending: "Pendentes",
  decided: "Concluídos",
  no_candidates: "Sem candidatos",
  quoted: "Apenas cotados",
  pending_revision: "Pendente de revisão",
  incomplete: "Dados incompletos",
};

const ITEM_DOMAIN_LABELS: Record<ItemDomain, string> = {
  MEDICATION: "Medicamento",
  MEDICAL_DEVICE: "Dispositivo médico",
  INDETERMINATE: "Domínio indeterminado",
};

function matchesListFilter(item: ConferenceItem, filterKey: ItemListFilterKey): boolean {
  if (filterKey === "pending") {
    return item.decision_type === "PENDING" || item.review_status === "PENDING_REVISION";
  }
  if (filterKey === "decided") return item.decision_type !== "PENDING";
  if (filterKey === "no_candidates") return item.search_status === "NOT_FOUND";
  if (filterKey === "quoted") return item.is_quoted;
  if (filterKey === "pending_revision") return item.review_status === "PENDING_REVISION";
  if (filterKey === "incomplete") return item.has_incomplete_data;
  return true;
}

export function ConferenceWorkspacePage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [conference, setConference] = useState<Conference | null>(null);
  const [progress, setProgress] = useState<ConferenceProgress | null>(null);
  const [orderedItems, setOrderedItems] = useState<ConferenceItem[]>([]);
  const [currentItem, setCurrentItem] = useState<ConferenceItem | null>(null);
  const [activeNavFilter, setActiveNavFilter] = useState<ItemListFilterKey>("all");

  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [totalFound, setTotalFound] = useState(0);
  const [storedCandidates, setStoredCandidates] = useState(0);
  const [loadingMoreCandidates, setLoadingMoreCandidates] = useState(false);

  const [showSecondaryDetails, setShowSecondaryDetails] = useState(false);
  const [jumpNumberInput, setJumpNumberInput] = useState("");
  const [jumpError, setJumpError] = useState<string | null>(null);
  const [exportingExcel, setExportingExcel] = useState(false);

  const [loadingPage, setLoadingPage] = useState(true);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [researching, setResearching] = useState(false);
  const [startingBatchSearch, setStartingBatchSearch] = useState(false);
  const [saving, setSaving] = useState(false);

  const [pageError, setPageError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const [itemListOpen, setItemListOpen] = useState(false);
  const [itemListInitialFilter, setItemListInitialFilter] =
    useState<ItemListFilterKey>("all");
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [manualModalError, setManualModalError] = useState<string | null>(null);
  const [manualPrefill, setManualPrefill] = useState<ManualDecisionPrefill | null>(
    null,
  );
  const [contextualModalOpen, setContextualModalOpen] = useState(false);
  const [operationalRefs, setOperationalRefs] =
    useState<ConferenceItemOperationalReferencesResponse | null>(null);
  const [loadingOperationalRefs, setLoadingOperationalRefs] = useState(false);

  const currentItemRef = useRef<ConferenceItem | null>(null);
  currentItemRef.current = currentItem;
  const selectionEpochRef = useRef(0);
  const savingRef = useRef(false);

  useEffect(() => {
    function handleBeforeUnload(e: BeforeUnloadEvent) {
      if (saving) {
        e.preventDefault();
        e.returnValue = "";
      }
    }
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [saving]);

  const loadCandidatesForItem = useCallback(
    async (
      confId: string,
      itemId: string,
      targetLimit = 5,
      append = false,
    ) => {
      if (append) {
        setLoadingMoreCandidates(true);
      } else {
        setLoadingCandidates(true);
      }
      try {
        const res = await listItemCandidates(confId, itemId, 1, targetLimit);
        setTotalFound(res.total_found);
        setStoredCandidates(res.stored_candidates);
        setCandidates(res.candidates);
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
      if (savingRef.current) return;
      selectionEpochRef.current += 1;
      const epoch = selectionEpochRef.current;

      setSaveError(null);
      setJumpError(null);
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
        await loadCandidatesForItem(
          confId,
          itemId,
          detail.item_domain === "MEDICATION" ? 50 : 5,
          false,
        );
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
        setActiveNavFilter(listParam);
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
      await loadCandidatesForItem(
        conferenceId,
        target.id,
        detail.item_domain === "MEDICATION" ? 50 : 5,
        false,
      );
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
    if (!conferenceId || !currentItem?.id) {
      setOperationalRefs(null);
      return;
    }
    let cancelled = false;
    setLoadingOperationalRefs(true);
    getConferenceItemOperationalReferences(conferenceId, currentItem.id)
      .then((res) => {
        if (!cancelled) setOperationalRefs(res);
      })
      .catch(() => {
        if (!cancelled) setOperationalRefs(null);
      })
      .finally(() => {
        if (!cancelled) setLoadingOperationalRefs(false);
      });
    return () => {
      cancelled = true;
    };
  }, [
    conferenceId,
    currentItem?.id,
    currentItem?.decision_type,
    currentItem?.selected_registration_number,
    currentItem?.brand_divergence_status,
  ]);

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
            await loadCandidatesForItem(
              conferenceId,
              refreshed.id,
              refreshed.item_domain === "MEDICATION" ? 50 : 5,
              false,
            );
          }
        }

        if (!nextProg.search_running) {
          const all = await listAllConferenceItems(conferenceId);
          setOrderedItems(all);
          if (activeItem) {
            const refreshed = await getConferenceItem(conferenceId, activeItem.id);
            setCurrentItem(refreshed);
            await loadCandidatesForItem(
              conferenceId,
              refreshed.id,
              refreshed.item_domain === "MEDICATION" ? 50 : 5,
              false,
            );
          }
        }
      } catch {
        // Ignore transient polling failures
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [conferenceId, progress?.search_running, loadCandidatesForItem]);

  const navItems = useMemo(() => {
    if (activeNavFilter === "all") return orderedItems;
    const filtered = orderedItems.filter((item) =>
      matchesListFilter(item, activeNavFilter),
    );
    if (currentItem && !filtered.some((i) => i.id === currentItem.id)) {
      return orderedItems;
    }
    return filtered;
  }, [orderedItems, activeNavFilter, currentItem]);

  const currentIndex = useMemo(() => {
    if (!currentItem) return -1;
    return navItems.findIndex((i) => i.id === currentItem.id);
  }, [navItems, currentItem]);

  const prevItem = currentIndex > 0 ? navItems[currentIndex - 1] : null;
  const nextItem =
    currentIndex >= 0 && currentIndex < navItems.length - 1
      ? navItems[currentIndex + 1]
      : null;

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

  function isCandidateSelected(cand: Candidate): boolean {
    if (!currentItem || currentItem.decision_type === "PENDING") return false;
    if (currentItem.selected_candidate_id) {
      return currentItem.selected_candidate_id === cand.id;
    }
    return (
      currentItem.decision_source === "CANDIDATE_SELECTION" &&
      currentItem.selected_registration_number === cand.registration_number
    );
  }

  async function handleSaveCandidateDecision(
    candidate: Candidate,
    decisionType: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED",
    presentation?: PresentationMatchDetail,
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
        presentation_registration_number:
          presentation?.presentation_registration_number || null,
        presentation_id: presentation?.presentation_id || null,
        presentation_description: presentation?.original_description || null,
        official_verified: false,
      });
      await refreshProgressAndSyncItem(updated);
      const presSuffix = updated.selected_presentation_registration_number
        ? ` (apres. ${updated.selected_presentation_registration_number})`
        : "";
      setActionNotice(
        `Decisão gravada para o Item ${updated.item_number}: registro ${updated.selected_registration_number}${presSuffix} incluído para exportação.`,
      );
    } catch (err) {
      setSaveError(
        err instanceof Error
          ? err.message
          : "Falha ao salvar a seleção. A decisão anterior não foi alterada.",
      );
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleToggleCandidateSelect(
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    const samePresSelected =
      presentation &&
      isCandidateSelected(candidate) &&
      currentItem.selected_presentation_registration_number ===
        presentation.presentation_registration_number;
    if ((!presentation && isCandidateSelected(candidate)) || samePresSelected) {
      await handleClearDecision();
      return;
    }
    const existingType = currentItem.decision_type;
    const fallbackType =
      candidate.candidate_domain === "MEDICATION" ? "REGISTERED" : "NUMBER_PROVIDED";
    const targetType: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED" =
      existingType === "REGISTERED" || existingType === "NOTIFIED"
        ? existingType
        : fallbackType;
    await handleSaveCandidateDecision(candidate, targetType, presentation);
  }

  async function handleChangeItemDomain(nextDomain: ItemDomain) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    try {
      const updated = await updateItemDomain(
        conferenceId,
        currentItem.id,
        nextDomain,
      );
      await refreshProgressAndSyncItem(updated);
      setActionNotice(
        `Domínio do Item ${updated.item_number} atualizado para ${
          ITEM_DOMAIN_LABELS[nextDomain] || nextDomain
        }. Execute a pesquisa para atualizar os candidatos.`,
      );
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : "Falha ao atualizar domínio do item.",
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
      setManualPrefill(null);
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

  function handleUseOperationalReference(ref: ConferenceItemOperationalReference) {
    if (!ref.can_direct_reuse) return;
    const targetType: SanitaryDecisionType =
      ref.sanitary_category === "REGISTERED" || ref.sanitary_category === "NOTIFIED"
        ? (ref.sanitary_category as SanitaryDecisionType)
        : "NUMBER_PROVIDED";
    setManualModalError(null);
    setManualPrefill({
      decision_type: targetType,
      registration_number: ref.registration_number,
      holder_name: ref.current_holder_name || null,
      notes: `Reutilização assistida da memória operacional (${
        ref.source_conference_name || "histórico"
      }${ref.source_item_number ? ` · Item ${ref.source_item_number}` : ""}).`,
    });
    setManualModalOpen(true);
  }

  async function handleMarkPendingRevision() {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    try {
      const updated = await markItemPendingRevision(conferenceId, currentItem.id);
      await refreshProgressAndSyncItem(updated);
      setActionNotice(`Item ${updated.item_number} marcado como pendente de revisão.`);
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : "Erro ao marcar item para revisão.",
      );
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
      setActionNotice("Seleção removida. O item retornou para pendente.");
    } catch (err) {
      setSaveError(
        err instanceof Error
          ? err.message
          : "Erro ao remover a seleção. Tente novamente.",
      );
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
      await loadCandidatesForItem(
        conferenceId,
        currentItem.id,
        updated.item_domain === "MEDICATION" ? 50 : 5,
        false,
      );
      setActionNotice("Pesquisa complementar concluída.");
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Erro ao executar pesquisa complementar.",
      );
    } finally {
      setResearching(false);
    }
  }

  async function handleQuickExportExcel() {
    if (!conferenceId || exportingExcel) return;
    setExportingExcel(true);
    setPageError(null);
    try {
      const { blob, filename } = await exportConferenceExcel(conferenceId, {
        conferenceName: conference?.name,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setActionNotice(`Planilha "${filename}" exportada com as decisões salvas até o momento.`);
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Erro ao exportar planilha Excel.",
      );
    } finally {
      setExportingExcel(false);
    }
  }

  async function handleStartRemainingBatchSearch() {
    if (!conferenceId || startingBatchSearch || progress?.search_running) return;
    setStartingBatchSearch(true);
    setPageError(null);
    try {
      await startConferenceSearch(conferenceId, {
        only_selected: true,
        only_unsearched: true,
        run_async: true,
      });
      const nextProg = await getConferenceProgress(conferenceId);
      setProgress(nextProg);
      setActionNotice("Pesquisa em lote iniciada para os itens pendentes.");
    } catch (err) {
      setPageError(
        err instanceof Error
          ? err.message
          : "Não foi possível iniciar a pesquisa em lote.",
      );
    } finally {
      setStartingBatchSearch(false);
    }
  }

  async function handleJumpToItem(e: FormEvent) {
    e.preventDefault();
    if (!conferenceId || savingRef.current) return;
    const rawTarget = jumpNumberInput.trim();
    if (!rawTarget) {
      setJumpError("Informe o número original do item.");
      return;
    }
    setJumpError(null);

    let match = orderedItems.find(
      (item) => item.item_number.trim().toLowerCase() === rawTarget.toLowerCase(),
    );

    if (!match) {
      try {
        const res = await listConferenceItems(conferenceId, {
          item_number: rawTarget,
          page: 1,
          page_size: 1,
        });
        match = res.items.find(
          (item) => item.item_number.trim().toLowerCase() === rawTarget.toLowerCase(),
        );
      } catch {
        // Handled below as not found
      }
    }

    if (!match) {
      setJumpError(`Item "${rawTarget}" não encontrado nesta conferência.`);
      return;
    }

    if (activeNavFilter !== "all" && !matchesListFilter(match, activeNavFilter)) {
      setActiveNavFilter("all");
    }
    setJumpNumberInput("");
    await selectAndLoadItem(conferenceId, match.id);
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
  const pendingCount = Math.max(0, totalDenominator - decidedNumerator);
  const completionPct =
    totalDenominator > 0 ? Math.round((decidedNumerator / totalDenominator) * 100) : 0;

  const bySearch = summary?.by_search_status || {};
  const awaitingSearchCount =
    summary?.selected_awaiting_search ?? bySearch.AWAITING_SEARCH ?? 0;
  const searchErrorsCount =
    summary?.selected_search_error ?? bySearch.SEARCH_ERROR ?? 0;
  const searchedCount =
    (bySearch.CANDIDATES_AVAILABLE ?? 0) +
    (bySearch.INSUFFICIENT_MATCH ?? 0) +
    (bySearch.NOT_FOUND ?? 0);

  const hasExtraProposalMetadata = Boolean(
    currentItem?.extra_manufacturer ||
      currentItem?.extra_model ||
      currentItem?.extra_commercial_code,
  );

  const searchDefaults = useMemo(() => {
    if (!currentItem) return { query: "", brand: "" };
    return extractEditableSearchDefaults(
      currentItem.search_terms_used,
      currentItem.description,
      currentItem.offered_brand,
    );
  }, [currentItem]);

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
              ({completionPct}% • {pendingCount} {pendingCount === 1 ? "pendente" : "pendentes"})
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              aria-label="Ver lista de itens"
              onClick={() => {
                setItemListInitialFilter(activeNavFilter);
                setItemListOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
            >
              <ClipboardList className="h-4 w-4" />
              <span className="hidden md:inline">Lista de itens</span>
            </button>

            <Link
              to={`/conferences/${conferenceId}/review`}
              aria-label="Revisão e exportação"
              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[13px] font-medium text-on-surface hover:bg-surface-low"
            >
              <FileCheck2 className="h-4 w-4 text-primary" />
              <span className="hidden sm:inline">Revisão</span>
            </Link>

            <button
              type="button"
              data-testid="quick-export-excel-btn"
              disabled={exportingExcel || !conferenceId}
              onClick={handleQuickExportExcel}
              title="Baixar planilha Excel com os registros já preenchidos no MSLookup"
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-[13px] font-semibold text-white transition-colors hover:bg-primary-container disabled:opacity-50"
            >
              <Download className="h-4 w-4" />
              <span>
                {exportingExcel ? "Exportando..." : "Exportar planilha Excel"}
              </span>
            </button>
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

      {!progress?.search_running && (awaitingSearchCount > 0 || searchErrorsCount > 0) && (
        <div className="border-b border-outline-variant bg-surface-low/80 px-4 py-2.5">
          <div className="mx-auto flex max-w-[780px] flex-wrap items-center justify-between gap-3 text-[12px]">
            <div className="flex flex-wrap items-center gap-2 text-on-surface-variant">
              {awaitingSearchCount > 0 && (
                <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                  {awaitingSearchCount} aguardando pesquisa
                </span>
              )}
              {searchedCount > 0 && (
                <span className="rounded bg-surface-lowest px-2 py-0.5">
                  {searchedCount} já pesquisados
                </span>
              )}
              {searchErrorsCount > 0 && (
                <span className="rounded bg-error-container px-2 py-0.5 font-semibold text-on-error-container">
                  {searchErrorsCount} com falha
                </span>
              )}
            </div>

            <button
              type="button"
              disabled={startingBatchSearch}
              onClick={handleStartRemainingBatchSearch}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-[12px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              <span>
                {startingBatchSearch
                  ? "Iniciando pesquisa..."
                  : awaitingSearchCount > 0 && searchedCount === 0
                    ? "Executar pesquisa em lote"
                    : "Retomar pesquisa pendente"}
              </span>
            </button>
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
            <div
              data-testid="conference-guidance-line"
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-outline-variant/60 bg-surface-lowest px-3.5 py-2 text-[12px] text-on-surface-variant"
            >
              <span>
                Ao clicar em <strong className="text-on-surface">Selecionar registro</strong>, o MSLookup grava a escolha diretamente neste item para inclusão em <strong className="text-on-surface">Exportar planilha Excel</strong> (não é necessário concluir todos os itens para exportar).
              </span>
            </div>

            <nav
              aria-label="Navegação entre itens"
              className="space-y-2 rounded-xl border border-outline-variant bg-surface-lowest px-4 py-3 text-[13px] text-on-surface-variant shadow-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  disabled={!prevItem || saving}
                  onClick={() =>
                    prevItem && conferenceId && selectAndLoadItem(conferenceId, prevItem.id)
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 font-medium text-on-surface transition-colors hover:bg-surface-low disabled:opacity-40"
                >
                  <ArrowLeft className="h-4 w-4" />
                  <span>Item anterior</span>
                </button>

                <div className="flex flex-wrap items-center gap-2">
                  <span
                    data-testid="nav-item-number"
                    className="font-mono-tabular rounded-md border border-primary/25 bg-primary-fixed/70 px-2.5 py-1 text-[13px] font-semibold text-primary"
                  >
                    Item {currentItem.item_number}
                  </span>
                  <span
                    data-testid="sequence-position"
                    className="font-mono-tabular text-[11px] text-on-surface-variant"
                  >
                    Posição {currentIndex + 1} de {navItems.length}
                  </span>
                </div>

                <button
                  type="button"
                  disabled={!nextItem || saving}
                  onClick={() =>
                    nextItem && conferenceId && selectAndLoadItem(conferenceId, nextItem.id)
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-1.5 font-semibold text-white transition-colors hover:bg-primary-container disabled:opacity-40"
                >
                  <span>Próximo item</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-outline-variant/50 pt-2">
                <form
                  onSubmit={handleJumpToItem}
                  className="flex flex-wrap items-center gap-1.5"
                >
                  <label className="inline-flex items-center gap-1.5 text-[12px] text-on-surface-variant">
                    <span>Ir ao item</span>
                    <input
                      type="text"
                      value={jumpNumberInput}
                      disabled={saving}
                      onChange={(e) => {
                        setJumpNumberInput(e.target.value);
                        if (jumpError) setJumpError(null);
                      }}
                      placeholder="Nº original"
                      aria-label="Ir ao item"
                      className="font-mono-tabular w-24 rounded-md border border-outline-variant bg-surface-lowest px-2 py-1 text-[12px] text-on-surface focus:border-primary focus:outline-none"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={saving}
                    className="rounded-md border border-outline-variant bg-surface-low px-2.5 py-1 text-[12px] font-medium text-on-surface hover:bg-surface-container disabled:opacity-40"
                  >
                    Ir
                  </button>
                </form>

                {activeNavFilter !== "all" && (
                  <button
                    type="button"
                    onClick={() => setActiveNavFilter("all")}
                    className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary-fixed/50 px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary-fixed"
                  >
                    <span>
                      Filtro: {FILTER_LABELS[activeNavFilter]} ({navItems.length})
                    </span>
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>

              {jumpError && (
                <p role="alert" className="text-[12px] font-medium text-error">
                  {jumpError}
                </p>
              )}
            </nav>

            <section className="rounded-xl border border-outline-variant bg-surface-lowest p-7 shadow-xs">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      data-testid="hero-item-number"
                      className="font-mono-tabular rounded border border-primary/25 bg-primary-fixed/70 px-3 py-1 text-[13px] font-semibold tracking-wider text-primary uppercase"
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

                    {(currentItem.item_domain ||
                      conference?.conference_domain === "MIXED" ||
                      conference?.conference_domain === "MEDICATIONS") && (
                      <select
                        aria-label="Domínio do item"
                        disabled={saving}
                        value={
                          (currentItem.item_domain as ItemDomain) || "MEDICAL_DEVICE"
                        }
                        onChange={(e) =>
                          handleChangeItemDomain(e.target.value as ItemDomain)
                        }
                        className="rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11px] font-medium text-on-surface focus:border-primary focus:outline-none"
                      >
                        <option value="MEDICAL_DEVICE">Dispositivo médico</option>
                        <option value="MEDICATION">Medicamento</option>
                        <option value="INDETERMINATE">Indeterminado</option>
                      </select>
                    )}
                  </div>

                  <button
                    type="button"
                    disabled={saving}
                    onClick={handleMarkPendingRevision}
                    className="inline-flex items-center gap-1 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-40"
                  >
                    <Flag className="h-3.5 w-3.5" />
                    <span>Marcar para revisão</span>
                  </button>
                </div>

                {currentItem.item_domain === "INDETERMINATE" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-950">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                      <span>
                        Domínio indeterminado: selecione manualmente Medicamento ou Dispositivo médico antes de pesquisar.
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => handleChangeItemDomain("MEDICATION")}
                        className="rounded-md bg-primary px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                      >
                        Definir como Medicamento
                      </button>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => handleChangeItemDomain("MEDICAL_DEVICE")}
                        className="rounded-md border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11px] font-semibold text-on-surface hover:bg-surface-low disabled:opacity-50"
                      >
                        Definir como Dispositivo médico
                      </button>
                    </div>
                  </div>
                )}

                {currentItem.base_change_alert && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-950">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                    <span>{currentItem.base_change_alert}</span>
                  </div>
                )}

                <h1 className="text-[22px] leading-snug font-semibold tracking-tight text-on-surface break-words">
                  {currentItem.description}
                </h1>

                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-outline-variant/70 bg-surface-low px-4 py-2.5">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-[13px] font-medium text-on-surface-variant">
                      Marca ofertada:
                    </span>
                    <span className="text-[16px] font-semibold text-on-surface">
                      {currentItem.offered_brand || "Não informada"}
                    </span>
                    {currentItem.original_offered_brand &&
                      currentItem.original_offered_brand !== currentItem.offered_brand && (
                        <span className="rounded bg-surface-container px-2 py-0.5 text-[11px] font-medium text-on-surface-variant">
                          Marca original da proposta: {currentItem.original_offered_brand}
                        </span>
                      )}
                  </div>

                  <button
                    type="button"
                    data-testid="open-contextual-commercial-btn"
                    onClick={() => setContextualModalOpen(true)}
                    className="inline-flex items-center gap-1 rounded-md border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11px] font-medium text-on-surface-variant transition-colors hover:border-primary hover:text-primary"
                  >
                    <Building2 className="h-3.5 w-3.5" />
                    <span>Registrar conhecimento comercial</span>
                  </button>
                </div>

                {currentItem.candidates_brand_warning && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-950">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                    <span>{currentItem.candidates_brand_warning}</span>
                  </div>
                )}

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
                      {currentItem.decision_source && (
                        <span className="rounded bg-surface-low px-2 py-0.5 text-[11px] font-medium text-on-surface-variant">
                          {DECISION_SOURCE_LABELS[currentItem.decision_source] ||
                            currentItem.decision_source}
                        </span>
                      )}
                      {currentItem.official_verified && (
                        <span className="rounded bg-primary-fixed px-2 py-0.5 text-[11px] font-semibold text-primary">
                          Consulta oficial confirmada
                        </span>
                      )}
                      {currentItem.manual_unverified && (
                        <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                          Número não localizado na base local
                        </span>
                      )}
                    </div>
                    <p className="font-mono-tabular text-[13px] text-on-surface">
                      {currentItem.export_preview_text}
                    </p>
                    {currentItem.selected_registration_number && (
                      <p className="text-[12px] text-on-surface-variant">
                        Registro-base gravado para exportação:{" "}
                        <strong className="font-mono-tabular text-on-surface">
                          {currentItem.selected_registration_number}
                        </strong>
                        {currentItem.selected_presentation_registration_number
                          ? ` • Apresentação CMED selecionada (13 dígitos): ${currentItem.selected_presentation_registration_number}`
                          : ""}
                      </p>
                    )}
                    {currentItem.selected_presentation_description && (
                      <p className="text-[11px] text-on-surface-variant">
                        Descrição da apresentação: {currentItem.selected_presentation_description}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleClearDecision}
                      className="inline-flex items-center gap-1 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Remover seleção</span>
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
                      ? `Clique no círculo ou no card de um candidato para selecioná-lo imediatamente.${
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

              <ComplementarySearchBox
                key={`${currentItem.id}-${currentItem.item_domain || ""}-${currentItem.search_terms_used || ""}`}
                initialQuery={searchDefaults.query}
                initialBrand={searchDefaults.brand}
                itemDomain={currentItem.item_domain}
                searchTermsUsed={currentItem.search_terms_used}
                loading={researching}
                onSearch={handleComplementaryResearch}
              />

              {loadingCandidates ? (
                <div className="rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center text-[13px] text-on-surface-variant shadow-xs">
                  Carregando registros candidatos...
                </div>
              ) : candidates.length > 0 ? (
                <div className="space-y-3">
                  {candidates.some((cand) => cand.candidate_domain === "MEDICATION") ? (
                    <GroupedDrugCandidatesList
                      candidates={candidates}
                      brandOrLab={searchDefaults.brand || currentItem.offered_brand}
                      renderCandidate={(cand) => {
                        const isSelected = isCandidateSelected(cand);
                        const defaultDecisionType:
                          | "REGISTERED"
                          | "NOTIFIED"
                          | "NUMBER_PROVIDED" =
                          isSelected &&
                          (currentItem.decision_type === "REGISTERED" ||
                            currentItem.decision_type === "NOTIFIED")
                            ? currentItem.decision_type
                            : "REGISTERED";
                        return (
                          <CandidateCard
                            key={cand.id}
                            candidate={cand}
                            isSelected={isSelected}
                            selectedPresentationReg={
                              currentItem.selected_presentation_registration_number
                            }
                            saving={saving}
                            defaultDecisionType={defaultDecisionType}
                            onToggleSelect={handleToggleCandidateSelect}
                            onSaveWithFraming={handleSaveCandidateDecision}
                          />
                        );
                      }}
                    />
                  ) : (
                    candidates.map((cand) => {
                      const isSelected = isCandidateSelected(cand);
                      const defaultDecisionType:
                        | "REGISTERED"
                        | "NOTIFIED"
                        | "NUMBER_PROVIDED" =
                        isSelected &&
                        (currentItem.decision_type === "REGISTERED" ||
                          currentItem.decision_type === "NOTIFIED")
                          ? currentItem.decision_type
                          : "NUMBER_PROVIDED";
                      return (
                        <CandidateCard
                          key={cand.id}
                          candidate={cand}
                          isSelected={isSelected}
                          selectedPresentationReg={
                            currentItem.selected_presentation_registration_number
                          }
                          saving={saving}
                          defaultDecisionType={defaultDecisionType}
                          onToggleSelect={handleToggleCandidateSelect}
                          onSaveWithFraming={handleSaveCandidateDecision}
                        />
                      );
                    })
                  )}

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
                            Math.min(storedCandidates, candidates.length + 20),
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
                <div className="space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-6 text-center shadow-xs">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-surface-low text-primary">
                    <ListChecks className="h-5 w-5" />
                  </div>
                  <div className="space-y-1.5">
                    <h3 className="text-[15px] font-semibold text-on-surface">
                      Nenhum candidato encontrado.
                    </h3>
                    <p className="mx-auto max-w-lg text-[13px] text-on-surface-variant">
                      A ausência de candidatos na base local não significa isenção nem irregularidade sanitária. Ajuste os termos acima, consulte o portal oficial da Anvisa ou defina o enquadramento manualmente.
                    </p>
                  </div>
                </div>
              )}

              <OperationalMemoryReferencesCard
                data={operationalRefs}
                loading={loadingOperationalRefs}
                onUseReference={handleUseOperationalReference}
              />

              <button
                type="button"
                onClick={() => {
                  setManualModalError(null);
                  setManualPrefill(null);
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
          prefill={manualPrefill}
          onClose={() => {
            setManualModalOpen(false);
            setManualPrefill(null);
          }}
          onSubmit={handleSaveManualDecision}
        />
      )}

      {conferenceId && currentItem && (
        <ContextualCommercialModal
          open={contextualModalOpen}
          conferenceId={conferenceId}
          item={currentItem}
          candidates={candidates}
          onClose={() => setContextualModalOpen(false)}
          onSaved={(res) => {
            setContextualModalOpen(false);
            setActionNotice(
              `Conhecimento comercial salvo: ${res.term} → ${res.identity.reference_name}.`,
            );
          }}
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
          onSelectItem={(itemId, filterKey) => {
            setActiveNavFilter(filterKey);
            selectAndLoadItem(conferenceId, itemId);
          }}
        />
      )}
    </div>
  );
}
