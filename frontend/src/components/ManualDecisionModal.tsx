import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Check, ChevronDown, ChevronUp, X } from "lucide-react";
import type {
  ConferenceItem,
  ItemDecisionRequest,
  SanitaryDecisionType,
} from "../api/types";
import { buildExportPreviewText } from "../utils/sanitary";

export interface ManualDecisionPrefill {
  decision_type?: SanitaryDecisionType;
  registration_number?: string;
  holder_name?: string | null;
  notes?: string | null;
}

interface ManualDecisionModalProps {
  open: boolean;
  item: ConferenceItem;
  saving: boolean;
  errorMessage: string | null;
  prefill?: ManualDecisionPrefill | null;
  onClose: () => void;
  onSubmit: (payload: ItemDecisionRequest) => Promise<void>;
}

const FRAMING_OPTIONS: { value: SanitaryDecisionType; label: string }[] = [
  { value: "NUMBER_PROVIDED", label: "Número informado" },
  { value: "REGISTERED", label: "Registro Anvisa" },
  { value: "NOTIFIED", label: "Notificação Anvisa" },
  { value: "EXEMPT", label: "Isento / Dispensado" },
  { value: "NOT_APPLICABLE", label: "Não aplicável" },
  { value: "OTHER", label: "Outra informação" },
];

