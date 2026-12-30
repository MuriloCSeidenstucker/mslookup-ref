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
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ClipboardList,
  Download,
  ExternalLink,
  FileCheck2,
  Flag,
  Globe,
  History,
  ListChecks,
  Loader2,
  PanelLeft,
  Play,
  RotateCcw,
  Search,
  SearchX,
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
  updateItemsSearchSelection,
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
import { CandidateDetailDrawer } from "../components/CandidateDetailDrawer";
import {
  ComplementarySearchBox,
  extractEditableSearchDefaults,
} from "../components/ComplementarySearchBox";
import { ContextualCommercialModal } from "../components/ContextualCommercialModal";
import { ExternalSearchMenu } from "../components/ExternalSearchMenu";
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
  formatFormLabel,
  REVIEW_STATUS_LABELS,
  SEARCH_STATUS_LABELS,
} from "../utils/sanitary";

const FILTER_LABELS: Record<ItemListFilterKey, string> = {
  in_scope: "Em escopo",
  out_of_scope: "Fora do escopo",
  all: "Todos",
  pending: "Pendentes",
  decided: "Concluídos",
  no_candidates: "Sem candidatos",
  quoted: "Apenas cotados",
  pending_revision: "Revisão",
  incomplete: "Dados incompletos",
};

const ITEM_DOMAIN_LABELS: Record<ItemDomain, string> = {
  MEDICATION: "Medicamento",
  MEDICAL_DEVICE: "Dispositivo médico",
  INDETERMINATE: "Domínio indeterminado",
};

function matchesListFilter(item: ConferenceItem, filterKey: ItemListFilterKey): boolean {
  if (filterKey === "in_scope") return item.selected_for_search;
  if (filterKey === "out_of_scope") return !item.selected_for_search;
  if (filterKey === "pending") {
    return (
      item.selected_for_search &&
      (item.decision_type === "PENDING" || item.review_status === "PENDING_REVISION")
    );
  }
  if (filterKey === "decided") {
    return item.selected_for_search && item.decision_type !== "PENDING";
  }
  if (filterKey === "no_candidates") {
    return (
      item.selected_for_search &&
      (item.search_status === "NOT_FOUND" || item.search_status === "SEARCH_ERROR")
    );
  }
  if (filterKey === "quoted") return item.is_quoted;
  if (filterKey === "pending_revision") {
    return item.selected_for_search && item.review_status === "PENDING_REVISION";
  }
  if (filterKey === "incomplete") return item.has_incomplete_data;
  return true;
}

function getSidebarItemBadge(item: ConferenceItem): { label: string; cls: string } {
  if (!item.selected_for_search) {
    return {
      label: "Fora do escopo",
      cls: "border border-warning/40 bg-warning-container/60 text-on-warning-container",
    };
  }
  if (item.decision_type !== "PENDING") {
    return {
      label: "Selecionado",
      cls: "bg-success-container text-on-success-container",
    };
  }
  if (item.review_status === "PENDING_REVISION") {
    return {
      label: "Revisão",
      cls: "bg-warning-container text-on-warning-container",
    };
  }
  if (item.search_status === "SEARCH_ERROR") {
    return {
      label: "Falha na busca",
      cls: "bg-error-container text-on-error-container",
    };
  }
  if (item.search_status === "NOT_FOUND") {
    return {
      label: "Sem resultados",
      cls: "bg-error-container text-on-error-container",
    };
  }
  if (item.search_status === "AWAITING_SEARCH") {
    return {
      label: "Não pesquisado",
      cls: "bg-surface-container text-on-surface-variant",
    };
  }
  if (item.search_status === "SEARCHING") {
    return {
      label: "Pesquisando",
      cls: "bg-primary-soft text-on-primary-soft",
    };
  }
  return {
    label: "Pendente",
    cls: "bg-warning-container text-on-warning-container",
  };
}

