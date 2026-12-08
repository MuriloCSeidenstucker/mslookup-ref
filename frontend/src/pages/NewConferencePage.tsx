import { useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  FileSpreadsheet,
  Play,
  SlidersHorizontal,
  Upload,
} from "lucide-react";
import {
  importConferenceExcel,
  listAllConferenceItems,
  previewConferenceExcel,
  startConferenceSearch,
  updateItemsSearchSelection,
} from "../api/conferences";
import type {
  Conference,
  ConferenceDomain,
  ConferenceItem,
  NumberConvention,
  ProposalFieldKey,
  ProposalImportOptions,
  ProposalImportPreviewResponse,
  SearchSelectionMode,
} from "../api/types";
import { AppHeader } from "../components/AppHeader";

const CONFERENCE_DOMAIN_LABELS: Record<ConferenceDomain, string> = {
  MEDICAL_DEVICES: "Dispositivos médicos",
  MEDICATIONS: "Medicamentos",
  MIXED: "Mista (dispositivos e medicamentos)",
};

const SOURCE_SYSTEM_LABELS: Record<string, string> = {
  sicp: "SICP Hub (SICP)",
  digitagrp: "SICP Hub (DigitaGRP)",
  generic: "Planilha genérica (.xlsx)",
};

const FIELD_ORDER: Array<{ key: ProposalFieldKey; label: string; required?: boolean }> = [
  { key: "description", label: "Descrição do produto", required: true },
  { key: "item_number", label: "Número do item" },
  { key: "brand", label: "Marca ou laboratório" },
  { key: "manufacturer", label: "Fabricante" },
  { key: "quantity", label: "Quantidade" },
  { key: "unit", label: "Unidade" },
  { key: "price", label: "Valor unitário" },
  { key: "model", label: "Modelo" },
  { key: "commercial_code", label: "Código comercial" },
];

