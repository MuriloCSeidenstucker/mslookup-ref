import { useEffect, useState, type FormEvent } from "react";
import { Check, ChevronDown, ChevronUp, Copy, ExternalLink, Search } from "lucide-react";
import { searchDrugs } from "../api/drugs";
import {
  getMedicalDevicesMetadata,
  searchMedicalDevices,
} from "../api/medicalDevices";
import type {
  DrugAttributes,
  MedicalDeviceGroup,
  MedicalDevicesMetadataResponse,
} from "../api/types";
import { AppHeader } from "../components/AppHeader";
import { formatCnpj, formatEvidenceLabel } from "../utils/sanitary";

type TabType = "devices" | "drugs";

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
  const [drugName, setDrugName] = useState("");
  const [drugActive, setDrugActive] = useState("");
  const [drugHolder, setDrugHolder] = useState("");
  const [drugResults, setDrugResults] = useState<DrugAttributes[]>([]);
  const [drugLoading, setDrugLoading] = useState(false);
  const [drugError, setDrugError] = useState<string | null>(null);
  const [drugSearched, setDrugSearched] = useState(false);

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

  async function handleDrugSubmit(e: FormEvent) {
    e.preventDefault();
    if (!drugName.trim()) {
      setDrugError("Informe o nome comercial do medicamento.");
      return;
    }
    setDrugLoading(true);
    setDrugError(null);
    setDrugSearched(true);
    try {
      const res = await searchDrugs({
        product_name: drugName,
        active_ingredient: drugActive || undefined,
        registration_holder: drugHolder || undefined,
      });
      setDrugResults(res.data);
    } catch (err) {
      setDrugResults([]);
      setDrugError(err instanceof Error ? err.message : "Erro ao consultar medicamentos.");
    } finally {
      setDrugLoading(false);
    }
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
            Consulte diretamente as bases locais de dispositivos médicos e medicamentos. A pesquisa em lote de conferências utiliza apenas a base de dispositivos médicos.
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

            {drugSearched && !drugLoading && !drugError && (
              <div className="space-y-3">
                <p className="text-[13px] font-medium text-on-surface-variant">
                  {drugResults.length} {drugResults.length === 1 ? "registro exibido" : "registros exibidos"}
                </p>

                {drugResults.map((drug) => (
                  <article
                    key={`${drug.registration_number}-${drug.product_name}`}
                    className="rounded-xl border border-outline-variant/40 bg-surface-lowest p-4"
                  >
                    <h2 className="text-[15px] font-semibold text-on-surface">
                      {drug.product_name}
                    </h2>
                    <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[13px] text-on-surface-variant">
                      <span>
                        Reg. Anvisa:{" "}
                        <strong className="font-mono-tabular text-on-surface">
                          {drug.registration_number}
                        </strong>
                      </span>
                      <span>•</span>
                      <span>
                        Princípio ativo:{" "}
                        {drug.active_ingredient || "Não informado na base oficial"}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[12px] text-on-surface-variant">
                      <span>Detentor: {drug.registration_holder}</span>
                      <span>•</span>
                      <span>Categoria: {drug.regulatory_category}</span>
                      {drug.expiration_date && (
                        <>
                          <span>•</span>
                          <span className="font-mono-tabular">
                            Vencimento: {drug.expiration_date}
                          </span>
                        </>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
