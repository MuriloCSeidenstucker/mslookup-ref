import { useEffect, useState, type FormEvent } from "react";
import { Building2, GitBranch, History, ShieldCheck, Tag, X } from "lucide-react";
import {
  addCommercialAlias,
  addCommercialBrandAssociation,
  addCommercialName,
  createCommercialRelationship,
  deactivateCommercialAlias,
  deactivateCommercialBrandAssociation,
  deactivateCommercialIdentity,
  deactivateCommercialName,
  deactivateCommercialRelationship,
  endCommercialRelationship,
  listCommercialIdentities,
  reactivateCommercialIdentity,
  updateCommercialAlias,
  updateCommercialBrandAssociation,
  updateCommercialIdentity,
  updateCommercialName,
} from "../api/commercialKnowledge";
import type {
  CommercialIdentityDetailResponse,
  CommercialIdentityListItem,
} from "../api/types";
import {
  ALIAS_KIND_LABELS,
  BRAND_EVIDENCE_LABELS,
  EVIDENCE_SCOPE_LABELS,
  MANUAL_RELATIONSHIP_TYPE_OPTIONS,
  NAME_TYPE_LABELS,
  RELATIONSHIP_TYPE_LABELS,
  SOURCE_LABELS,
  sourceBadgeClass,
  VALIDITY_STATUS_LABELS,
  validityBadgeClass,
  VERIFICATION_LABELS,
  verificationBadgeClass,
} from "../utils/commercial";
import { formatCnpj } from "../utils/sanitary";
import { RelationshipReviewForm } from "./RelationshipReviewForm";

interface CompanyDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: CommercialIdentityDetailResponse | null;
  onClose: () => void;
  onRefresh: (identityId: string, noticeMessage?: string) => Promise<void> | void;
  onError: (message: string) => void;
}

