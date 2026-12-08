import { useState, type FormEvent } from "react";
import { ChevronDown, ChevronUp, ExternalLink, RotateCcw, Search } from "lucide-react";
import type { ItemDomain, ResearchItemRequest } from "../api/types";

interface ComplementarySearchBoxProps {
  initialQuery?: string;
  initialBrand?: string;
  itemDomain?: ItemDomain | string | null;
  searchTermsUsed?: string | null;
  loading: boolean;
  onSearch: (payload: ResearchItemRequest) => Promise<void>;
}

export function extractEditableSearchDefaults(
  searchTermsUsed: string | null | undefined,
  description: string,
  offeredBrand: string | null | undefined,
): { query: string; brand: string } {
  let query = "";
  let brand = (offeredBrand || "").trim();
  if (searchTermsUsed) {
    const prodMatch = searchTermsUsed.match(/produto=\[([^\]]*)\]/);
    if (prodMatch?.[1]) {
      query = prodMatch[1]
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
        .join(" ");
    }
    const brandMatch = searchTermsUsed.match(/marca=\[([^\]]*)\]/);
    if (brandMatch?.[1] && !brand) {
      brand = brandMatch[1].trim();
    }
  }
  if (!query) {
    query = description
      .replace(/\(?\s*exclusivo\s+me\s*\)?/gi, " ")
      .replace(/\s+/g, " ")
      .trim()
      .split(" ")
      .slice(0, 5)
      .join(" ");
  }
  return { query, brand };
}

export function ComplementarySearchBox({
  initialQuery = "",
  initialBrand = "",
  itemDomain = null,
  searchTermsUsed = null,
  loading,
  onSearch,
}: ComplementarySearchBoxProps) {
  const isMedication = itemDomain === "MEDICATION";
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [q, setQ] = useState(initialQuery);
  const [brand, setBrand] = useState(initialBrand);
  const [technicalName, setTechnicalName] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [holder, setHolder] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [model, setModel] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await onSearch({
      q: q.trim() || null,
      brand: brand.trim() || null,
      technical_name: technicalName.trim() || null,
      registration_number: registrationNumber.trim() || null,
      holder: holder.trim() || null,
      manufacturer: isMedication ? null : manufacturer.trim() || null,
      model: isMedication ? null : model.trim() || null,
      search_domain: itemDomain || null,
    });
  }

  return (
    <section
      aria-label="Pesquisa complementar na base Anvisa"
      className="rounded-md border border-outline-variant bg-complementary-surface p-4"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="inline-flex items-center gap-2 text-[14px] font-semibold text-on-surface">
            <Search className="h-4 w-4 text-primary" />
            <span>
              {isMedication
                ? "Refinar pesquisa de medicamentos na base Anvisa"
                : "Refinar pesquisa na base Anvisa"}
            </span>
          </h3>
          {searchTermsUsed && (
            <p className="mt-0.5 text-[11px] text-on-surface-variant">
              Última busca: <span className="font-mono-tabular">{searchTermsUsed}</span>
            </p>
          )}
        </div>

        <a
          href={
            isMedication
              ? "https://consultas.anvisa.gov.br/#/medicamentos/"
              : "https://consultas.anvisa.gov.br/#/saude/"
          }
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 rounded border border-outline-variant bg-surface-lowest px-2.5 py-1 text-[12px] font-medium text-secondary hover:text-primary"
        >
          <span>Portal oficial Anvisa</span>
          <ExternalLink className="h-3.5 w-3.5" />
        </a>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
          <label className="block sm:col-span-6">
            <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
              {isMedication ? "Descrição ou nome do medicamento" : "Termos do produto"}
            </span>
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={
                isMedication
                  ? "Ex.: amoxicilina 500 mg capsula"
                  : "Ex.: luva procedimento vinil"
              }
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
            />
          </label>

          <label className="block sm:col-span-4">
            <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
              {isMedication ? "Marca / Laboratório" : "Marca"}
            </span>
            <input
              type="text"
              value={brand}
              onChange={(e) => setBrand(e.target.value)}
              placeholder="Opcional"
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
            />
          </label>

          <div className="flex items-end sm:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-secondary px-3 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              <span>{loading ? "Buscando..." : "Pesquisar"}</span>
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setShowAdvanced((prev) => !prev)}
            className="inline-flex items-center gap-1 text-[12px] font-medium text-secondary hover:text-primary"
          >
            <span>
              {showAdvanced ? "Ocultar campos avançados" : "Campos avançados"}
            </span>
            {showAdvanced ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>

          <button
            type="button"
            disabled={loading}
            onClick={() => onSearch({})}
            className="inline-flex items-center gap-1 rounded-lg border border-outline-variant px-2.5 py-1 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Repetir busca automática</span>
          </button>
        </div>

        {showAdvanced && (
          <div className="grid grid-cols-1 gap-3 border-t border-outline-variant/60 pt-3 sm:grid-cols-2">
            {isMedication && (
              <label className="block sm:col-span-2">
                <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                  Princípio ativo complementar
                </span>
                <input
                  type="text"
                  value={technicalName}
                  onChange={(e) => setTechnicalName(e.target.value)}
                  placeholder="Ex.: DIPIRONA SODICA, MONTELUCASTE"
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>
            )}

            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Número de regularização
              </span>
              <input
                type="text"
                value={registrationNumber}
                onChange={(e) => setRegistrationNumber(e.target.value)}
                placeholder={isMedication ? "9 ou 13 dígitos" : "Somente dígitos"}
                className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Detentor
              </span>
              <input
                type="text"
                value={holder}
                onChange={(e) => setHolder(e.target.value)}
                placeholder="Razão social ou parte do nome"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            {!isMedication && (
              <>
                <label className="block">
                  <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                    Fabricante
                  </span>
                  <input
                    type="text"
                    value={manufacturer}
                    onChange={(e) => setManufacturer(e.target.value)}
                    placeholder="Nome do fabricante"
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                </label>

                <label className="block">
                  <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                    Modelo
                  </span>
                  <input
                    type="text"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="Código ou modelo comercial"
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                </label>
              </>
            )}
          </div>
        )}
      </form>
    </section>
  );
}
