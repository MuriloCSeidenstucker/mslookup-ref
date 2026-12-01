import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Check, X } from "lucide-react";
import type {
  ConferenceItem,
  ItemDecisionRequest,
  SanitaryDecisionType,
} from "../api/types";
import { buildExportPreviewText } from "../utils/sanitary";

interface ManualDecisionModalProps {
  open: boolean;
  item: ConferenceItem;
  saving: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onSubmit: (payload: ItemDecisionRequest) => Promise<void>;
}

const FRAMING_OPTIONS: { value: SanitaryDecisionType; label: string }[] = [
  { value: "REGISTERED", label: "Registro Anvisa" },
  { value: "NOTIFIED", label: "Notificação Anvisa" },
  { value: "EXEMPT", label: "Isenção ou dispensa" },
  { value: "NOT_APPLICABLE", label: "Não aplicável" },
  { value: "OTHER", label: "Outra condição regulatória" },
  { value: "PENDING", label: "Pendente" },
];

export function ManualDecisionModal({
  open,
  item,
  saving,
  errorMessage,
  onClose,
  onSubmit,
}: ManualDecisionModalProps) {
  const [decisionType, setDecisionType] = useState<SanitaryDecisionType>(
    (item.decision_type as SanitaryDecisionType) || "REGISTERED",
  );
  const [registrationNumber, setRegistrationNumber] = useState(
    item.selected_registration_number || "",
  );
  const [model, setModel] = useState(item.selected_model || "");
  const [normativeAct, setNormativeAct] = useState(item.normative_act || "");
  const [normativeArticle, setNormativeArticle] = useState(item.normative_article || "");
  const [justification, setJustification] = useState(item.justification || "");
  const [supportingLink, setSupportingLink] = useState(item.supporting_link || "");
  const [notes, setNotes] = useState(item.notes || "");
  const [customExportText, setCustomExportText] = useState(item.custom_export_text || "");
  const [officialVerified, setOfficialVerified] = useState(item.official_verified);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const initialType = (item.decision_type as SanitaryDecisionType) || "PENDING";
    setDecisionType(initialType === "PENDING" ? "REGISTERED" : initialType);
    setRegistrationNumber(item.selected_registration_number || "");
    setModel(item.selected_model || "");
    setNormativeAct(item.normative_act || "");
    setNormativeArticle(item.normative_article || "");
    setJustification(item.justification || "");
    setSupportingLink(item.supporting_link || "");
    setNotes(item.notes || "");
    setCustomExportText(item.custom_export_text || "");
    setOfficialVerified(item.official_verified);
    setLocalError(null);
  }, [open, item]);

  if (!open) return null;

  const isRegOrNotif = decisionType === "REGISTERED" || decisionType === "NOTIFIED";
  const needsJustification =
    decisionType === "EXEMPT" ||
    decisionType === "NOT_APPLICABLE" ||
    decisionType === "OTHER";

  const previewText = buildExportPreviewText({
    decision_type: decisionType,
    registration_number: registrationNumber,
    model,
    normative_act: normativeAct,
    normative_article: normativeArticle,
    justification,
    custom_export_text: customExportText,
    manual_unverified: isRegOrNotif && item.manual_unverified,
    is_quoted: item.is_quoted,
  });

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLocalError(null);

    if (isRegOrNotif && !registrationNumber.replace(/\D/g, "")) {
      setLocalError(
        "Informe o número de registro ou notificação para este enquadramento.",
      );
      return;
    }
    if (needsJustification && !justification.trim()) {
      setLocalError(
        "A justificativa é obrigatória para isenção, não aplicabilidade ou outra condição.",
      );
      return;
    }

    await onSubmit({
      decision_type: decisionType,
      candidate_id: null,
      registration_number: isRegOrNotif ? registrationNumber.trim() : null,
      model: model.trim() || null,
      normative_act: needsJustification ? normativeAct.trim() || null : null,
      normative_article: decisionType === "EXEMPT" ? normativeArticle.trim() || null : null,
      justification: needsJustification ? justification.trim() : null,
      supporting_link: needsJustification ? supportingLink.trim() || null : null,
      notes: notes.trim() || null,
      custom_export_text: customExportText.trim() || null,
      official_verified: decisionType === "PENDING" ? false : officialVerified,
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="manual-modal-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-outline-variant bg-surface-lowest shadow-xl">
        <div className="flex items-center justify-between border-b border-surface-high px-6 py-4">
          <div>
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
          <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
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
                Enquadramento sanitário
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
                        : "border-outline-variant/70 bg-surface-low/50 text-on-surface hover:bg-surface-low"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {isRegOrNotif && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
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
                  <span className="mt-1 block text-[11px] text-on-surface-variant">
                    Números ausentes na base local são aceitos e sinalizados para conferência.
                  </span>
                </label>

                <label className="block">
                  <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                    Modelo ou referência
                  </span>
                  <input
                    type="text"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="Opcional"
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                </label>
              </div>
            )}

            {needsJustification && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <label className="block">
                    <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                      RDC, IN ou fundamentação normativa
                    </span>
                    <input
                      type="text"
                      value={normativeAct}
                      onChange={(e) => setNormativeAct(e.target.value)}
                      placeholder="Ex.: RDC nº ... (opcional)"
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                    />
                  </label>

                  {decisionType === "EXEMPT" && (
                    <label className="block">
                      <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                        Artigo / inciso / anexo
                      </span>
                      <input
                        type="text"
                        value={normativeArticle}
                        onChange={(e) => setNormativeArticle(e.target.value)}
                        placeholder="Opcional"
                        className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                      />
                    </label>
                  )}
                </div>

                <label className="block">
                  <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                    Justificativa *
                  </span>
                  <textarea
                    rows={3}
                    value={justification}
                    onChange={(e) => setJustification(e.target.value)}
                    placeholder="Descreva objetivamente o fundamento técnico ou regulatório aplicável ao item."
                    className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                  <span className="mt-1 block text-[11px] text-on-surface-variant">
                    Informar uma RDC sem justificativa não é permitido.
                  </span>
                </label>

                <label className="block">
                  <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                    Link comprobatório
                  </span>
                  <input
                    type="url"
                    value={supportingLink}
                    onChange={(e) => setSupportingLink(e.target.value)}
                    placeholder="https://..."
                    className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                  />
                </label>
              </div>
            )}

            {decisionType !== "PENDING" && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <label className="block">
                    <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                      Texto personalizado para exportação
                    </span>
                    <input
                      type="text"
                      value={customExportText}
                      onChange={(e) => setCustomExportText(e.target.value)}
                      placeholder="Opcional (substitui o texto automático)"
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                    />
                  </label>

                  <label className="block">
                    <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                      Observações internas
                    </span>
                    <input
                      type="text"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Opcional"
                      className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                    />
                  </label>
                </div>

                <label className="flex items-start gap-2.5 rounded-lg border border-outline-variant/50 bg-surface-low/50 p-3 text-[13px] text-on-surface">
                  <input
                    type="checkbox"
                    checked={officialVerified}
                    onChange={(e) => setOfficialVerified(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-outline-variant text-primary focus:ring-primary"
                  />
                  <span>
                    Consulta confirmada no portal oficial da Anvisa pelo usuário
                  </span>
                </label>
              </div>
            )}

            {decisionType === "PENDING" && (
              <label className="block">
                <span className="mb-1 block text-[12px] font-semibold text-on-surface-variant">
                  Observações
                </span>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Opcional"
                  className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
                />
              </label>
            )}

            <div className="rounded-lg border border-surface-high bg-surface-low/70 p-3.5">
              <span className="block text-[11px] font-semibold tracking-wider text-outline uppercase">
                Prévia da informação para exportação
              </span>
              <p className="font-mono-tabular mt-1 text-[13px] text-on-surface">
                {previewText}
              </p>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-surface-high bg-surface px-6 py-3.5">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="rounded-lg border border-outline-variant bg-surface-lowest px-4 py-2 text-[13px] font-medium text-on-surface-variant hover:bg-surface-low disabled:opacity-50"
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
