import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Plus,
  Search,
} from "lucide-react";
import {
  createCommercialIdentity,
  deactivateCommercialRelationship,
  endCommercialRelationship,
  getCommercialIdentityDetail,
  getCommercialStatus,
  listCommercialIdentities,
  listPendingCommercialRelationships,
  previewCommercialResolution,
} from "../api/commercialKnowledge";
import type {
  CommercialIdentityDetailResponse,
  CommercialIdentityListItem,
  CommercialPreviewResponse,
  CommercialRelationship,
  CommercialStatusResponse,
} from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { CompanyDetailDrawer } from "../components/CompanyDetailDrawer";
import { RelationshipReviewForm } from "../components/RelationshipReviewForm";
import {
  EVIDENCE_SCOPE_LABELS,
  RELATIONSHIP_TYPE_LABELS,
  SOURCE_LABELS,
  sourceBadgeClass,
  VALIDITY_STATUS_LABELS,
  validityBadgeClass,
  VERIFICATION_LABELS,
  verificationBadgeClass,
} from "../utils/commercial";
import { formatCnpj } from "../utils/sanitary";

type PendingFilter =
  | "all"
  | "unverified"
  | "ambiguous"
  | "unresolved_relationships"
  | "legacy_indeterminate";

type ReviewQueueFilter =
  | "all_reviewable"
  | "missing_target"
  | "unverified"
  | "unclassified"
  | "unknown_validity"
  | "ended_or_inactive"
  | "all";

type ActiveTab = "identities" | "review_relationships";

const PENDING_FILTERS: { key: PendingFilter; label: string }[] = [
  { key: "all", label: "Todas" },
  { key: "unverified", label: "Não verificadas" },
  { key: "ambiguous", label: "Ambíguas / compartilhadas" },
  { key: "unresolved_relationships", label: "Sem destino identificado" },
  { key: "legacy_indeterminate", label: "Divergências legadas" },
];

const REVIEW_FILTERS: { key: ReviewQueueFilter; label: string }[] = [
  { key: "all_reviewable", label: "Todos a revisar" },
  { key: "missing_target", label: "Sem destino" },
  { key: "unverified", label: "Não verificados" },
  { key: "unclassified", label: "Sem classificação" },
  { key: "unknown_validity", label: "Vigência desconhecida" },
  { key: "ended_or_inactive", label: "Encerrados / desativados" },
  { key: "all", label: "Todos ativos" },
];

