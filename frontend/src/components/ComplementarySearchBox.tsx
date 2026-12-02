import { useEffect, useState, type FormEvent } from "react";
import { ChevronDown, ChevronUp, RotateCcw, Search } from "lucide-react";
import type { ResearchItemRequest } from "../api/types";

interface ComplementarySearchBoxProps {
  defaultExpanded?: boolean;
  initialQuery?: string;
  loading: boolean;
  onSearch: (payload: ResearchItemRequest) => Promise<void>;
}

export function ComplementarySearchBox({
  defaultExpanded = false,
  initialQuery = "",
  loading,
  onSearch,
}: ComplementarySearchBoxProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  useEffect(() => {
    if (defaultExpanded) {
      setExpanded(true);
    }
  }, [defaultExpanded]);
  const [q, setQ] = useState(initialQuery);
  const [brand, setBrand] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [holder, setHolder] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [model, setModel] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await onSearch({
      q: q.trim() || null,
      brand: brand.trim() || null,
      registration_number: registrationNumber.trim() || null,
      holder: holder.trim() || null,
      manufacturer: manufacturer.trim() || null,
      model: model.trim() || null,
    });
  }

  return (
    <div className="rounded-xl border border-outline-variant bg-surface-lowest shadow-xs">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-4 py-3 text-left text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-low hover:text-on-surface"
      >
        <span className="inline-flex items-center gap-2">
          <Search className="h-4 w-4 text-primary" />
          <span>Pesquisa complementar na base Anvisa</span>
        </span>
        {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>

      {expanded && (
        <form
          onSubmit={handleSubmit}
          className="space-y-3 border-t border-outline-variant px-4 py-4"
        >
          <p className="text-[12px] text-on-surface-variant">
            Informe termos alternativos, marca, fabricante, modelo ou número de registro. Uma nova pesquisa atualiza os candidatos sem apagar decisões já salvas.
          </p>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Termos do produto
              </span>
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Ex.: seringa descartavel 10ml"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Marca
              </span>
              <input
                type="text"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                placeholder="Ex.: Descarpack"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Número de regularização
              </span>
              <input
                type="text"
                value={registrationNumber}
                onChange={(e) => setRegistrationNumber(e.target.value)}
                placeholder="Somente dígitos"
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
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                Fabricante ou modelo
              </span>
              <input
                type="text"
                value={manufacturer || model}
                onChange={(e) => {
                  setManufacturer(e.target.value);
                  setModel("");
                }}
                placeholder="Nome do fabricante"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <button
              type="button"
              disabled={loading}
              onClick={() => onSearch({})}
              className="inline-flex items-center gap-1.5 rounded-lg border border-outline-variant px-3 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Repetir busca automática</span>
            </button>

            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-secondary px-4 py-1.5 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              <span>{loading ? "Pesquisando..." : "Pesquisar novamente"}</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
