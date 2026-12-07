import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, AlertTriangle, Building2, Search, X } from "lucide-react";
import {
  createContextualCommercialAssociation,
  getCommercialStatus,
  listCommercialIdentities,
  previewCommercialResolution,
} from "../api/commercialKnowledge";
import type {
  Candidate,
  CommercialIdentityListItem,
  CommercialPreviewResponse,
  ConferenceItem,
  ContextualCreateResponse,
} from "../api/types";
import { VERIFICATION_LABELS } from "../utils/commercial";
import { formatCnpj } from "../utils/sanitary";

interface ContextualCommercialModalProps {
  open: boolean;
  conferenceId: string;
  item: ConferenceItem;
  candidates: Candidate[];
  onClose: () => void;
  onSaved: (res: ContextualCreateResponse) => void;
}

export function ContextualCommercialModal({
  open,
  conferenceId,
  item,
  candidates,
  onClose,
  onSaved,
}: ContextualCommercialModalProps) {
  const [tablesAvailable, setTablesAvailable] = useState<boolean | null>(null);
  const [associationKind, setAssociationKind] = useState<"BRAND" | "ALIAS">("BRAND");
  const [term, setTerm] = useState("");
  const [aliasKind, setAliasKind] = useState("QUOTATION_NAME");
  const [evidenceType, setEvidenceType] = useState("CONFERENCE_CURATION");
  const [evidence, setEvidence] = useState("");

  const [identityMode, setIdentityMode] = useState<"existing" | "new">("existing");
  const [identityQuery, setIdentityQuery] = useState("");
  const [identityResults, setIdentityResults] = useState<CommercialIdentityListItem[]>([]);
  const [searchingIdentities, setSearchingIdentities] = useState(false);
  const [selectedIdentityId, setSelectedIdentityId] = useState("");

  const [newRefName, setNewRefName] = useState("");
  const [newCnpj, setNewCnpj] = useState("");
  const [newCountry, setNewCountry] = useState("BRASIL");

  const [preview, setPreview] = useState<CommercialPreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isDivergenceBlocked = item.brand_divergence_status === "UNRESOLVED";

  useEffect(() => {
    if (!open) return;
    setErrorMessage(null);
    setPreview(null);
    setAssociationKind("BRAND");
    setTerm(item.offered_brand || item.extra_manufacturer || "");
    setAliasKind("QUOTATION_NAME");
    setEvidenceType("CONFERENCE_CURATION");
    setEvidence(`Item ${item.item_number} da conferência`);
    setIdentityMode("existing");
    setIdentityQuery("");
    setIdentityResults([]);
    setSelectedIdentityId("");
    setNewRefName("");
    setNewCnpj("");
    setNewCountry("BRASIL");

    getCommercialStatus()
      .then((st) => setTablesAvailable(st.tables_available))
      .catch(() => setTablesAvailable(null));
  }, [open, item]);

  if (!open) return null;

  const selectedCandidate =
    candidates.find((c) => c.id === item.selected_candidate_id) || candidates[0] || null;

  const termSuggestions = Array.from(
    new Set(
      [item.offered_brand, item.extra_manufacturer]
        .map((v) => (v || "").trim())
        .filter(Boolean),
    ),
  );

  const entitySuggestions: { label: string; query: string }[] = [];
  if (selectedCandidate?.holder_cnpj) {
    entitySuggestions.push({
      label: `Sugestão detentor: ${selectedCandidate.holder_name}`,
      query: selectedCandidate.holder_cnpj,
    });
  } else if (selectedCandidate?.holder_name) {
    entitySuggestions.push({
      label: `Sugestão detentor: ${selectedCandidate.holder_name}`,
      query: selectedCandidate.holder_name,
    });
  }
  if (selectedCandidate?.manufacturers?.[0]?.manufacturer_name) {
    entitySuggestions.push({
      label: `Sugestão fabricante: ${selectedCandidate.manufacturers[0].manufacturer_name}`,
      query: selectedCandidate.manufacturers[0].manufacturer_name,
    });
  }
  if (item.extra_manufacturer) {
    entitySuggestions.push({
      label: `Fabricante informado: ${item.extra_manufacturer}`,
      query: item.extra_manufacturer,
    });
  }

  async function runIdentitySearch(queryToUse: string) {
    if (!queryToUse.trim()) {
      setIdentityResults([]);
      return;
    }
    setSearchingIdentities(true);
    setErrorMessage(null);
    try {
      const res = await listCommercialIdentities({
        q: queryToUse.trim(),
        page: 1,
        page_size: 10,
      });
      setIdentityResults(res.items);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Erro ao buscar empresas cadastradas.",
      );
    } finally {
      setSearchingIdentities(false);
    }
  }

  async function runPreview() {
    if (!term.trim()) {
      setPreview(null);
      return;
    }
    setLoadingPreview(true);
    try {
      const res = await previewCommercialResolution({ term: term.trim() });
      setPreview(res);
    } catch {
      setPreview(null);
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (isDivergenceBlocked) return;
    setErrorMessage(null);

    if (identityMode === "existing" && !selectedIdentityId) {
      setErrorMessage(
        "Selecione uma empresa existente na lista ou altere para cadastrar nova empresa.",
      );
      return;
    }

    setSaving(true);
    try {
      const res = await createContextualCommercialAssociation({
        conference_id: conferenceId,
        item_id: item.id,
        association_kind: associationKind,
        term: term.trim(),
        identity_id: identityMode === "existing" ? selectedIdentityId : null,
        new_identity:
          identityMode === "new"
            ? {
                reference_name: newRefName.trim(),
                cnpj: newCnpj.trim() || null,
                country: newCountry.trim() || null,
              }
            : null,
        alias_kind: aliasKind,
        evidence_type: evidenceType,
        evidence: evidence.trim(),
      });
      onSaved(res);
    } catch (err) {
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Não foi possível salvar o cadastro comercial.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="contextual-commercial-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4"
    >
      <div className="flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-outline-variant bg-surface-lowest shadow-xl">
        <div className="flex items-center justify-between border-b border-outline-variant/70 px-5 py-4">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" />
            <h2
              id="contextual-commercial-title"
              className="text-[16px] font-semibold text-on-surface"
            >
              Registrar conhecimento comercial (Item {item.item_number})
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar"
            className="rounded-lg p-1 text-on-surface-variant hover:bg-surface-low"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-[13px]">
          {isDivergenceBlocked ? (
            <div
              data-testid="contextual-divergence-blocked"
              className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950"
            >
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div className="space-y-1">
                  <p className="font-semibold">
                    Cadastro contextual bloqueado por divergência de marca
                  </p>
                  <p className="text-[12px]">
                    Este item possui <code>brand_divergence_status = UNRESOLVED</code>.
                    Resolva primeiro a divergência comercial da marca antes de vincular novas associações comerciais a partir dele. A conferência e a pesquisa sanitária seguem liberadas.
                  </p>
                </div>
              </div>
            </div>
          ) : tablesAvailable === false ? (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-[12px] text-amber-950">
              As tabelas de conhecimento comercial ainda não estão disponíveis neste banco de dados.
            </div>
          ) : (
            <form id="contextual-commercial-form" onSubmit={handleSubmit} className="space-y-4">
              <p className="rounded-lg border border-outline-variant/70 bg-surface-low px-3 py-2 text-[11px] text-on-surface-variant">
                Este cadastro complementa apenas a base comercial e não altera a decisão sanitária, os candidatos ou a posição na fila. Não presuma que detentor, fabricante e titular da marca sejam a mesma empresa.
              </p>

              {errorMessage && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-error/30 bg-error-container/70 p-3 text-[12px] text-on-error-container"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{errorMessage}</span>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setAssociationKind("BRAND")}
                  className={`rounded-lg border px-3 py-2 text-[12px] font-semibold ${
                    associationKind === "BRAND"
                      ? "border-primary bg-primary-fixed/60 text-primary"
                      : "border-outline-variant bg-surface-lowest text-on-surface-variant"
                  }`}
                >
                  Marca ↔ Empresa
                </button>
                <button
                  type="button"
                  onClick={() => setAssociationKind("ALIAS")}
                  className={`rounded-lg border px-3 py-2 text-[12px] font-semibold ${
                    associationKind === "ALIAS"
                      ? "border-primary bg-primary-fixed/60 text-primary"
                      : "border-outline-variant bg-surface-lowest text-on-surface-variant"
                  }`}
                >
                  Alias ↔ Empresa
                </button>
              </div>

              <div className="space-y-1.5">
                <label className="block text-[12px] font-medium text-on-surface-variant">
                  {associationKind === "BRAND"
                    ? "Marca comercial *"
                    : "Alias / abreviação *"}
                  <input
                    type="text"
                    required
                    value={term}
                    onChange={(e) => setTerm(e.target.value)}
                    placeholder="Informe o termo a vincular..."
                    className="mt-1 w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                </label>

                {termSuggestions.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="text-on-surface-variant">Sugestões do item:</span>
                    {termSuggestions.map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => setTerm(s)}
                        className="rounded-full border border-outline-variant bg-surface-low px-2.5 py-0.5 text-on-surface hover:border-primary"
                      >
                        {s}
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={runPreview}
                      disabled={loadingPreview || !term.trim()}
                      className="ml-auto rounded border border-outline-variant px-2 py-0.5 font-medium text-primary hover:bg-primary-fixed/40 disabled:opacity-40"
                    >
                      {loadingPreview ? "Verificando..." : "Verificar ambiguidades"}
                    </button>
                  </div>
                )}

                {preview && (
                  <div className="rounded-lg border border-outline-variant bg-surface-low p-2.5 text-[11px]">
                    {preview.candidates.length === 0 ? (
                      <span className="text-on-surface-variant">
                        Nenhuma associação ativa encontrada para &ldquo;{preview.query_term}&rdquo;.
                      </span>
                    ) : (
                      <div className="space-y-1">
                        <p className="font-semibold text-amber-950">
                          {preview.is_ambiguous
                            ? `Atenção: termo já associado a ${preview.candidates.length} empresa(s):`
                            : "Termo já associado a:"}
                        </p>
                        {preview.candidates.map((c) => (
                          <p key={`${c.identity_id}-${c.match_type}`}>
                            • {c.reference_name}{" "}
                            {c.cnpj ? `(${formatCnpj(c.cnpj)})` : "(sem CNPJ)"} —{" "}
                            {VERIFICATION_LABELS[c.verification_status] ||
                              c.verification_status}
                          </p>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="space-y-2 rounded-xl border border-outline-variant/80 bg-surface-low p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-on-surface">
                    Empresa vinculada *
                  </span>
                  <div className="flex gap-1.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setIdentityMode("existing")}
                      className={`rounded px-2.5 py-1 font-medium ${
                        identityMode === "existing"
                          ? "bg-primary text-white"
                          : "bg-surface-lowest text-on-surface-variant"
                      }`}
                    >
                      Buscar existente
                    </button>
                    <button
                      type="button"
                      onClick={() => setIdentityMode("new")}
                      className={`rounded px-2.5 py-1 font-medium ${
                        identityMode === "new"
                          ? "bg-primary text-white"
                          : "bg-surface-lowest text-on-surface-variant"
                      }`}
                    >
                      Cadastrar nova
                    </button>
                  </div>
                </div>

                {identityMode === "existing" ? (
                  <div className="space-y-2">
                    {entitySuggestions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        {entitySuggestions.map((sg) => (
                          <button
                            key={sg.label}
                            type="button"
                            onClick={() => {
                              setIdentityQuery(sg.query);
                              void runIdentitySearch(sg.query);
                            }}
                            className="rounded-full border border-outline-variant bg-surface-lowest px-2.5 py-0.5 text-on-surface hover:border-primary"
                          >
                            {sg.label}
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={identityQuery}
                        onChange={(e) => setIdentityQuery(e.target.value)}
                        placeholder="Buscar empresa por nome, CNPJ ou alias..."
                        className="flex-1 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                      />
                      <button
                        type="button"
                        disabled={searchingIdentities}
                        onClick={() => runIdentitySearch(identityQuery)}
                        className="inline-flex items-center gap-1 rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[12px] font-medium"
                      >
                        <Search className="h-3.5 w-3.5" />
                        <span>{searchingIdentities ? "..." : "Buscar"}</span>
                      </button>
                    </div>

                    {identityResults.length > 0 && (
                      <div className="max-h-40 space-y-1 overflow-y-auto">
                        {identityResults.map((idItem) => (
                          <label
                            key={idItem.id}
                            className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-[12px] ${
                              selectedIdentityId === idItem.id
                                ? "border-primary bg-primary-fixed/40"
                                : "border-outline-variant bg-surface-lowest"
                            }`}
                          >
                            <span className="flex items-center gap-2">
                              <input
                                type="radio"
                                name="contextual_identity_id"
                                checked={selectedIdentityId === idItem.id}
                                onChange={() => setSelectedIdentityId(idItem.id)}
                              />
                              <span>
                                <strong>{idItem.reference_name}</strong>{" "}
                                <span className="font-mono-tabular text-[11px] text-on-surface-variant">
                                  {idItem.cnpj ? formatCnpj(idItem.cnpj) : "Sem CNPJ"}
                                </span>
                              </span>
                            </span>
                            <span className="text-[10px] text-on-surface-variant">
                              {idItem.is_official ? "Oficial" : "Operacional"}
                            </span>
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <input
                      type="text"
                      required
                      value={newRefName}
                      onChange={(e) => setNewRefName(e.target.value)}
                      placeholder="Razão social / nome *"
                      className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px] sm:col-span-2"
                    />
                    <input
                      type="text"
                      value={newCnpj}
                      onChange={(e) => setNewCnpj(e.target.value)}
                      placeholder="CNPJ (opcional)"
                      className="font-mono-tabular rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                    />
                    <input
                      type="text"
                      value={newCountry}
                      onChange={(e) => setNewCountry(e.target.value)}
                      placeholder="País"
                      className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-[12px]"
                    />
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {associationKind === "BRAND" ? (
                  <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                    <span>Natureza da associação *</span>
                    <select
                      value={evidenceType}
                      onChange={(e) => setEvidenceType(e.target.value)}
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-2 text-[12px] text-on-surface"
                    >
                      <option value="CONFERENCE_CURATION">Curadoria em conferência</option>
                      <option value="CATALOG_EVIDENCE">Catálogo / ficha técnica</option>
                      <option value="HOLDER_BRAND">Marca associada ao detentor</option>
                      <option value="MANUFACTURER_BRAND">Marca associada ao fabricante</option>
                      <option value="DOCUMENTAL_EVIDENCE">Evidência documental</option>
                    </select>
                  </label>
                ) : (
                  <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                    <span>Tipo de alias *</span>
                    <select
                      value={aliasKind}
                      onChange={(e) => setAliasKind(e.target.value)}
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-2 text-[12px] text-on-surface"
                    >
                      <option value="QUOTATION_NAME">Nome em cotação</option>
                      <option value="ABBREVIATION">Abreviação</option>
                      <option value="SPELLING_VARIANT">Variante ortográfica</option>
                      <option value="PUNCTUATION_VARIANT">Variante de pontuação</option>
                    </select>
                  </label>
                )}

                <label className="space-y-1 text-[12px] font-medium text-on-surface-variant">
                  <span>Evidência / referência *</span>
                  <input
                    type="text"
                    required
                    value={evidence}
                    onChange={(e) => setEvidence(e.target.value)}
                    placeholder="Ex.: Rótulo, catálogo, proposta..."
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-2 text-[12px] text-on-surface"
                  />
                </label>
              </div>
            </form>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-outline-variant/70 px-5 py-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-outline-variant px-3.5 py-1.5 text-[12px] font-medium text-on-surface-variant hover:bg-surface-low"
          >
            Fechar
          </button>
          {!isDivergenceBlocked && tablesAvailable !== false && (
            <button
              type="submit"
              form="contextual-commercial-form"
              disabled={saving}
              className="rounded-lg bg-primary px-4 py-1.5 text-[12px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
            >
              {saving ? "Confirmando..." : "Confirmar cadastro comercial"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
