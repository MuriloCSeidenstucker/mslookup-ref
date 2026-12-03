import { useEffect, useState, type ChangeEvent } from "react";
import { AlertCircle, CheckCircle2, FileSpreadsheet, Upload, X } from "lucide-react";
import {
  applyExternalResultsImport,
  previewExternalResultsImport,
} from "../api/conferences";
import type {
  ExternalImportApplyResponse,
  ExternalImportIssue,
  ExternalImportPreviewResponse,
  ExternalImportResolutions,
  ExternalItemAction,
} from "../api/types";
import { DECISION_TYPE_LABELS } from "../utils/sanitary";

interface ExternalImportModalProps {
  open: boolean;
  conferenceId: string;
  onClose: () => void;
  onApplied: (result: ExternalImportApplyResponse) => Promise<void> | void;
}

export function ExternalImportModal({
  open,
  conferenceId,
  onClose,
  onApplied,
}: ExternalImportModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<ExternalImportPreviewResponse | null>(null);
  const [appliedResult, setAppliedResult] = useState<ExternalImportApplyResponse | null>(
    null,
  );
  const [expandedDescriptions, setExpandedDescriptions] = useState<
    Record<string, boolean>
  >({});
  const [resolutions, setResolutions] = useState<ExternalImportResolutions>({
    brand_divergence_policy: "skip",
    description_divergence_policy: "skip",
    conflict_policy: "skip",
    item_actions: {},
  });

  useEffect(() => {
    if (!open) return;
    setError(null);
  }, [open]);

  if (!open) return null;

  function resetAll() {
    setFile(null);
    setPreview(null);
    setAppliedResult(null);
    setError(null);
    setExpandedDescriptions({});
    setResolutions({
      brand_divergence_policy: "skip",
      description_divergence_policy: "skip",
      conflict_policy: "skip",
      item_actions: {},
    });
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0] || null;
    setFile(selected);
    setPreview(null);
    setAppliedResult(null);
    setError(null);
  }

  async function handlePreview() {
    if (!file || loadingPreview) return;
    setLoadingPreview(true);
    setError(null);
    try {
      const res = await previewExternalResultsImport(conferenceId, file);
      setPreview(res);
      setExpandedDescriptions({});
      setResolutions({
        brand_divergence_policy: "skip",
        description_divergence_policy: "skip",
        conflict_policy: "skip",
        item_actions: {},
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível analisar a planilha informada.",
      );
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleApply() {
    if (!file || !preview || applying) return;
    setApplying(true);
    setError(null);
    try {
      const result = await applyExternalResultsImport(conferenceId, file, resolutions);
      setAppliedResult(result);
      await onApplied(result);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível aplicar a importação externa.",
      );
    } finally {
      setApplying(false);
    }
  }

  function setItemAction(itemNumber: string, action: ExternalItemAction) {
    setResolutions((prev) => ({
      ...prev,
      item_actions: {
        ...prev.item_actions,
        [itemNumber]: action,
      },
    }));
  }

  function toggleDescription(key: string) {
    setExpandedDescriptions((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  }

  function renderIssueRow(
    issue: ExternalImportIssue,
    mode: "brand" | "other" | "readonly",
  ) {
    const override = resolutions.item_actions[issue.item_number];
    const descKey = `${mode}-${issue.item_number}-${issue.excel_row}`;
    const mainDescription =
      issue.conference_description || issue.spreadsheet_description || "";
    const isLongDesc = mainDescription.length > 140;
    const isExpanded = Boolean(expandedDescriptions[descKey]);
    const displayedDesc =
      isLongDesc && !isExpanded
        ? `${mainDescription.slice(0, 140).trim()}...`
        : mainDescription;

    return (
      <div
        key={`${issue.item_number}-${issue.excel_row}`}
        className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-outline-variant/60 bg-surface-lowest p-3 text-[12px]"
      >
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono-tabular rounded bg-primary-fixed/60 px-2 py-0.5 font-semibold text-primary">
              Item {issue.item_number}
            </span>
            {issue.normalized_sanitary && (
              <span className="font-mono-tabular text-on-surface">
                Planilha: <strong>{issue.normalized_sanitary}</strong>
              </span>
            )}
            {issue.base_match && (
              <span className="rounded bg-surface-low px-1.5 py-0.5 text-[11px] text-on-surface-variant">
                {issue.base_match === "MEDICAL_DEVICES"
                  ? "Base dispositivos"
                  : issue.base_match === "DRUGS"
                    ? "Base medicamentos"
                    : "Ausente nas bases locais"}
              </span>
            )}
            {issue.already_applied && (
              <span className="rounded bg-surface-container px-1.5 py-0.5 text-[11px] font-medium text-on-surface-variant">
                Registro já importado
              </span>
            )}
            {issue.brand_divergence_status === "KEPT_ORIGINAL_CONSCIOUSLY" && (
              <span className="rounded bg-tertiary-fixed px-1.5 py-0.5 text-[11px] font-medium text-tertiary">
                Marca mantida conscientemente
              </span>
            )}
          </div>

          {mainDescription && (
            <div className="text-[12px] text-on-surface">
              <span className="font-medium text-on-surface-variant">Produto: </span>
              <span>{displayedDesc}</span>
              {isLongDesc && (
                <button
                  type="button"
                  onClick={() => toggleDescription(descKey)}
                  className="ml-1.5 text-[11px] font-semibold text-primary hover:underline"
                >
                  {isExpanded ? "Recolher" : "Ver descrição completa"}
                </button>
              )}
              {issue.spreadsheet_description &&
                issue.conference_description &&
                issue.match_status.includes("DESCRIPTION") && (
                  <p className="mt-0.5 text-[11px] text-on-surface-variant">
                    Descrição na planilha: {issue.spreadsheet_description}
                  </p>
                )}
            </div>
          )}

          {issue.base_commercial_name && (
            <p className="text-on-surface-variant">
              Nome comercial na base:{" "}
              <strong className="text-on-surface">{issue.base_commercial_name}</strong>
              {issue.base_holder_name ? ` (${issue.base_holder_name})` : ""}
            </p>
          )}

          {(issue.conference_brand !== null || issue.spreadsheet_brand !== null) && (
            <p className="text-on-surface-variant">
              Marca atual:{" "}
              <strong className="text-on-surface">
                {issue.conference_brand || "—"}
              </strong>{" "}
              • Marca na planilha:{" "}
              <strong className="text-on-surface">
                {issue.spreadsheet_brand || "—"}
              </strong>
              {issue.original_offered_brand &&
                issue.original_offered_brand !== issue.conference_brand && (
                  <span className="ml-1.5 text-[11px]">
                    (Original da proposta: {issue.original_offered_brand})
                  </span>
                )}
            </p>
          )}

          {issue.existing_decision_type && issue.existing_decision_type !== "PENDING" && (
            <p className="text-on-surface-variant">
              Decisão atual:{" "}
              <strong className="text-on-surface">
                {DECISION_TYPE_LABELS[issue.existing_decision_type] ||
                  issue.existing_decision_type}
              </strong>
              {issue.existing_registration_number
                ? ` (${issue.existing_registration_number})`
                : ""}
            </p>
          )}

          {issue.numeric_warning && (
            <p className="text-amber-800">{issue.numeric_warning}</p>
          )}
        </div>

        {mode === "brand" && (
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setItemAction(issue.item_number, "skip")}
              className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                override === "skip"
                  ? "border-primary bg-primary text-white"
                  : "border-outline-variant bg-surface-low text-on-surface-variant"
              }`}
            >
              Ignorar resultado externo
            </button>
            <button
              type="button"
              onClick={() => setItemAction(issue.item_number, "update_brand_and_apply")}
              className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                override === "update_brand_and_apply"
                  ? "border-primary bg-primary text-white"
                  : "border-outline-variant bg-surface-low text-on-surface-variant"
              }`}
            >
              Atualizar marca e importar
            </button>
            <button
              type="button"
              onClick={() => setItemAction(issue.item_number, "apply_keep_brand")}
              className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                override === "apply_keep_brand" || override === "apply"
                  ? "border-primary bg-primary text-white"
                  : "border-outline-variant bg-surface-low text-on-surface-variant"
              }`}
            >
              Manter marca atual e importar
            </button>
          </div>
        )}

        {mode === "other" && (
          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => setItemAction(issue.item_number, "skip")}
              className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                override === "skip"
                  ? "border-primary bg-primary text-white"
                  : "border-outline-variant bg-surface-low text-on-surface-variant"
              }`}
            >
              Pular
            </button>
            <button
              type="button"
              onClick={() => setItemAction(issue.item_number, "apply")}
              className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                override === "apply"
                  ? "border-primary bg-primary text-white"
                  : "border-outline-variant bg-surface-low text-on-surface-variant"
              }`}
            >
              Importar
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="external-import-modal-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-outline-variant bg-surface-lowest shadow-xl">
        <div className="flex items-center justify-between border-b border-outline-variant px-6 py-4">
          <div>
            <h2
              id="external-import-modal-title"
              className="text-base font-semibold text-on-surface"
            >
              Importar resultados externos (.xlsx)
            </h2>
            <p className="text-[12px] text-on-surface-variant">
              Associa decisões externas pelo número original do item, preservando valores e histórico.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              resetAll();
              onClose();
            }}
            aria-label="Fechar importação externa"
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-error/30 bg-error-container/60 p-3.5 text-[13px] text-on-error-container"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {!appliedResult && (
            <div className="space-y-3 rounded-xl border border-outline-variant bg-surface-low/50 p-4">
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-outline-variant bg-surface-lowest px-5 py-6 text-center hover:bg-surface-low">
                <Upload className="h-6 w-6 text-primary" />
                <span className="mt-2 text-[13px] font-medium text-on-surface">
                  {file ? file.name : "Selecione a planilha Excel com os registros preenchidos"}
                </span>
                <span className="mt-0.5 text-[12px] text-on-surface-variant">
                  Colunas reconhecidas: Item, Descrição, Marca e Registro Anvisa
                </span>
                <input
                  type="file"
                  accept=".xlsx"
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>

              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={!file || loadingPreview || applying}
                  onClick={handlePreview}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-secondary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                >
                  <FileSpreadsheet className="h-4 w-4" />
                  <span>{loadingPreview ? "Analisando prévia..." : "Analisar prévia"}</span>
                </button>
              </div>
            </div>
          )}

          {preview && !appliedResult && (
            <div className="space-y-5">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-outline-variant bg-surface-low p-3">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Correspondências exatas
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                    {preview.summary.exact_matches}
                  </span>
                </div>
                <div className="rounded-lg border border-outline-variant bg-surface-low p-3">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Prontos p/ importar
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-tertiary">
                    {preview.summary.ready_to_apply_directly}
                  </span>
                </div>
                <div className="rounded-lg border border-outline-variant bg-surface-low p-3">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Números / Isento / Vazios
                  </span>
                  <span className="font-mono-tabular mt-1 block text-sm font-semibold text-on-surface">
                    {preview.summary.numbered_items} / {preview.summary.exempt_declarations} /{" "}
                    {preview.summary.empty_sanitary_items}
                  </span>
                </div>
                <div className="rounded-lg border border-outline-variant bg-surface-low p-3">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Ausentes da conferência
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                    {preview.summary.unmatched_items}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 text-[12px]">
                <span className="rounded border border-outline-variant bg-surface-low px-2.5 py-1">
                  Dispositivos médicos: <strong>{preview.summary.in_medical_devices}</strong>
                </span>
                <span className="rounded border border-outline-variant bg-surface-low px-2.5 py-1">
                  Medicamentos: <strong>{preview.summary.in_drugs}</strong>
                </span>
                <span className="rounded border border-outline-variant bg-surface-low px-2.5 py-1">
                  Ausentes das bases: <strong>{preview.summary.absent_from_bases}</strong>
                </span>
                {preview.summary.invisible_char_occurrences > 0 && (
                  <span className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-amber-950">
                    Espaços invisíveis removidos:{" "}
                    <strong>{preview.summary.invisible_char_occurrences}</strong>
                  </span>
                )}
                {preview.summary.numeric_storage_warnings > 0 && (
                  <span className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-amber-950">
                    Células numéricas no Excel:{" "}
                    <strong>{preview.summary.numeric_storage_warnings}</strong>
                  </span>
                )}
                {preview.summary.already_applied_items > 0 && (
                  <span className="rounded border border-outline-variant bg-surface-low px-2.5 py-1">
                    Já importados (inalterados):{" "}
                    <strong>{preview.summary.already_applied_items}</strong>
                  </span>
                )}
              </div>

              {preview.brand_divergences.length > 0 && (
                <section className="space-y-2.5 rounded-xl border border-amber-300 bg-amber-50/70 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-amber-950">
                      Divergências de marca ({preview.brand_divergences.length})
                    </h3>
                    <select
                      aria-label="Política para divergências de marca"
                      value={resolutions.brand_divergence_policy}
                      onChange={(e) =>
                        setResolutions((prev) => ({
                          ...prev,
                          brand_divergence_policy: e.target.value as
                            | "skip"
                            | "update_brand_and_apply"
                            | "apply_keep_brand",
                        }))
                      }
                      className="rounded border border-amber-400 bg-surface-lowest px-2.5 py-1 text-[12px]"
                    >
                      <option value="skip">Ignorar resultado externo</option>
                      <option value="update_brand_and_apply">
                        Atualizar marca para planilha e importar resultado
                      </option>
                      <option value="apply_keep_brand">
                        Manter marca atual e importar conscientemente
                      </option>
                    </select>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {preview.brand_divergences.map((issue) => renderIssueRow(issue, "brand"))}
                  </div>
                </section>
              )}

              {preview.description_divergences.length > 0 && (
                <section className="space-y-2.5 rounded-xl border border-amber-300 bg-amber-50/70 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-amber-950">
                      Divergências de descrição ({preview.description_divergences.length})
                    </h3>
                    <select
                      aria-label="Política para divergências de descrição"
                      value={resolutions.description_divergence_policy}
                      onChange={(e) =>
                        setResolutions((prev) => ({
                          ...prev,
                          description_divergence_policy: e.target.value as "skip" | "apply",
                        }))
                      }
                      className="rounded border border-amber-400 bg-surface-lowest px-2.5 py-1 text-[12px]"
                    >
                      <option value="skip">Pular itens com descrição divergente</option>
                      <option value="apply">Importar mesmo com divergência</option>
                    </select>
                  </div>
                  <div className="max-h-48 space-y-2 overflow-y-auto">
                    {preview.description_divergences.map((issue) =>
                      renderIssueRow(issue, "other"),
                    )}
                  </div>
                </section>
              )}

              {preview.decision_conflicts.length > 0 && (
                <section className="space-y-2.5 rounded-xl border border-error/35 bg-error-container/30 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-on-error-container">
                      Conflitos com decisões existentes ({preview.decision_conflicts.length})
                    </h3>
                    <select
                      aria-label="Política para conflitos de decisão"
                      value={resolutions.conflict_policy}
                      onChange={(e) =>
                        setResolutions((prev) => ({
                          ...prev,
                          conflict_policy: e.target.value as "skip" | "overwrite",
                        }))
                      }
                      className="rounded border border-error/40 bg-surface-lowest px-2.5 py-1 text-[12px]"
                    >
                      <option value="skip">Preservar decisões existentes</option>
                      <option value="overwrite">Sobrescrever com planilha externa</option>
                    </select>
                  </div>
                  <div className="max-h-48 space-y-2 overflow-y-auto">
                    {preview.decision_conflicts.map((issue) => renderIssueRow(issue, "other"))}
                  </div>
                </section>
              )}

              {preview.duplicate_items.length > 0 && (
                <section className="space-y-2 rounded-xl border border-error/35 bg-error-container/30 p-4">
                  <h3 className="text-[13px] font-semibold text-on-error-container">
                    Numerações duplicadas ou ambíguas ({preview.duplicate_items.length}) — não serão importadas
                  </h3>
                  <div className="max-h-36 space-y-2 overflow-y-auto">
                    {preview.duplicate_items.map((issue) => renderIssueRow(issue, "readonly"))}
                  </div>
                </section>
              )}
            </div>
          )}

          {appliedResult && (
            <div className="space-y-3 rounded-xl border border-tertiary/30 bg-tertiary-fixed/50 p-5 text-[13px]">
              <div className="flex items-center gap-2 font-semibold text-tertiary">
                <CheckCircle2 className="h-5 w-5" />
                <span>Importação externa aplicada com sucesso</span>
              </div>
              <ul className="font-mono-tabular space-y-1 text-on-surface">
                <li>Decisões aplicadas: {appliedResult.applied_count}</li>
                {(appliedResult.updated_brands_count ?? 0) > 0 && (
                  <li>Marcas atualizadas: {appliedResult.updated_brands_count}</li>
                )}
                <li>Ignoradas por idempotência (já iguais): {appliedResult.skipped_unchanged}</li>
                <li>Células vazias preservadas: {appliedResult.skipped_empty}</li>
                <li>
                  Conflitos/divergências preservados:{" "}
                  {appliedResult.skipped_conflict_or_divergence}
                </li>
                <li>Itens ausentes na conferência: {appliedResult.skipped_unmatched}</li>
              </ul>
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-outline-variant bg-surface px-6 py-3.5">
          {!appliedResult ? (
            <>
              <button
                type="button"
                onClick={() => {
                  resetAll();
                  onClose();
                }}
                className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={!preview || applying}
                onClick={handleApply}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
              >
                <span>
                  {applying ? "Aplicando importação..." : "Confirmar e aplicar importação"}
                </span>
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => {
                resetAll();
                onClose();
              }}
              className="rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container"
            >
              Concluir
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