export function CommercialKnowledgePage() {
  const [searchParams] = useSearchParams();
  const initialQuery = searchParams.get("q") || "";
  const [status, setStatus] = useState<CommercialStatusResponse | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTab>("identities");

  const [query, setQuery] = useState(initialQuery);
  const [searchType, setSearchType] = useState("all");
  const [sourceFilter, setSourceFilter] = useState("");
  const [verificationFilter, setVerificationFilter] = useState("");
  const [pendingFilter, setPendingFilter] = useState<PendingFilter>("all");
  const [includeInactive, setIncludeInactive] = useState(false);

  const [items, setItems] = useState<CommercialIdentityListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [preview, setPreview] = useState<CommercialPreviewResponse | null>(null);
  const [previewTerm, setPreviewTerm] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [detail, setDetail] = useState<CommercialIdentityDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newRefName, setNewRefName] = useState("");
  const [newCnpj, setNewCnpj] = useState("");
  const [newCountry, setNewCountry] = useState("BRASIL");
  const [newVerStatus, setNewVerStatus] = useState("MANUAL_VERIFIED");
  const [newEvidence, setNewEvidence] = useState("");
  const [creatingIdentity, setCreatingIdentity] = useState(false);

  const [reviewRels, setReviewRels] = useState<CommercialRelationship[]>([]);
  const [reviewRelsTotal, setReviewRelsTotal] = useState(0);
  const [reviewRelsPage, setReviewRelsPage] = useState(1);
  const [reviewFilter, setReviewFilter] = useState<ReviewQueueFilter>("all_reviewable");
  const [reviewQuery, setReviewQuery] = useState("");
  const [reviewingRelId, setReviewingRelId] = useState<string | null>(null);

  const loadStatusAndList = useCallback(
    async (targetPage = 1) => {
      setLoading(true);
      setError(null);
      try {
        const [st, listRes] = await Promise.all([
          getCommercialStatus(),
          listCommercialIdentities({
            q: query,
            search_type: searchType,
            source: sourceFilter || undefined,
            verification_status: verificationFilter || undefined,
            pending_filter: pendingFilter,
            include_inactive: includeInactive,
            page: targetPage,
            page_size: 15,
          }),
        ]);
        setStatus(st);
        setItems(listRes.items);
        setTotal(listRes.total);
        setPage(listRes.page);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Erro ao carregar base de conhecimento comercial.",
        );
      } finally {
        setLoading(false);
      }
    },
    [query, searchType, sourceFilter, verificationFilter, pendingFilter, includeInactive],
  );

  const loadDetail = useCallback(
    async (identityId: string) => {
      setSelectedId(identityId);
      setDrawerOpen(true);
      setLoadingDetail(true);
      setError(null);
      try {
        const res = await getCommercialIdentityDetail(identityId, includeInactive);
        setDetail(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erro ao carregar detalhes.");
      } finally {
        setLoadingDetail(false);
      }
    },
    [includeInactive],
  );

  const loadReviewRelationships = useCallback(
    async (targetPage = 1) => {
      setError(null);
      try {
        const res = await listPendingCommercialRelationships(
          targetPage,
          15,
          reviewFilter,
          reviewQuery,
        );
        setReviewRels(res.items);
        setReviewRelsTotal(res.total);
        setReviewRelsPage(res.page);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Erro ao listar vínculos a revisar.",
        );
      }
    },
    [reviewFilter, reviewQuery],
  );

  useEffect(() => {
    void loadStatusAndList(1);
  }, [loadStatusAndList]);

  useEffect(() => {
    if (activeTab === "review_relationships" && status?.tables_available) {
      void loadReviewRelationships(1);
    }
  }, [activeTab, status?.tables_available, loadReviewRelationships]);

  async function refreshCurrent(identityId?: string, message?: string) {
    if (message) setNotice(message);
    await loadStatusAndList(page);
    const idToReload = identityId ?? selectedId;
    if (idToReload && drawerOpen) {
      await loadDetail(idToReload);
    }
    if (activeTab === "review_relationships") {
      await loadReviewRelationships(reviewRelsPage);
    }
  }

  async function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    await loadStatusAndList(1);
  }

  async function handlePreviewSubmit(e: FormEvent) {
    e.preventDefault();
    if (!previewTerm.trim()) {
      setPreview(null);
      return;
    }
    setPreviewLoading(true);
    setError(null);
    try {
      const digitsOnly = previewTerm.replace(/\D/g, "");
      const res = await previewCommercialResolution({
        term: digitsOnly.length === 14 ? undefined : previewTerm.trim(),
        cnpj: digitsOnly.length === 14 ? digitsOnly : undefined,
      });
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro na prévia de colisão.");
    } finally {
      setPreviewLoading(false);
    }
  }

  async function handleCreateIdentity(e: FormEvent) {
    e.preventDefault();
    setCreatingIdentity(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createCommercialIdentity({
        reference_name: newRefName,
        cnpj: newCnpj.trim() || null,
        country: newCountry.trim() || null,
        verification_status: newVerStatus,
        evidence: newEvidence.trim() || null,
      });
      setShowCreateForm(false);
      setNewRefName("");
      setNewCnpj("");
      setNewEvidence("");
      setNotice(`Identidade cadastrada: ${created.reference_name}.`);
      setSelectedId(created.id);
      setDrawerOpen(true);
      await loadStatusAndList(page);
      await loadDetail(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao cadastrar identidade.");
    } finally {
      setCreatingIdentity(false);
    }
  }

  const summary = status?.summary;
  const missingTargetCount =
    summary?.relationships_missing_target ?? summary?.unresolved_relationships ?? 0;
  const unverifiedRelsCount = summary?.relationships_unverified ?? 0;
  const unclassifiedRelsCount = summary?.relationships_unclassified ?? 0;
  const unknownValidityRelsCount = summary?.relationships_unknown_validity ?? 0;
  const endedOrInactiveRelsCount = summary?.relationships_ended_or_inactive ?? 0;

  const totalPages = Math.max(1, Math.ceil(total / 15));
  const reviewRelsTotalPages = Math.max(1, Math.ceil(reviewRelsTotal / 15));

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] space-y-6 px-4 py-8 md:px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <h1 className="text-[24px] font-semibold tracking-tight text-on-surface">
              Conhecimento comercial
            </h1>
            <p className="text-[13px] text-on-surface-variant">
              Consulta e curadoria de identidades empresariais, aliases, marcas e vínculos comerciais.
            </p>
          </div>

          {status?.tables_available && (
            <button
              type="button"
              onClick={() => setShowCreateForm((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
            >
              <Plus className="h-4 w-4" />
              <span>Nova empresa</span>
            </button>
          )}
        </div>

        {status && !status.tables_available && (
          <div
            role="status"
            data-testid="commercial-tables-unavailable"
            className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-4 text-[13px] text-amber-950"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <div className="space-y-1">
              <p className="font-semibold">Base de conhecimento comercial indisponível neste banco</p>
              <p>
                {status.message ||
                  "As tabelas comerciais da Fase 4A/4C não foram aplicadas ao banco atual. As conferências sanitárias e consultas ANVISA seguem funcionando normalmente."}
              </p>
            </div>
          </div>
        )}

        {status?.tables_available && summary && (
          <section className="space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-4 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="rounded bg-surface-low px-2.5 py-1 font-medium text-on-surface">
                  Empresas: <strong>{summary.identities_total}</strong>
                </span>
                <span className="rounded bg-surface-low px-2.5 py-1 font-medium text-on-surface">
                  Marcas: <strong>{summary.brands_total}</strong>
                </span>
                <span className="rounded bg-amber-100 px-2.5 py-1 font-medium text-amber-950">
                  Aliases compartilhados: <strong>{summary.ambiguous_aliases}</strong>
                </span>
              </div>

              <span className="rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11px] font-medium text-on-surface-variant">
                Ranqueamento automático:{" "}
                {status.commercial_integration_enabled ? "Ativado" : "Desativado (padrão)"}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 border-t border-outline-variant/50 pt-2.5 text-[11px]">
              <span className="rounded bg-surface-low px-2 py-1 text-on-surface-variant">
                Sem destino: <strong>{missingTargetCount}</strong>
              </span>
              <span className="rounded bg-amber-50 px-2 py-1 text-amber-950">
                Não verificados: <strong>{unverifiedRelsCount}</strong>
              </span>
              <span className="rounded bg-amber-50 px-2 py-1 text-amber-950">
                Sem classificação: <strong>{unclassifiedRelsCount}</strong>
              </span>
              <span className="rounded bg-amber-50 px-2 py-1 text-amber-950">
                Vigência desconhecida: <strong>{unknownValidityRelsCount}</strong>
              </span>
              <span className="rounded bg-surface-low px-2 py-1 text-on-surface-variant">
                Encerrados / desativados: <strong>{endedOrInactiveRelsCount}</strong>
              </span>
            </div>

            {missingTargetCount === 0 &&
              (unverifiedRelsCount > 0 ||
                unclassifiedRelsCount > 0 ||
                unknownValidityRelsCount > 0) && (
                <p className="text-[11px] text-on-surface-variant">
                  Todas as empresas de destino foram identificadas, mas ainda existem vínculos não verificados, sem classificação ou com vigência desconhecida.
                </p>
              )}

            <div className="flex flex-wrap gap-2 border-t border-outline-variant/60 pt-3">
              <button
                type="button"
                onClick={() => setActiveTab("identities")}
                className={`rounded-lg px-3 py-1.5 text-[12px] font-semibold transition-colors ${
                  activeTab === "identities"
                    ? "bg-primary text-white"
                    : "bg-surface-low text-on-surface-variant hover:text-on-surface"
                }`}
              >
                Empresas e curadoria
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("review_relationships")}
                className={`rounded-lg px-3 py-1.5 text-[12px] font-semibold transition-colors ${
                  activeTab === "review_relationships"
                    ? "bg-primary text-white"
                    : "bg-surface-low text-on-surface-variant hover:text-on-surface"
                }`}
              >
                Vínculos a revisar ({unverifiedRelsCount + missingTargetCount})
              </button>
            </div>
          </section>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-error/30 bg-error-container/70 p-4 text-[13px] text-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {notice && (
          <div className="flex items-start gap-2 rounded-xl border border-tertiary/25 bg-tertiary-fixed/70 p-3.5 text-[13px] text-tertiary">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        {showCreateForm && status?.tables_available && (
          <form
            onSubmit={handleCreateIdentity}
            className="space-y-3 rounded-xl border border-primary/30 bg-surface-lowest p-5 shadow-xs"
          >
            <h2 className="text-[15px] font-semibold text-on-surface">
              Cadastrar identidade empresarial
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1 text-[12px] font-medium text-on-surface-variant sm:col-span-2">
                <span>Razão social / nome de referência *</span>
                <input
                  type="text"
                  required
                  value={newRefName}
                  onChange={(e) => setNewRefName(e.target.value)}
                  placeholder="Ex.: ALPHA PRODUTOS MEDICOS LTDA"
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>

              <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                <span>CNPJ (opcional para fabricante estrangeiro)</span>
                <input
                  type="text"
                  value={newCnpj}
                  onChange={(e) => setNewCnpj(e.target.value)}
                  placeholder="14 dígitos (ex.: 01.057.428/0001-33)"
                  className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>

              <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                <span>País</span>
                <input
                  type="text"
                  value={newCountry}
                  onChange={(e) => setNewCountry(e.target.value)}
                  placeholder="BRASIL, ALEMANHA, EUA..."
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>

              <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                <span>Verificação inicial</span>
                <select
                  value={newVerStatus}
                  onChange={(e) => setNewVerStatus(e.target.value)}
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                >
                  <option value="MANUAL_VERIFIED">Verificado manualmente</option>
                  <option value="UNVERIFIED">Não verificado</option>
                </select>
              </label>

              <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                <span>Fonte ou justificativa</span>
                <input
                  type="text"
                  value={newEvidence}
                  onChange={(e) => setNewEvidence(e.target.value)}
                  placeholder="Proposta comercial, catálogo, CNPJ..."
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="rounded-lg border border-outline-variant px-3 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={creatingIdentity}
                className="rounded-lg bg-primary px-4 py-1.5 text-[12px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
              >
                {creatingIdentity ? "Salvando..." : "Salvar empresa"}
              </button>
            </div>
          </form>
        )}

        {status?.tables_available && activeTab === "review_relationships" && (
          <section className="space-y-4 rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs">
            <div className="space-y-1.5">
              <h2 className="text-[16px] font-semibold text-on-surface">
                Vínculos a revisar
              </h2>
              <p className="rounded-lg border border-outline-variant/60 bg-surface-low px-3 py-2 text-[12px] text-on-surface-variant">
                Vínculos legados não tipificados não são utilizados para expansão automática das pesquisas. A revisão integral do conhecimento legado não é obrigatória para usar a aplicação.
              </p>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void loadReviewRelationships(1);
              }}
              className="flex flex-wrap gap-2"
            >
              <input
                type="text"
                value={reviewQuery}
                onChange={(e) => setReviewQuery(e.target.value)}
                placeholder="Filtrar vínculos por empresa, CNPJ ou justificativa..."
                className="min-w-[200px] flex-1 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px]"
              />
              <button
                type="submit"
                className="rounded-lg bg-primary px-3.5 py-1.5 text-[12px] font-semibold text-white"
              >
                Filtrar
              </button>
            </form>

            <div className="flex flex-wrap gap-1.5">
              {REVIEW_FILTERS.map((rf) => (
                <button
                  key={rf.key}
                  type="button"
                  onClick={() => setReviewFilter(rf.key)}
                  className={`rounded-full px-3 py-1 text-[11px] font-semibold transition-colors ${
                    reviewFilter === rf.key
                      ? "bg-primary text-white"
                      : "border border-outline-variant bg-surface-low text-on-surface-variant hover:text-on-surface"
                  }`}
                >
                  {rf.label}
                </button>
              ))}
            </div>

            {reviewRels.length === 0 ? (
              <p className="rounded-lg bg-surface-low p-4 text-[13px] text-on-surface-variant">
                Nenhum vínculo encontrado para este filtro.
              </p>
            ) : (
              <div className="space-y-3">
                {reviewRels.map((rel) => (
                  <div
                    key={rel.id}
                    className={`space-y-2 rounded-lg border border-outline-variant p-3.5 ${
                      !rel.is_active ? "opacity-70" : ""
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-0.5 text-[13px]">
                        <p className="font-semibold text-on-surface">
                          {rel.source_identity_name || rel.source_identity_id}
                          {rel.source_identity_cnpj && (
                            <span className="font-mono-tabular ml-2 text-[12px] font-normal text-on-surface-variant">
                              {formatCnpj(rel.source_identity_cnpj)}
                            </span>
                          )}
                        </p>
                        <p className="text-[12px] text-on-surface-variant">
                          Destino:{" "}
                          <strong>
                            {rel.target_identity_name ||
                              `Não identificado (${rel.unresolved_target_name || "sem nome"})`}
                          </strong>
                          {rel.target_identity_cnpj && (
                            <span className="font-mono-tabular ml-1.5">
                              ({formatCnpj(rel.target_identity_cnpj)})
                            </span>
                          )}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-1">
                        <span
                          className={`rounded px-2 py-0.5 text-[11px] font-semibold ${verificationBadgeClass(
                            rel.verification_status,
                          )}`}
                        >
                          {VERIFICATION_LABELS[rel.verification_status] ||
                            rel.verification_status}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[11px] font-semibold ${validityBadgeClass(
                            rel.validity_status,
                          )}`}
                        >
                          {VALIDITY_STATUS_LABELS[rel.validity_status] ||
                            rel.validity_status}
                        </span>
                        {!rel.is_active && (
                          <span className="rounded bg-error-container px-2 py-0.5 text-[11px] font-semibold text-on-error-container">
                            Desativado
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-on-surface-variant">
                      <span className="rounded bg-surface-low px-2 py-0.5 font-medium text-on-surface">
                        {RELATIONSHIP_TYPE_LABELS[rel.relationship_type] ||
                          rel.relationship_type}
                        {rel.relationship_type_detail
                          ? `: ${rel.relationship_type_detail}`
                          : ""}
                      </span>
                      <span className="rounded bg-surface-low px-2 py-0.5">
                        {EVIDENCE_SCOPE_LABELS[rel.evidence_scope] || rel.evidence_scope}
                      </span>
                      {rel.reciprocal_relationships.length > 0 && (
                        <span className="rounded bg-primary-fixed/60 px-2 py-0.5 font-medium text-primary">
                          Possui vínculo inverso
                        </span>
                      )}
                    </div>

                    {rel.evidence && (
                      <p className="text-[11px] text-on-surface-variant">
                        Fonte/justificativa: {rel.evidence}
                      </p>
                    )}
                    {rel.end_reason && (
                      <p className="text-[11px] text-on-surface-variant">
                        Encerramento: {rel.end_reason}
                      </p>
                    )}
                    {rel.deactivation_reason && (
                      <p className="text-[11px] text-error">
                        Desativado por incorreção: {rel.deactivation_reason}
                      </p>
                    )}

                    {rel.is_active && !rel.is_official && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() =>
                            setReviewingRelId((prev) => (prev === rel.id ? null : rel.id))
                          }
                          className="rounded-lg bg-primary px-3 py-1 text-[12px] font-semibold text-white hover:bg-primary-container"
                        >
                          Revisar vínculo
                        </button>
                        {rel.validity_status !== "ENDED" && (
                          <button
                            type="button"
                            onClick={async () => {
                              const reason = window.prompt(
                                "Motivo ou fonte do encerramento histórico (o vínculo permanecerá como referência histórica):",
                              );
                              if (!reason?.trim()) return;
                              try {
                                await endCommercialRelationship(rel.id, {
                                  end_reason: reason.trim(),
                                });
                                await refreshCurrent(
                                  undefined,
                                  "Encerramento histórico registrado preservando o vínculo.",
                                );
                              } catch (err) {
                                setError(
                                  err instanceof Error
                                    ? err.message
                                    : "Erro ao registrar encerramento.",
                                );
                              }
                            }}
                            className="rounded-lg border border-outline-variant px-3 py-1 text-[12px] font-medium text-on-surface hover:bg-surface-low"
                          >
                            Registrar encerramento
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={async () => {
                            const reason = window.prompt(
                              "Motivo da desativação por incorreção (para vínculos encerrados historicamente, use Registrar encerramento):",
                            );
                            if (!reason?.trim()) return;
                            try {
                              await deactivateCommercialRelationship(
                                rel.id,
                                reason.trim(),
                              );
                              await refreshCurrent(
                                undefined,
                                "Vínculo desativado por incorreção preservando histórico.",
                              );
                            } catch (err) {
                              setError(
                                err instanceof Error
                                  ? err.message
                                  : "Erro ao desativar vínculo.",
                              );
                            }
                          }}
                          className="rounded-lg border border-outline-variant px-3 py-1 text-[12px] font-medium text-error hover:bg-surface-low"
                        >
                          Desativar por incorreção
                        </button>
                      </div>
                    )}

                    {reviewingRelId === rel.id && (
                      <RelationshipReviewForm
                        rel={rel}
                        onCancel={() => setReviewingRelId(null)}
                        onError={(msg) => setError(msg)}
                        onSaved={async (msg) => {
                          setReviewingRelId(null);
                          await refreshCurrent(undefined, msg);
                        }}
                      />
                    )}
                  </div>
                ))}
              </div>
            )}

            {reviewRelsTotalPages > 1 && (
              <div className="flex items-center justify-between border-t border-outline-variant/60 pt-3 text-[12px]">
                <button
                  type="button"
                  disabled={reviewRelsPage <= 1}
                  onClick={() => loadReviewRelationships(reviewRelsPage - 1)}
                  className="inline-flex items-center gap-1 rounded border border-outline-variant px-2.5 py-1 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Anterior
                </button>
                <span>
                  Página {reviewRelsPage} de {reviewRelsTotalPages}
                </span>
                <button
                  type="button"
                  disabled={reviewRelsPage >= reviewRelsTotalPages}
                  onClick={() => loadReviewRelationships(reviewRelsPage + 1)}
                  className="inline-flex items-center gap-1 rounded border border-outline-variant px-2.5 py-1 disabled:opacity-40"
                >
                  Próxima
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </section>
        )}

        {status?.tables_available && activeTab === "identities" && (
          <>
            <section className="space-y-4 rounded-xl border border-outline-variant bg-surface-lowest p-5 shadow-xs">
              <form onSubmit={handleSearchSubmit} className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Buscar por nome, CNPJ, alias ou marca..."
                    aria-label="Buscar conhecimento comercial"
                    className="min-w-[220px] flex-1 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                  <select
                    value={searchType}
                    onChange={(e) => setSearchType(e.target.value)}
                    aria-label="Campo de busca"
                    className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface"
                  >
                    <option value="all">Todos os campos</option>
                    <option value="name">Nome</option>
                    <option value="cnpj">CNPJ</option>
                    <option value="alias">Alias</option>
                    <option value="brand">Marca</option>
                  </select>
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
                  >
                    <Search className="h-4 w-4" />
                    <span>Buscar</span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {PENDING_FILTERS.map((pf) => (
                    <button
                      key={pf.key}
                      type="button"
                      onClick={() => setPendingFilter(pf.key)}
                      className={`rounded-full px-3 py-1 text-[11px] font-semibold transition-colors ${
                        pendingFilter === pf.key
                          ? "bg-primary text-white"
                          : "border border-outline-variant bg-surface-low text-on-surface-variant hover:text-on-surface"
                      }`}
                    >
                      {pf.label}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-3 border-t border-outline-variant/50 pt-3 text-[12px]">
                  <select
                    value={sourceFilter}
                    onChange={(e) => setSourceFilter(e.target.value)}
                    aria-label="Filtrar por origem"
                    className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                  >
                    <option value="">Todas as origens</option>
                    <option value="ANVISA_MEDICAL_DEVICES">ANVISA Dispositivos</option>
                    <option value="ANVISA_DRUGS">ANVISA Medicamentos</option>
                    <option value="LEGACY_DICTIONARY">Dicionário legado</option>
                    <option value="OPERATOR_CURATION">Curadoria operacional</option>
                  </select>

                  <select
                    value={verificationFilter}
                    onChange={(e) => setVerificationFilter(e.target.value)}
                    aria-label="Filtrar por verificação"
                    className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                  >
                    <option value="">Todas as verificações</option>
                    <option value="OFFICIAL_MATCH">Oficial ANVISA</option>
                    <option value="MANUAL_VERIFIED">Verificado manualmente</option>
                    <option value="UNVERIFIED">Não verificado</option>
                    <option value="AMBIGUOUS">Ambíguo</option>
                  </select>

                  <label className="inline-flex items-center gap-1.5 text-on-surface-variant">
                    <input
                      type="checkbox"
                      checked={includeInactive}
                      onChange={(e) => setIncludeInactive(e.target.checked)}
                    />
                    <span>Incluir desativados</span>
                  </label>
                </div>
              </form>

              <form
                onSubmit={handlePreviewSubmit}
                className="flex flex-wrap items-center gap-2 border-t border-outline-variant/50 pt-3"
              >
                <input
                  type="text"
                  value={previewTerm}
                  onChange={(e) => setPreviewTerm(e.target.value)}
                  placeholder="Prévia de resolução determinística (ex.: EMS, JP, marca ou CNPJ)..."
                  className="flex-1 rounded-lg border border-outline-variant bg-surface-low px-3 py-1.5 text-[12px]"
                />
                <button
                  type="submit"
                  disabled={previewLoading}
                  className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium hover:bg-surface-low"
                >
                  {previewLoading ? "Testando..." : "Testar resolução"}
                </button>
              </form>

              {preview && (
                <div className="space-y-2 rounded-lg border border-outline-variant bg-surface-low p-3 text-[12px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      Resolução determinística para &ldquo;{preview.query_cnpj || preview.query_term}&rdquo;:
                    </span>
                    {preview.is_ambiguous ? (
                      <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-950">
                        Ambiguidade detectada ({preview.candidates.length} candidatas)
                      </span>
                    ) : preview.resolved ? (
                      <span className="rounded bg-tertiary-fixed px-2 py-0.5 font-semibold text-tertiary">
                        Correspondência única
                      </span>
                    ) : (
                      <span className="rounded bg-surface-container px-2 py-0.5 text-on-surface-variant">
                        Sem correspondência ativa
                      </span>
                    )}
                  </div>
                  {preview.ambiguity_reason && (
                    <p className="text-amber-900">{preview.ambiguity_reason}</p>
                  )}
                  {preview.candidates.length > 0 && (
                    <ul className="space-y-1">
                      {preview.candidates.map((cand) => (
                        <li
                          key={`${cand.identity_id}-${cand.match_type}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-lowest px-2.5 py-1.5"
                        >
                          <span>
                            <strong>{cand.reference_name}</strong>{" "}
                            {cand.cnpj && (
                              <span className="font-mono-tabular text-on-surface-variant">
                                ({formatCnpj(cand.cnpj)})
                              </span>
                            )}
                          </span>
                          <span className="text-[11px] text-on-surface-variant">
                            {cand.match_type} •{" "}
                            {VERIFICATION_LABELS[cand.verification_status] ||
                              cand.verification_status}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </section>

            <section className="space-y-3">
              <div className="flex items-center justify-between text-[12px] text-on-surface-variant">
                <span>
                  {loading
                    ? "Carregando..."
                    : `${total} identidade(s) encontrada(s)`}
                </span>
                <span>
                  Página {page} de {totalPages}
                </span>
              </div>

              {!loading && items.length === 0 ? (
                <div className="rounded-xl border border-outline-variant bg-surface-lowest p-8 text-center text-[13px] text-on-surface-variant">
                  Nenhuma identidade empresarial corresponde aos filtros aplicados.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {items.map((item) => {
                    const isSelected = selectedId === item.id && drawerOpen;
                    return (
                      <article
                        key={item.id}
                        data-testid={`identity-card-${item.id}`}
                        className={`rounded-xl border p-4 shadow-xs transition-colors ${
                          isSelected
                            ? "border-primary bg-primary-fixed/15 ring-2 ring-primary/25"
                            : "border-outline-variant bg-surface-lowest hover:border-outline"
                        } ${!item.is_active ? "opacity-70" : ""}`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="text-[15px] font-semibold text-on-surface">
                                {item.reference_name}
                              </h3>
                              {!item.is_active && (
                                <span className="rounded bg-error-container px-2 py-0.5 text-[11px] font-semibold text-on-error-container">
                                  Desativada
                                </span>
                              )}
                            </div>
                            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-on-surface-variant">
                              <span className="font-mono-tabular">
                                {item.cnpj ? formatCnpj(item.cnpj) : "Sem CNPJ"}
                              </span>
                              {item.country && <span>{item.country}</span>}
                              <span>
                                {item.aliases_count} alias(es) • {item.brands_count}{" "}
                                marca(s)
                              </span>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`rounded px-2 py-0.5 text-[11px] font-medium ${sourceBadgeClass(
                                item.is_official,
                              )}`}
                            >
                              {SOURCE_LABELS[item.source] || item.source}
                            </span>
                            <span
                              className={`rounded px-2 py-0.5 text-[11px] font-semibold ${verificationBadgeClass(
                                item.verification_status,
                              )}`}
                            >
                              {VERIFICATION_LABELS[item.verification_status] ||
                                item.verification_status}
                            </span>
                          </div>
                        </div>

                        {(item.has_ambiguous_aliases ||
                          item.unresolved_relationships_count > 0 ||
                          item.aliases_preview.length > 0 ||
                          item.brands_preview.length > 0) && (
                          <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                            {item.has_ambiguous_aliases && (
                              <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-950">
                                Alias compartilhado/ambíguo
                              </span>
                            )}
                            {item.unresolved_relationships_count > 0 && (
                              <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-950">
                                {item.unresolved_relationships_count} vínculo(s) sem destino
                              </span>
                            )}
                            {item.aliases_preview.map((a) => (
                              <span
                                key={a}
                                className="rounded bg-surface-low px-2 py-0.5 text-on-surface-variant"
                              >
                                alias: {a}
                              </span>
                            ))}
                            {item.brands_preview.map((b) => (
                              <span
                                key={b}
                                className="rounded bg-primary-fixed/40 px-2 py-0.5 text-primary"
                              >
                                marca: {b}
                              </span>
                            ))}
                          </div>
                        )}

                        <div className="mt-3 flex justify-end">
                          <button
                            type="button"
                            onClick={() => loadDetail(item.id)}
                            className="rounded-lg border border-outline-variant bg-surface-low px-3 py-1 text-[12px] font-medium text-on-surface hover:bg-surface-container"
                          >
                            {isSelected ? "Detalhes abertos" : "Abrir detalhes"}
                          </button>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}

              {totalPages > 1 && (
                <div className="flex items-center justify-between rounded-xl border border-outline-variant bg-surface-lowest px-4 py-2.5 text-[12px]">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => loadStatusAndList(page - 1)}
                    className="inline-flex items-center gap-1 rounded border border-outline-variant px-2.5 py-1 disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    Anterior
                  </button>
                  <span>
                    Página {page} de {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => loadStatusAndList(page + 1)}
                    className="inline-flex items-center gap-1 rounded border border-outline-variant px-2.5 py-1 disabled:opacity-40"
                  >
                    Próxima
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </section>
          </>
        )}
      </main>

      <CompanyDetailDrawer
        open={drawerOpen}
        loading={loadingDetail}
        detail={detail}
        onClose={() => setDrawerOpen(false)}
        onRefresh={refreshCurrent}
        onError={(msg) => setError(msg)}
      />
    </div>
  );
}