export function NewConferencePage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [conferenceDomain, setConferenceDomain] =
    useState<ConferenceDomain>("MEDICAL_DEVICES");
  const [file, setFile] = useState<File | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [preview, setPreview] = useState<ProposalImportPreviewResponse | null>(null);
  const [showStructureAdjustments, setShowStructureAdjustments] = useState(false);
  const [showIgnoredRows, setShowIgnoredRows] = useState(false);
  const [importing, setImporting] = useState(false);
  const [startingSearch, setStartingSearch] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<Conference | null>(null);
  const [items, setItems] = useState<ConferenceItem[]>([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [showItemSelector, setShowItemSelector] = useState(false);

  async function runPreview(
    targetFile: File,
    overrides?: ProposalImportOptions,
    autoExpandOnIssue = false,
  ) {
    setLoadingPreview(true);
    setError(null);
    try {
      const res = await previewConferenceExcel(targetFile, {
        conference_domain: overrides?.conference_domain ?? conferenceDomain,
        sheet_name: overrides?.sheet_name,
        header_row: overrides?.header_row,
        column_mapping: overrides?.column_mapping,
        search_selection_mode: overrides?.search_selection_mode,
        selected_rows: overrides?.selected_rows,
        generate_missing_item_numbers: overrides?.generate_missing_item_numbers,
        included_doubtful_rows: overrides?.included_doubtful_rows,
        number_convention: overrides?.number_convention,
      });
      setPreview(res);
      if (autoExpandOnIssue) {
        const hasMappingIssue =
          !res.can_confirm ||
          res.ambiguities.some(
            (a) =>
              a.code === "MISSING_DESCRIPTION_COLUMN" ||
              a.code === "AMBIGUOUS_BRAND_MANUFACTURER_COLUMN" ||
              a.code === "AMBIGUOUS_BRAND_MODEL_COLUMN" ||
              a.code === "MULTIPLE_COLUMN_CANDIDATES",
          );
        setShowStructureAdjustments(hasMappingIssue);
      }
    } catch (err) {
      setPreview(null);
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível analisar a planilha informada.",
      );
    } finally {
      setLoadingPreview(false);
    }
  }

  function buildCurrentOptions(
    patch?: Partial<ProposalImportOptions>,
  ): ProposalImportOptions {
    const cfg = preview?.effective_config;
    return {
      conference_domain: patch?.conference_domain ?? conferenceDomain,
      sheet_name: patch?.sheet_name !== undefined ? patch.sheet_name : cfg?.sheet_name,
      header_row: patch?.header_row !== undefined ? patch.header_row : cfg?.header_row,
      column_mapping:
        patch?.column_mapping !== undefined ? patch.column_mapping : cfg?.column_mapping,
      search_selection_mode:
        patch?.search_selection_mode !== undefined
          ? patch.search_selection_mode
          : cfg?.search_selection_mode,
      selected_rows:
        patch?.selected_rows !== undefined ? patch.selected_rows : cfg?.selected_rows,
      generate_missing_item_numbers:
        patch?.generate_missing_item_numbers !== undefined
          ? patch.generate_missing_item_numbers
          : cfg?.generate_missing_item_numbers,
      included_doubtful_rows:
        patch?.included_doubtful_rows !== undefined
          ? patch.included_doubtful_rows
          : cfg?.included_doubtful_rows,
      number_convention:
        patch?.number_convention !== undefined
          ? patch.number_convention
          : cfg?.number_convention ?? "AUTO",
    };
  }

  async function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0] || null;
    setFile(selected);
    setPreview(null);
    setError(null);
    setShowStructureAdjustments(false);
    setShowIgnoredRows(false);
    if (selected) {
      await runPreview(selected, { conference_domain: conferenceDomain }, true);
    }
  }

  async function handleDomainChange(nextDomain: ConferenceDomain) {
    setConferenceDomain(nextDomain);
    if (file && preview) {
      await runPreview(file, buildCurrentOptions({ conference_domain: nextDomain }));
    }
  }

  async function handleSheetChange(nextSheet: string) {
    if (!file) return;
    await runPreview(
      file,
      {
        conference_domain: conferenceDomain,
        sheet_name: nextSheet,
        number_convention: preview?.effective_config.number_convention ?? "AUTO",
      },
      true,
    );
  }

  async function handleHeaderRowChange(nextRow: number) {
    if (!file || !Number.isFinite(nextRow) || nextRow < 1) return;
    await runPreview(
      file,
      {
        conference_domain: conferenceDomain,
        sheet_name: preview?.effective_config.sheet_name,
        header_row: nextRow,
        number_convention: preview?.effective_config.number_convention ?? "AUTO",
      },
      false,
    );
  }

  async function handleColumnMappingChange(
    fieldKey: ProposalFieldKey,
    rawColValue: string,
  ) {
    if (!file || !preview) return;
    const nextCol = rawColValue === "" ? null : Number(rawColValue);
    const nextMap: Partial<Record<ProposalFieldKey, number | null>> = {
      ...preview.effective_config.column_mapping,
    };
    if (nextCol !== null) {
      for (const key of Object.keys(nextMap) as ProposalFieldKey[]) {
        if (key !== fieldKey && nextMap[key] === nextCol) {
          nextMap[key] = null;
        }
      }
    }
    nextMap[fieldKey] = nextCol;
    await runPreview(file, buildCurrentOptions({ column_mapping: nextMap }));
  }

  async function handleSearchModeChange(mode: SearchSelectionMode) {
    if (!file || !preview) return;
    let nextSelectedRows = preview.effective_config.selected_rows;
    if (mode === "MANUAL" && nextSelectedRows.length === 0) {
      nextSelectedRows = preview.items
        .filter((i) => i.selected_for_search)
        .map((i) => i.excel_row);
    }
    await runPreview(
      file,
      buildCurrentOptions({
        search_selection_mode: mode,
        selected_rows: mode === "MANUAL" ? nextSelectedRows : [],
      }),
    );
  }

  async function handleManualPreviewRowToggle(excelRow: number) {
    if (!file || !preview) return;
    const currentSet = new Set(
      preview.items.filter((i) => i.selected_for_search).map((i) => i.excel_row),
    );
    if (currentSet.has(excelRow)) {
      currentSet.delete(excelRow);
    } else {
      currentSet.add(excelRow);
    }
    await runPreview(
      file,
      buildCurrentOptions({
        search_selection_mode: "MANUAL",
        selected_rows: Array.from(currentSet).sort((a, b) => a - b),
      }),
    );
  }

  async function handleManualPreviewSelectAll(selectAll: boolean) {
    if (!file || !preview) return;
    const nextRows = selectAll ? preview.items.map((i) => i.excel_row) : [];
    await runPreview(
      file,
      buildCurrentOptions({
        search_selection_mode: "MANUAL",
        selected_rows: nextRows,
      }),
    );
  }

  async function handleDoubtfulToggle(excelRow: number) {
    if (!file || !preview) return;
    const current = new Set(preview.effective_config.included_doubtful_rows);
    if (current.has(excelRow)) {
      current.delete(excelRow);
    } else {
      current.add(excelRow);
    }
    await runPreview(
      file,
      buildCurrentOptions({
        included_doubtful_rows: Array.from(current).sort((a, b) => a - b),
      }),
    );
  }

  async function handleGenerateMissingToggle(enabled: boolean) {
    if (!file || !preview) return;
    await runPreview(
      file,
      buildCurrentOptions({ generate_missing_item_numbers: enabled }),
    );
  }

  async function handleNumberConventionChange(conv: NumberConvention) {
    if (!file || !preview) return;
    await runPreview(file, buildCurrentOptions({ number_convention: conv }));
  }

  async function handleImport(e: FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Selecione uma planilha .xlsx para iniciar a conferência.");
      return;
    }
    if (!preview || !preview.can_confirm) {
      setError("Resolva as pendências da prévia antes de confirmar a importação.");
      return;
    }
    setImporting(true);
    setError(null);
    try {
      const cfg = preview.effective_config;
      const conf = await importConferenceExcel(file, name, conferenceDomain, {
        sheet_name: cfg.sheet_name,
        header_row: cfg.header_row,
        column_mapping: cfg.column_mapping,
        search_selection_mode: cfg.search_selection_mode,
        selected_rows: cfg.selected_rows,
        generate_missing_item_numbers: cfg.generate_missing_item_numbers,
        included_doubtful_rows: cfg.included_doubtful_rows,
        number_convention: cfg.number_convention,
        expected_file_sha256: preview.file_sha256,
        preview_token: preview.preview_token,
      });
      setImported(conf);
      if ((conf.summary?.selected_for_search_count ?? conf.quoted_items) === 0) {
        await loadItemsForSelection(conf.id);
        setShowItemSelector(true);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao importar a planilha informada.",
      );
    } finally {
      setImporting(false);
    }
  }

  async function loadItemsForSelection(conferenceId: string) {
    setLoadingItems(true);
    try {
      const all = await listAllConferenceItems(conferenceId);
      setItems(all);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao carregar itens importados.",
      );
    } finally {
      setLoadingItems(false);
    }
  }

  async function handleToggleSelection(item: ConferenceItem) {
    if (!imported) return;
    const nextVal = !item.selected_for_search;
    try {
      await updateItemsSearchSelection(imported.id, [item.id], nextVal);
      setItems((prev) =>
        prev.map((row) =>
          row.id === item.id ? { ...row, selected_for_search: nextVal } : row,
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao atualizar seleção.");
    }
  }

  async function handleSelectAll(selected: boolean) {
    if (!imported || items.length === 0) return;
    try {
      await updateItemsSearchSelection(
        imported.id,
        items.map((i) => i.id),
        selected,
      );
      setItems((prev) => prev.map((i) => ({ ...i, selected_for_search: selected })));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao atualizar seleção em lote.");
    }
  }

  async function handleStartSearch() {
    if (!imported) return;
    setStartingSearch(true);
    setError(null);
    try {
      await startConferenceSearch(imported.id, {
        only_selected: true,
        run_async: true,
      });
      navigate(`/conferences/${imported.id}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível iniciar a pesquisa na base Anvisa.",
      );
      setStartingSearch(false);
    }
  }

  const selectedCount =
    items.length > 0
      ? items.filter((i) => i.selected_for_search).length
      : imported?.summary?.selected_for_search_count ?? imported?.quoted_items ?? 0;

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] px-4 py-10 md:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-on-surface">
            Nova conferência
          </h1>
          <p className="mt-1 text-[14px] text-on-surface-variant">
            Importe uma planilha Excel (.xlsx) — exportada pelo SICP Hub (SICP ou DigitaGRP) ou uma planilha genérica com descrições de produtos — para iniciar a conferência sanitária.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-6 flex items-start gap-2 rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {!imported ? (
          <form onSubmit={handleImport} className="space-y-6">
            <section className="space-y-5 rounded-xl border border-outline-variant/40 bg-surface-lowest p-6">
              <label className="block">
                <span className="mb-1.5 block text-[13px] font-medium text-on-surface">
                  Nome da conferência (opcional)
                </span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Ex.: Pregão Eletrônico Nova Ponte 2026"
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2.5 text-[14px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>

              <label className="block">
                <span className="mb-1.5 block text-[13px] font-medium text-on-surface">
                  Domínio da conferência
                </span>
                <select
                  aria-label="Domínio da conferência"
                  value={conferenceDomain}
                  onChange={(e) =>
                    handleDomainChange(e.target.value as ConferenceDomain)
                  }
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2.5 text-[14px] text-on-surface focus:border-primary focus:outline-none"
                >
                  <option value="MEDICAL_DEVICES">
                    Dispositivos médicos (padrão)
                  </option>
                  <option value="MEDICATIONS">Medicamentos</option>
                  <option value="MIXED">
                    Mista (dispositivos médicos e medicamentos)
                  </option>
                </select>
                <span className="mt-1 block text-[12px] text-on-surface-variant">
                  Define qual motor especializado será utilizado durante a pesquisa em lote dos itens.
                </span>
              </label>

              <div>
                <span className="mb-1.5 block text-[13px] font-medium text-on-surface">
                  Planilha de proposta (.xlsx) *
                </span>
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-outline-variant bg-surface-low/50 px-6 py-8 text-center transition-colors hover:bg-surface-low">
                  <Upload className="h-7 w-7 text-primary" />
                  <span className="mt-2 text-[14px] font-medium text-on-surface">
                    {file ? file.name : "Clique para selecionar o arquivo .xlsx"}
                  </span>
                  <span className="mt-1 text-[12px] text-on-surface-variant">
                    Formatos suportados: .xlsx (SICP, DigitaGRP ou planilhas genéricas com coluna de descrição)
                  </span>
                  <input
                    type="file"
                    accept=".xlsx"
                    onChange={handleFileChange}
                    className="sr-only"
                  />
                </label>
              </div>
            </section>

            {loadingPreview && (
              <div
                role="status"
                className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-5 text-[13px] text-on-surface-variant"
              >
                Analisando estrutura da planilha (.xlsx)...
              </div>
            )}

            {preview && !loadingPreview && (
              <section
                aria-label="Prévia da importação"
                className="space-y-5 rounded-xl border border-outline-variant/40 bg-surface-lowest p-6"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <span className="rounded bg-surface-container px-2 py-0.5 text-[11px] font-semibold text-on-surface-variant">
                      Prévia antes da criação
                    </span>
                    <h2 className="mt-2 text-lg font-semibold text-on-surface">
                      Estrutura identificada
                    </h2>
                    <p className="text-[13px] text-on-surface-variant">
                      Aba:{" "}
                      <strong className="text-on-surface">
                        {preview.effective_config.sheet_name}
                      </strong>{" "}
                      • Cabeçalho:{" "}
                      <strong className="text-on-surface">
                        Linha {preview.effective_config.header_row}
                      </strong>{" "}
                      • Origem:{" "}
                      <strong className="text-on-surface">
                        {SOURCE_SYSTEM_LABELS[preview.source_system] ||
                          preview.source_system}
                      </strong>
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      setShowStructureAdjustments((prev) => !prev)
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    <span>
                      {showStructureAdjustments
                        ? "Ocultar ajustes"
                        : "Ajustar aba, cabeçalho e colunas"}
                    </span>
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg bg-surface-low p-3.5">
                    <span className="block text-[11px] font-semibold text-outline uppercase">
                      Produtos identificados
                    </span>
                    <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                      {preview.summary.total_items}
                    </span>
                  </div>
                  <div className="rounded-lg bg-surface-low p-3.5">
                    <span className="block text-[11px] font-semibold text-outline uppercase">
                      Para pesquisa
                    </span>
                    <span className="font-mono-tabular mt-1 block text-lg font-semibold text-primary">
                      {preview.summary.selected_for_search_items}
                    </span>
                  </div>
                  <div className="rounded-lg bg-surface-low p-3.5">
                    <span className="block text-[11px] font-semibold text-outline uppercase">
                      Itens cotados
                    </span>
                    <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                      {preview.summary.quoted_items}
                    </span>
                  </div>
                  <div className="rounded-lg bg-surface-low p-3.5">
                    <span className="block text-[11px] font-semibold text-outline uppercase">
                      Linhas ignoradas
                    </span>
                    <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                      {preview.summary.ignored_rows_count}
                    </span>
                  </div>
                </div>

                {preview.ambiguities.length > 0 && (
                  <div className="space-y-2 rounded-lg border border-amber-300/70 bg-amber-50/70 p-4 text-[13px] text-amber-950">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
                      <span>Observações e pendências detectadas</span>
                    </div>
                    <ul className="list-disc space-y-1 pl-5 text-[12px]">
                      {preview.ambiguities.map((issue, idx) => (
                        <li
                          key={`${issue.code}-${idx}`}
                          className={
                            issue.severity === "blocking"
                              ? "font-semibold text-error"
                              : undefined
                          }
                        >
                          {issue.message}
                        </li>
                      ))}
                    </ul>

                    {preview.summary.missing_item_numbers_count > 0 && (
                      <label className="mt-2 flex items-center gap-2 pt-1 text-[12px] font-medium">
                        <input
                          type="checkbox"
                          checked={preview.effective_config.generate_missing_item_numbers}
                          onChange={(e) =>
                            handleGenerateMissingToggle(e.target.checked)
                          }
                          className="h-4 w-4 rounded border-outline-variant text-primary"
                        />
                        <span>
                          Gerar numeração sequencial para {preview.summary.missing_item_numbers_count}{" "}
                          {preview.summary.missing_item_numbers_count === 1
                            ? "item sem número original"
                            : "itens sem número original"}
                        </span>
                      </label>
                    )}

                    {preview.summary.ambiguous_numbers_count > 0 && (
                      <div className="mt-2 flex flex-wrap items-center gap-2 pt-1 text-[12px]">
                        <span className="font-medium">
                          Convenção para números ambíguos (ex.: 1.000):
                        </span>
                        <select
                          aria-label="Convenção para números ambíguos"
                          value={preview.effective_config.number_convention}
                          onChange={(e) =>
                            handleNumberConventionChange(
                              e.target.value as NumberConvention,
                            )
                          }
                          className="rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[12px]"
                        >
                          <option value="AUTO">
                            Manter sinalizado (não assumir automaticamente)
                          </option>
                          <option value="BR">
                            Padrão BR (ponto = milhar, vírgula = decimal)
                          </option>
                          <option value="US">
                            Ponto decimal (1.000 = 1,000)
                          </option>
                        </select>
                      </div>
                    )}
                  </div>
                )}

                {preview.doubtful_rows.length > 0 && (
                  <div className="space-y-2 rounded-lg border border-outline-variant/60 bg-surface-low/60 p-4">
                    <h3 className="text-[13px] font-semibold text-on-surface">
                      Linhas duvidosas ({preview.doubtful_rows.length}) — decida se devem virar itens
                    </h3>
                    <div className="max-h-44 divide-y divide-surface-high overflow-y-auto rounded border border-outline-variant/40 bg-surface-lowest">
                      {preview.doubtful_rows.map((row) => (
                        <label
                          key={row.excel_row}
                          className="flex cursor-pointer items-start gap-2.5 px-3 py-2 text-[12px]"
                        >
                          <input
                            type="checkbox"
                            checked={row.included}
                            onChange={() => handleDoubtfulToggle(row.excel_row)}
                            className="mt-0.5 h-4 w-4 rounded border-outline-variant text-primary"
                          />
                          <div className="min-w-0 flex-1">
                            <span className="font-semibold text-on-surface">
                              Linha {row.excel_row}:
                            </span>{" "}
                            <span className="text-on-surface-variant">
                              {row.raw_preview}
                            </span>
                            <span className="block text-[11px] text-outline">
                              {row.reason}
                            </span>
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>
                )}

                {showStructureAdjustments && (
                  <div className="space-y-4 rounded-lg border border-outline-variant/60 bg-surface-low/40 p-4">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <label className="block">
                        <span className="mb-1 block text-[12px] font-medium text-on-surface">
                          Aba da planilha
                        </span>
                        <select
                          aria-label="Aba da planilha"
                          value={preview.effective_config.sheet_name}
                          onChange={(e) => handleSheetChange(e.target.value)}
                          className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px]"
                        >
                          {preview.sheets.map((s) => (
                            <option key={s.name} value={s.name}>
                              {s.name}
                              {s.is_recommended ? " (recomendada)" : ""} — {s.reason}
                            </option>
                          ))}
                        </select>
                      </label>

                      <label className="block">
                        <span className="mb-1 block text-[12px] font-medium text-on-surface">
                          Linha do cabeçalho
                        </span>
                        <input
                          aria-label="Linha do cabeçalho"
                          type="number"
                          min={1}
                          value={preview.effective_config.header_row}
                          onChange={(e) =>
                            handleHeaderRowChange(Number(e.target.value))
                          }
                          className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px]"
                        />
                      </label>
                    </div>

                    <div>
                      <span className="mb-2 block text-[12px] font-semibold text-on-surface">
                        Mapeamento de colunas
                      </span>
                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        {FIELD_ORDER.map((field) => {
                          const mappedIdx =
                            preview.effective_config.column_mapping[field.key];
                          return (
                            <label key={field.key} className="block">
                              <span className="mb-1 block text-[11px] font-medium text-on-surface-variant">
                                {field.label}
                                {field.required ? " *" : ""}
                              </span>
                              <select
                                aria-label={`Coluna para ${field.label}`}
                                value={mappedIdx === null || mappedIdx === undefined ? "" : String(mappedIdx)}
                                onChange={(e) =>
                                  handleColumnMappingChange(field.key, e.target.value)
                                }
                                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                              >
                                <option value="">Não mapear</option>
                                {preview.columns.map((col) => (
                                  <option key={col.col_index} value={String(col.col_index)}>
                                    {col.column_letter}:{" "}
                                    {col.raw_header || "(sem título)"}
                                  </option>
                                ))}
                              </select>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}

                <div className="space-y-3 border-t border-surface-high pt-4">
                  <div>
                    <span className="mb-1.5 block text-[12px] font-semibold text-on-surface">
                      Itens selecionados para pesquisa automática
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          { id: "ALL_ITEMS", label: "Todos os itens" },
                          { id: "QUOTED_ONLY", label: "Somente itens cotados" },
                          { id: "MANUAL", label: "Seleção manual" },
                        ] as const
                      ).map((opt) => {
                        const active =
                          preview.effective_config.search_selection_mode === opt.id;
                        return (
                          <button
                            key={opt.id}
                            type="button"
                            onClick={() => handleSearchModeChange(opt.id)}
                            className={`rounded-lg border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                              active
                                ? "border-primary bg-primary text-white"
                                : "border-outline-variant bg-surface-lowest text-on-surface-variant hover:bg-surface-low"
                            }`}
                          >
                            {opt.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {preview.effective_config.search_selection_mode === "MANUAL" &&
                    preview.items.length > 0 && (
                      <div className="space-y-2 rounded-lg border border-outline-variant/40 bg-surface-low/30 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-[12px] font-medium text-on-surface">
                            Selecione os itens para pesquisa ({preview.summary.selected_for_search_items} de {preview.summary.total_items})
                          </span>
                          <div className="flex gap-2">
                            <button
                              type="button"
                              onClick={() => handleManualPreviewSelectAll(true)}
                              className="rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11px] font-medium hover:bg-surface-low"
                            >
                              Selecionar todos
                            </button>
                            <button
                              type="button"
                              onClick={() => handleManualPreviewSelectAll(false)}
                              className="rounded border border-outline-variant bg-surface-lowest px-2 py-1 text-[11px] font-medium hover:bg-surface-low"
                            >
                              Limpar seleção
                            </button>
                          </div>
                        </div>
                        <div className="max-h-56 divide-y divide-surface-high overflow-y-auto rounded border border-outline-variant/40 bg-surface-lowest">
                          {preview.items.map((item) => (
                            <label
                              key={`${item.excel_row}-${item.row_order}`}
                              className="flex cursor-pointer items-start gap-2.5 px-3 py-2 text-[12px]"
                            >
                              <input
                                type="checkbox"
                                checked={item.selected_for_search}
                                onChange={() =>
                                  handleManualPreviewRowToggle(item.excel_row)
                                }
                                className="mt-0.5 h-4 w-4 rounded border-outline-variant text-primary"
                              />
                              <div className="min-w-0 flex-1">
                                <span className="font-mono-tabular font-semibold text-primary">
                                  Item {item.item_number || "(s/n)"}
                                </span>{" "}
                                <span className="text-on-surface">
                                  {item.description}
                                </span>
                              </div>
                            </label>
                          ))}
                        </div>
                      </div>
                    )}
                </div>

                {preview.sample_items.length > 0 && (
                  <div className="space-y-2">
                    <h3 className="text-[12px] font-semibold text-on-surface">
                      Amostra dos produtos reconhecidos ({Math.min(preview.sample_items.length, preview.summary.total_items)} de {preview.summary.total_items})
                    </h3>
                    <div className="overflow-x-auto rounded-lg border border-outline-variant/40">
                      <table className="w-full text-left text-[12px]">
                        <thead className="bg-surface-low text-[11px] text-on-surface-variant">
                          <tr>
                            <th className="px-3 py-2 font-semibold">Item</th>
                            <th className="px-3 py-2 font-semibold">Descrição</th>
                            <th className="px-3 py-2 font-semibold">Marca / Lab</th>
                            <th className="px-3 py-2 font-semibold">Fabricante</th>
                            <th className="px-3 py-2 font-semibold">Valor Unit.</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-surface-high">
                          {preview.sample_items.slice(0, 6).map((item) => (
                            <tr key={`${item.excel_row}-${item.row_order}`}>
                              <td className="px-3 py-2 align-top font-mono-tabular whitespace-nowrap">
                                <span className="font-semibold text-on-surface">
                                  {item.item_number || "—"}
                                </span>
                                {item.item_number_generated && (
                                  <span className="ml-1 rounded bg-amber-100 px-1 py-0.5 text-[10px] text-amber-900">
                                    gerado
                                  </span>
                                )}
                                {item.is_duplicate_item_number && (
                                  <span className="ml-1 rounded bg-error-container px-1 py-0.5 text-[10px] text-on-error-container">
                                    duplicado
                                  </span>
                                )}
                              </td>
                              <td className="px-3 py-2 align-top text-on-surface">
                                <span className="line-clamp-2">{item.description}</span>
                                <span className="block text-[10px] text-outline">
                                  Linha {item.excel_row}
                                </span>
                              </td>
                              <td className="px-3 py-2 align-top text-on-surface-variant">
                                {item.offered_brand || "—"}
                              </td>
                              <td className="px-3 py-2 align-top text-on-surface-variant">
                                {item.extra_manufacturer || "—"}
                              </td>
                              <td className="px-3 py-2 align-top font-mono-tabular text-on-surface-variant">
                                {item.unit_price || "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {preview.ignored_rows.length > 0 && (
                  <div className="border-t border-surface-high pt-3">
                    <button
                      type="button"
                      onClick={() => setShowIgnoredRows((prev) => !prev)}
                      className="inline-flex items-center gap-1 text-[12px] font-medium text-on-surface-variant hover:text-on-surface"
                    >
                      {showIgnoredRows ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                      <span>
                        {showIgnoredRows ? "Ocultar" : "Ver"} {preview.ignored_rows.length}{" "}
                        {preview.ignored_rows.length === 1
                          ? "linha ignorada"
                          : "linhas ignoradas"}
                      </span>
                    </button>
                    {showIgnoredRows && (
                      <div className="mt-2 max-h-44 divide-y divide-surface-high overflow-y-auto rounded-lg border border-outline-variant/40 bg-surface-low/40 text-[12px]">
                        {preview.ignored_rows.map((row) => (
                          <div key={row.excel_row} className="px-3 py-2">
                            <span className="font-semibold text-on-surface">
                              Linha {row.excel_row}
                            </span>{" "}
                            <span className="text-on-surface-variant">
                              ({row.reason})
                            </span>
                            {row.raw_preview && (
                              <span className="block truncate text-[11px] text-outline">
                                {row.raw_preview}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </section>
            )}

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={
                  importing || loadingPreview || !file || !preview?.can_confirm
                }
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-5 py-2.5 text-[13px] font-semibold text-white transition-colors hover:bg-primary-container disabled:opacity-50"
              >
                <FileSpreadsheet className="h-4 w-4" />
                <span>{importing ? "Importando planilha..." : "Importar proposta"}</span>
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-6">
            <section className="space-y-4 rounded-xl border border-outline-variant/40 bg-surface-lowest p-6">
              <div>
                <span className="rounded bg-tertiary-fixed px-2 py-0.5 text-[11px] font-semibold text-tertiary">
                  Proposta importada
                </span>
                <h2 className="mt-2 text-lg font-semibold text-on-surface">
                  {imported.name}
                </h2>
                <p className="text-[13px] text-on-surface-variant">
                  Arquivo: {imported.source_filename}
                  {imported.source_sheet_name && (
                    <>
                      {" • Aba: "}
                      <strong className="text-on-surface">
                        {imported.source_sheet_name}
                      </strong>
                    </>
                  )}
                  {" • Sistema identificado: "}
                  <strong className="uppercase text-on-surface">
                    {imported.source_system}
                  </strong>
                  {imported.conference_domain && (
                    <>
                      {" • Domínio: "}
                      <strong className="text-on-surface">
                        {CONFERENCE_DOMAIN_LABELS[
                          imported.conference_domain as ConferenceDomain
                        ] || imported.conference_domain}
                      </strong>
                    </>
                  )}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg bg-surface-low p-3.5">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Total de itens
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                    {imported.total_items}
                  </span>
                </div>
                <div className="rounded-lg bg-surface-low p-3.5">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Itens cotados
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-primary">
                    {imported.quoted_items}
                  </span>
                </div>
                <div className="rounded-lg bg-surface-low p-3.5">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Não cotados
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                    {Math.max(0, imported.total_items - imported.quoted_items)}
                  </span>
                </div>
                <div className="rounded-lg bg-surface-low p-3.5">
                  <span className="block text-[11px] font-semibold text-outline uppercase">
                    Dados incompletos
                  </span>
                  <span className="font-mono-tabular mt-1 block text-lg font-semibold text-on-surface">
                    {imported.incomplete_items}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-surface-high pt-4">
                <div className="text-[13px] text-on-surface-variant">
                  <strong className="text-on-surface">{selectedCount}</strong>{" "}
                  {selectedCount === 1
                    ? "item selecionado"
                    : "itens selecionados"}{" "}
                  para pesquisa automática.
                  {selectedCount === 0 && (
                    <span className="ml-1">
                      Nenhum item selecionado; escolha manualmente os itens desejados abaixo.
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  onClick={async () => {
                    const next = !showItemSelector;
                    setShowItemSelector(next);
                    if (next && items.length === 0) {
                      await loadItemsForSelection(imported.id);
                    }
                  }}
                  className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
                >
                  {showItemSelector
                    ? "Ocultar seleção manual"
                    : "Ajustar itens para pesquisa"}
                </button>
              </div>
            </section>

            {showItemSelector && (
              <section className="space-y-3 rounded-xl border border-outline-variant/40 bg-surface-lowest p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[14px] font-semibold text-on-surface">
                    Selecionar itens para pesquisa em lote
                  </h3>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => handleSelectAll(true)}
                      className="rounded border border-outline-variant px-2.5 py-1 text-[12px] font-medium hover:bg-surface-low"
                    >
                      Selecionar todos
                    </button>
                    <button
                      type="button"
                      onClick={() => handleSelectAll(false)}
                      className="rounded border border-outline-variant px-2.5 py-1 text-[12px] font-medium hover:bg-surface-low"
                    >
                      Limpar seleção
                    </button>
                  </div>
                </div>

                {loadingItems ? (
                  <p className="py-4 text-[13px] text-on-surface-variant">
                    Carregando itens...
                  </p>
                ) : (
                  <div className="max-h-72 divide-y divide-surface-high overflow-y-auto rounded-lg border border-outline-variant/40">
                    {items.map((item) => (
                      <label
                        key={item.id}
                        className="flex cursor-pointer items-start gap-3 px-3.5 py-2.5 text-[13px] hover:bg-surface-low/50"
                      >
                        <input
                          type="checkbox"
                          checked={item.selected_for_search}
                          onChange={() => handleToggleSelection(item)}
                          className="mt-1 h-4 w-4 rounded border-outline-variant text-primary"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-mono-tabular font-semibold text-primary">
                              Item {item.item_number}
                            </span>
                            {item.is_quoted && (
                              <span className="rounded bg-surface-container px-1.5 py-0.5 text-[10px] font-medium">
                                Cotado
                              </span>
                            )}
                            {item.has_incomplete_data && (
                              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
                                Dados incompletos
                              </span>
                            )}
                          </div>
                          <p className="line-clamp-2 text-on-surface">
                            {item.description}
                          </p>
                        </div>
                      </label>
                    ))}
                  </div>
                )}
              </section>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => navigate(`/conferences/${imported.id}`)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2.5 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low"
              >
                <span>Abrir conferência sem pesquisar agora</span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <button
                type="button"
                disabled={startingSearch || selectedCount === 0}
                onClick={handleStartSearch}
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-5 py-2.5 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
              >
                <Play className="h-4 w-4" />
                <span>
                  {startingSearch
                    ? "Iniciando pesquisa..."
                    : "Iniciar pesquisa na base ANVISA"}
                </span>
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
