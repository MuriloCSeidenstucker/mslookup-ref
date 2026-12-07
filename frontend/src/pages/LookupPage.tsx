import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Check, ChevronDown, ChevronUp, Copy, ExternalLink, Info, Search } from "lucide-react";
import { searchDrugsGrouped, searchDrugsSpecialized } from "../api/drugs";
import {
  getMedicalDevicesMetadata,
  searchMedicalDevices,
} from "../api/medicalDevices";
import type {
  DrugGroupedAttributes,
  DrugGroupedResponse,
  MedicalDeviceGroup,
  MedicalDevicesMetadataResponse,
  PharmaceuticalSpecializedResponse,
} from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { DrugCandidateCard } from "../components/DrugCandidateCard";
import { GroupedDrugCandidatesList } from "../components/GroupedDrugCandidatesList";
import { formatCnpj, formatEvidenceLabel } from "../utils/sanitary";

type TabType = "devices" | "drugs";
type DrugLookupMode = "basic" | "specialized";

export function LookupPage() {
  const [tab, setTab] = useState<TabType>("devices");
  const [metadata, setMetadata] = useState<MedicalDevicesMetadataResponse | null>(null);

  // Devices state
  const [devQuery, setDevQuery] = useState("");
  const [devReg, setDevReg] = useState("");
  const [devBrand, setDevBrand] = useState("");
  const [devResults, setDevResults] = useState<MedicalDeviceGroup[]>([]);
  const [devTotal, setDevTotal] = useState(0);
  const [devPage, setDevPage] = useState(1);
  const [devLoading, setDevLoading] = useState(false);
  const [devError, setDevError] = useState<string | null>(null);
  const [devSearched, setDevSearched] = useState(false);
  const [expandedRegs, setExpandedRegs] = useState<Record<string, boolean>>({});
  const [copiedReg, setCopiedReg] = useState<string | null>(null);

  // Drugs state
  const [drugMode, setDrugMode] = useState<DrugLookupMode>("basic");
  const [drugName, setDrugName] = useState("");
  const [drugActive, setDrugActive] = useState("");
  const [drugHolder, setDrugHolder] = useState("");
  const [drugGroupedResponse, setDrugGroupedResponse] =
    useState<DrugGroupedResponse | null>(null);
  const [drugExpandedRegs, setDrugExpandedRegs] = useState<Record<string, boolean>>({});
  const [drugLoading, setDrugLoading] = useState(false);
  const [drugError, setDrugError] = useState<string | null>(null);
  const [drugSearched, setDrugSearched] = useState(false);

  // Specialized drug lookup state
  const [specDesc, setSpecDesc] = useState("");
  const [specBrand, setSpecBrand] = useState("");
  const [specInfo, setSpecInfo] = useState("");
  const [showSpecComplementary, setShowSpecComplementary] = useState(false);
  const [specLimit, setSpecLimit] = useState(20);
  const [specResponse, setSpecResponse] =
    useState<PharmaceuticalSpecializedResponse | null>(null);
  const [specLoading, setSpecLoading] = useState(false);
  const [specError, setSpecError] = useState<string | null>(null);

  useEffect(() => {
    getMedicalDevicesMetadata()
      .then(setMetadata)
      .catch(() => {
        // Metadata is informative only
      });
  }, []);

  async function runDeviceSearch(page = 1) {
    setDevLoading(true);
    setDevError(null);
    setDevSearched(true);
    try {
      const res = await searchMedicalDevices({
        q: devQuery || undefined,
        registration_number: devReg || undefined,
        brand: devBrand || undefined,
        page,
        page_size: 20,
      });
      setDevResults(res.data);
      setDevTotal(res.total_registrations);
      setDevPage(res.page);
    } catch (err) {
      setDevResults([]);
      setDevTotal(0);
      setDevError(err instanceof Error ? err.message : "Erro ao consultar dispositivos.");
    } finally {
      setDevLoading(false);
    }
  }

  async function handleDeviceSubmit(e: FormEvent) {
    e.preventDefault();
    await runDeviceSearch(1);
  }

  async function runDrugGroupedSearch(limit = 20) {
    if (!drugName.trim()) {
      setDrugError("Informe o nome comercial do medicamento.");
      return;
    }
    setDrugLoading(true);
    setDrugError(null);
    setDrugSearched(true);
    try {
      const res = await searchDrugsGrouped({
        product_name: drugName,
        active_ingredient: drugActive || undefined,
        registration_holder: drugHolder || undefined,
        limit,
      });
      setDrugGroupedResponse(res);
    } catch (err) {
      setDrugGroupedResponse(null);
      setDrugError(err instanceof Error ? err.message : "Erro ao consultar medicamentos.");
    } finally {
      setDrugLoading(false);
    }
  }

  async function handleDrugSubmit(e: FormEvent) {
    e.preventDefault();
    await runDrugGroupedSearch(20);
  }

  async function runSpecializedSearch(nextLimit: number) {
    if (!specDesc.trim()) {
      setSpecError("Informe a descrição do medicamento para pesquisa especializada.");
      return;
    }
    setSpecLoading(true);
    setSpecError(null);
    setSpecLimit(nextLimit);
    try {
      const res = await searchDrugsSpecialized({
        description: specDesc,
        brand: specBrand || undefined,
        complementary_info: specInfo || undefined,
        limit: nextLimit,
      });
      setSpecResponse(res);
    } catch (err) {
      setSpecResponse(null);
      setSpecError(
        err instanceof Error
          ? err.message
          : "Erro ao executar pesquisa especializada de medicamentos.",
      );
    } finally {
      setSpecLoading(false);
    }
  }

  async function handleSpecializedDrugSubmit(e: FormEvent) {
    e.preventDefault();
    await runSpecializedSearch(20);
  }

  async function copyNumber(reg: string) {
    try {
      await navigator.clipboard.writeText(reg);
      setCopiedReg(reg);
      window.setTimeout(() => setCopiedReg(null), 1600);
    } catch {
      // ignore
    }
  }

  const devTotalPages = Math.max(1, Math.ceil(devTotal / 20));

  return (
    <div className="min-h-screen bg-surface">
      <AppHeader />

      <main className="mx-auto max-w-[780px] px-4 py-10 md:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-on-surface">
            Consulta individual ANVISA
          </h1>
          <p className="mt-1 text-[14px] text-on-surface-variant">
            Consulte diretamente as bases locais de dispositivos médicos e medicamentos, sem criar conferência ou gravação na memória operacional.
          </p>
        </div>

        <div className="mb-6 inline-flex rounded-xl border border-outline-variant/50 bg-surface-lowest p-1">
          <button
            type="button"
            onClick={() => setTab("devices")}
            className={`rounded-lg px-4 py-2 text-[13px] font-semibold transition-colors ${
              tab === "devices"
                ? "bg-primary text-white"
                : "text-on-surface-variant hover:text-on-surface"
            }`}
          >
            Dispositivos médicos
          </button>
          <button
            type="button"
            onClick={() => setTab("drugs")}
            className={`rounded-lg px-4 py-2 text-[13px] font-semibold transition-colors ${
              tab === "drugs"
                ? "bg-primary text-white"
                : "text-on-surface-variant hover:text-on-surface"
            }`}
          >
            Medicamentos
          </button>
        </div>

        {tab === "devices" ? (
          <div className="space-y-6">
            <form
              onSubmit={handleDeviceSubmit}
              className="space-y-4 rounded-xl border border-outline-variant/40 bg-surface-lowest p-5"
            >
              {metadata?.medical_devices?.source_updated_at && (
                <p className="font-mono-tabular text-[12px] text-on-surface-variant">
                  Base ANVISA de dispositivos: {metadata.medical_devices.distinct_registrations} registros • Atualização: {metadata.medical_devices.source_updated_at}
                </p>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <label className="block sm:col-span-3">
                  <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                    Termos do produto (nome comercial ou técnico)
                  </span>
                  <input
                    type="text"
                    value={devQuery}
                    onChange={(e) => setDevQuery(e.target.value)}
                    placeholder="Ex.: seringa descartavel, pinca anatomica"
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                  />
                </label>

                <label className="block sm:col-span-2">
                  <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                    Marca / fabricante / detentor
                  </span>
                  <input
                    type="text"
                    value={devBrand}
                    onChange={(e) => setDevBrand(e.target.value)}
                    placeholder="Opcional"
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                  />
                </label>

                <label className="block">
                  <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                    Nº de regularização
                  </span>
                  <input
                    type="text"
                    value={devReg}
                    onChange={(e) => setDevReg(e.target.value)}
                    placeholder="Somente dígitos"
                    className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                  />
                </label>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={devLoading}
                  className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                >
                  <Search className="h-4 w-4" />
                  <span>{devLoading ? "Consultando..." : "Consultar dispositivos"}</span>
                </button>
              </div>
            </form>

            {devError && (
              <div
                role="alert"
                className="rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
              >
                {devError}
              </div>
            )}

            {devSearched && !devLoading && !devError && (
              <div className="space-y-3">
                <p className="text-[13px] font-medium text-on-surface-variant">
                  {devTotal} {devTotal === 1 ? "registro encontrado" : "registros encontrados"}
                </p>

                {devResults.map((item) => {
                  const isOpen = !!expandedRegs[item.registration_number];
                  return (
                    <article
                      key={item.registration_number}
                      className="overflow-hidden rounded-xl border border-outline-variant/40 bg-surface-lowest"
                    >
                      <div className="flex items-start justify-between gap-3 p-4">
                        <div className="space-y-1">
                          <h2 className="text-[15px] font-semibold text-on-surface">
                            {item.commercial_name}
                          </h2>
                          <p className="text-[13px] text-on-surface-variant">
                            Reg. Anvisa:{" "}
                            <strong className="font-mono-tabular text-on-surface">
                              {item.registration_number}
                            </strong>{" "}
                            • Detentor: {item.holder_name}
                          </p>
                        </div>

                        <button
                          type="button"
                          onClick={() =>
                            setExpandedRegs((prev) => ({
                              ...prev,
                              [item.registration_number]: !isOpen,
                            }))
                          }
                          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
                        >
                          <span>{isOpen ? "Recolher" : "Detalhes"}</span>
                          {isOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                      </div>

                      {isOpen && (
                        <div className="space-y-3 border-t border-surface-high bg-surface-low/50 p-4 text-[13px]">
                          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                            <div>
                              <span className="block text-[11px] font-semibold text-outline uppercase">
                                Nome técnico
                              </span>
                              <span>{item.technical_name}</span>
                            </div>
                            <div>
                              <span className="block text-[11px] font-semibold text-outline uppercase">
                                Classe de risco e validade
                              </span>
                              <span>
                                Classe {item.risk_class} • {item.validity_raw}
                                {item.validity_date ? ` (${item.validity_date})` : ""}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[11px] font-semibold text-outline uppercase">
                                CNPJ do detentor
                              </span>
                              <span className="font-mono-tabular">{formatCnpj(item.holder_cnpj)}</span>
                            </div>
                            <div>
                              <span className="block text-[11px] font-semibold text-outline uppercase">
                                Atualização dos dados
                              </span>
                              <span className="font-mono-tabular">{item.source_updated_at}</span>
                            </div>
                          </div>

                          {item.manufacturers.length > 0 && (
                            <div>
                              <span className="block text-[11px] font-semibold text-outline uppercase">
                                Fabricantes
                              </span>
                              <ul className="mt-1 space-y-0.5">
                                {item.manufacturers.map((m, i) => (
                                  <li key={`${m.manufacturer_name || "m"}-${i}`}>
                                    {m.manufacturer_name || "Não informado"}
                                    {m.manufacturer_country ? ` (${m.manufacturer_country})` : ""}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {item.match_evidences.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {item.match_evidences.map((ev) => (
                                <span
                                  key={ev}
                                  className="rounded border border-outline-variant/50 bg-surface-lowest px-2 py-0.5 text-[12px]"
                                >
                                  {formatEvidenceLabel(ev)}
                                </span>
                              ))}
                            </div>
                          )}

                          <div className="flex flex-wrap gap-2 pt-1">
                            <a
                              href={item.official_detail_url || item.official_portal_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium text-secondary hover:bg-surface-low"
                            >
                              <span>Consultar na Anvisa</span>
                              <ExternalLink className="h-3.5 w-3.5" />
                            </a>
                            <button
                              type="button"
                              onClick={() => copyNumber(item.registration_number)}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
                            >
                              {copiedReg === item.registration_number ? (
                                <Check className="h-3.5 w-3.5 text-tertiary" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                              <span>
                                {copiedReg === item.registration_number ? "Número copiado" : "Copiar número"}
                              </span>
                            </button>
                          </div>
                        </div>
                      )}
                    </article>
                  );
                })}

                {devTotal > 20 && (
                  <div className="flex items-center justify-between pt-2 text-[12px] text-on-surface-variant">
                    <span>
                      Página {devPage} de {devTotalPages}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={devPage <= 1}
                        onClick={() => runDeviceSearch(devPage - 1)}
                        className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1 disabled:opacity-40"
                      >
                        Anterior
                      </button>
                      <button
                        type="button"
                        disabled={devPage >= devTotalPages}
                        onClick={() => runDeviceSearch(devPage + 1)}
                        className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1 disabled:opacity-40"
                      >
                        Próxima
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-outline-variant/40 bg-surface-lowest p-3">
              <div className="inline-flex rounded-lg bg-surface-low p-1">
                <button
                  type="button"
                  onClick={() => setDrugMode("basic")}
                  className={`rounded-md px-3 py-1.5 text-[12px] font-semibold transition-colors ${
                    drugMode === "basic"
                      ? "bg-primary text-white"
                      : "text-on-surface-variant hover:text-on-surface"
                  }`}
                >
                  Consulta direta por nome
                </button>
                <button
                  type="button"
                  onClick={() => setDrugMode("specialized")}
                  className={`rounded-md px-3 py-1.5 text-[12px] font-semibold transition-colors ${
                    drugMode === "specialized"
                      ? "bg-primary text-white"
                      : "text-on-surface-variant hover:text-on-surface"
                  }`}
                >
                  Pesquisa especializada
                </button>
              </div>
              <span className="inline-flex items-center gap-1.5 text-[11px] text-on-surface-variant">
                <Info className="h-3.5 w-3.5 text-primary" />
                Consulta isolada — sem geração de conferência ou memória operacional
              </span>
            </div>

            {drugMode === "basic" ? (
              <>
                <form
                  onSubmit={handleDrugSubmit}
                  className="space-y-4 rounded-xl border border-outline-variant/40 bg-surface-lowest p-5"
                >
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <label className="block sm:col-span-3">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Nome do medicamento *
                      </span>
                      <input
                        type="text"
                        value={drugName}
                        onChange={(e) => setDrugName(e.target.value)}
                        placeholder="Ex.: DIPIRONA, PARACETAMOL, METRONIDAZOL"
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>

                    <label className="block sm:col-span-2">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Princípio ativo (opcional)
                      </span>
                      <input
                        type="text"
                        value={drugActive}
                        onChange={(e) => setDrugActive(e.target.value)}
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>

                    <label className="block">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Detentor (opcional)
                      </span>
                      <input
                        type="text"
                        value={drugHolder}
                        onChange={(e) => setDrugHolder(e.target.value)}
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>
                  </div>

                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={drugLoading}
                      className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                    >
                      <Search className="h-4 w-4" />
                      <span>{drugLoading ? "Consultando..." : "Consultar medicamentos"}</span>
                    </button>
                  </div>
                </form>

                {drugError && (
                  <div
                    role="alert"
                    className="rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
                  >
                    {drugError}
                  </div>
                )}

                {drugSearched && !drugLoading && !drugError && drugGroupedResponse && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-on-surface-variant">
                      <span className="font-medium">
                        {drugGroupedResponse.distinct_registrations_count}{" "}
                        {drugGroupedResponse.distinct_registrations_count === 1
                          ? "registro sanitário distinto"
                          : "registros sanitários distintos"}{" "}
                        (agrupados a partir de {drugGroupedResponse.raw_rows_count}{" "}
                        {drugGroupedResponse.raw_rows_count === 1 ? "linha" : "linhas"} na base oficial)
                      </span>
                      {drugGroupedResponse.truncated_by_limit && (
                        <button
                          type="button"
                          onClick={() => runDrugGroupedSearch(50)}
                          className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[12px] font-medium text-primary hover:bg-surface-low"
                        >
                          Exibir até 50 registros distintos
                        </button>
                      )}
                    </div>

                    {drugGroupedResponse.data.map((drug: DrugGroupedAttributes) => {
                      const isExpanded = Boolean(drugExpandedRegs[drug.registration_number]);
                      const anvisaUrl = `https://consultas.anvisa.gov.br/#/medicamentos/q/?numeroRegistro=${drug.registration_number}`;
                      return (
                        <article
                          key={drug.registration_number}
                          data-testid={`drug-grouped-card-${drug.registration_number}`}
                          className="overflow-hidden rounded-xl border border-outline-variant/60 bg-surface-lowest p-4"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="min-w-0 flex-1 space-y-1.5">
                              <div className="flex flex-wrap items-center gap-2">
                                <h2 className="text-[15px] font-semibold text-on-surface">
                                  {drug.product_name}
                                </h2>
                                {drug.occurrence_count > 1 && (
                                  <span className="rounded bg-surface-low px-2 py-0.5 text-[11px] font-medium text-on-surface-variant">
                                    {drug.occurrence_count} linhas agrupadas na base
                                  </span>
                                )}
                                <span
                                  className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                                    drug.has_status_divergence
                                      ? "bg-amber-100 text-amber-900"
                                      : drug.registration_status_label.toLowerCase().includes("ativo") &&
                                          !drug.registration_status_label.toLowerCase().includes("inativo")
                                        ? "bg-tertiary-fixed text-tertiary"
                                        : "bg-surface-low text-on-surface-variant"
                                  }`}
                                >
                                  Situação: {drug.registration_status_label}
                                </span>
                              </div>

                              <div className="flex flex-wrap gap-x-3 gap-y-1 text-[13px] text-on-surface-variant">
                                <span>
                                  Reg. Anvisa:{" "}
                                  <strong className="font-mono-tabular text-on-surface">
                                    {drug.registration_number}
                                  </strong>
                                </span>
                                <span>•</span>
                                <span>Detentor: {drug.registration_holder}</span>
                              </div>

                              <div className="flex flex-wrap gap-x-3 gap-y-1 text-[12px] text-on-surface-variant">
                                <span>
                                  Princípio ativo:{" "}
                                  {drug.active_ingredient || "Não informado na base oficial"}
                                </span>
                                <span>•</span>
                                <span>Categoria: {drug.regulatory_category}</span>
                              </div>
                            </div>

                            <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                              <a
                                href={anvisaUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                title="Abrir consulta no portal da Anvisa (nova aba)"
                                className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-secondary hover:bg-surface-low hover:text-primary"
                              >
                                <span>Consultar na Anvisa</span>
                                <ExternalLink className="h-3.5 w-3.5" />
                              </a>

                              <button
                                type="button"
                                onClick={() => copyNumber(drug.registration_number)}
                                aria-label={`Copiar número ${drug.registration_number}`}
                                className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 bg-surface-lowest px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
                              >
                                {copiedReg === drug.registration_number ? (
                                  <Check className="h-3.5 w-3.5 text-tertiary" />
                                ) : (
                                  <Copy className="h-3.5 w-3.5" />
                                )}
                                <span>
                                  {copiedReg === drug.registration_number ? "Copiado" : "Copiar registro"}
                                </span>
                              </button>

                              <button
                                type="button"
                                aria-expanded={isExpanded}
                                onClick={() =>
                                  setDrugExpandedRegs((prev) => ({
                                    ...prev,
                                    [drug.registration_number]: !isExpanded,
                                  }))
                                }
                                className="inline-flex items-center gap-1 rounded-lg border border-outline-variant/60 px-2.5 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
                              >
                                <span>{isExpanded ? "Ocultar detalhes" : "Ver detalhes"}</span>
                                {isExpanded ? (
                                  <ChevronUp className="h-4 w-4" />
                                ) : (
                                  <ChevronDown className="h-4 w-4" />
                                )}
                              </button>
                            </div>
                          </div>

                          {drug.has_data_divergence && !isExpanded && (
                            <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-amber-300/80 bg-amber-50 px-2.5 py-1.5 text-[12px] text-amber-950">
                              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" />
                              <span>{drug.data_divergences[0]}</span>
                            </div>
                          )}

                          {isExpanded && (
                            <div className="mt-3 space-y-2.5 border-t border-outline-variant/60 pt-3 text-[12px] text-on-surface-variant">
                              {drug.has_data_divergence && (
                                <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-amber-950">
                                  <span className="font-semibold">
                                    Divergências preservadas entre linhas originais:
                                  </span>
                                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                                    {drug.data_divergences.map((div, idx) => (
                                      <li key={`${div}-${idx}`}>{div}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                              {drug.product_names.length > 1 && (
                                <div>Nomes na base: {drug.product_names.join(" | ")}</div>
                              )}
                              {drug.registration_holders.length > 1 && (
                                <div>Detentores na base: {drug.registration_holders.join(" | ")}</div>
                              )}
                              {drug.expiration_dates.length > 0 && (
                                <div className="font-mono-tabular">
                                  Vencimento(s) registrado(s): {drug.expiration_dates.join(", ")}
                                </div>
                              )}
                              <div className="flex flex-wrap items-center gap-3 pt-1">
                                <a
                                  href={anvisaUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1 font-medium text-secondary hover:underline"
                                >
                                  <span>Consultar na Anvisa</span>
                                  <ExternalLink className="h-3.5 w-3.5" />
                                </a>
                              </div>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}
              </>
            ) : (
              <>
                <form
                  onSubmit={handleSpecializedDrugSubmit}
                  className="space-y-4 rounded-xl border border-outline-variant/40 bg-surface-lowest p-5"
                >
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="block sm:col-span-2">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Descrição técnica do medicamento *
                      </span>
                      <input
                        type="text"
                        value={specDesc}
                        onChange={(e) => setSpecDesc(e.target.value)}
                        placeholder="Ex.: DIPIRONA 500 MG/ML SOL INJ AMPOLA 2 ML"
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>

                    <label className="block sm:col-span-2">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Marca ou laboratório (opcional)
                      </span>
                      <input
                        type="text"
                        value={specBrand}
                        onChange={(e) => setSpecBrand(e.target.value)}
                        placeholder="Ex.: EMS, MEDLEY, TEUTO"
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => setShowSpecComplementary((prev) => !prev)}
                      className="inline-flex items-center gap-1 text-[12px] font-medium text-secondary hover:text-primary"
                    >
                      <span>
                        {showSpecComplementary
                          ? "Ocultar campos complementares"
                          : "Campos complementares opcionais"}
                      </span>
                      {showSpecComplementary ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                    </button>

                    <button
                      type="submit"
                      disabled={specLoading}
                      className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
                    >
                      <Search className="h-4 w-4" />
                      <span>
                        {specLoading
                          ? "Pesquisando..."
                          : "Executar pesquisa especializada"}
                      </span>
                    </button>
                  </div>

                  {showSpecComplementary && (
                    <label className="block border-t border-outline-variant/60 pt-3">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Informações complementares (opcional)
                      </span>
                      <input
                        type="text"
                        value={specInfo}
                        onChange={(e) => setSpecInfo(e.target.value)}
                        placeholder="Forma, concentração ou via adicional"
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] focus:border-primary focus:outline-none"
                      />
                    </label>
                  )}
                </form>

                {specError && (
                  <div
                    role="alert"
                    className="rounded-xl border border-error/30 bg-error-container/60 p-4 text-[13px] text-on-error-container"
                  >
                    {specError}
                  </div>
                )}

                {specResponse && !specLoading && !specError && (
                  <div className="space-y-3">
                    {specResponse.warnings.length > 0 && (
                      <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-[12px] text-amber-950">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                        <span>{specResponse.warnings.join(" • ")}</span>
                      </div>
                    )}

                    <div className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-3.5 text-[12px] text-on-surface-variant">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-on-surface">
                          Exibindo {specResponse.count} de{" "}
                          {specResponse.total_candidates_evaluated}{" "}
                          {specResponse.total_candidates_evaluated === 1
                            ? "registro compatível avaliado"
                            : "registros avaliados"}
                        </span>
                        <span className="rounded bg-surface-low px-2 py-0.5 text-[11px]">
                          {specResponse.presentations_table_available
                            ? "Base CMED disponível (comparação por apresentação quando houver vínculo)"
                            : "Base complementar CMED indisponível neste ambiente"}
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                        <span>
                          Substâncias:{" "}
                          {specResponse.query_extracted.active_ingredients.join(", ") ||
                            "Nenhuma exata"}
                        </span>
                        {specResponse.query_extracted.concentrations.length > 0 && (
                          <span>
                            Concentrações:{" "}
                            {specResponse.query_extracted.concentrations.join(", ")}
                          </span>
                        )}
                        {specResponse.query_extracted.pharmaceutical_form && (
                          <span>
                            Forma: {specResponse.query_extracted.pharmaceutical_form}
                          </span>
                        )}
                      </div>
                    </div>

                    <GroupedDrugCandidatesList
                      candidates={specResponse.candidates}
                      brandOrLab={specResponse.brand_or_lab}
                      renderCandidate={(cand) => (
                        <DrugCandidateCard
                          key={`${cand.registration_number}-${cand.product_name}`}
                          mode="lookup"
                          item={cand}
                        />
                      )}
                      footerAction={
                        specResponse.count < specResponse.total_candidates_evaluated &&
                        specLimit < 100 ? (
                          <div className="flex justify-center pt-2">
                            <button
                              type="button"
                              disabled={specLoading}
                              onClick={() => runSpecializedSearch(Math.min(100, specLimit + 20))}
                              className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-primary hover:bg-surface-low disabled:opacity-50"
                            >
                              Exibir mais candidatos ({Math.min(100, specLimit + 20)} de{" "}
                              {specResponse.total_candidates_evaluated})
                            </button>
                          </div>
                        ) : undefined
                      }
                    />
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
