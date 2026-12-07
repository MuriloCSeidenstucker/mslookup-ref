import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Edit3,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import {
  confirmOperationalAssociation,
  correctOperationalAssociation,
  deactivateOperationalAssociation,
  revaluateOperationalMemory,
} from "../api/operationalMemory";
import type {
  OperationalAssociationDetail,
  OperationalProductDetailResponse,
} from "../api/types";
import {
  ASSOCIATION_ORIGIN_LABELS,
  buildTechnicalCharacteristics,
  DOMAIN_LABELS,
  OFFICIAL_PRESENCE_LABELS,
  officialPresenceBadgeClass,
  REVIEW_STATUS_LABELS,
  reviewStatusBadgeClass,
} from "../utils/operationalMemory";

interface OperationalProductDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: OperationalProductDetailResponse | null;
  onClose: () => void;
  onUpdated: () => Promise<void>;
}

export function OperationalProductDetailDrawer({
  open,
  loading,
  detail,
  onClose,
  onUpdated,
}: OperationalProductDetailDrawerProps) {
  const [actionAssocId, setActionAssocId] = useState<string | null>(null);
  const [actionMode, setActionMode] = useState<
    "confirm" | "correct" | "deactivate" | null
  >(null);
  const [evidenceInput, setEvidenceInput] = useState("");
  const [reasonInput, setReasonInput] = useState("");
  const [newRegInput, setNewRegInput] = useState("");
  const [confirmNewOnCorrect, setConfirmNewOnCorrect] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) return null;

  function openAction(
    assoc: OperationalAssociationDetail,
    mode: "confirm" | "correct" | "deactivate",
  ) {
    setActionAssocId(assoc.id);
    setActionMode(mode);
    setEvidenceInput(assoc.evidence || "");
    setReasonInput("");
    setNewRegInput(assoc.registration_number);
    setConfirmNewOnCorrect(false);
    setErrorMsg(null);
  }

  function closeAction() {
    setActionAssocId(null);
    setActionMode(null);
    setErrorMsg(null);
  }

  async function handleConfirmSubmit() {
    if (!actionAssocId || !evidenceInput.trim()) {
      setErrorMsg("Informe a evidência ou justificativa para confirmar.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await confirmOperationalAssociation(actionAssocId, {
        evidence: evidenceInput.trim(),
      });
      closeAction();
      await onUpdated();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao confirmar associação.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCorrectSubmit() {
    if (!actionAssocId || !newRegInput.trim() || !reasonInput.trim()) {
      setErrorMsg("Informe o novo número e o motivo da correção.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await correctOperationalAssociation(actionAssocId, {
        new_registration_number: newRegInput.trim(),
        reason: reasonInput.trim(),
        evidence: evidenceInput.trim() || reasonInput.trim(),
        confirm_new: confirmNewOnCorrect,
      });
      closeAction();
      await onUpdated();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao corrigir associação.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeactivateSubmit() {
    if (!actionAssocId || !reasonInput.trim()) {
      setErrorMsg("Informe o motivo da desativação.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await deactivateOperationalAssociation(actionAssocId, {
        reason: reasonInput.trim(),
      });
      closeAction();
      await onUpdated();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao desativar associação.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevaluateProduct() {
    if (!detail) return;
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await revaluateOperationalMemory({ product_id: detail.product.id });
      await onUpdated();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erro ao reavaliar produto.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-on-surface/35 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Detalhes do produto operacional"
    >
      <div
        data-testid="operational-product-detail-panel"
        className="flex h-full w-full max-w-2xl min-w-0 flex-col overflow-x-hidden border-l border-outline-variant bg-surface shadow-2xl"
      >
        <div className="flex min-w-0 items-start justify-between gap-3 border-b border-outline-variant bg-surface-lowest px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-base font-semibold text-on-surface">
              Produto na Memória Operacional
            </h2>
            {detail && (
              <p className="mt-0.5 line-clamp-2 break-words text-[13px] text-on-surface-variant">
                {detail.product.original_description}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar detalhes"
            className="shrink-0 rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-low"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="min-w-0 flex-1 space-y-5 overflow-x-hidden overflow-y-auto p-5 text-[13px]">
          {loading && <p className="text-on-surface-variant">Carregando detalhes...</p>}

          {errorMsg && (
            <div className="break-words rounded-lg border border-error/30 bg-error-container/60 px-3 py-2 text-on-error-container">
              {errorMsg}
            </div>
          )}

          {!loading && detail && (() => {
            const characteristics = buildTechnicalCharacteristics(
              detail.product.technical_features,
            );
            const identifiedList = characteristics.filter(
              (c) => c.status === "identified",
            );
            const conflictingList = characteristics.filter(
              (c) => c.status === "conflicting",
            );
            const unknownList = characteristics.filter(
              (c) => c.status === "unknown",
            );
            return (
            <>
              <section className="min-w-0 space-y-3 rounded-xl border border-outline-variant bg-surface-lowest p-4">
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                    <span className="rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11.5px] font-medium text-on-surface">
                      {DOMAIN_LABELS[detail.product.domain] ||
                        detail.product.domain}
                    </span>
                    {detail.product.offered_brand && (
                      <span className="max-w-full break-words rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11.5px] text-on-surface">
                        Marca: {detail.product.offered_brand}
                      </span>
                    )}
                    {detail.product.commercial_identity_label && (
                      <span className="max-w-full break-words rounded border border-outline-variant bg-surface-low px-2 py-0.5 text-[11.5px] text-on-surface">
                        Empresa: {detail.product.commercial_identity_label}
                      </span>
                    )}
                    {detail.has_conflicts && (
                      <span className="inline-flex items-center gap-1 rounded border border-warning/30 bg-warning-container px-2 py-0.5 text-[11.5px] font-medium text-on-warning-container">
                        <AlertTriangle className="h-3 w-3 shrink-0" />
                        Múltiplos registros conflitantes
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleRevaluateProduct}
                    className="inline-flex shrink-0 items-center gap-1 rounded-md border border-outline-variant bg-surface-low px-2.5 py-1 text-[12px] font-medium text-on-surface hover:bg-surface-container disabled:opacity-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>Reavaliar base atual</span>
                  </button>
                </div>

                <div className="min-w-0 space-y-2.5 pt-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-on-surface">
                      Características técnicas identificadas
                    </h3>
                    <div className="flex flex-wrap gap-1.5 text-[11px]">
                      <span className="rounded border border-primary/30 bg-primary-container/25 px-1.5 py-0.5 font-medium text-primary">
                        Identificadas ({identifiedList.length})
                      </span>
                      <span className="rounded border border-warning/30 bg-warning-container px-1.5 py-0.5 font-medium text-on-warning-container">
                        Conflitantes ({conflictingList.length})
                      </span>
                      <span className="rounded border border-outline-variant bg-surface-low px-1.5 py-0.5 text-on-surface-variant">
                        Desconhecidas ({unknownList.length})
                      </span>
                    </div>
                  </div>

                  {conflictingList.length > 0 && (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {conflictingList.map((trait) => (
                        <div
                          key={trait.key}
                          className="min-w-0 rounded-lg border border-warning/40 bg-warning-container/40 px-3 py-2 text-[12px]"
                        >
                          <span className="block text-[11px] font-semibold text-on-warning-container uppercase">
                            {trait.label} · Conflitante
                          </span>
                          <span className="mt-0.5 block break-words font-medium text-on-surface">
                            {trait.value}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {identifiedList.length > 0 ? (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {identifiedList.map((trait) => (
                        <div
                          key={trait.key}
                          className="min-w-0 rounded-lg border border-primary/25 bg-primary-container/15 px-3 py-2 text-[12px]"
                        >
                          <span className="block text-[11px] font-semibold text-primary uppercase">
                            {trait.label}
                          </span>
                          <span className="mt-0.5 block break-words font-medium text-on-surface">
                            {trait.value}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-[12px] text-on-surface-variant">
                      Nenhuma característica técnica estruturada foi extraída automaticamente desta descrição.
                    </p>
                  )}

                  {unknownList.length > 0 && (
                    <div className="min-w-0 rounded-lg border border-outline-variant/70 bg-surface-low/50 px-3 py-2 text-[12px]">
                      <span className="block text-[11px] font-semibold text-on-surface-variant uppercase">
                        Não identificadas / desconhecidas na descrição
                      </span>
                      <p className="mt-0.5 break-words text-on-surface-variant">
                        {unknownList.map((u) => u.label).join(", ")}.
                      </p>
                      <p className="mt-1 text-[11px] text-outline">
                        Tamanhos decimais sem unidade (como 8,5 em luvas cirúrgicas) permanecem na descrição textual, sem extração estruturada automática.
                      </p>
                    </div>
                  )}
                </div>

                <details className="group min-w-0 rounded-lg border border-outline-variant bg-surface-low/60 px-3 py-2">
                  <summary className="flex cursor-pointer list-none items-center gap-1.5 text-[12px] font-medium text-on-surface-variant hover:text-on-surface">
                    <ChevronRight className="h-3.5 w-3.5 transition-transform group-open:rotate-90" />
                    <span>Detalhes técnicos</span>
                  </summary>
                  <div className="mt-2.5 min-w-0 space-y-2 border-t border-outline-variant/60 pt-2.5 text-[12px] text-on-surface-variant">
                    <p className="min-w-0 break-words">
                      <strong className="text-on-surface">Descrição normalizada:</strong>{" "}
                      {detail.product.normalized_description}
                    </p>
                    <p className="min-w-0 break-all">
                      <strong className="text-on-surface">Fingerprint técnico:</strong>{" "}
                      <span className="font-mono">
                        {detail.product.comparison_fingerprint}
                      </span>
                    </p>
                    <p className="min-w-0 break-all">
                      <strong className="text-on-surface">Versão de normalização:</strong>{" "}
                      <span className="font-mono">
                        {detail.product.normalization_version}
                      </span>
                    </p>
                    <p className="min-w-0 break-all">
                      <strong className="text-on-surface">Identificador interno:</strong>{" "}
                      <span className="font-mono">{detail.product.id}</span>
                    </p>
                  </div>
                </details>
              </section>

              <section className="space-y-2.5">
                <h3 className="text-[13.5px] font-semibold text-on-surface">
                  Associações sanitárias ({detail.associations.length})
                </h3>
                {detail.associations.length === 0 ? (
                  <p className="text-[12.5px] text-on-surface-variant">
                    Nenhuma associação sanitária registrada para este produto.
                  </p>
                ) : (
                  detail.associations.map((assoc) => (
                    <div
                      key={assoc.id}
                      className={`space-y-2 rounded-xl border p-3.5 ${
                        assoc.is_active
                          ? "border-outline-variant bg-surface-lowest"
                          : "border-outline-variant/60 bg-surface-low/60 opacity-80"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-sm font-semibold text-on-surface">
                              {assoc.registration_number}
                            </span>
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[11px] font-medium ${reviewStatusBadgeClass(
                                assoc.review_status,
                              )}`}
                            >
                              {REVIEW_STATUS_LABELS[assoc.review_status] ||
                                assoc.review_status}
                            </span>
                            <span className="rounded border border-outline-variant bg-surface-low px-1.5 py-0.5 text-[11px] text-on-surface-variant">
                              {ASSOCIATION_ORIGIN_LABELS[assoc.origin] ||
                                assoc.origin}
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-[12px] text-on-surface-variant">
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[11px] ${officialPresenceBadgeClass(
                                assoc.current_official_presence ||
                                  assoc.official_presence_status,
                              )}`}
                            >
                              Atual:{" "}
                              {OFFICIAL_PRESENCE_LABELS[
                                assoc.current_official_presence ||
                                  assoc.official_presence_status
                              ] || assoc.official_presence_status}
                            </span>
                            <span>
                              Snapshot:{" "}
                              {OFFICIAL_PRESENCE_LABELS[
                                assoc.official_presence_status
                              ] || assoc.official_presence_status}
                              {assoc.base_source_updated_at
                                ? ` (${assoc.base_source_updated_at})`
                                : ""}
                            </span>
                          </div>
                        </div>

                        {assoc.is_active && (
                          <div className="flex flex-wrap gap-1.5">
                            {assoc.review_status !== "OPERATIONAL_CONFIRMED" && (
                              <button
                                type="button"
                                onClick={() => openAction(assoc, "confirm")}
                                className="inline-flex items-center gap-1 rounded border border-success/40 bg-success-container px-2 py-1 text-[11.5px] font-medium text-on-success-container hover:opacity-90"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                <span>Confirmar</span>
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => openAction(assoc, "correct")}
                              className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-low px-2 py-1 text-[11.5px] font-medium text-on-surface hover:bg-surface-container"
                            >
                              <Edit3 className="h-3.5 w-3.5" />
                              <span>Corrigir</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => openAction(assoc, "deactivate")}
                              className="inline-flex items-center gap-1 rounded border border-error/30 bg-error-container/50 px-2 py-1 text-[11.5px] font-medium text-on-error-container hover:opacity-90"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              <span>Desativar</span>
                            </button>
                          </div>
                        )}
                      </div>

                      {assoc.revaluation_reason && (
                        <p className="text-[12px] text-on-warning-container">
                          Motivo reavaliação: {assoc.revaluation_reason}
                        </p>
                      )}
                      {assoc.evidence && (
                        <p className="text-[12px] text-on-surface-variant">
                          Evidência: {assoc.evidence}
                        </p>
                      )}
                      {assoc.deactivation_reason && (
                        <p className="text-[12px] text-on-error-container">
                          Desativação/correção: {assoc.deactivation_reason}
                        </p>
                      )}

                      {actionAssocId === assoc.id && actionMode && (
                        <div className="space-y-2 rounded-lg border border-primary/30 bg-surface-low p-3">
                          {actionMode === "confirm" && (
                            <>
                              <label className="block">
                                <span className="mb-1 block text-[11.5px] font-medium text-on-surface">
                                  Evidência / justificativa *
                                </span>
                                <input
                                  type="text"
                                  value={evidenceInput}
                                  onChange={(e) => setEvidenceInput(e.target.value)}
                                  className="w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px]"
                                />
                              </label>
                              <div className="flex justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={closeAction}
                                  className="rounded border border-outline-variant px-2.5 py-1 text-[12px]"
                                >
                                  Cancelar
                                </button>
                                <button
                                  type="button"
                                  disabled={submitting}
                                  onClick={handleConfirmSubmit}
                                  className="rounded bg-primary px-3 py-1 text-[12px] font-medium text-white disabled:opacity-50"
                                >
                                  Salvar confirmação
                                </button>
                              </div>
                            </>
                          )}

                          {actionMode === "correct" && (
                            <>
                              <label className="block">
                                <span className="mb-1 block text-[11.5px] font-medium text-on-surface">
                                  Novo número de regularização *
                                </span>
                                <input
                                  type="text"
                                  value={newRegInput}
                                  onChange={(e) => setNewRegInput(e.target.value)}
                                  className="font-mono w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px]"
                                />
                              </label>
                              <label className="block">
                                <span className="mb-1 block text-[11.5px] font-medium text-on-surface">
                                  Motivo da correção *
                                </span>
                                <input
                                  type="text"
                                  value={reasonInput}
                                  onChange={(e) => setReasonInput(e.target.value)}
                                  className="w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px]"
                                />
                              </label>
                              <label className="flex items-center gap-2 text-[12px] text-on-surface">
                                <input
                                  type="checkbox"
                                  checked={confirmNewOnCorrect}
                                  onChange={(e) =>
                                    setConfirmNewOnCorrect(e.target.checked)
                                  }
                                />
                                <span>Já confirmar a nova associação operacionalmente</span>
                              </label>
                              <div className="flex justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={closeAction}
                                  className="rounded border border-outline-variant px-2.5 py-1 text-[12px]"
                                >
                                  Cancelar
                                </button>
                                <button
                                  type="button"
                                  disabled={submitting}
                                  onClick={handleCorrectSubmit}
                                  className="rounded bg-primary px-3 py-1 text-[12px] font-medium text-white disabled:opacity-50"
                                >
                                  Registrar correção
                                </button>
                              </div>
                            </>
                          )}

                          {actionMode === "deactivate" && (
                            <>
                              <label className="block">
                                <span className="mb-1 block text-[11.5px] font-medium text-on-surface">
                                  Motivo da desativação *
                                </span>
                                <input
                                  type="text"
                                  value={reasonInput}
                                  onChange={(e) => setReasonInput(e.target.value)}
                                  className="w-full rounded border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12.5px]"
                                />
                              </label>
                              <div className="flex justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={closeAction}
                                  className="rounded border border-outline-variant px-2.5 py-1 text-[12px]"
                                >
                                  Cancelar
                                </button>
                                <button
                                  type="button"
                                  disabled={submitting}
                                  onClick={handleDeactivateSubmit}
                                  className="rounded bg-error px-3 py-1 text-[12px] font-medium text-white disabled:opacity-50"
                                >
                                  Confirmar desativação
                                </button>
                              </div>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </section>

              <section className="min-w-0 space-y-2">
                <h3 className="text-[13.5px] font-semibold text-on-surface">
                  Observações em conferências ({detail.observations.length})
                </h3>
                {detail.observations.map((obs) => (
                  <div
                    key={obs.id}
                    className="min-w-0 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[12px]"
                  >
                    <p className="break-words font-medium text-on-surface">
                      {obs.conference_name ||
                        obs.conference_id ||
                        "Observação manual"}
                      {obs.item_number ? ` · Item ${obs.item_number}` : ""}
                      {obs.observed_registration_number
                        ? ` · Reg. ${obs.observed_registration_number}`
                        : ""}
                    </p>
                    <p className="break-words text-on-surface-variant">
                      Marca: {obs.observed_brand || "—"} · Decisão:{" "}
                      {obs.source_decision_type || "—"}
                    </p>
                  </div>
                ))}
              </section>

              <section className="min-w-0 space-y-2">
                <h3 className="text-[13.5px] font-semibold text-on-surface">
                  Histórico de alterações ({detail.history.length})
                </h3>
                <div className="min-w-0 space-y-1.5">
                  {detail.history.map((ev) => (
                    <div
                      key={ev.id}
                      className="min-w-0 break-words rounded-lg border border-outline-variant/60 bg-surface-lowest px-3 py-2 text-[11.5px] text-on-surface-variant"
                    >
                      <span className="font-semibold text-on-surface">
                        {ev.action}
                      </span>{" "}
                      · {ev.actor || "sistema"}
                      {ev.reason ? ` — ${ev.reason}` : ""}
                    </div>
                  ))}
                </div>
              </section>
            </>
            );
          })()}
        </div>
      </div>
    </div>
  );
}