export function ManualDecisionModal({
  open,
  item,
  saving,
  errorMessage,
  prefill,
  onClose,
  onSubmit,
}: ManualDecisionModalProps) {
  const [decisionType, setDecisionType] = useState<SanitaryDecisionType>("REGISTERED");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [normativeAct, setNormativeAct] = useState("");
  const [exportText, setExportText] = useState("");
  const [exportTextEdited, setExportTextEdited] = useState(false);

  const [showComplementary, setShowComplementary] = useState(false);
  const [justification, setJustification] = useState("");
  const [notes, setNotes] = useState("");
  const [manufacturerName, setManufacturerName] = useState("");
  const [holderName, setHolderName] = useState("");
  const [model, setModel] = useState("");
  const [supportingLink, setSupportingLink] = useState("");
  const [normativeArticle, setNormativeArticle] = useState("");
  const [officialVerified, setOfficialVerified] = useState(false);
  const [confirmInOperationalMemory, setConfirmInOperationalMemory] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const rawType = (item.decision_type as SanitaryDecisionType) || "PENDING";
    const initialType =
      prefill?.decision_type || (rawType === "PENDING" ? "REGISTERED" : rawType);
    const initReg =
      prefill?.registration_number !== undefined
        ? prefill.registration_number
        : item.selected_registration_number || "";
    const initAct = item.normative_act || "";
    const initArticle = item.normative_article || "";
    const initModel = item.selected_model || "";
    const initJust = item.justification || "";
    const initCustom = prefill ? "" : item.custom_export_text || "";

    setDecisionType(initialType);
    setRegistrationNumber(initReg);
    setNormativeAct(initAct);
    setNormativeArticle(initArticle);
    setModel(initModel);
    setJustification(initJust);
    setNotes(prefill?.notes ?? (item.notes || ""));
    setManufacturerName(item.selected_manufacturer_name || "");
    setHolderName(prefill?.holder_name ?? (item.selected_holder_name || ""));
    setSupportingLink(item.supporting_link || "");
    setOfficialVerified(prefill ? false : item.official_verified);
    setConfirmInOperationalMemory(false);
    setShowComplementary(Boolean(prefill?.notes || prefill?.holder_name));
    setLocalError(null);

    if (initCustom.trim()) {
      setExportText(initCustom);
      setExportTextEdited(true);
    } else {
      setExportText(
        buildExportPreviewText({
          decision_type: initialType,
          registration_number: initReg,
          model: initModel,
          normative_act: initAct,
          normative_article: initArticle,
          justification: initJust,
          manual_unverified: false,
          is_quoted: item.is_quoted,
        }),
      );
      setExportTextEdited(false);
    }
  }, [open, item, prefill]);

  const isRegOrNotif =
    decisionType === "REGISTERED" ||
    decisionType === "NOTIFIED" ||
    decisionType === "NUMBER_PROVIDED";
  const showNormativeField =
    decisionType === "EXEMPT" ||
    decisionType === "NOT_APPLICABLE" ||
    decisionType === "OTHER";

  useEffect(() => {
    if (!open || exportTextEdited) return;
    setExportText(
      buildExportPreviewText({
        decision_type: decisionType,
        registration_number: registrationNumber,
        model,
        normative_act: normativeAct,
        normative_article: normativeArticle,
        justification,
        manual_unverified: false,
        is_quoted: item.is_quoted,
      }),
    );
  }, [
    open,
    exportTextEdited,
    decisionType,
    registrationNumber,
    model,
    normativeAct,
    normativeArticle,
    justification,
    item.is_quoted,
  ]);

  if (!open) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    setLocalError(null);

    if (isRegOrNotif && !registrationNumber.replace(/\D/g, "")) {
      setLocalError(
        "Informe o número de registro ou notificação para este enquadramento.",
      );
      return;
    }

    if (decisionType === "OTHER" && !exportText.trim() && !justification.trim()) {
      setLocalError("Informe o texto destinado ao relatório para outra informação.");
      return;
    }

    const defaultGenerated = buildExportPreviewText({
      decision_type: decisionType,
      registration_number: registrationNumber,
      model,
      normative_act: normativeAct,
      normative_article: normativeArticle,
      justification,
      manual_unverified: false,
      is_quoted: item.is_quoted,
    });

    const trimmedExport = exportText.trim();
    const customPayloadText =
      decisionType === "OTHER"
        ? trimmedExport || justification.trim() || null
        : trimmedExport && trimmedExport !== defaultGenerated
          ? trimmedExport
          : null;

    await onSubmit({
      decision_type: decisionType,
      candidate_id:
        isRegOrNotif &&
        registrationNumber.trim() === (item.selected_registration_number || "")
          ? item.selected_candidate_id
          : null,
      registration_number: isRegOrNotif ? registrationNumber.trim() : null,
      model: model.trim() || null,
      manufacturer_name: manufacturerName.trim() || null,
      holder_name: holderName.trim() || null,
      normative_act: showNormativeField ? normativeAct.trim() || null : null,
      normative_article: showNormativeField ? normativeArticle.trim() || null : null,
      justification: showNormativeField ? justification.trim() || null : null,
      supporting_link: showNormativeField ? supportingLink.trim() || null : null,
      notes: notes.trim() || null,
      custom_export_text: customPayloadText,
      official_verified: officialVerified,
      confirm_in_operational_memory:
        isRegOrNotif && item.brand_divergence_status !== "UNRESOLVED"
          ? confirmInOperationalMemory
          : false,
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="manual-modal-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-outline-variant bg-surface-lowest shadow-xl">
        <div className="flex items-center justify-between border-b border-outline-variant px-6 py-4">
          <div className="min-w-0 pr-4">
            <h2 id="manual-modal-title" className="text-base font-semibold text-on-surface">
              Definir manualmente — Item {item.item_number}
            </h2>
            <p className="mt-0.5 line-clamp-1 text-[13px] text-on-surface-variant">
              {item.description}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar definição manual"
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
            {(localError || errorMessage) && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-error/30 bg-error-container/60 px-3.5 py-2.5 text-[13px] text-on-error-container"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{localError || errorMessage}</span>
              </div>
            )}

            <div>
              <span className="mb-2 block text-[12px] font-semibold tracking-wider text-outline uppercase">
                Tipo de enquadramento
              </span>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {FRAMING_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => {
                      setDecisionType(opt.value);
                      setLocalError(null);
                    }}
                    className={`rounded-lg border px-3 py-2 text-left text-[13px] font-medium transition-colors ${
                      decisionType === opt.value
                        ? "border-primary bg-primary text-white"
                        : "border-outline-variant bg-surface-low text-on-surface hover:bg-surface-container"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {isRegOrNotif && (
              <label className="block">
                <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                  Número de regularização *
                </span>
                <input
                  type="text"
                  value={registrationNumber}
                  onChange={(e) => setRegistrationNumber(e.target.value)}
                  placeholder="Ex.: 10330660112"
                  className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>
            )}

            {showNormativeField && (
              <label className="block">
                <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                  RDC ou referência normativa (opcional)
                </span>
                <input
                  type="text"
                  value={normativeAct}
                  onChange={(e) => setNormativeAct(e.target.value)}
                  placeholder="Ex.: RDC 751/2022"
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>
            )}

            <div>
              <div className="mb-1 flex items-center justify-between gap-2">
                <label
                  htmlFor="manual-export-text"
                  className="text-[12px] font-semibold text-on-surface-variant"
                >
                  Texto que será exportado {decisionType === "OTHER" ? "*" : ""}
                </label>
                {exportTextEdited && (
                  <button
                    type="button"
                    onClick={() => setExportTextEdited(false)}
                    className="text-[11px] font-medium text-primary hover:underline"
                  >
                    Restaurar automático
                  </button>
                )}
              </div>
              <textarea
                id="manual-export-text"
                rows={2}
                value={exportText}
                onChange={(e) => {
                  setExportText(e.target.value);
                  setExportTextEdited(true);
                }}
                placeholder={
                  decisionType === "OTHER"
                    ? "Informe o texto sanitário para a proposta"
                    : "Gerado automaticamente; edite livremente se desejar"
                }
                className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
            </div>

            <div className="rounded-lg border border-outline-variant bg-surface-low/60">
              <button
                type="button"
                aria-expanded={showComplementary}
                onClick={() => setShowComplementary((prev) => !prev)}
                className="flex w-full items-center justify-between px-4 py-2.5 text-left text-[13px] font-medium text-on-surface-variant hover:text-on-surface"
              >
                <span>Informações complementares (opcional)</span>
                {showComplementary ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </button>

              {showComplementary && (
                <div className="space-y-3 border-t border-outline-variant px-4 py-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="block">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Modelo ou referência
                      </span>
                      <input
                        type="text"
                        value={model}
                        onChange={(e) => setModel(e.target.value)}
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                      />
                    </label>

                    {showNormativeField && (
                      <label className="block">
                        <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                          Artigo, inciso ou anexo
                        </span>
                        <input
                          type="text"
                          value={normativeArticle}
                          onChange={(e) => setNormativeArticle(e.target.value)}
                          className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                        />
                      </label>
                    )}

                    <label className="block">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Fabricante
                      </span>
                      <input
                        type="text"
                        value={manufacturerName}
                        onChange={(e) => setManufacturerName(e.target.value)}
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                      />
                    </label>

                    <label className="block">
                      <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                        Detentor
                      </span>
                      <input
                        type="text"
                        value={holderName}
                        onChange={(e) => setHolderName(e.target.value)}
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                      />
                    </label>
                  </div>

                  {showNormativeField && (
                    <>
                      <label className="block">
                        <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                          Justificativa
                        </span>
                        <textarea
                          rows={2}
                          value={justification}
                          onChange={(e) => setJustification(e.target.value)}
                          className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                        />
                      </label>

                      <label className="block">
                        <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                          Fonte comprobatória (URL)
                        </span>
                        <input
                          type="url"
                          value={supportingLink}
                          onChange={(e) => setSupportingLink(e.target.value)}
                          placeholder="https://..."
                          className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                        />
                      </label>
                    </>
                  )}

                  <label className="block">
                    <span className="mb-1 block text-[12px] font-medium text-on-surface-variant">
                      Observações
                    </span>
                    <input
                      type="text"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                    />
                  </label>

                  <label className="flex items-start gap-2.5 rounded-lg border border-outline-variant bg-surface-lowest p-3 text-[13px] text-on-surface">
                    <input
                      type="checkbox"
                      checked={officialVerified}
                      onChange={(e) => setOfficialVerified(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-outline-variant text-primary focus:ring-primary"
                    />
                    <span>Consulta confirmada no portal oficial da Anvisa pelo usuário</span>
                  </label>

                  {isRegOrNotif && (
                    <label className="flex items-start gap-2.5 rounded-lg border border-outline-variant bg-surface-lowest p-3 text-[13px] text-on-surface">
                      <input
                        type="checkbox"
                        disabled={item.brand_divergence_status === "UNRESOLVED"}
                        checked={confirmInOperationalMemory}
                        onChange={(e) =>
                          setConfirmInOperationalMemory(e.target.checked)
                        }
                        className="mt-0.5 h-4 w-4 rounded border-outline-variant text-primary focus:ring-primary disabled:opacity-50"
                      />
                      <span>
                        Confirmar também esta associação na memória operacional
                        {item.brand_divergence_status === "UNRESOLVED"
                          ? " (bloqueado por divergência comercial UNRESOLVED)"
                          : ""}
                      </span>
                    </label>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-outline-variant bg-surface-low px-6 py-3.5">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-container disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-[13px] font-semibold text-white hover:bg-primary-container disabled:opacity-50"
            >
              <Check className="h-4 w-4" />
              <span>{saving ? "Salvando..." : "Salvar decisão"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