export function CompanyDetailDrawer({
  open,
  loading,
  detail,
  onClose,
  onRefresh,
  onError,
}: CompanyDetailDrawerProps) {
  const [editingIdentity, setEditingIdentity] = useState(false);
  const [editRefName, setEditRefName] = useState("");
  const [editCnpj, setEditCnpj] = useState("");
  const [editCountry, setEditCountry] = useState("");
  const [editEvidence, setEditEvidence] = useState("");

  const [altName, setAltName] = useState("");
  const [altNameType, setAltNameType] = useState("TRADE_NAME");
  const [altNameEvidence, setAltNameEvidence] = useState("");
  const [altNameConfirmed, setAltNameConfirmed] = useState(false);

  const [aliasInput, setAliasInput] = useState("");
  const [aliasKind, setAliasKind] = useState("ABBREVIATION");
  const [aliasEvidence, setAliasEvidence] = useState("");
  const [aliasVerStatus, setAliasVerStatus] = useState("MANUAL_VERIFIED");

  const [brandInput, setBrandInput] = useState("");
  const [brandEvidenceType, setBrandEvidenceType] = useState("CATALOG_EVIDENCE");
  const [brandEvidenceDetail, setBrandEvidenceDetail] = useState("");

  const [reviewingRelId, setReviewingRelId] = useState<string | null>(null);

  const [relTargetSearch, setRelTargetSearch] = useState("");
  const [relTargetOptions, setRelTargetOptions] = useState<CommercialIdentityListItem[]>([]);
  const [relTargetId, setRelTargetId] = useState("");
  const [relType, setRelType] = useState("ECONOMIC_GROUP");
  const [relTypeDetail, setRelTypeDetail] = useState("");
  const [relValidity, setRelValidity] = useState("ACTIVE");
  const [relScope, setRelScope] = useState("BRAZILIAN_LEGAL_ENTITIES");
  const [relScopeDetail, setRelScopeDetail] = useState("");
  const [relTemporalRef, setRelTemporalRef] = useState("");
  const [relIsEvent, setRelIsEvent] = useState(false);
  const [relEventDate, setRelEventDate] = useState("");
  const [relEndReason, setRelEndReason] = useState("");
  const [relEvidence, setRelEvidence] = useState("");
  const [relRegNumber, setRelRegNumber] = useState("");
  const [relProdContext, setRelProdContext] = useState("");

  useEffect(() => {
    if (!detail) return;
    setEditRefName(detail.identity.reference_name);
    setEditCnpj(detail.identity.cnpj || "");
    setEditCountry(detail.identity.country || "");
    setEditEvidence("");
    setEditingIdentity(false);
    setReviewingRelId(null);
  }, [detail]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  async function searchRelationshipTargets(term: string) {
    if (!term.trim()) {
      setRelTargetOptions([]);
      return;
    }
    try {
      const res = await listCommercialIdentities({ q: term.trim(), page: 1, page_size: 8 });
      setRelTargetOptions(res.items);
    } catch {
      setRelTargetOptions([]);
    }
  }

  async function handleSaveIdentityEdit(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      await updateCommercialIdentity(detail.identity.id, {
        reference_name: editRefName,
        cnpj: editCnpj,
        country: editCountry,
        evidence: editEvidence || undefined,
      });
      setEditingIdentity(false);
      await onRefresh(detail.identity.id, "Identidade operacional atualizada.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao atualizar identidade.");
    }
  }

  async function handleDeactivateIdentity() {
    if (!detail) return;
    const reason = window.prompt(
      "Motivo da desativação por incorreção desta identidade operacional:",
    );
    if (!reason?.trim()) return;
    try {
      await deactivateCommercialIdentity(detail.identity.id, reason.trim());
      await onRefresh(
        detail.identity.id,
        "Identidade desativada preservando histórico de curadoria.",
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao desativar identidade.");
    }
  }

  async function handleReactivateIdentity() {
    if (!detail) return;
    try {
      await reactivateCommercialIdentity(detail.identity.id, "Reativada pela curadoria");
      await onRefresh(detail.identity.id, "Identidade reativada.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao reativar identidade.");
    }
  }

  async function handleAddName(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      await addCommercialName(detail.identity.id, {
        name: altName,
        name_type: altNameType,
        evidence: altNameEvidence.trim() || null,
        is_historical_change_confirmed: altNameConfirmed,
      });
      setAltName("");
      setAltNameEvidence("");
      setAltNameConfirmed(false);
      await onRefresh(detail.identity.id, "Nome alternativo registrado.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao adicionar nome.");
    }
  }

  async function handleAddAlias(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      const res = await addCommercialAlias(detail.identity.id, {
        alias: aliasInput,
        alias_kind: aliasKind,
        evidence: aliasEvidence.trim() || null,
        verification_status: aliasVerStatus,
      });
      setAliasInput("");
      setAliasEvidence("");
      await onRefresh(
        detail.identity.id,
        res.is_shared
          ? `Alias '${res.alias.alias}' cadastrado com alerta de ambiguidade (compartilhado com ${res.shared_identities.length} outra(s) empresa(s)).`
          : `Alias '${res.alias.alias}' cadastrado.`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao cadastrar alias.");
    }
  }

  async function handleAddBrand(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      const res = await addCommercialBrandAssociation({
        brand_name: brandInput,
        identity_id: detail.identity.id,
        evidence_type: brandEvidenceType,
        evidence_detail: brandEvidenceDetail.trim() || null,
      });
      setBrandInput("");
      setBrandEvidenceDetail("");
      await onRefresh(
        detail.identity.id,
        res.is_shared
          ? `Marca '${res.association.brand_name}' vinculada (também associada a ${res.shared_identities.length} outra(s) empresa(s)).`
          : `Marca '${res.association.brand_name}' vinculada.`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao vincular marca.");
    }
  }

  async function handleCreateRelationship(e: FormEvent) {
    e.preventDefault();
    if (!detail || !relTargetId) return;
    try {
      await createCommercialRelationship({
        source_identity_id: detail.identity.id,
        target_identity_id: relTargetId,
        relationship_type: relType,
        relationship_type_detail: relType === "OTHER" ? relTypeDetail : null,
        evidence: relEvidence,
        registration_number: relRegNumber.trim() || null,
        product_context: relProdContext.trim() || null,
        validity_status: relValidity,
        evidence_scope: relScope,
        scope_detail: relScopeDetail.trim() || null,
        temporal_reference: relTemporalRef.trim() || null,
        is_event: relIsEvent,
        event_date: relIsEvent ? relEventDate.trim() || null : null,
        end_reason: relValidity === "ENDED" ? relEndReason.trim() || null : null,
      });
      setRelTargetSearch("");
      setRelTargetOptions([]);
      setRelTargetId("");
      setRelTypeDetail("");
      setRelScopeDetail("");
      setRelTemporalRef("");
      setRelEventDate("");
      setRelEndReason("");
      setRelEvidence("");
      setRelRegNumber("");
      setRelProdContext("");
      await onRefresh(detail.identity.id, "Relacionamento comercial registrado.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao criar relacionamento.");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/35">
      <div
        className="flex-1"
        aria-hidden="true"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Detalhamento da empresa"
        data-testid="identity-detail-panel"
        className="flex h-full w-full max-w-[620px] flex-col border-l border-outline-variant bg-surface-lowest shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-outline-variant px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" />
            <span className="text-[14px] font-semibold text-on-surface">
              Detalhes da empresa
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar detalhes"
            className="inline-flex items-center gap-1 rounded-lg border border-outline-variant px-2.5 py-1 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
          >
            <X className="h-3.5 w-3.5" />
            <span>Fechar</span>
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-5">
          {loading ? (
            <p className="py-10 text-center text-[13px] text-on-surface-variant">
              Carregando detalhamento da empresa...
            </p>
          ) : !detail ? (
            <p className="py-10 text-center text-[13px] text-on-surface-variant">
              Selecione uma empresa para visualizar os detalhes.
            </p>
          ) : (
            <>
              <div className="space-y-3 border-b border-outline-variant/70 pb-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <h2 className="text-[18px] font-semibold text-on-surface">
                      {detail.identity.reference_name}
                    </h2>
                    <p className="font-mono-tabular text-[12px] text-on-surface-variant">
                      {detail.identity.cnpj
                        ? `CNPJ: ${formatCnpj(detail.identity.cnpj)}`
                        : "Sem CNPJ catalogado"}{" "}
                      {detail.identity.country ? `• ${detail.identity.country}` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-medium ${sourceBadgeClass(
                        detail.identity.is_official,
                      )}`}
                    >
                      {SOURCE_LABELS[detail.identity.source] || detail.identity.source}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-semibold ${verificationBadgeClass(
                        detail.identity.verification_status,
                      )}`}
                    >
                      {VERIFICATION_LABELS[detail.identity.verification_status] ||
                        detail.identity.verification_status}
                    </span>
                  </div>
                </div>

                {detail.identity.is_official ? (
                  <div className="flex items-center gap-2 rounded-lg border border-primary/20 bg-primary-fixed/40 px-3 py-2 text-[12px] text-primary">
                    <ShieldCheck className="h-4 w-4 shrink-0" />
                    <span>
                      Identidade oficial da ANVISA protegida contra sobrescrita ou desativação manual. Utilize as seções abaixo para complementar com registros de curadoria.
                    </span>
                  </div>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setEditingIdentity((p) => !p)}
                      className="rounded-lg border border-outline-variant bg-surface-low px-3 py-1 text-[12px] font-medium"
                    >
                      {editingIdentity ? "Cancelar edição" : "Editar identidade"}
                    </button>
                    {detail.identity.is_active ? (
                      <button
                        type="button"
                        onClick={handleDeactivateIdentity}
                        className="rounded-lg border border-error/40 px-3 py-1 text-[12px] font-medium text-error hover:bg-error-container/50"
                      >
                        Desativar por incorreção
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={handleReactivateIdentity}
                        className="rounded-lg border border-tertiary/40 px-3 py-1 text-[12px] font-medium text-tertiary"
                      >
                        Reativar identidade
                      </button>
                    )}
                  </div>
                )}

                {editingIdentity && !detail.identity.is_official && (
                  <form
                    onSubmit={handleSaveIdentityEdit}
                    className="grid grid-cols-1 gap-2 rounded-lg border border-outline-variant bg-surface-low p-3 sm:grid-cols-2"
                  >
                    <input
                      type="text"
                      required
                      value={editRefName}
                      onChange={(e) => setEditRefName(e.target.value)}
                      placeholder="Nome de referência"
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] sm:col-span-2"
                    />
                    <input
                      type="text"
                      value={editCnpj}
                      onChange={(e) => setEditCnpj(e.target.value)}
                      placeholder="CNPJ (14 dígitos ou vazio)"
                      className="font-mono-tabular rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                    />
                    <input
                      type="text"
                      value={editCountry}
                      onChange={(e) => setEditCountry(e.target.value)}
                      placeholder="País"
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                    />
                    <input
                      type="text"
                      value={editEvidence}
                      onChange={(e) => setEditEvidence(e.target.value)}
                      placeholder="Fonte ou justificativa da correção"
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] sm:col-span-2"
                    />
                    <div className="flex justify-end sm:col-span-2">
                      <button
                        type="submit"
                        className="rounded bg-primary px-3 py-1 text-[12px] font-semibold text-white"
                      >
                        Salvar alterações
                      </button>
                    </div>
                  </form>
                )}
              </div>

              {/* Nomes alternativos */}
              <div className="space-y-3">
                <h3 className="text-[14px] font-semibold text-on-surface">
                  Nomes empresariais e variantes
                </h3>
                <div className="space-y-2">
                  {detail.names.map((n) => (
                    <div
                      key={n.id}
                      className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border border-outline-variant/80 px-3 py-2 text-[12px] ${
                        !n.is_active ? "opacity-60" : ""
                      }`}
                    >
                      <div>
                        <p className="font-medium text-on-surface">
                          {n.name}{" "}
                          {!n.is_active && (
                            <span className="text-error">(Desativado)</span>
                          )}
                        </p>
                        <p className="text-[11px] text-on-surface-variant">
                          {NAME_TYPE_LABELS[n.name_type] || n.name_type} •{" "}
                          {SOURCE_LABELS[n.source] || n.source}
                          {n.source_reference ? ` • Ref: ${n.source_reference}` : ""}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-semibold ${verificationBadgeClass(
                            n.verification_status,
                          )}`}
                        >
                          {VERIFICATION_LABELS[n.verification_status] ||
                            n.verification_status}
                        </span>
                        {!n.is_official && n.is_active && (
                          <>
                            {n.verification_status !== "MANUAL_VERIFIED" && (
                              <button
                                type="button"
                                onClick={async () => {
                                  await updateCommercialName(n.id, {
                                    verification_status: "MANUAL_VERIFIED",
                                  });
                                  await onRefresh(detail.identity.id);
                                }}
                                className="rounded border border-outline-variant px-2 py-0.5 text-[11px]"
                              >
                                Confirmar
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={async () => {
                                const reason = window.prompt(
                                  "Motivo da desativação por incorreção:",
                                );
                                if (!reason?.trim()) return;
                                await deactivateCommercialName(n.id, reason.trim());
                                await onRefresh(detail.identity.id);
                              }}
                              className="rounded border border-outline-variant px-2 py-0.5 text-[11px] text-error"
                            >
                              Desativar
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {detail.identity.is_active && (
                  <form
                    onSubmit={handleAddName}
                    className="space-y-2 rounded-lg border border-outline-variant/70 bg-surface-low p-3 text-[12px]"
                  >
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="text"
                        required
                        value={altName}
                        onChange={(e) => setAltName(e.target.value)}
                        placeholder="Adicionar nome alternativo..."
                        className="min-w-[160px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      />
                      <select
                        value={altNameType}
                        onChange={(e) => setAltNameType(e.target.value)}
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      >
                        <option value="TRADE_NAME">Nome fantasia / comercial</option>
                        <option value="PREVIOUS_NAME">Razão social anterior</option>
                        <option value="LEGACY_INDETERMINATE">Divergência legada</option>
                      </select>
                      <input
                        type="text"
                        value={altNameEvidence}
                        onChange={(e) => setAltNameEvidence(e.target.value)}
                        placeholder="Fonte ou justificativa"
                        className="min-w-[140px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      />
                      <button
                        type="submit"
                        className="rounded bg-primary px-3 py-1.5 font-semibold text-white"
                      >
                        Adicionar nome
                      </button>
                    </div>
                    {altNameType === "PREVIOUS_NAME" && (
                      <label className="inline-flex items-center gap-1.5 text-[11px] text-amber-950">
                        <input
                          type="checkbox"
                          checked={altNameConfirmed}
                          onChange={(e) => setAltNameConfirmed(e.target.checked)}
                        />
                        <span>
                          Confirmo evidência documental de alteração histórica de razão social (obrigatório)
                        </span>
                      </label>
                    )}
                  </form>
                )}
              </div>

              {/* Aliases */}
              <div className="space-y-3 border-t border-outline-variant/60 pt-4">
                <h3 className="text-[14px] font-semibold text-on-surface">
                  Aliases e abreviações comerciais
                </h3>
                <div className="space-y-2">
                  {detail.aliases.length === 0 ? (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhum alias cadastrado para esta empresa.
                    </p>
                  ) : (
                    detail.aliases.map((a) => (
                      <div
                        key={a.id}
                        className={`space-y-1.5 rounded-lg border border-outline-variant/80 px-3 py-2 text-[12px] ${
                          !a.is_active ? "opacity-60" : ""
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="font-semibold text-on-surface">
                              {a.alias}
                            </span>{" "}
                            <span className="text-[11px] text-on-surface-variant">
                              ({ALIAS_KIND_LABELS[a.alias_kind] || a.alias_kind} •{" "}
                              {SOURCE_LABELS[a.source] || a.source})
                            </span>
                            {!a.is_active && (
                              <span className="ml-2 text-[11px] text-error">
                                (Desativado: {a.deactivation_reason})
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`rounded px-2 py-0.5 text-[10px] font-semibold ${verificationBadgeClass(
                                a.verification_status,
                              )}`}
                            >
                              {VERIFICATION_LABELS[a.verification_status] ||
                                a.verification_status}
                            </span>
                            {!a.is_official && a.is_active && (
                              <>
                                {a.verification_status !== "MANUAL_VERIFIED" && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      await updateCommercialAlias(a.id, {
                                        verification_status: "MANUAL_VERIFIED",
                                      });
                                      await onRefresh(detail.identity.id);
                                    }}
                                    className="rounded border border-outline-variant px-2 py-0.5 text-[11px]"
                                  >
                                    Confirmar
                                  </button>
                                )}
                                {a.verification_status !== "AMBIGUOUS" && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      await updateCommercialAlias(a.id, {
                                        verification_status: "AMBIGUOUS",
                                      });
                                      await onRefresh(detail.identity.id);
                                    }}
                                    className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-950"
                                  >
                                    Marcar ambíguo
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={async () => {
                                    const nextText = window.prompt(
                                      "Corrigir texto do alias:",
                                      a.alias,
                                    );
                                    if (!nextText?.trim() || nextText.trim() === a.alias) {
                                      return;
                                    }
                                    await updateCommercialAlias(a.id, {
                                      alias: nextText.trim(),
                                    });
                                    await onRefresh(detail.identity.id);
                                  }}
                                  className="rounded border border-outline-variant px-2 py-0.5 text-[11px]"
                                >
                                  Corrigir
                                </button>
                                <button
                                  type="button"
                                  onClick={async () => {
                                    const reason = window.prompt(
                                      "Motivo da desativação por incorreção:",
                                    );
                                    if (!reason?.trim()) return;
                                    await deactivateCommercialAlias(a.id, reason.trim());
                                    await onRefresh(detail.identity.id);
                                  }}
                                  className="rounded border border-outline-variant px-2 py-0.5 text-[11px] text-error"
                                >
                                  Desativar
                                </button>
                              </>
                            )}
                          </div>
                        </div>

                        {(a.evidence || a.source_reference) && (
                          <p className="text-[11px] text-on-surface-variant">
                            Fonte/Ref: {a.evidence || a.source_reference}
                          </p>
                        )}

                        {a.is_shared && a.shared_identities.length > 0 && (
                          <p className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-950">
                            Ambiguidade: também atribuído a{" "}
                            {a.shared_identities.map((s) => s.reference_name).join(", ")}.
                          </p>
                        )}
                      </div>
                    ))
                  )}
                </div>

                {detail.identity.is_active && (
                  <form
                    onSubmit={handleAddAlias}
                    className="flex flex-wrap gap-2 rounded-lg border border-outline-variant/70 bg-surface-low p-3 text-[12px]"
                  >
                    <input
                      type="text"
                      required
                      value={aliasInput}
                      onChange={(e) => setAliasInput(e.target.value)}
                      placeholder="Novo alias / abreviação..."
                      className="min-w-[140px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    />
                    <select
                      value={aliasKind}
                      onChange={(e) => setAliasKind(e.target.value)}
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    >
                      <option value="ABBREVIATION">Abreviação</option>
                      <option value="QUOTATION_NAME">Nome em cotação</option>
                      <option value="SPELLING_VARIANT">Variante ortográfica</option>
                      <option value="PUNCTUATION_VARIANT">Variante de pontuação</option>
                    </select>
                    <select
                      value={aliasVerStatus}
                      onChange={(e) => setAliasVerStatus(e.target.value)}
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    >
                      <option value="MANUAL_VERIFIED">Verificado manualmente</option>
                      <option value="UNVERIFIED">Não verificado</option>
                    </select>
                    <input
                      type="text"
                      value={aliasEvidence}
                      onChange={(e) => setAliasEvidence(e.target.value)}
                      placeholder="Fonte ou justificativa"
                      className="min-w-[140px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    />
                    <button
                      type="submit"
                      className="rounded bg-primary px-3 py-1.5 font-semibold text-white"
                    >
                      Adicionar alias
                    </button>
                  </form>
                )}
              </div>

              {/* Marcas */}
              <div className="space-y-3 border-t border-outline-variant/60 pt-4">
                <h3 className="flex items-center gap-1.5 text-[14px] font-semibold text-on-surface">
                  <Tag className="h-4 w-4 text-primary" />
                  <span>Marcas comerciais associadas</span>
                </h3>
                <div className="space-y-2">
                  {detail.brands.length === 0 ? (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhuma marca associada a esta empresa.
                    </p>
                  ) : (
                    detail.brands.map((b) => (
                      <div
                        key={b.id}
                        className={`space-y-1 rounded-lg border border-outline-variant/80 px-3 py-2 text-[12px] ${
                          !b.is_active ? "opacity-60" : ""
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="font-semibold text-on-surface">
                              {b.brand_name}
                            </span>{" "}
                            <span className="text-[11px] text-on-surface-variant">
                              ({BRAND_EVIDENCE_LABELS[b.evidence_type] || b.evidence_type})
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`rounded px-2 py-0.5 text-[10px] font-semibold ${verificationBadgeClass(
                                b.verification_status,
                              )}`}
                            >
                              {VERIFICATION_LABELS[b.verification_status] ||
                                b.verification_status}
                            </span>
                            {!b.is_official && b.is_active && (
                              <>
                                {b.verification_status !== "MANUAL_VERIFIED" && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      await updateCommercialBrandAssociation(b.id, {
                                        verification_status: "MANUAL_VERIFIED",
                                      });
                                      await onRefresh(detail.identity.id);
                                    }}
                                    className="rounded border border-outline-variant px-2 py-0.5 text-[11px]"
                                  >
                                    Confirmar
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={async () => {
                                    const reason = window.prompt(
                                      "Motivo da desativação por incorreção:",
                                    );
                                    if (!reason?.trim()) return;
                                    await deactivateCommercialBrandAssociation(
                                      b.id,
                                      reason.trim(),
                                    );
                                    await onRefresh(detail.identity.id);
                                  }}
                                  className="rounded border border-outline-variant px-2 py-0.5 text-[11px] text-error"
                                >
                                  Desativar
                                </button>
                              </>
                            )}
                          </div>
                        </div>
                        {b.evidence_detail && (
                          <p className="text-[11px] text-on-surface-variant">
                            Detalhe: {b.evidence_detail}
                          </p>
                        )}
                        {b.is_shared && b.shared_identities.length > 0 && (
                          <p className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-950">
                            Marca compartilhada também com:{" "}
                            {b.shared_identities.map((s) => s.reference_name).join(", ")}.
                          </p>
                        )}
                      </div>
                    ))
                  )}
                </div>

                {detail.identity.is_active && (
                  <form
                    onSubmit={handleAddBrand}
                    className="flex flex-wrap gap-2 rounded-lg border border-outline-variant/70 bg-surface-low p-3 text-[12px]"
                  >
                    <input
                      type="text"
                      required
                      value={brandInput}
                      onChange={(e) => setBrandInput(e.target.value)}
                      placeholder="Nome da marca comercial..."
                      className="min-w-[140px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    />
                    <select
                      value={brandEvidenceType}
                      onChange={(e) => setBrandEvidenceType(e.target.value)}
                      className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    >
                      <option value="CATALOG_EVIDENCE">Catálogo / ficha técnica</option>
                      <option value="CONFERENCE_CURATION">Curadoria em conferência</option>
                      <option value="HOLDER_BRAND">Marca associada ao detentor</option>
                      <option value="MANUFACTURER_BRAND">Marca associada ao fabricante</option>
                      <option value="DOCUMENTAL_EVIDENCE">Evidência documental</option>
                    </select>
                    <input
                      type="text"
                      value={brandEvidenceDetail}
                      onChange={(e) => setBrandEvidenceDetail(e.target.value)}
                      placeholder="Fonte ou justificativa"
                      className="min-w-[140px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                    />
                    <button
                      type="submit"
                      className="rounded bg-primary px-3 py-1.5 font-semibold text-white"
                    >
                      Vincular marca
                    </button>
                  </form>
                )}
              </div>

              {/* Relacionamentos */}
              <div className="space-y-3 border-t border-outline-variant/60 pt-4">
                <h3 className="flex items-center gap-1.5 text-[14px] font-semibold text-on-surface">
                  <GitBranch className="h-4 w-4 text-primary" />
                  <span>Relacionamentos e eventos empresariais</span>
                </h3>
                <p className="text-[11px] text-on-surface-variant">
                  Relacionamentos preservam origem, vigência, abrangência e direção, e nunca implicam equivalência automática de portfólio.
                </p>

                {[
                  {
                    label: "Relações originadas nesta empresa",
                    rows: detail.relationships_from,
                    dir: "out",
                  },
                  {
                    label: "Relações apontando para esta empresa",
                    rows: detail.relationships_to,
                    dir: "in",
                  },
                ].map((group) => (
                  <div key={group.dir} className="space-y-2">
                    <p className="text-[12px] font-semibold text-on-surface-variant">
                      {group.label} ({group.rows.length})
                    </p>
                    {group.rows.map((rel) => (
                      <div
                        key={rel.id}
                        className={`space-y-1.5 rounded-lg border border-outline-variant/80 px-3 py-2.5 text-[12px] ${
                          !rel.is_active ? "opacity-65" : ""
                        }`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <p className="font-semibold text-on-surface">
                              {group.dir === "out"
                                ? rel.target_identity_name ||
                                  `Sem destino (${rel.unresolved_target_name || "não identificado"})`
                                : rel.source_identity_name || rel.source_identity_id}
                            </p>
                            <p className="text-[11px] text-on-surface-variant">
                              {RELATIONSHIP_TYPE_LABELS[rel.relationship_type] ||
                                rel.relationship_type}
                              {rel.relationship_type_detail
                                ? `: ${rel.relationship_type_detail}`
                                : ""}
                              {rel.is_event
                                ? ` • Evento${rel.event_date ? ` (${rel.event_date})` : ""}`
                                : ""}
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center gap-1">
                            <span
                              className={`rounded px-2 py-0.5 text-[10px] font-semibold ${verificationBadgeClass(
                                rel.verification_status,
                              )}`}
                            >
                              {VERIFICATION_LABELS[rel.verification_status] ||
                                rel.verification_status}
                            </span>
                            <span
                              className={`rounded px-2 py-0.5 text-[10px] font-semibold ${validityBadgeClass(
                                rel.validity_status,
                              )}`}
                            >
                              {VALIDITY_STATUS_LABELS[rel.validity_status] ||
                                rel.validity_status}
                            </span>
                            {!rel.is_active && (
                              <span className="rounded bg-error-container px-2 py-0.5 text-[10px] font-semibold text-on-error-container">
                                Desativado
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-2 text-[11px] text-on-surface-variant">
                          <span>
                            Abrangência:{" "}
                            {EVIDENCE_SCOPE_LABELS[rel.evidence_scope] ||
                              rel.evidence_scope}
                            {rel.scope_detail ? ` (${rel.scope_detail})` : ""}
                          </span>
                          {rel.temporal_reference && (
                            <span>• Ref. temporal: {rel.temporal_reference}</span>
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

                        {!rel.is_official && rel.is_active && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            <button
                              type="button"
                              onClick={() =>
                                setReviewingRelId((prev) =>
                                  prev === rel.id ? null : rel.id,
                                )
                              }
                              className="rounded border border-primary/40 bg-primary-fixed/40 px-2.5 py-0.5 text-[11px] font-medium text-primary"
                            >
                              Revisar vínculo
                            </button>
                            {rel.validity_status !== "ENDED" && (
                              <button
                                type="button"
                                onClick={async () => {
                                  const reason = window.prompt(
                                    "Motivo ou fonte do encerramento histórico:",
                                  );
                                  if (!reason?.trim()) return;
                                  try {
                                    await endCommercialRelationship(rel.id, {
                                      end_reason: reason.trim(),
                                    });
                                    await onRefresh(
                                      detail.identity.id,
                                      "Encerramento histórico registrado preservando o vínculo.",
                                    );
                                  } catch (err) {
                                    onError(
                                      err instanceof Error
                                        ? err.message
                                        : "Erro ao registrar encerramento.",
                                    );
                                  }
                                }}
                                className="rounded border border-outline-variant px-2 py-0.5 text-[11px] text-on-surface"
                              >
                                Registrar encerramento
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={async () => {
                                const reason = window.prompt(
                                  "Motivo da desativação por incorreção (não usar para relacionamentos históricos encerrados):",
                                );
                                if (!reason?.trim()) return;
                                try {
                                  await deactivateCommercialRelationship(
                                    rel.id,
                                    reason.trim(),
                                  );
                                  await onRefresh(
                                    detail.identity.id,
                                    "Vínculo desativado por incorreção.",
                                  );
                                } catch (err) {
                                  onError(
                                    err instanceof Error
                                      ? err.message
                                      : "Erro ao desativar vínculo.",
                                  );
                                }
                              }}
                              className="rounded border border-outline-variant px-2 py-0.5 text-[11px] text-error"
                            >
                              Desativar por incorreção
                            </button>
                          </div>
                        )}

                        {reviewingRelId === rel.id && (
                          <RelationshipReviewForm
                            rel={rel}
                            onCancel={() => setReviewingRelId(null)}
                            onError={onError}
                            onSaved={async (msg) => {
                              setReviewingRelId(null);
                              await onRefresh(detail.identity.id, msg);
                            }}
                          />
                        )}
                      </div>
                    ))}
                  </div>
                ))}

                {detail.identity.is_active && (
                  <form
                    onSubmit={handleCreateRelationship}
                    className="space-y-2.5 rounded-lg border border-outline-variant/70 bg-surface-low p-3 text-[12px]"
                  >
                    <p className="font-semibold text-on-surface">
                      Novo relacionamento ou evento comercial
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="text"
                        value={relTargetSearch}
                        onChange={(e) => setRelTargetSearch(e.target.value)}
                        placeholder="Buscar empresa relacionada..."
                        className="min-w-[160px] flex-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      />
                      <button
                        type="button"
                        onClick={() => searchRelationshipTargets(relTargetSearch)}
                        className="rounded border border-outline-variant bg-surface-lowest px-3 py-1.5 font-medium"
                      >
                        Buscar empresa
                      </button>
                    </div>

                    {relTargetOptions.length > 0 && (
                      <select
                        required
                        value={relTargetId}
                        onChange={(e) => setRelTargetId(e.target.value)}
                        className="w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      >
                        <option value="">Selecione a empresa relacionada...</option>
                        {relTargetOptions
                          .filter((opt) => opt.id !== detail.identity.id)
                          .map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.reference_name}{" "}
                              {opt.cnpj ? `(${formatCnpj(opt.cnpj)})` : "(sem CNPJ)"}
                            </option>
                          ))}
                      </select>
                    )}

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <select
                        value={relType}
                        onChange={(e) => setRelType(e.target.value)}
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                      >
                        {MANUAL_RELATIONSHIP_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>

                      {relType === "OTHER" && (
                        <input
                          type="text"
                          required
                          value={relTypeDetail}
                          onChange={(e) => setRelTypeDetail(e.target.value)}
                          placeholder="Descreva a natureza *"
                          className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                        />
                      )}

                      <select
                        value={relValidity}
                        onChange={(e) => setRelValidity(e.target.value)}
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      >
                        <option value="ACTIVE">Vigente</option>
                        <option value="UNKNOWN">Vigência desconhecida</option>
                        <option value="ENDED">Encerrada historicamente</option>
                      </select>

                      <select
                        value={relScope}
                        onChange={(e) => setRelScope(e.target.value)}
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      >
                        {Object.entries(EVIDENCE_SCOPE_LABELS).map(([k, lbl]) => (
                          <option key={k} value={k}>
                            {lbl}
                          </option>
                        ))}
                      </select>

                      <input
                        type="text"
                        value={relScopeDetail}
                        onChange={(e) => setRelScopeDetail(e.target.value)}
                        placeholder="Detalhe abrangência (marca, produto...)"
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      />

                      <input
                        type="text"
                        value={relTemporalRef}
                        onChange={(e) => setRelTemporalRef(e.target.value)}
                        placeholder="Referência temporal (opcional)"
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                      />

                      <label className="inline-flex items-center gap-1.5 sm:col-span-2">
                        <input
                          type="checkbox"
                          checked={relIsEvent}
                          onChange={(e) => setRelIsEvent(e.target.checked)}
                        />
                        <span>Evento ocorrido em data específica</span>
                      </label>

                      {relIsEvent && (
                        <input
                          type="text"
                          value={relEventDate}
                          onChange={(e) => setRelEventDate(e.target.value)}
                          placeholder="Data do evento (opcional, não inventar)"
                          className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                        />
                      )}

                      {relValidity === "ENDED" && (
                        <input
                          type="text"
                          required
                          value={relEndReason}
                          onChange={(e) => setRelEndReason(e.target.value)}
                          placeholder="Motivo do encerramento *"
                          className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                        />
                      )}

                      <input
                        type="text"
                        required
                        value={relEvidence}
                        onChange={(e) => setRelEvidence(e.target.value)}
                        placeholder="Fonte ou justificativa obrigatória *"
                        className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                      />
                    </div>

                    {relType === "HOLDER_MANUFACTURER" && (
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <input
                          type="text"
                          value={relRegNumber}
                          onChange={(e) => setRelRegNumber(e.target.value)}
                          placeholder="Nº registro ANVISA (ou produto)"
                          className="font-mono-tabular rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                        />
                        <input
                          type="text"
                          value={relProdContext}
                          onChange={(e) => setRelProdContext(e.target.value)}
                          placeholder="Contexto do produto"
                          className="rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
                        />
                      </div>
                    )}

                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={!relTargetId}
                        className="rounded bg-primary px-3 py-1.5 font-semibold text-white disabled:opacity-40"
                      >
                        Registrar vínculo
                      </button>
                    </div>
                  </form>
                )}
              </div>

              {/* Histórico */}
              {detail.curation_events.length > 0 && (
                <div className="space-y-2 border-t border-outline-variant/60 pt-4">
                  <h3 className="flex items-center gap-1.5 text-[13px] font-semibold text-on-surface-variant">
                    <History className="h-4 w-4" />
                    <span>Histórico de curadoria ({detail.curation_events.length})</span>
                  </h3>
                  <ul className="space-y-1 text-[11px] text-on-surface-variant">
                    {detail.curation_events.slice(0, 12).map((ev) => (
                      <li key={ev.id} className="rounded bg-surface-low px-2.5 py-1.5">
                        <strong>{ev.action}</strong> ({ev.entity_type})
                        {ev.evidence ? ` • Fonte: ${ev.evidence}` : ""}
                        {ev.reason ? ` • Motivo: ${ev.reason}` : ""}
                        {ev.context_conference_id ? " • Origem: conferência" : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
