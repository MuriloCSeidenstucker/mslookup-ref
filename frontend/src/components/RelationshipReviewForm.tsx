import { useState, type FormEvent } from "react";
import { AlertTriangle } from "lucide-react";
import {
  listCommercialIdentities,
  resolveCommercialRelationship,
} from "../api/commercialKnowledge";
import type {
  CommercialIdentityListItem,
  CommercialRelationship,
} from "../api/types";
import {
  EVIDENCE_SCOPE_LABELS,
  MANUAL_RELATIONSHIP_TYPE_OPTIONS,
  RELATIONSHIP_TYPE_LABELS,
  SYMMETRIC_RELATIONSHIP_TYPES,
  VERIFICATION_LABELS,
} from "../utils/commercial";
import { formatCnpj } from "../utils/sanitary";

interface RelationshipReviewFormProps {
  rel: CommercialRelationship;
  onCancel: () => void;
  onSaved: (message: string) => Promise<void> | void;
  onError: (message: string) => void;
}

export function RelationshipReviewForm({
  rel,
  onCancel,
  onSaved,
  onError,
}: RelationshipReviewFormProps) {
  const [targetQuery, setTargetQuery] = useState(
    rel.target_identity_name || rel.unresolved_target_name || "",
  );
  const [targetOptions, setTargetOptions] = useState<CommercialIdentityListItem[]>([]);
  const [targetId, setTargetId] = useState(rel.target_identity_id || "");

  const [relType, setRelType] = useState(rel.relationship_type || "LEGACY_UNTYPED");
  const [relTypeDetail, setRelTypeDetail] = useState(rel.relationship_type_detail || "");
  const [verificationStatus, setVerificationStatus] = useState(
    rel.verification_status || "UNVERIFIED",
  );
  const [validityStatus, setValidityStatus] = useState(rel.validity_status || "UNKNOWN");
  const [evidenceScope, setEvidenceScope] = useState(
    rel.evidence_scope || "UNDETERMINED",
  );
  const [scopeDetail, setScopeDetail] = useState(rel.scope_detail || "");
  const [temporalRef, setTemporalRef] = useState(rel.temporal_reference || "");
  const [isEvent, setIsEvent] = useState(Boolean(rel.is_event));
  const [eventDate, setEventDate] = useState(rel.event_date || "");
  const [validFrom, setValidFrom] = useState(rel.valid_from || "");
  const [validUntil, setValidUntil] = useState(rel.valid_until || "");
  const [endReason, setEndReason] = useState(rel.end_reason || "");
  const [regNumber, setRegNumber] = useState("");
  const [productContext, setProductContext] = useState("");
  const [evidence, setEvidence] = useState("");

  const reciprocal = rel.reciprocal_relationships?.[0] || null;
  const [applyReciprocal, setApplyReciprocal] = useState(false);
  const [reciprocalType, setReciprocalType] = useState(
    reciprocal?.relationship_type || rel.relationship_type || "LEGACY_UNTYPED",
  );
  const [reciprocalDetail, setReciprocalDetail] = useState(
    reciprocal?.relationship_type_detail || "",
  );
  const [saving, setSaving] = useState(false);

  const isDirectional = !SYMMETRIC_RELATIONSHIP_TYPES.has(relType);

  async function searchTargets() {
    if (!targetQuery.trim()) {
      setTargetOptions([]);
      return;
    }
    try {
      const res = await listCommercialIdentities({
        q: targetQuery.trim(),
        page: 1,
        page_size: 8,
      });
      setTargetOptions(res.items.filter((i) => i.id !== rel.source_identity_id));
    } catch {
      setTargetOptions([]);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await resolveCommercialRelationship(rel.id, {
        target_identity_id: targetId || null,
        reclassified_type: relType,
        relationship_type_detail: relType === "OTHER" ? relTypeDetail : null,
        verification_status: verificationStatus,
        validity_status: validityStatus,
        evidence_scope: evidenceScope,
        scope_detail: scopeDetail.trim() || null,
        temporal_reference: temporalRef.trim() || null,
        is_event: isEvent,
        event_date: isEvent ? eventDate.trim() || null : null,
        valid_from: validFrom.trim() || null,
        valid_until: validUntil.trim() || null,
        end_reason: validityStatus === "ENDED" ? endReason.trim() || null : null,
        registration_number: regNumber.trim() || null,
        product_context: productContext.trim() || null,
        evidence: evidence.trim() || null,
        apply_to_reciprocal_id: applyReciprocal && reciprocal ? reciprocal.id : null,
        reciprocal_relationship_type:
          applyReciprocal && reciprocal ? reciprocalType : null,
        reciprocal_relationship_type_detail:
          applyReciprocal && reciprocal && reciprocalType === "OTHER"
            ? reciprocalDetail
            : null,
      });
      await onSaved(
        applyReciprocal && reciprocal
          ? "Revisão salva no vínculo e aplicada ao vínculo inverso."
          : "Revisão do vínculo salva preservando histórico.",
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erro ao salvar revisão.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="mt-3 space-y-3 rounded-xl border border-primary/30 bg-surface-low p-4 text-[12px]"
    >
      <div className="space-y-1.5">
        <p className="font-semibold text-on-surface">
          1. Identificar empresa de destino
        </p>
        <p className="text-[11px] text-on-surface-variant">
          Atual:{" "}
          <strong>
            {rel.target_identity_name ||
              `Não identificada (${rel.unresolved_target_name || "sem nome"})`}
          </strong>
          . Você pode manter sem destino se ainda não houver confirmação.
        </p>
        <div className="flex gap-2">
          <input
            type="text"
            value={targetQuery}
            onChange={(e) => setTargetQuery(e.target.value)}
            placeholder="Buscar empresa de destino por nome ou CNPJ..."
            className="flex-1 rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
          />
          <button
            type="button"
            onClick={searchTargets}
            className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 font-medium hover:bg-surface-container"
          >
            Buscar
          </button>
        </div>
        {targetOptions.length > 0 && (
          <select
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            aria-label="Selecionar empresa de destino"
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5"
          >
            <option value="">Manter sem empresa de destino identificada</option>
            {targetOptions.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.reference_name}{" "}
                {opt.cnpj ? `(${formatCnpj(opt.cnpj)})` : "(sem CNPJ)"}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="grid grid-cols-1 gap-2.5 border-t border-outline-variant/60 pt-3 sm:grid-cols-2">
        <label className="space-y-1 font-medium text-on-surface-variant sm:col-span-2">
          <span>2. Classificar relacionamento</span>
          <select
            value={relType}
            onChange={(e) => {
              const next = e.target.value;
              setRelType(next);
              if (SYMMETRIC_RELATIONSHIP_TYPES.has(next)) {
                setReciprocalType(next);
              }
            }}
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          >
            <option value="LEGACY_UNTYPED">
              Manter legado de natureza indeterminada
            </option>
            {MANUAL_RELATIONSHIP_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>

        {relType === "OTHER" && (
          <label className="space-y-1 font-medium text-on-surface-variant sm:col-span-2">
            <span>Descrição da natureza *</span>
            <input
              type="text"
              required
              value={relTypeDetail}
              onChange={(e) => setRelTypeDetail(e.target.value)}
              placeholder="Descreva a natureza do vínculo..."
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
            />
          </label>
        )}

        {relType === "HOLDER_MANUFACTURER" && (
          <>
            <label className="space-y-1 font-medium text-on-surface-variant">
              <span>Nº registro ANVISA</span>
              <input
                type="text"
                value={regNumber}
                onChange={(e) => setRegNumber(e.target.value)}
                placeholder="Ex.: 80100000099"
                className="font-mono-tabular w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
              />
            </label>
            <label className="space-y-1 font-medium text-on-surface-variant">
              <span>Contexto do produto</span>
              <input
                type="text"
                value={productContext}
                onChange={(e) => setProductContext(e.target.value)}
                placeholder="Produto ou linha específica"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
              />
            </label>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 gap-2.5 border-t border-outline-variant/60 pt-3 sm:grid-cols-2">
        <label className="space-y-1 font-medium text-on-surface-variant">
          <span>3. Estado de verificação</span>
          <select
            value={verificationStatus}
            onChange={(e) => setVerificationStatus(e.target.value)}
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          >
            <option value="UNVERIFIED">Não verificado</option>
            <option value="MANUAL_VERIFIED">Confirmar verificação manual</option>
            <option value="AMBIGUOUS">Marcar como ambíguo</option>
          </select>
        </label>

        <label className="space-y-1 font-medium text-on-surface-variant">
          <span>Vigência</span>
          <select
            value={validityStatus}
            onChange={(e) => setValidityStatus(e.target.value)}
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          >
            <option value="UNKNOWN">Vigência desconhecida</option>
            <option value="ACTIVE">Vigente</option>
            <option value="ENDED">Encerrada historicamente</option>
          </select>
        </label>

        <div className="flex flex-wrap items-center gap-4 sm:col-span-2">
          <label className="inline-flex items-center gap-1.5 text-on-surface">
            <input
              type="checkbox"
              checked={isEvent}
              onChange={(e) => setIsEvent(e.target.checked)}
            />
            <span>Evento ocorrido em data específica (em vez de relação contínua)</span>
          </label>
        </div>

        {isEvent ? (
          <label className="space-y-1 font-medium text-on-surface-variant">
            <span>Data do evento (opcional, não inventar)</span>
            <input
              type="text"
              value={eventDate}
              onChange={(e) => setEventDate(e.target.value)}
              placeholder="Ex.: 2023-10-04 ou 10/2023"
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
            />
          </label>
        ) : (
          <>
            <label className="space-y-1 font-medium text-on-surface-variant">
              <span>Válido desde (opcional)</span>
              <input
                type="text"
                value={validFrom}
                onChange={(e) => setValidFrom(e.target.value)}
                placeholder="Ex.: 2018-07-13"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
              />
            </label>
            <label className="space-y-1 font-medium text-on-surface-variant">
              <span>Válido até (opcional)</span>
              <input
                type="text"
                value={validUntil}
                onChange={(e) => setValidUntil(e.target.value)}
                placeholder="Ex.: 2023-10-04"
                className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
              />
            </label>
          </>
        )}

        <label className="space-y-1 font-medium text-on-surface-variant">
          <span>Referência temporal (opcional)</span>
          <input
            type="text"
            value={temporalRef}
            onChange={(e) => setTemporalRef(e.target.value)}
            placeholder="Ex.: Relatório anual 2018 / Spin-off 2023"
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          />
        </label>

        {validityStatus === "ENDED" && (
          <label className="space-y-1 font-medium text-on-surface-variant sm:col-span-2">
            <span>Motivo ou contexto do encerramento *</span>
            <input
              type="text"
              required
              value={endReason}
              onChange={(e) => setEndReason(e.target.value)}
              placeholder="Ex.: Separação societária concluída em 04/10/2023"
              className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
            />
          </label>
        )}
      </div>

      <div className="grid grid-cols-1 gap-2.5 border-t border-outline-variant/60 pt-3 sm:grid-cols-2">
        <label className="space-y-1 font-medium text-on-surface-variant">
          <span>4. Abrangência da evidência</span>
          <select
            value={evidenceScope}
            onChange={(e) => setEvidenceScope(e.target.value)}
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          >
            {Object.entries(EVIDENCE_SCOPE_LABELS).map(([k, lbl]) => (
              <option key={k} value={k}>
                {lbl}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1 font-medium text-on-surface-variant">
          <span>Detalhe de abrangência (marcas, produtos, registros)</span>
          <input
            type="text"
            value={scopeDetail}
            onChange={(e) => setScopeDetail(e.target.value)}
            placeholder="Ex.: Effient® / Neosaldina / CNPJ específico"
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          />
        </label>

        {evidenceScope === "GLOBAL_GROUP" && (
          <p className="rounded bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-950 sm:col-span-2">
            Nota: evidência global ou de grupo econômico não confirma automaticamente vínculo jurídico direto entre CNPJs brasileiros nem equivalência entre portfólios.
          </p>
        )}
      </div>

      <div className="space-y-1.5 border-t border-outline-variant/60 pt-3">
        <label className="block space-y-1 font-medium text-on-surface-variant">
          <span>
            5. Fonte ou justificativa{" "}
            {rel.evidence ? "(será preservada e complementada)" : "*"}
          </span>
          <textarea
            rows={2}
            value={evidence}
            onChange={(e) => setEvidence(e.target.value)}
            placeholder="Informe documento, comunicado oficial, URL ou justificativa..."
            className="w-full rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface"
          />
        </label>
      </div>

      {reciprocal && (
        <div
          data-testid="reciprocal-relationship-box"
          className="space-y-2 rounded-lg border border-amber-300 bg-amber-50/80 p-3"
        >
          <div className="flex items-start gap-2 text-[11px] text-amber-950">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <div className="space-y-1">
              <p className="font-semibold">
                Vínculo inverso identificado ({rel.target_identity_name} →{" "}
                {rel.source_identity_name})
              </p>
              <p>
                Classificação atual do inverso:{" "}
                <strong>
                  {RELATIONSHIP_TYPE_LABELS[reciprocal.relationship_type] ||
                    reciprocal.relationship_type}
                </strong>{" "}
                •{" "}
                {VERIFICATION_LABELS[reciprocal.verification_status] ||
                  reciprocal.verification_status}
              </p>
              {isDirectional && (
                <p className="font-medium">
                  Atenção: a natureza selecionada possui direção específica. Não presuma simetria automática; escolha explicitamente como o vínculo inverso deve ser classificado.
                </p>
              )}
            </div>
          </div>

          <label className="inline-flex items-center gap-1.5 font-medium text-on-surface">
            <input
              type="checkbox"
              checked={applyReciprocal}
              onChange={(e) => setApplyReciprocal(e.target.checked)}
            />
            <span>Aplicar revisão correspondente ao vínculo inverso (mediante confirmação)</span>
          </label>

          {applyReciprocal && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={reciprocalType}
                onChange={(e) => setReciprocalType(e.target.value)}
                aria-label="Classificação do vínculo inverso"
                className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 text-on-surface sm:col-span-2"
              >
                <option value="LEGACY_UNTYPED">
                  Manter legado de natureza indeterminada
                </option>
                {MANUAL_RELATIONSHIP_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              {reciprocalType === "OTHER" && (
                <input
                  type="text"
                  required
                  value={reciprocalDetail}
                  onChange={(e) => setReciprocalDetail(e.target.value)}
                  placeholder="Descreva a natureza para o vínculo inverso *"
                  className="rounded-lg border border-outline-variant bg-surface-lowest px-2.5 py-1.5 sm:col-span-2"
                />
              )}
            </div>
          )}
        </div>
      )}

      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-outline-variant bg-surface-lowest px-3 py-1.5 font-medium text-on-surface-variant"
        >
          Cancelar
        </button>
        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-primary px-4 py-1.5 font-semibold text-white hover:bg-primary-container disabled:opacity-50"
        >
          {saving ? "Salvando..." : "Salvar revisão"}
        </button>
      </div>
    </form>
  );
}