export function ConferenceWorkspacePage() {
  const { conferenceId } = useParams<{ conferenceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [conference, setConference] = useState<Conference | null>(null);
  const [progress, setProgress] = useState<ConferenceProgress | null>(null);
  const [orderedItems, setOrderedItems] = useState<ConferenceItem[]>([]);
  const [currentItem, setCurrentItem] = useState<ConferenceItem | null>(null);
  const [activeNavFilter, setActiveNavFilter] = useState<ItemListFilterKey>("in_scope");
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true,
  );
  const [sidebarQuery, setSidebarQuery] = useState("");
  const [showRefineSearch, setShowRefineSearch] = useState(false);

  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [totalFound, setTotalFound] = useState(0);
  const [evaluatedCount, setEvaluatedCount] = useState<number | null>(null);
  const [retrievedCount, setRetrievedCount] = useState<number | null>(null);
  const [storedCandidates, setStoredCandidates] = useState(0);
  const [loadingMoreCandidates, setLoadingMoreCandidates] = useState(false);

  const [showSecondaryDetails, setShowSecondaryDetails] = useState(false);
  const [showSearchScopeDetails, setShowSearchScopeDetails] = useState(false);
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
    useState<ItemListFilterKey>("in_scope");
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [manualModalError, setManualModalError] = useState<string | null>(null);
  const [manualPrefill, setManualPrefill] = useState<ManualDecisionPrefill | null>(
    null,
  );
  const [contextualModalOpen, setContextualModalOpen] = useState(false);
  const [inspectedCandidateId, setInspectedCandidateId] = useState<string | null>(null);
  const [expandLongDescription, setExpandLongDescription] = useState(false);
  const [quickManualReg, setQuickManualReg] = useState("");
  const [quickManualNotes, setQuickManualNotes] = useState("");
  const [operationalRefs, setOperationalRefs] =
    useState<ConferenceItemOperationalReferencesResponse | null>(null);
  const [loadingOperationalRefs, setLoadingOperationalRefs] = useState(false);

  const currentItemRef = useRef<ConferenceItem | null>(null);
  currentItemRef.current = currentItem;
  const selectionEpochRef = useRef(0);
  const savingRef = useRef(false);
  const operationalSectionRef = useRef<HTMLDivElement | null>(null);
  const sidebarListRef = useRef<HTMLElement | null>(null);
  const sidebarItemRefs = useRef<Record<string, HTMLButtonElement | null>>({});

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
        setEvaluatedCount(res.evaluated_count ?? res.total_found);
        setRetrievedCount(res.retrieved_count ?? null);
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
      setShowSearchScopeDetails(false);
      setShowRefineSearch(false);
      setInspectedCandidateId(null);
      setExpandLongDescription(false);
      setQuickManualReg("");
      setQuickManualNotes("");
      setLoadingCandidates(true);
      setCandidates([]);
      setTotalFound(0);
      setEvaluatedCount(null);
      setRetrievedCount(null);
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
          detail.item_domain === "MEDICATION" ? 100 : 5,
          false,
        );
      } catch (err) {
        if (selectionEpochRef.current !== epoch) return;
        setLoadingCandidates(false);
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
        allItems.find((i) => i.selected_for_search && i.decision_type === "PENDING") ||
        allItems.find((i) => i.selected_for_search) ||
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
        detail.item_domain === "MEDICATION" ? 100 : 5,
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
              refreshed.item_domain === "MEDICATION" ? 100 : 5,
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
              refreshed.item_domain === "MEDICATION" ? 100 : 5,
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

  const inScopeItems = useMemo(
    () => orderedItems.filter((item) => item.selected_for_search),
    [orderedItems],
  );

  const outOfScopeItems = useMemo(
    () => orderedItems.filter((item) => !item.selected_for_search),
    [orderedItems],
  );

  const navItems = useMemo(() => {
    if (activeNavFilter === "out_of_scope") return outOfScopeItems;
    if (activeNavFilter === "all" || activeNavFilter === "in_scope") {
      return inScopeItems;
    }
    return orderedItems.filter((item) => matchesListFilter(item, activeNavFilter));
  }, [orderedItems, inScopeItems, outOfScopeItems, activeNavFilter]);

  const sidebarItems = useMemo(() => {
    const base = orderedItems.filter((item) =>
      matchesListFilter(item, activeNavFilter),
    );
    const q = sidebarQuery.trim().toLowerCase();
    if (!q) return base;
    const exact = base.filter(
      (i) => i.item_number.trim().toLowerCase() === q,
    );
    const partial = base.filter(
      (i) =>
        i.item_number.trim().toLowerCase() !== q &&
        (i.item_number.toLowerCase().includes(q) ||
          i.description.toLowerCase().includes(q) ||
          (i.offered_brand || "").toLowerCase().includes(q)),
    );
    return [...exact, ...partial];
  }, [orderedItems, activeNavFilter, sidebarQuery]);

  const currentIndex = useMemo(() => {
    if (!currentItem) return -1;
    return navItems.findIndex((i) => i.id === currentItem.id);
  }, [navItems, currentItem]);

  const { prevItem, nextItem } = useMemo(() => {
    if (!currentItem) return { prevItem: null, nextItem: null };
    if (currentIndex >= 0) {
      return {
        prevItem: currentIndex > 0 ? navItems[currentIndex - 1] : null,
        nextItem:
          currentIndex < navItems.length - 1 ? navItems[currentIndex + 1] : null,
      };
    }
    let nearestPrev: ConferenceItem | null = null;
    let nearestNext: ConferenceItem | null = null;
    for (const candidate of navItems) {
      if (candidate.row_order < currentItem.row_order) {
        nearestPrev = candidate;
      } else if (candidate.row_order > currentItem.row_order) {
        nearestNext = candidate;
        break;
      }
    }
    return { prevItem: nearestPrev, nextItem: nearestNext };
  }, [currentItem, currentIndex, navItems]);

  useEffect(() => {
    if (!sidebarOpen || !currentItem?.id) return;
    const container = sidebarListRef.current;
    const el = sidebarItemRefs.current[currentItem.id];
    if (!container || !el) return;
    const containerRect = container.getBoundingClientRect();
    const elRect = el.getBoundingClientRect();
    const hasMeasurableRects =
      containerRect.height > 0 && elRect.height > 0;
    if (hasMeasurableRects) {
      const isVisible =
        elRect.top >= containerRect.top && elRect.bottom <= containerRect.bottom;
      if (isVisible) return;
    }
    if (typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ block: "nearest" });
    }
  }, [currentItem?.id, sidebarOpen]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (!conferenceId || savingRef.current) return;
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (e.altKey && e.key === "ArrowUp" && prevItem) {
        e.preventDefault();
        selectAndLoadItem(conferenceId, prevItem.id);
      } else if (e.altKey && e.key === "ArrowDown" && nextItem) {
        e.preventDefault();
        selectAndLoadItem(conferenceId, nextItem.id);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [conferenceId, prevItem, nextItem, selectAndLoadItem]);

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
      (currentItem.decision_source === "CANDIDATE_SELECTION" ||
        currentItem.decision_source === "AUTOMATED_HIGH_CONFIDENCE") &&
      currentItem.selected_registration_number === cand.registration_number
    );
  }

  async function handleSaveCandidateDecision(
    candidate: Candidate,
    decisionType: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED",
    presentation?: PresentationMatchDetail,
    advanceAfterSave = false,
  ) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    if (!currentItem.selected_for_search) {
      setSaveError(
        `O item ${currentItem.item_number} está fora do escopo de análise. Inclua-o explicitamente no escopo antes de registrar uma decisão sanitária.`,
      );
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    let nextTargetId: string | null = null;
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
      nextTargetId = updated.next_pending_item_id || null;
      const presSuffix = updated.selected_presentation_registration_number
        ? ` (apres. ${updated.selected_presentation_registration_number})`
        : "";
      setActionNotice(
        advanceAfterSave && !nextTargetId
          ? `Decisão gravada para o Item ${updated.item_number}: registro ${updated.selected_registration_number}${presSuffix}. Não há outros itens pendentes no escopo.`
          : `Decisão gravada para o Item ${updated.item_number}: registro ${updated.selected_registration_number}${presSuffix} incluído para exportação.`,
      );
    } catch (err) {
      setSaveError(
        err instanceof Error
          ? err.message
          : "Falha ao salvar a seleção. A decisão anterior não foi alterada.",
      );
      return;
    } finally {
      savingRef.current = false;
      setSaving(false);
    }

    if (advanceAfterSave && nextTargetId && nextTargetId !== currentItem.id) {
      await selectAndLoadItem(conferenceId, nextTargetId);
    }
  }

  async function handleSelectAndAdvanceCandidate(
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) {
    if (!currentItem) return;
    const existingType = currentItem.decision_type;
    const fallbackType =
      candidate.candidate_domain === "MEDICATION" ? "REGISTERED" : "NUMBER_PROVIDED";
    const targetType: "REGISTERED" | "NOTIFIED" | "NUMBER_PROVIDED" =
      existingType === "REGISTERED" || existingType === "NOTIFIED"
        ? existingType
        : fallbackType;
    await handleSaveCandidateDecision(candidate, targetType, presentation, true);
  }

  async function handleQuickManualSave(advanceAfterSave: boolean) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    if (!currentItem.selected_for_search) {
      setSaveError(
        `O item ${currentItem.item_number} está fora do escopo de análise. Inclua-o explicitamente no escopo antes de registrar uma decisão sanitária.`,
      );
      return;
    }
    const cleanReg = quickManualReg.replace(/\D/g, "").trim();
    if (!cleanReg) {
      setSaveError("Informe o número do registro ANVISA ou use Definir manualmente para outros enquadramentos.");
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    let nextTargetId: string | null = null;
    try {
      const updated = await saveItemDecision(conferenceId, currentItem.id, {
        decision_type:
          currentItem.item_domain === "MEDICATION" ? "REGISTERED" : "NUMBER_PROVIDED",
        registration_number: cleanReg,
        notes: quickManualNotes.trim() || null,
        official_verified: false,
      });
      await refreshProgressAndSyncItem(updated);
      nextTargetId = updated.next_pending_item_id || null;
      setQuickManualReg("");
      setQuickManualNotes("");
      setActionNotice(
        advanceAfterSave && !nextTargetId
          ? `Decisão manual gravada para o Item ${updated.item_number}. Não há outros itens pendentes no escopo.`
          : `Decisão manual gravada para o Item ${updated.item_number}: registro ${updated.selected_registration_number}.`,
      );
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : "Falha ao salvar decisão manual.",
      );
      return;
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
    if (advanceAfterSave && nextTargetId && nextTargetId !== currentItem.id) {
      await selectAndLoadItem(conferenceId, nextTargetId);
    }
  }

  async function handleToggleCandidateSelect(
    candidate: Candidate,
    presentation?: PresentationMatchDetail,
  ) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    if (!currentItem.selected_for_search) {
      setSaveError(
        `O item ${currentItem.item_number} está fora do escopo de análise. Inclua-o explicitamente no escopo antes de selecionar um registro.`,
      );
      return;
    }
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

  async function handleIncludeCurrentItemInScope() {
    if (!conferenceId || !currentItem || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setSaveError(null);
    setActionNotice(null);
    try {
      await updateItemsSearchSelection(conferenceId, [currentItem.id], true);
      const refreshed = await getConferenceItem(conferenceId, currentItem.id);
      await refreshProgressAndSyncItem(refreshed);
      setActionNotice(
        `Item ${refreshed.item_number} incluído explicitamente no escopo de análise.`,
      );
    } catch (err) {
      setSaveError(
        err instanceof Error
          ? err.message
          : "Falha ao incluir item no escopo de análise.",
      );
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleSaveManualDecision(payload: ItemDecisionRequest) {
    if (!conferenceId || !currentItem || savingRef.current) return;
    if (!currentItem.selected_for_search) {
      setManualModalError(
        `O item ${currentItem.item_number} está fora do escopo de análise. Inclua-o explicitamente no escopo antes de registrar uma decisão sanitária.`,
      );
      return;
    }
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
    if (!currentItem.selected_for_search) {
      setSaveError(
        `O item ${currentItem.item_number} está fora do escopo de análise. Inclua-o explicitamente no escopo antes de pesquisar.`,
      );
      return;
    }
    setResearching(true);
    setPageError(null);
    setActionNotice(null);
    try {
      const updated = await researchConferenceItem(conferenceId, currentItem.id, payload);
      await refreshProgressAndSyncItem(updated);
      await loadCandidatesForItem(
        conferenceId,
        currentItem.id,
        updated.item_domain === "MEDICATION" ? 100 : 5,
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

    const outsideActiveFilter = !matchesListFilter(match, activeNavFilter);
    setJumpNumberInput("");
    await selectAndLoadItem(conferenceId, match.id);
    if (outsideActiveFilter) {
      setActionNotice(
        `Item ${match.item_number} aberto para consulta (${
          match.selected_for_search
            ? `fora do filtro "${FILTER_LABELS[activeNavFilter]}"`
            : "fora do escopo de análise"
        }). O filtro ativo foi mantido.`,
      );
    }
  }

  const summary = progress?.summary;
  const totalDenominator =
    summary?.in_scope_items ??
    summary?.selected_for_search_count ??
    inScopeItems.length;
  const decidedNumerator =
    summary?.in_scope_decided ??
    inScopeItems.filter((i) => i.decision_type !== "PENDING").length;
  const pendingCount = Math.max(0, totalDenominator - decidedNumerator);
  const completionPct =
    totalDenominator > 0 ? Math.round((decidedNumerator / totalDenominator) * 100) : 0;

  const bySearch = summary?.by_search_status || {};
  const awaitingSearchCount =
    summary?.selected_awaiting_search ??
    inScopeItems.filter((i) => i.search_status === "AWAITING_SEARCH").length;
  const searchErrorsCount =
    summary?.selected_search_error ??
    inScopeItems.filter((i) => i.search_status === "SEARCH_ERROR").length;
  const searchedCount =
    inScopeItems.filter(
      (i) =>
        i.search_status === "CANDIDATES_AVAILABLE" ||
        i.search_status === "INSUFFICIENT_MATCH" ||
        i.search_status === "NOT_FOUND",
    ).length ||
    (bySearch.CANDIDATES_AVAILABLE ?? 0) +
      (bySearch.INSUFFICIENT_MATCH ?? 0) +
      (bySearch.NOT_FOUND ?? 0);
  const pendingRevisionCount =
    summary?.in_scope_pending_revision ??
    inScopeItems.filter((i) => i.review_status === "PENDING_REVISION").length;
  const noCandidatesCount =
    summary?.in_scope_no_candidates ??
    inScopeItems.filter(
      (i) => i.search_status === "NOT_FOUND" || i.search_status === "SEARCH_ERROR",
    ).length;
  const isCurrentOutOfScope = Boolean(currentItem && !currentItem.selected_for_search);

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

  const effectiveEvaluated = evaluatedCount ?? totalFound;
  const isEmptyOrErrorSearch =
    Boolean(currentItem) &&
    !loadingCandidates &&
    candidates.length === 0 &&
    (currentItem?.search_status === "NOT_FOUND" ||
      currentItem?.search_status === "INSUFFICIENT_MATCH" ||
      currentItem?.search_status === "SEARCH_ERROR" ||
      currentItem?.search_status === "AWAITING_SEARCH" ||
      currentItem?.search_status === "SEARCHING");

  const refinePanelVisible =
    showRefineSearch ||
    (Boolean(currentItem) &&
      candidates.length === 0 &&
      (currentItem?.search_status === "NOT_FOUND" ||
        currentItem?.search_status === "INSUFFICIENT_MATCH" ||
        currentItem?.search_status === "SEARCH_ERROR"));

  const operationalRefsCount = operationalRefs
    ? operationalRefs.recommended_references.length +
      operationalRefs.unreviewed_references.length +
      operationalRefs.conflicting_references.length
    : 0;

  const portalUrlForItem =
    currentItem?.item_domain === "MEDICATION"
      ? "https://consultas.anvisa.gov.br/#/medicamentos/"
      : "https://consultas.anvisa.gov.br/#/saude/";

  const inspectedCandidate = useMemo(
    () =>
      inspectedCandidateId
        ? candidates.find((c) => c.id === inspectedCandidateId) || null
        : null,
    [inspectedCandidateId, candidates],
  );
  const inspectedIndex = useMemo(
    () =>
      inspectedCandidate
        ? candidates.findIndex((c) => c.id === inspectedCandidate.id) + 1
        : 0,
    [inspectedCandidate, candidates],
  );
  const firstDrugQuery = candidates.find((c) => c.extra_details?.query_extracted)
    ?.extra_details?.query_extracted;
  const isLongDescription = (currentItem?.description?.length || 0) > 260;

  return (
    <div className="flex min-h-screen flex-col bg-surface text-on-surface lg:h-screen lg:overflow-hidden">
      <header className="sticky top-0 z-40 border-b border-nav bg-nav px-4 py-2 text-on-nav lg:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2 lg:flex-nowrap">
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <button
              type="button"
              onClick={() => navigate("/")}
              className="shrink-0 text-[18px] font-bold tracking-tight text-on-nav hover:text-primary-fixed"
            >
              MSLookup
            </button>
            <span className="hidden shrink-0 rounded-sm bg-white/15 px-2 py-0.5 text-[11px] font-semibold text-on-nav sm:inline-block">
              Conferência
            </span>
            {conference && (
              <span
                title={conference.name}
                className="hidden max-w-[160px] truncate text-[13.5px] font-semibold text-on-nav md:inline-block lg:max-w-[200px] xl:max-w-[320px]"
              >
                {conference.name}
              </span>
            )}

            <div
              data-testid="completion-progress"
              title={`Escopo efetivo: ${decidedNumerator} de ${totalDenominator} concluídos${outOfScopeItems.length > 0 ? ` · ${outOfScopeItems.length} fora do escopo` : ""}`}
              className="hidden shrink-0 items-center gap-2 whitespace-nowrap rounded-full border border-white/25 bg-white/10 px-2.5 py-1 text-[11.5px] text-on-nav md:flex"
            >
              <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/25">
                <div
                  className="h-full rounded-full bg-copy-border transition-all"
                  style={{ width: `${Math.min(100, completionPct)}%` }}
                />
              </div>
              <span className="font-mono-tabular">
                <strong className="font-semibold text-on-nav">{decidedNumerator} de {totalDenominator}</strong>{" "}
                <span className="text-white/80">
                  ({completionPct}% · {pendingCount} {pendingCount === 1 ? "pendente" : "pendentes"})
                </span>
              </span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              aria-label="Alternar barra lateral de itens"
              aria-expanded={sidebarOpen}
              title="Alternar barra lateral de itens"
              onClick={() => setSidebarOpen((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded border px-2.5 py-1.5 text-[12.5px] font-semibold transition-colors ${
                sidebarOpen
                  ? "border-white bg-surface-lowest text-nav hover:bg-selected-surface"
                  : "border-white/25 bg-white/10 text-on-nav hover:bg-white/20"
              }`}
            >
              <PanelLeft className="h-4 w-4 shrink-0" />
              <span className="hidden xl:inline">Lista lateral</span>
            </button>

            <button
              type="button"
              aria-label="Ver lista de itens"
              title="Ver lista completa de itens"
              onClick={() => {
                setItemListInitialFilter(activeNavFilter);
                setItemListOpen(true);
              }}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded border border-white/25 bg-white/10 px-2.5 py-1.5 text-[12.5px] font-semibold text-on-nav transition-colors hover:bg-white/20"
            >
              <ClipboardList className="h-4 w-4 shrink-0" />
              <span className="hidden 2xl:inline">Lista completa</span>
            </button>

            <Link
              to={`/conferences/${conferenceId}/review`}
              aria-label="Revisão e exportação"
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded border border-white/25 bg-white/10 px-2.5 py-1.5 text-[12.5px] font-semibold text-on-nav transition-colors hover:bg-white/20"
            >
              <FileCheck2 className="h-4 w-4 shrink-0 text-warning-container" />
              <span className="hidden md:inline">Revisão</span>
              {pendingRevisionCount > 0 && (
                <span className="font-mono-tabular rounded-full bg-warning-container px-1.5 py-0.5 text-[11px] font-semibold text-on-warning-container">
                  {pendingRevisionCount}
                </span>
              )}
            </Link>

            <button
              type="button"
              data-testid="quick-export-excel-btn"
              disabled={exportingExcel || !conferenceId}
              onClick={handleQuickExportExcel}
              title="Baixar planilha Excel com os registros já preenchidos no MSLookup"
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded bg-primary px-3 py-1.5 text-[12.5px] font-semibold text-on-primary ring-1 ring-white/25 transition-colors hover:bg-primary-container disabled:opacity-50"
            >
              <Download className="h-4 w-4 shrink-0" />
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
          <div className="flex flex-wrap items-center justify-between gap-3 text-[12px]">
            <span className="font-medium text-on-surface">
              Pesquisando base ANVISA:{" "}
              <strong className="font-mono-tabular">
                {progress.search_processed} / {progress.search_total}
              </strong>
            </span>
            <div className="h-1.5 w-48 overflow-hidden rounded-full bg-surface-container">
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
        <div className="border-b border-outline-variant bg-surface-low px-4 py-2">
          <div className="flex flex-wrap items-center justify-between gap-3 text-[12px]">
            <div className="flex flex-wrap items-center gap-2 text-on-surface-variant">
              {awaitingSearchCount > 0 && (
                <span className="rounded bg-warning-container px-2 py-0.5 font-semibold text-on-warning-container">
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
                  {searchErrorsCount} com falha na busca
                </span>
              )}
            </div>

            <button
              type="button"
              disabled={startingBatchSearch}
              onClick={handleStartRemainingBatchSearch}
              className="inline-flex items-center gap-1.5 rounded bg-primary px-3 py-1 text-[12px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-50"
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

      <div className="flex flex-1 min-h-0 lg:overflow-hidden">
        {sidebarOpen && (
          <aside
            aria-label="Lista lateral de itens"
            className="flex w-72 shrink-0 flex-col border-r border-outline-variant bg-sidebar lg:h-full"
          >
            <div className="flex flex-col gap-2 border-b border-outline-variant p-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-[14px] font-semibold text-on-surface">
                  {activeNavFilter === "in_scope"
                    ? `Itens em escopo (${inScopeItems.length})`
                    : `Itens (${sidebarItems.length} de ${orderedItems.length})`}
                </h2>
                <button
                  type="button"
                  aria-label="Recolher lista de itens"
                  onClick={() => setSidebarOpen(false)}
                  className="inline-flex h-7 w-7 items-center justify-center rounded border border-outline-variant bg-surface-lowest text-on-surface-variant hover:text-on-surface"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
              </div>

              <div className="relative flex items-center">
                <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-on-surface-variant" />
                <input
                  type="search"
                  value={sidebarQuery}
                  onChange={(e) => setSidebarQuery(e.target.value)}
                  placeholder="Buscar item, descrição ou marca..."
                  aria-label="Buscar na lista lateral"
                  className="w-full rounded border border-outline-variant bg-surface-lowest py-1.5 pr-2.5 pl-8 text-[12px] text-on-surface placeholder:text-on-surface-variant focus:border-primary focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-1">
                {(
                  [
                    { key: "in_scope", label: `Em escopo (${inScopeItems.length})` },
                    { key: "pending", label: `Pendentes (${pendingCount})` },
                    {
                      key: "pending_revision",
                      label: `Revisão (${pendingRevisionCount})`,
                    },
                    {
                      key: "no_candidates",
                      label: `Sem resultados (${noCandidatesCount})`,
                    },
                    {
                      key: "out_of_scope",
                      label: `Fora do escopo (${outOfScopeItems.length})`,
                    },
                    { key: "all", label: `Todos (${orderedItems.length})` },
                  ] as const
                ).map((tab) => {
                  const active = activeNavFilter === tab.key;
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      onClick={() => setActiveNavFilter(tab.key)}
                      className={`rounded-sm px-2 py-1 text-[11px] font-semibold transition-colors ${
                        active
                          ? "bg-primary text-on-primary"
                          : "border border-outline-variant bg-surface-lowest text-on-surface-variant hover:text-on-surface"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <nav
              ref={sidebarListRef}
              aria-label="Fila de itens para conferência"
              className="flex-1 divide-y divide-outline-variant overflow-y-auto"
            >
              {sidebarItems.length === 0 ? (
                <p className="p-4 text-[12px] text-on-surface-variant">
                  Nenhum item corresponde ao filtro atual.
                </p>
              ) : (
                sidebarItems.map((row) => {
                  const isCurrent = row.id === currentItem?.id;
                  const badge = getSidebarItemBadge(row);
                  return (
                    <button
                      key={row.id}
                      ref={(node) => {
                        sidebarItemRefs.current[row.id] = node;
                      }}
                      type="button"
                      disabled={saving}
                      aria-current={isCurrent ? "page" : undefined}
                      onClick={() =>
                        conferenceId && selectAndLoadItem(conferenceId, row.id)
                      }
                      className={`block w-full px-3 py-2.5 text-left transition-colors ${
                        isCurrent
                          ? "border-l-4 border-primary bg-surface-lowest"
                          : !row.selected_for_search
                            ? "bg-surface-low/60 opacity-85 hover:bg-surface-lowest/80"
                            : "hover:bg-surface-lowest/70"
                      }`}
                    >
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span
                          className={`font-mono-tabular text-[11px] font-semibold ${
                            isCurrent ? "text-primary" : "text-on-surface-variant"
                          }`}
                        >
                          ITEM {row.item_number}
                          {isCurrent ? " · ATUAL" : ""}
                        </span>
                        <span
                          className={`rounded-sm px-1.5 py-0.5 text-[10px] font-semibold ${badge.cls}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      <p
                        className={`truncate text-[12px] text-on-surface ${
                          isCurrent ? "font-semibold" : "font-medium"
                        }`}
                      >
                        {row.description}
                      </p>
                      <p className="truncate text-[11px] text-on-surface-variant">
                        {row.offered_brand ? `Marca: ${row.offered_brand}` : "Sem marca"}
                        {row.selected_registration_number
                          ? ` · Reg. ${row.selected_registration_number}`
                          : row.candidate_count > 0
                            ? ` · ${row.candidate_count} avaliados`
                            : ""}
                      </p>
                    </button>
                  );
                })
              )}
            </nav>

            <div className="border-t border-outline-variant bg-surface-container px-3 py-2 text-[11px] text-on-surface-variant">
              Atalhos: Alt+↑ / Alt+↓ para navegar itens
            </div>
          </aside>
        )}

        <main className="flex min-w-0 flex-1 flex-col lg:h-full lg:overflow-hidden">
          {loadingPage ? (
            <div className="m-6 rounded-md border border-outline-variant bg-surface-lowest p-10 text-center text-[14px] text-on-surface-variant">
              Carregando conferência...
            </div>
          ) : !currentItem ? (
            <div className="m-6 rounded-md border border-outline-variant bg-surface-lowest p-10 text-center text-[14px] text-on-surface-variant">
              Nenhum item encontrado nesta conferência.
            </div>
          ) : (
            <>
              <div className="shrink-0 space-y-2.5 border-b border-copy-border/80 bg-product-surface px-4 py-3 lg:px-5">
                {pageError && (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-md border border-error/30 bg-error-container p-2.5 text-[12.5px] text-on-error-container"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{pageError}</span>
                  </div>
                )}

                {saveError && (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-md border border-error/30 bg-error-container p-2.5 text-[12.5px] text-on-error-container"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{saveError}</span>
                  </div>
                )}

                {actionNotice && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-success/40 bg-success-container px-3 py-1.5 text-[12.5px] text-on-success-container">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>{actionNotice}</span>
                    </div>
                    {nextItem && currentItem.decision_type !== "PENDING" && (
                      <button
                        type="button"
                        onClick={() =>
                          conferenceId && selectAndLoadItem(conferenceId, nextItem.id)
                        }
                        className="rounded bg-success px-2.5 py-0.5 text-[11.5px] font-semibold text-on-success hover:opacity-90"
                      >
                        Avançar para Item {nextItem.item_number} →
                      </button>
                    )}
                  </div>
                )}

                <nav
                  aria-label="Navegação entre itens"
                  className="flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      disabled={!prevItem || saving}
                      onClick={() =>
                        prevItem &&
                        conferenceId &&
                        selectAndLoadItem(conferenceId, prevItem.id)
                      }
                      className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[12px] font-semibold text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface disabled:opacity-40"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" />
                      <span>Item anterior</span>
                    </button>

                    <div className="flex items-center gap-1.5 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[12px]">
                      <span
                        data-testid="nav-item-number"
                        className="font-mono-tabular font-semibold text-primary"
                      >
                        Item {currentItem.item_number}
                      </span>
                      <span className="text-outline-variant">·</span>
                      <span
                        data-testid="sequence-position"
                        className="font-mono-tabular text-[11.5px] text-on-surface-variant"
                      >
                        {currentIndex >= 0
                          ? `Posição ${currentIndex + 1} de ${navItems.length}`
                          : isCurrentOutOfScope
                            ? `Fora do escopo (${navItems.length} no escopo)`
                            : `Fora do filtro (${navItems.length} exibidos)`}
                      </span>
                    </div>

                    <button
                      type="button"
                      disabled={!nextItem || saving}
                      onClick={() =>
                        nextItem &&
                        conferenceId &&
                        selectAndLoadItem(conferenceId, nextItem.id)
                      }
                      className="inline-flex items-center gap-1 rounded bg-primary px-3 py-1 text-[12px] font-semibold text-on-primary transition-colors hover:bg-primary-container disabled:opacity-40"
                    >
                      <span>Próximo item</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>

                    <form
                      onSubmit={handleJumpToItem}
                      className="ml-1 flex items-center gap-1"
                    >
                      <label className="inline-flex items-center gap-1 text-[11.5px] text-on-surface-variant">
                        <span className="hidden xl:inline">Nº original:</span>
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
                          className="font-mono-tabular w-24 rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11.5px] text-on-surface focus:border-primary focus:outline-none"
                        />
                      </label>
                      <button
                        type="submit"
                        disabled={saving}
                        className="rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11.5px] font-semibold text-on-surface hover:bg-surface-low disabled:opacity-40"
                      >
                        Ir
                      </button>
                    </form>

                    {activeNavFilter !== "in_scope" && (
                      <button
                        type="button"
                        onClick={() => setActiveNavFilter("in_scope")}
                        className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary-soft px-2 py-0.5 text-[11px] font-semibold text-primary hover:bg-secondary-container"
                      >
                        <span>
                          Filtro: {FILTER_LABELS[activeNavFilter]} (
                          {activeNavFilter === "all"
                            ? orderedItems.length
                            : navItems.length}
                          )
                        </span>
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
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
                        className="rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11.5px] font-semibold text-on-surface focus:border-primary focus:outline-none"
                      >
                        <option value="MEDICAL_DEVICE">Dispositivo médico</option>
                        <option value="MEDICATION">Medicamento</option>
                        <option value="INDETERMINATE">Indeterminado</option>
                      </select>
                    )}

                    <button
                      type="button"
                      data-testid="open-contextual-commercial-btn"
                      onClick={() => setContextualModalOpen(true)}
                      className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11.5px] font-semibold text-on-surface-variant transition-colors hover:border-primary hover:text-primary"
                    >
                      <Building2 className="h-3.5 w-3.5" />
                      <span className="hidden 2xl:inline">Registrar conhecimento comercial</span>
                      <span className="2xl:hidden">Comercial</span>
                    </button>

                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleMarkPendingRevision}
                      className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11.5px] font-semibold text-on-surface-variant hover:bg-surface-low disabled:opacity-40"
                    >
                      <Flag className="h-3.5 w-3.5 text-warning" />
                      <span>Marcar revisão</span>
                    </button>
                  </div>
                </nav>

                {jumpError && (
                  <p role="alert" className="text-[12px] font-medium text-error">
                    {jumpError}
                  </p>
                )}

                <section aria-label="Produto em conferência" className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-on-surface-variant">
                      <span
                        data-testid="hero-item-number"
                        className="font-mono-tabular rounded-sm bg-primary-soft px-2 py-0.5 font-semibold text-on-primary-soft"
                      >
                        Item {currentItem.item_number}
                      </span>
                      <span
                        className={`rounded-sm px-2 py-0.5 font-semibold ${
                          currentItem.decision_type === "PENDING"
                            ? "bg-warning-container text-on-warning-container"
                            : "bg-success-container text-on-success-container"
                        }`}
                      >
                        {DECISION_TYPE_LABELS[currentItem.decision_type] ||
                          currentItem.decision_type}
                      </span>
                      <span
                        className={`rounded-sm px-2 py-0.5 font-medium ${
                          currentItem.is_quoted
                            ? "bg-surface-lowest text-on-surface"
                            : "bg-surface-low text-outline"
                        }`}
                      >
                        {currentItem.is_quoted ? "Cotado" : "Não cotado"}
                      </span>
                      {currentItem.review_status === "PENDING_REVISION" && (
                        <span className="rounded-sm bg-warning-container px-2 py-0.5 font-semibold text-on-warning-container">
                          {REVIEW_STATUS_LABELS.PENDING_REVISION}
                        </span>
                      )}
                      {currentItem.quantity && (
                        <span className="font-mono-tabular">
                          {currentItem.quantity}{" "}
                          {currentItem.unit ? currentItem.unit : ""}
                        </span>
                      )}
                      {currentItem.unit_price && (
                        <span className="font-mono-tabular">
                          · R$ {currentItem.unit_price}
                        </span>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <ExternalSearchMenu
                        description={currentItem.description}
                        offeredBrand={currentItem.offered_brand}
                      />
                    </div>
                  </div>

                  {isCurrentOutOfScope && (
                    <div
                      role="status"
                      data-testid="out-of-scope-banner"
                      className="flex flex-wrap items-center justify-between gap-3 rounded border border-warning/60 bg-warning-container px-3 py-2 text-[12px] text-on-warning-container"
                    >
                      <div className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                        <span>
                          <strong>Item fora do escopo de análise.</strong>{" "}
                          Ignorado pela navegação sequencial e pela pesquisa automática; decisões sanitárias permanecem bloqueadas até inclusão explícita.
                          {currentItem.decision_type !== "PENDING"
                            ? " Há uma decisão histórica preservada."
                            : ""}
                        </span>
                      </div>
                      <button
                        type="button"
                        data-testid="include-in-scope-btn"
                        disabled={saving}
                        onClick={handleIncludeCurrentItemInScope}
                        className="shrink-0 rounded bg-primary px-3 py-1 text-[11.5px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-50"
                      >
                        Incluir no escopo de análise
                      </button>
                    </div>
                  )}

                  {currentItem.item_domain === "INDETERMINATE" && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-warning/40 bg-warning-container/70 px-3 py-2 text-[12px] text-on-warning-container">
                      <div className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                        <span>
                          Domínio indeterminado: selecione manualmente Medicamento ou Dispositivo médico antes de pesquisar.
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => handleChangeItemDomain("MEDICATION")}
                          className="rounded bg-primary px-2.5 py-1 text-[11px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-50"
                        >
                          Definir como Medicamento
                        </button>
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => handleChangeItemDomain("MEDICAL_DEVICE")}
                          className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11px] font-semibold text-on-surface hover:bg-surface-low disabled:opacity-50"
                        >
                          Definir como Dispositivo médico
                        </button>
                      </div>
                    </div>
                  )}

                  {currentItem.base_change_alert && (
                    <div className="flex items-start gap-2 rounded border border-warning/40 bg-warning-container/70 px-3 py-1.5 text-[12px] text-on-warning-container">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{currentItem.base_change_alert}</span>
                    </div>
                  )}

                  <div className="space-y-0.5">
                    <h1
                      className={`text-[18px] leading-snug font-bold tracking-tight text-on-surface break-words ${
                        isLongDescription && !expandLongDescription ? "line-clamp-2" : ""
                      }`}
                    >
                      {currentItem.description}
                    </h1>
                    {isLongDescription && (
                      <button
                        type="button"
                        onClick={() => setExpandLongDescription((prev) => !prev)}
                        className="text-[11.5px] font-semibold text-primary hover:underline"
                      >
                        {expandLongDescription
                          ? "Recolher descrição"
                          : "Ver descrição integral"}
                      </button>
                    )}
                    <div
                      data-testid="hero-offered-brand"
                      className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[12.5px] text-on-surface-variant"
                    >
                      <span className="font-semibold">Marca ofertada:</span>
                      <span className="font-bold text-primary">
                        {currentItem.offered_brand || "Não informada"}
                      </span>
                      {currentItem.original_offered_brand &&
                        currentItem.original_offered_brand !== currentItem.offered_brand && (
                          <span className="rounded-sm bg-surface-container px-1.5 py-0.5 text-[11px]">
                            Original: {currentItem.original_offered_brand}
                          </span>
                        )}
                    </div>
                  </div>

                  {firstDrugQuery ? (
                    <div className="grid grid-cols-2 gap-2 border-t border-copy-border/60 pt-2 text-[11.5px] md:grid-cols-4">
                      <div>
                        <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                          1. Princípio ativo
                        </span>
                        <span className="font-semibold text-on-surface break-words">
                          {firstDrugQuery.active_ingredients.join(", ") || "Não identificado"}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                          2. Concentração
                        </span>
                        <span className="font-semibold text-on-surface break-words">
                          {firstDrugQuery.concentrations.join("; ") || "Não identificada"}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                          3. Forma farmacêutica
                        </span>
                        <span className="font-semibold text-on-surface break-words">
                          {firstDrugQuery.pharmaceutical_form
                            ? formatFormLabel(firstDrugQuery.pharmaceutical_form)
                            : "Não identificada"}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10.5px] font-semibold text-on-surface-variant">
                          4. Volume / Apres.
                        </span>
                        <span className="font-semibold text-on-surface break-words">
                          {[firstDrugQuery.container_type, firstDrugQuery.volume_per_container]
                            .filter(Boolean)
                            .join(" ") || "Não especificado"}
                        </span>
                      </div>
                    </div>
                  ) : hasExtraProposalMetadata ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-copy-border/60 pt-1.5 text-[11.5px]">
                      <button
                        type="button"
                        onClick={() => setShowSecondaryDetails((prev) => !prev)}
                        className="inline-flex items-center gap-1 font-semibold text-secondary hover:text-primary"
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
                    </div>
                  ) : null}

                  {showSecondaryDetails && hasExtraProposalMetadata && (
                    <div className="grid grid-cols-1 gap-2 rounded border border-outline-variant/80 bg-complementary-surface p-2.5 text-[11.5px] text-on-surface-variant sm:grid-cols-3">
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
                          <span className="text-on-surface">
                            {currentItem.extra_model}
                          </span>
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

                  {currentItem.candidates_brand_warning && (
                    <div className="flex items-start gap-2 rounded border border-warning/40 bg-warning-container/70 px-3 py-1.5 text-[12px] text-on-warning-container">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{currentItem.candidates_brand_warning}</span>
                    </div>
                  )}
                </section>
              </div>

              <div className="flex min-h-0 flex-1 overflow-hidden">
                <div className="min-w-0 flex-1 space-y-4 overflow-y-auto p-4 lg:p-5">

              {currentItem.decision_type !== "PENDING" && (
                <section
                  data-testid="saved-decision-banner"
                  className="rounded-md border border-success/50 bg-success-container/45 px-4 py-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2.5">
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2 text-[12px]">
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-success" />
                        <span className="font-semibold text-on-success-container">
                          {currentItem.export_preview_text}
                        </span>
                        <span className="rounded-sm bg-success-container px-1.5 py-0.5 text-[10.5px] font-semibold text-on-success-container">
                          {DECISION_TYPE_LABELS[currentItem.decision_type] ||
                            currentItem.decision_type}
                        </span>
                        {currentItem.decision_source && (
                          <span className="rounded-sm bg-surface-lowest px-1.5 py-0.5 text-[10.5px] font-medium text-on-surface-variant">
                            {DECISION_SOURCE_LABELS[currentItem.decision_source] ||
                              currentItem.decision_source}
                          </span>
                        )}
                        {currentItem.official_verified && (
                          <span className="rounded-sm bg-primary-soft px-1.5 py-0.5 text-[10.5px] font-semibold text-primary">
                            Consulta oficial confirmada
                          </span>
                        )}
                        {currentItem.manual_unverified && (
                          <span className="rounded-sm bg-warning-container px-1.5 py-0.5 text-[10.5px] font-semibold text-on-warning-container">
                            Número não localizado na base local
                          </span>
                        )}
                      </div>
                      {currentItem.selected_presentation_description && (
                        <p className="truncate pl-6 text-[11px] text-on-surface-variant">
                          Apres.: {currentItem.selected_presentation_description}
                          {currentItem.selected_presentation_registration_number
                            ? ` (${currentItem.selected_presentation_registration_number})`
                            : ""}
                        </p>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        disabled={saving}
                        onClick={handleClearDecision}
                        className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-on-surface-variant hover:bg-surface-low disabled:opacity-40"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Desfazer seleção</span>
                      </button>
                      <button
                        type="button"
                        disabled={saving || isCurrentOutOfScope}
                        onClick={() => {
                          setManualModalError(null);
                          setManualModalOpen(true);
                        }}
                        className="inline-flex items-center gap-1 rounded border border-primary bg-surface-lowest px-2.5 py-1 text-[11.5px] font-semibold text-primary hover:bg-primary-soft disabled:opacity-40"
                      >
                        <span>Corrigir decisão</span>
                      </button>
                      {nextItem && conferenceId && (
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => selectAndLoadItem(conferenceId, nextItem.id)}
                          className="inline-flex items-center gap-1 rounded bg-primary px-2.5 py-1 text-[11.5px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-40"
                        >
                          <span>Avançar para Item {nextItem.item_number}</span>
                          <ArrowRight className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </section>
              )}

              <section aria-label="Resultados da pesquisa" className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="font-mono-tabular text-[17px] font-semibold tracking-tight text-on-surface">
                      {candidates.length > 0
                        ? `${storedCandidates} ${
                            storedCandidates === 1
                              ? "candidato disponibilizado"
                              : "candidatos disponibilizados"
                          }`
                        : currentItem.search_status === "AWAITING_SEARCH"
                          ? "Pesquisa ainda não realizada"
                          : currentItem.search_status === "SEARCHING"
                            ? "Pesquisa em andamento"
                            : currentItem.search_status === "SEARCH_ERROR"
                              ? "Pesquisa com falha"
                              : "Nenhum candidato encontrado"}
                    </h2>
                    <p
                      data-testid="conference-guidance-line"
                      className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-on-surface-variant"
                    >
                      {candidates.length > 0 ? (
                        <>
                          <span>
                            Exibindo <strong className="text-on-surface">{candidates.length}</strong> de{" "}
                            <strong className="text-on-surface">{storedCandidates}</strong> disponibilizados · Correspondência técnica não substitui a conferência oficial.
                          </span>
                          {(effectiveEvaluated > 0 ||
                            (retrievedCount !== null && retrievedCount > 0)) && (
                            <button
                              type="button"
                              aria-expanded={showSearchScopeDetails}
                              onClick={() =>
                                setShowSearchScopeDetails((prev) => !prev)
                              }
                              className="inline-flex items-center gap-1 rounded border border-outline-variant bg-complementary-surface px-2 py-0.5 text-[11px] font-semibold text-on-surface-variant hover:border-primary hover:text-primary"
                            >
                              <span>
                                {showSearchScopeDetails
                                  ? "Ocultar alcance"
                                  : "Alcance da busca"}
                              </span>
                              {showSearchScopeDetails ? (
                                <ChevronUp className="h-3 w-3" />
                              ) : (
                                <ChevronDown className="h-3 w-3" />
                              )}
                            </button>
                          )}
                        </>
                      ) : (
                        <>
                          Estado da pesquisa:{" "}
                          <strong className="text-on-surface">
                            {SEARCH_STATUS_LABELS[currentItem.search_status] ||
                              currentItem.search_status}
                          </strong>
                          .
                        </>
                      )}
                    </p>
                    {candidates.length > 0 && showSearchScopeDetails && (
                      <p
                        data-testid="search-scope-details"
                        className="mt-1.5 inline-flex flex-wrap items-center gap-x-3 rounded border border-outline-variant bg-complementary-surface px-2.5 py-1 text-[11.5px] text-on-surface-variant"
                      >
                        {effectiveEvaluated > 0 && (
                          <span>
                            <strong className="font-mono-tabular text-on-surface">
                              {effectiveEvaluated.toLocaleString("pt-BR")}
                            </strong>{" "}
                            avaliados na base local
                          </span>
                        )}
                        {retrievedCount !== null &&
                          retrievedCount > 0 &&
                          retrievedCount !== effectiveEvaluated && (
                            <span>
                              ·{" "}
                              <strong className="font-mono-tabular text-on-surface">
                                {retrievedCount}
                              </strong>{" "}
                              recuperados no recorte inicial
                            </span>
                          )}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={isCurrentOutOfScope}
                      aria-expanded={refinePanelVisible}
                      onClick={() => setShowRefineSearch((prev) => !prev)}
                      className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-[13px] font-semibold transition-colors disabled:opacity-40 ${
                        refinePanelVisible
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-outline-variant bg-surface-lowest text-on-surface hover:bg-surface-low"
                      }`}
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      <span>Refinar pesquisa</span>
                    </button>

                    <a
                      href={portalUrlForItem}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] font-semibold text-primary hover:bg-primary-soft"
                    >
                      <span>Portal oficial Anvisa</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>

                {refinePanelVisible && !isCurrentOutOfScope && (
                  <ComplementarySearchBox
                    key={`${currentItem.id}-${currentItem.item_domain || ""}-${currentItem.search_terms_used || ""}`}
                    initialQuery={searchDefaults.query}
                    initialBrand={searchDefaults.brand}
                    itemDomain={currentItem.item_domain}
                    searchTermsUsed={currentItem.search_terms_used}
                    loading={researching}
                    onSearch={handleComplementaryResearch}
                  />
                )}

                {loadingCandidates ? (
                  <div className="rounded-md border border-outline-variant bg-surface-lowest p-6 text-center text-[13px] text-on-surface-variant">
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
                              offeredBrand={currentItem.offered_brand}
                              isSelected={isSelected}
                              isInspecting={inspectedCandidateId === cand.id}
                              isOtherCandidateAfterSelection={
                                currentItem.decision_type !== "PENDING" && !isSelected
                              }
                              selectedPresentationReg={
                                currentItem.selected_presentation_registration_number
                              }
                              saving={saving || isCurrentOutOfScope}
                              defaultDecisionType={defaultDecisionType}
                              onInspect={(c) =>
                                setInspectedCandidateId((prev) =>
                                  prev === c.id ? null : c.id,
                                )
                              }
                              onToggleSelect={handleToggleCandidateSelect}
                              onSelectAndAdvance={handleSelectAndAdvanceCandidate}
                              onAdvanceNext={
                                nextItem && conferenceId
                                  ? () => selectAndLoadItem(conferenceId, nextItem.id)
                                  : undefined
                              }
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
                            offeredBrand={currentItem.offered_brand}
                            isSelected={isSelected}
                            isInspecting={inspectedCandidateId === cand.id}
                            isOtherCandidateAfterSelection={
                              currentItem.decision_type !== "PENDING" && !isSelected
                            }
                            selectedPresentationReg={
                              currentItem.selected_presentation_registration_number
                            }
                            saving={saving || isCurrentOutOfScope}
                            defaultDecisionType={defaultDecisionType}
                            onInspect={(c) =>
                              setInspectedCandidateId((prev) =>
                                prev === c.id ? null : c.id,
                              )
                            }
                            onToggleSelect={handleToggleCandidateSelect}
                            onSelectAndAdvance={handleSelectAndAdvanceCandidate}
                            onAdvanceNext={
                              nextItem && conferenceId
                                ? () => selectAndLoadItem(conferenceId, nextItem.id)
                                : undefined
                            }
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
                          className="rounded border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-semibold text-on-surface hover:bg-surface-low disabled:opacity-50"
                        >
                          {loadingMoreCandidates
                            ? "Carregando mais..."
                            : `Carregar mais registros (${candidates.length} de ${storedCandidates})`}
                        </button>
                      </div>
                    )}
                  </div>
                ) : isEmptyOrErrorSearch ? (
                  <div className="space-y-4">
                    {currentItem.search_status === "AWAITING_SEARCH" && (
                      <div className="flex flex-wrap items-center justify-between gap-4 rounded-md border border-outline-variant bg-surface-lowest p-5">
                        <div className="flex items-start gap-3">
                          <ListChecks className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
                          <div>
                            <h3 className="text-[15px] font-semibold text-on-surface">
                              Pesquisa ainda não realizada para este item
                            </h3>
                            <p className="mt-0.5 text-[13px] text-on-surface-variant">
                              Execute a pesquisa automática para consultar as bases locais da Anvisa, ou utilize a pesquisa complementar acima.
                            </p>
                          </div>
                        </div>
                        <button
                          type="button"
                          disabled={researching || isCurrentOutOfScope}
                          onClick={() => handleComplementaryResearch({})}
                          className="inline-flex items-center gap-1.5 rounded bg-primary px-4 py-2 text-[13px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-50"
                        >
                          <Play className="h-4 w-4" />
                          <span>
                            {researching ? "Pesquisando..." : "Pesquisar este item"}
                          </span>
                        </button>
                      </div>
                    )}

                    {currentItem.search_status === "SEARCHING" && (
                      <div className="flex items-center gap-3 rounded-md border border-outline-variant bg-surface-lowest p-5 text-[13px] text-on-surface-variant">
                        <Loader2 className="h-5 w-5 animate-spin text-primary" />
                        <span>Pesquisa em andamento na base local...</span>
                      </div>
                    )}

                    {currentItem.search_status === "SEARCH_ERROR" && (
                      <div className="flex flex-wrap items-center justify-between gap-4 rounded-md border border-error/40 bg-error-container/60 p-5 text-on-error-container">
                        <div className="flex items-start gap-3">
                          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
                          <div>
                            <h3 className="text-[15px] font-semibold">
                              Pesquisa com falha durante a consulta automática
                            </h3>
                            <p className="mt-0.5 text-[13px]">
                              {currentItem.search_error
                                ? `Detalhe técnico registrado: ${currentItem.search_error}. `
                                : ""}
                              Você pode repetir a busca ou ajustar os termos em Refinar pesquisa acima.
                            </p>
                          </div>
                        </div>
                        <button
                          type="button"
                          disabled={researching || isCurrentOutOfScope}
                          onClick={() => handleComplementaryResearch({})}
                          className="inline-flex items-center gap-1.5 rounded bg-error px-3.5 py-2 text-[12px] font-semibold text-on-error hover:opacity-90 disabled:opacity-50"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          <span>Repetir busca</span>
                        </button>
                      </div>
                    )}

                    {(currentItem.search_status === "NOT_FOUND" ||
                      currentItem.search_status === "INSUFFICIENT_MATCH") && (
                      <div className="space-y-3 rounded-md border border-outline-variant bg-surface-lowest p-5">
                        <div className="flex items-start gap-3">
                          <SearchX className="mt-0.5 h-5 w-5 shrink-0 text-warning" />
                          <div>
                            <h3 className="text-[15px] font-semibold text-on-surface">
                              {currentItem.offered_brand
                                ? `Nenhum candidato satisfatório encontrado para a marca "${currentItem.offered_brand}"`
                                : "Nenhum candidato satisfatório encontrado na base local"}
                            </h3>
                            <p className="mt-0.5 text-[13px] text-on-surface-variant">
                              A ausência de candidatos na base local não significa isenção nem irregularidade sanitária. Refine os termos acima ou informe manualmente após conferência oficial.
                            </p>
                          </div>
                        </div>

                        {!isCurrentOutOfScope && (
                          <div className="space-y-2.5 rounded-md border border-outline-variant/80 bg-complementary-surface p-3.5">
                            <h4 className="text-[13px] font-semibold text-on-surface">
                              Decisão manual rápida
                            </h4>
                            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                              <label className="block text-[11.5px] font-medium text-on-surface-variant">
                                Número do registro ANVISA (Base ou Apresentação)
                                <input
                                  type="text"
                                  value={quickManualReg}
                                  disabled={saving}
                                  onChange={(e) => setQuickManualReg(e.target.value)}
                                  placeholder="Ex.: 1031100420015"
                                  className="font-mono-tabular mt-1 w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px] text-on-surface focus:border-primary focus:outline-none"
                                />
                              </label>
                              <label className="block text-[11.5px] font-medium text-on-surface-variant">
                                Observação / justificativa
                                <input
                                  type="text"
                                  value={quickManualNotes}
                                  disabled={saving}
                                  onChange={(e) => setQuickManualNotes(e.target.value)}
                                  placeholder="Opcional"
                                  className="mt-1 w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px] text-on-surface focus:border-primary focus:outline-none"
                                />
                              </label>
                            </div>
                            <div className="flex flex-wrap items-center justify-end gap-2">
                              <button
                                type="button"
                                disabled={saving}
                                onClick={handleMarkPendingRevision}
                                className="rounded border border-warning/50 bg-warning-container px-3 py-1.5 text-[12px] font-semibold text-on-warning-container hover:opacity-90 disabled:opacity-40"
                              >
                                Marcar para revisão posterior
                              </button>
                              <button
                                type="button"
                                disabled={saving}
                                onClick={() => handleQuickManualSave(false)}
                                className="rounded border border-primary bg-surface-lowest px-3 py-1.5 text-[12px] font-semibold text-primary hover:bg-primary-soft disabled:opacity-40"
                              >
                                Salvar decisão manual
                              </button>
                              <button
                                type="button"
                                disabled={saving}
                                onClick={() => handleQuickManualSave(true)}
                                className="rounded bg-primary px-3.5 py-1.5 text-[12px] font-semibold text-on-primary hover:bg-primary-container disabled:opacity-40"
                              >
                                Salvar e avançar
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <a
                        href={portalUrlForItem}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-start justify-between gap-3 rounded-md border border-outline-variant bg-surface-lowest p-4 text-left transition-colors hover:bg-surface-low"
                      >
                        <div className="flex items-start gap-3">
                          <Globe className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
                          <div>
                            <span className="block text-[14px] font-semibold text-on-surface">
                              Consultar portal oficial da Anvisa
                            </span>
                            <span className="mt-0.5 block text-[12px] text-on-surface-variant">
                              Abrir a consulta pública oficial em nova aba para busca direta por CNPJ ou processo.
                            </span>
                          </div>
                        </div>
                        <ExternalLink className="h-4 w-4 shrink-0 text-on-surface-variant" />
                      </a>

                      <button
                        type="button"
                        onClick={() =>
                          operationalSectionRef.current?.scrollIntoView({
                            behavior: "smooth",
                            block: "nearest",
                          })
                        }
                        className="flex items-start justify-between gap-3 rounded-md border border-outline-variant bg-surface-lowest p-4 text-left transition-colors hover:bg-surface-low"
                      >
                        <div className="flex items-start gap-3">
                          <History className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
                          <div>
                            <span className="block text-[14px] font-semibold text-on-surface">
                              Consultar referências históricas ({operationalRefsCount})
                            </span>
                            <span className="mt-0.5 block text-[12px] text-on-surface-variant">
                              Ver registros aplicados anteriormente na Memória operacional para este produto.
                            </span>
                          </div>
                        </div>
                        <ChevronRight className="h-4 w-4 shrink-0 text-on-surface-variant" />
                      </button>

                      <button
                        type="button"
                        disabled={saving || isCurrentOutOfScope}
                        onClick={() => {
                          setManualModalError(null);
                          setManualPrefill(null);
                          setManualModalOpen(true);
                        }}
                        className="flex items-start justify-between gap-3 rounded-md border border-outline-variant bg-surface-lowest p-4 text-left transition-colors hover:border-primary hover:bg-surface-low disabled:opacity-40"
                      >
                        <div className="flex items-start gap-3">
                          <SlidersHorizontal className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
                          <div>
                            <span className="block text-[14px] font-semibold text-on-surface">
                              Definir manualmente
                            </span>
                            <span className="mt-0.5 block text-[12px] text-on-surface-variant">
                              Informar registro, notificação, isenção, não aplicabilidade ou outra informação.
                            </span>
                          </div>
                        </div>
                        <ChevronRight className="h-4 w-4 shrink-0 text-on-surface-variant" />
                      </button>

                      <button
                        type="button"
                        disabled={saving}
                        onClick={handleMarkPendingRevision}
                        className="flex items-start justify-between gap-3 rounded-md border border-outline-variant bg-surface-lowest p-4 text-left transition-colors hover:bg-surface-low disabled:opacity-50"
                      >
                        <div className="flex items-start gap-3">
                          <Flag className="mt-0.5 h-5 w-5 shrink-0 text-warning" />
                          <div>
                            <span className="block text-[14px] font-semibold text-on-surface">
                              Marcar para revisão posterior
                            </span>
                            <span className="mt-0.5 block text-[12px] text-on-surface-variant">
                              Sinalizar o item para revisão sem bloquear a exportação da planilha.
                            </span>
                          </div>
                        </div>
                        <ChevronRight className="h-4 w-4 shrink-0 text-on-surface-variant" />
                      </button>
                    </div>
                  </div>
                ) : null}

                <div ref={operationalSectionRef} className="space-y-3 pt-1">
                  <OperationalMemoryReferencesCard
                    data={operationalRefs}
                    loading={loadingOperationalRefs}
                    onUseReference={handleUseOperationalReference}
                  />

                  {!isEmptyOrErrorSearch && (
                    <button
                      type="button"
                      disabled={saving || isCurrentOutOfScope}
                      onClick={() => {
                        setManualModalError(null);
                        setManualPrefill(null);
                        setManualModalOpen(true);
                      }}
                      className="group flex w-full items-center justify-between gap-4 rounded-md border border-outline-variant bg-complementary-surface px-5 py-3.5 text-left transition-colors hover:border-primary disabled:opacity-40"
                    >
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-outline-variant bg-surface-low text-on-surface-variant group-hover:text-primary">
                          <SlidersHorizontal className="h-4 w-4" />
                        </div>
                        <div>
                          <span className="block text-[14px] font-semibold text-on-surface group-hover:text-primary">
                            Definir manualmente
                          </span>
                          <span className="block text-[12px] text-on-surface-variant">
                            Informe registro, notificação, isenção, não aplicabilidade ou outra informação para o relatório.
                          </span>
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-outline group-hover:text-primary" />
                    </button>
                  )}
                </div>
              </section>
                </div>

                {inspectedCandidate && (
                  <CandidateDetailDrawer
                    candidate={inspectedCandidate}
                    position={inspectedIndex}
                    total={candidates.length}
                    isSelected={isCandidateSelected(inspectedCandidate)}
                    selectedPresentationReg={
                      currentItem.selected_presentation_registration_number
                    }
                    saving={saving}
                    selectionDisabled={isCurrentOutOfScope}
                    onClose={() => setInspectedCandidateId(null)}
                    onSelect={(cand, pres) => handleToggleCandidateSelect(cand, pres)}
                    onSelectAndAdvance={(cand, pres) =>
                      handleSelectAndAdvanceCandidate(cand, pres)
                    }
                  />
                )}
              </div>
            </>
          )}
        </main>
      </div>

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
