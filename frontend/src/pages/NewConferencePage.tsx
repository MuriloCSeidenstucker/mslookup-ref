import { useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, FileSpreadsheet, Play, Upload } from "lucide-react";
import {
  importConferenceExcel,
  listAllConferenceItems,
  startConferenceSearch,
  updateItemsSearchSelection,
} from "../api/conferences";
import type { Conference, ConferenceDomain, ConferenceItem } from "../api/types";
import { AppHeader } from "../components/AppHeader";

const CONFERENCE_DOMAIN_LABELS: Record<ConferenceDomain, string> = {
  MEDICAL_DEVICES: "Dispositivos médicos",
  MEDICATIONS: "Medicamentos",
  MIXED: "Mista (dispositivos e medicamentos)",
};

export function NewConferencePage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [conferenceDomain, setConferenceDomain] =
    useState<ConferenceDomain>("MEDICAL_DEVICES");
  const [file, setFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [startingSearch, setStartingSearch] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<Conference | null>(null);
  const [items, setItems] = useState<ConferenceItem[]>([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [showItemSelector, setShowItemSelector] = useState(false);

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0] || null;
    setFile(selected);
    setError(null);
  }

  async function handleImport(e: FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Selecione uma planilha .xlsx exportada pelo SICP Hub.");
      return;
    }
    setImporting(true);
    setError(null);
    try {
      const conf = await importConferenceExcel(file, name, conferenceDomain);
      setImported(conf);
      if (conf.quoted_items === 0) {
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
      : imported?.quoted_items ?? 0;

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] px-4 py-10 md:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-on-surface">
            Nova conferência
          </h1>
          <p className="mt-1 text-[14px] text-on-surface-variant">
            Importe uma planilha Excel (.xlsx) do SICP Hub (SICP ou DigitaGRP) para iniciar a conferência sanitária.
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
          <form
            onSubmit={handleImport}
            className="space-y-5 rounded-xl border border-outline-variant/40 bg-surface-lowest p-6"
          >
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
                onChange={(e) => setConferenceDomain(e.target.value as ConferenceDomain)}
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2.5 text-[14px] text-on-surface focus:border-primary focus:outline-none"
              >
                <option value="MEDICAL_DEVICES">
                  Dispositivos médicos (padrão)
                </option>
                <option value="MEDICATIONS">Medicamentos</option>
                <option value="MIXED">Mista (dispositivos médicos e medicamentos)</option>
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
                  Formatos suportados: Proposta SICP e Proposta DigitaGRP
                </span>
                <input
                  type="file"
                  accept=".xlsx"
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={importing || !file}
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
              <label className="block">
              <span className="mb-1.5 block text-[13px] font-medium text-on-surface">
                Domínio da conferência
              </span>
              <select
                aria-label="Domínio da conferência"
                value={conferenceDomain}
                onChange={(e) => setConferenceDomain(e.target.value as ConferenceDomain)}
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3.5 py-2.5 text-[14px] text-on-surface focus:border-primary focus:outline-none"
              >
                <option value="MEDICAL_DEVICES">
                  Dispositivos médicos (padrão)
                </option>
                <option value="MEDICATIONS">Medicamentos</option>
                <option value="MIXED">Mista (dispositivos médicos e medicamentos)</option>
              </select>
              <span className="mt-1 block text-[12px] text-on-surface-variant">
                Define qual motor especializado será utilizado durante a pesquisa em lote dos itens.
              </span>
            </label>

            <div>
                <span className="rounded bg-tertiary-fixed px-2 py-0.5 text-[11px] font-semibold text-tertiary">
                  Proposta importada
                </span>
                <h2 className="mt-2 text-lg font-semibold text-on-surface">
                  {imported.name}
                </h2>
                <p className="text-[13px] text-on-surface-variant">
                  Arquivo: {imported.source_filename} • Sistema identificado:{" "}
                  <strong className="uppercase text-on-surface">{imported.source_system}</strong>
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
                  {selectedCount === 1 ? "item selecionado" : "itens selecionados"} para pesquisa automática.
                  {imported.quoted_items === 0 && (
                    <span className="ml-1">
                      Nenhum item possuía preço preenchido; selecione manualmente os itens desejados abaixo.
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
                  {showItemSelector ? "Ocultar seleção manual" : "Ajustar itens para pesquisa"}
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
                  <p className="py-4 text-[13px] text-on-surface-variant">Carregando itens...</p>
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
                          <p className="line-clamp-2 text-on-surface">{item.description}</p>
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
