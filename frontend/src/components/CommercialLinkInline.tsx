import { useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Link2,
  Loader2,
} from "lucide-react";
import { getCommercialLinkContext } from "../api/commercialKnowledge";
import type {
  CommercialLinkContextResponse,
  ConsolidatedCommercialRelationship,
} from "../api/types";
import {
  formatCnpj,
  formatDateTimeBr,
  formatSourceReferenceHuman,
  parseCommercialEvidence,
  translateAliasKindPt,
  translateCommercialRelationshipType,
  translateCommercialSource,
  translateEvidenceScopePt,
  translateValidityStatusPt,
  translateVerificationStatusPt,
} from "../utils/sanitary";

interface CommercialLinkInlineProps {
  offeredBrand?: string | null;
  holderName: string;
  holderCnpj?: string | null;
  commercialMatchStatus?: string | null;
  commercialIsAmbiguous?: boolean;
  commercialEvidences?: string[];
}

const VALIDATION_BADGES: Record<string, { label: string; cls: string }> = {
  CONFIRMED_LINK: {
    label: "Vínculo verificado",
    cls: "bg-success-container text-on-success-container",
  },
  OFFICIAL_OR_CURATED_CNPJ: {
    label: "Vínculo verificado",
    cls: "bg-success-container text-on-success-container",
  },
  OFFICIAL_MATCH: {
    label: "Confirmado na base oficial",
    cls: "bg-success-container text-on-success-container",
  },
  MANUAL_VERIFIED: {
    label: "Verificado manualmente",
    cls: "bg-success-container text-on-success-container",
  },
  UNVERIFIED_LINK: {
    label: "Vínculo histórico não verificado",
    cls: "bg-warning-container text-on-warning-container",
  },
  LEGACY_UNVERIFIED_ALIAS_CNPJ: {
    label: "Vínculo histórico não verificado",
    cls: "bg-warning-container text-on-warning-container",
  },
  UNVERIFIED: {
    label: "Pendente de verificação",
    cls: "bg-warning-container text-on-warning-container",
  },
  AMBIGUOUS_IDENTITY: {
    label: "Identidade ambígua",
    cls: "bg-warning-container text-on-warning-container",
  },
  AMBIGUOUS_ALIAS_CNPJ: {
    label: "Identidade ambígua",
    cls: "bg-warning-container text-on-warning-container",
  },
  AMBIGUOUS: {
    label: "Identidade ambígua",
    cls: "bg-warning-container text-on-warning-container",
  },
  TEXT_HYPOTHESIS_ONLY: {
    label: "Hipótese de correspondência",
    cls: "bg-surface-container text-on-surface-variant",
  },
  HOLDER_TOKEN_OVERLAP: {
    label: "Hipótese de correspondência",
    cls: "bg-surface-container text-on-surface-variant",
  },
  NO_LINK: {
    label: "Sem vínculo cadastrado",
    cls: "bg-surface-container text-on-surface-variant",
  },
};

const ELIGIBLE_STATUSES = new Set([
  "OFFICIAL_OR_CURATED_CNPJ",
  "LEGACY_UNVERIFIED_ALIAS_CNPJ",
  "AMBIGUOUS_ALIAS_CNPJ",
  "HOLDER_TOKEN_OVERLAP",
]);

function normalizeNominalText(raw: string): string {
  return raw
    .replace(/^\d{14}\s*-\s*/, "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

export function isDirectNominalBrandMatch(
  offeredBrand: string,
  holderName: string,
): boolean {
  const brandNorm = normalizeNominalText(offeredBrand);
  const holderNorm = normalizeNominalText(holderName);
  if (!brandNorm || !holderNorm || brandNorm.length < 4) {
    return false;
  }
  return ` ${holderNorm} `.includes(` ${brandNorm} `);
}

export function shouldDisplayCommercialLink(params: {
  offeredBrand?: string | null;
  holderName: string;
  commercialMatchStatus?: string | null;
  commercialIsAmbiguous?: boolean;
}): boolean {
  const cleanBrand = (params.offeredBrand || "").trim();
  const status = params.commercialMatchStatus || "";
  if (!cleanBrand || !status || !ELIGIBLE_STATUSES.has(status)) {
    return false;
  }
  if (params.commercialIsAmbiguous || status === "AMBIGUOUS_ALIAS_CNPJ") {
    return true;
  }
  if (status === "HOLDER_TOKEN_OVERLAP") {
    return true;
  }
  if (
    isDirectNominalBrandMatch(cleanBrand, params.holderName) &&
    (status === "LEGACY_UNVERIFIED_ALIAS_CNPJ" ||
      status === "OFFICIAL_OR_CURATED_CNPJ")
  ) {
    return false;
  }
  return true;
}

function shortHolderName(raw: string): string {
  const withoutCnpj = raw.replace(/^\d{14}\s*-\s*/, "").trim();
  return withoutCnpj.length > 44 ? `${withoutCnpj.slice(0, 42)}…` : withoutCnpj;
}

function formatValidityText(rel: ConsolidatedCommercialRelationship): string {
  const base = translateValidityStatusPt(rel.validity_status);
  const parts: string[] = [];
  if (rel.valid_from) parts.push(`desde ${rel.valid_from}`);
  if (rel.valid_until) parts.push(`até ${rel.valid_until}`);
  if (rel.event_date && parts.length === 0) parts.push(`evento em ${rel.event_date}`);
  if (parts.length === 0) return base;
  return `${base} (${parts.join(", ")})`;
}

function buildSummaryMessage(params: {
  context: CommercialLinkContextResponse;
  cleanBrand: string;
  holderLabel: string;
  commercialMatchStatus?: string | null;
}): string {
  const { context, cleanBrand, holderLabel, commercialMatchStatus } = params;
  const cls = context.match_classification;
  if (cls === "AMBIGUOUS_IDENTITY" || context.term_is_ambiguous) {
    const count = context.term_identity_count || context.term_resolved_identities?.length || 2;
    return `O termo "${cleanBrand}" está associado a ${count} empresas distintas cadastradas. Confirme qual detentor corresponde ao produto ofertado antes de decidir.`;
  }
  if (cls === "CONFIRMED_LINK") {
    const consolidated = context.consolidated_relationships || [];
    if (consolidated.length > 0) {
      const origin = consolidated[0].source_identity_name;
      const target = consolidated[0].target_identity_name;
      return `Há vínculo comercial verificado entre ${origin} e ${target}, explicando a relação entre a marca "${cleanBrand}" e o detentor ${holderLabel}.`;
    }
    return `Há vínculo comercial verificado entre a marca "${cleanBrand}" e o detentor ${holderLabel}.`;
  }
  if (cls === "UNVERIFIED_LINK") {
    return `Existe um registro histórico associando "${cleanBrand}" a ${holderLabel}, mas esse vínculo ainda não foi verificado manualmente.`;
  }
  if (commercialMatchStatus === "HOLDER_TOKEN_OVERLAP" || cls === "TEXT_HYPOTHESIS_ONLY") {
    return `Apenas uma semelhança parcial no nome foi observada durante a pesquisa. Isso não comprova vínculo comercial entre "${cleanBrand}" e ${holderLabel}.`;
  }
  return `Não há vínculo comercial direto cadastrado entre "${cleanBrand}" e ${holderLabel}.`;
}

function getLinkKindLabel(linkKind: string, detailKind?: string | null): string {
  if (linkKind === "ALIAS") {
    return detailKind ? translateAliasKindPt(detailKind) : "Apelido ou sigla comercial";
  }
  if (linkKind === "BRAND") {
    return "Marca vinculada";
  }
  return "Nome empresarial cadastrado";
}

function renderEvidenceBlock(
  evidences: Array<{ text: string; urls: string[] }>,
  humanRef?: string | null,
) {
  const nonEmptyTexts = Array.from(
    new Set(evidences.map((e) => e.text).filter(Boolean)),
  );
  const allUrls = Array.from(
    new Set(evidences.flatMap((e) => e.urls)),
  );

  if (!humanRef && nonEmptyTexts.length === 0 && allUrls.length === 0) {
    return (
      <span className="text-on-surface-variant">
        Nenhum documento ou link comprobatório registrado.
      </span>
    );
  }

  return (
    <div className="space-y-1">
      {humanRef && <p className="text-on-surface">{humanRef}</p>}
      {nonEmptyTexts.map((txt, idx) => (
        <p key={idx} className="text-on-surface break-words">
          {txt}
        </p>
      ))}
      {allUrls.length > 0 && (
        <ul className="flex flex-wrap gap-2 pt-0.5">
          {allUrls.map((url) => (
            <li key={url}>
              <a
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
              >
                <ExternalLink className="h-3 w-3 shrink-0" />
                <span className="truncate max-w-[280px]">{url}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function CommercialLinkInline({
  offeredBrand,
  holderName,
  holderCnpj,
  commercialMatchStatus,
  commercialIsAmbiguous = false,
}: CommercialLinkInlineProps) {
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [context, setContext] = useState<CommercialLinkContextResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const cleanBrand = (offeredBrand || "").trim();
  const holderClean = holderName.replace(/^\d{14}\s*-\s*/, "").trim();
  const holderShort = shortHolderName(holderName);

  if (
    !shouldDisplayCommercialLink({
      offeredBrand: cleanBrand,
      holderName,
      commercialMatchStatus,
      commercialIsAmbiguous,
    })
  ) {
    return null;
  }

  const badgeKey =
    context?.match_classification && VALIDATION_BADGES[context.match_classification]
      ? context.match_classification
      : commercialMatchStatus || "";

  const badge = VALIDATION_BADGES[badgeKey] || {
    label: "Referência comercial",
    cls: "bg-surface-container text-on-surface-variant",
  };

  async function handleToggle() {
    const next = !expanded;
    setExpanded(next);
    if (next && !context && !loading) {
      setLoading(true);
      setLoadError(null);
      try {
        const res = await getCommercialLinkContext({
          term: cleanBrand,
          holder_cnpj: holderCnpj || undefined,
          holder_name: holderClean || undefined,
        });
        setContext(res);
      } catch (err) {
        setLoadError(
          err instanceof Error
            ? err.message
            : "Não foi possível consultar os detalhes do vínculo comercial.",
        );
      } finally {
        setLoading(false);
      }
    }
  }

  const consolidatedRels = context?.consolidated_relationships || [];
  const hasLinks = Boolean(context && context.links.length > 0);
  const hasConsolidated = consolidatedRels.length > 0;
  const resolvedIdentities = context?.term_resolved_identities || [];

  return (
    <div
      data-testid="commercial-link-inline"
      className="rounded border border-outline-variant/80 bg-complementary-surface px-3 py-1.5 text-[11.5px]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5 text-on-surface-variant">
          <Link2 className="h-3.5 w-3.5 shrink-0 text-outline" />
          <span className="font-semibold text-on-surface">
            {cleanBrand} — {holderShort}
          </span>
          <span className={`rounded-sm px-1.5 py-0.5 text-[10.5px] font-semibold ${badge.cls}`}>
            {badge.label}
          </span>
        </div>

        <button
          type="button"
          aria-expanded={expanded}
          onClick={handleToggle}
          className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary hover:underline"
        >
          <span>{expanded ? "Ocultar detalhes" : "Detalhes do vínculo"}</span>
          {expanded ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {expanded && (
        <div
          data-testid="commercial-link-details"
          className="mt-2 space-y-2.5 border-t border-outline-variant/60 pt-2.5 text-[12px] text-on-surface-variant"
        >
          {loading && (
            <div className="flex items-center gap-1.5">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
              <span>Consultando base de conhecimento comercial...</span>
            </div>
          )}

          {loadError && <p className="text-error">{loadError}</p>}

          {context && (
            <div className="space-y-2.5">
              <p className="text-on-surface leading-relaxed">
                {buildSummaryMessage({
                  context,
                  cleanBrand,
                  holderLabel: holderShort,
                  commercialMatchStatus,
                })}
              </p>

              {context.term_is_ambiguous && resolvedIdentities.length > 1 && (
                <div className="rounded border border-warning/40 bg-warning-container/45 px-3 py-2 space-y-1">
                  <p className="text-[11px] font-semibold text-on-warning-container">
                    Empresas associadas ao termo "{cleanBrand}":
                  </p>
                  <ul className="list-disc space-y-0.5 pl-4 text-[11.5px] text-on-surface">
                    {resolvedIdentities.map((id) => (
                      <li key={id.id}>
                        <span className="font-medium">{id.reference_name}</span>
                        {id.cnpj ? ` — CNPJ ${formatCnpj(id.cnpj)}` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {hasConsolidated && (
                <div className="space-y-2">
                  {consolidatedRels.map((rel, idx) => {
                    const stBadge = VALIDATION_BADGES[rel.verification_status] || {
                      label: translateVerificationStatusPt(rel.verification_status),
                      cls: "bg-surface-container text-on-surface-variant",
                    };
                    const parsedEvidences = rel.evidences.map((ev) =>
                      parseCommercialEvidence(ev),
                    );
                    const arrow = rel.is_bidirectional ? "↔" : "→";

                    return (
                      <div
                        key={`${rel.source_identity_name}-${rel.target_identity_name}-${idx}`}
                        className="rounded border border-outline-variant/60 bg-surface-lowest p-3 space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface break-words">
                            {rel.source_identity_name} {arrow} {rel.target_identity_name}
                          </span>
                          <span className={`rounded-sm px-1.5 py-0.5 text-[10.5px] font-semibold ${stBadge.cls}`}>
                            {translateVerificationStatusPt(rel.verification_status)}
                          </span>
                        </div>

                        <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-[11.5px] sm:grid-cols-2">
                          <div>
                            <dt className="font-semibold text-on-surface">Natureza</dt>
                            <dd>
                              {translateCommercialRelationshipType(
                                rel.relationship_type,
                                rel.relationship_type_detail,
                              )}
                            </dd>
                          </div>
                          <div>
                            <dt className="font-semibold text-on-surface">Vigência</dt>
                            <dd>{formatValidityText(rel)}</dd>
                          </div>
                          <div>
                            <dt className="font-semibold text-on-surface">Origem</dt>
                            <dd>{translateCommercialSource(rel.source)}</dd>
                          </div>
                          <div>
                            <dt className="font-semibold text-on-surface">Abrangência</dt>
                            <dd>
                              {translateEvidenceScopePt(rel.evidence_scope)}
                              {rel.scope_detail ? ` (${rel.scope_detail})` : ""}
                            </dd>
                          </div>
                          <div className="sm:col-span-2">
                            <dt className="font-semibold text-on-surface">
                              Fontes e documentos comprobatórios
                            </dt>
                            <dd className="mt-0.5">
                              {renderEvidenceBlock(parsedEvidences)}
                            </dd>
                          </div>
                        </dl>

                        {rel.is_bidirectional && (
                          <p className="text-[11px] text-outline">
                            Vínculo registrado nos dois sentidos (consolidado em uma única linha).
                          </p>
                        )}
                        {rel.verification_status === "MANUAL_VERIFIED" && (
                          <p className="text-[11px] text-on-surface-variant">
                            Verificação cadastral manual não equivale a comprovação documental, vigência confirmada ou equivalência sanitária.
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {hasLinks && (
                <div className="space-y-2">
                  {context.links.map((lnk, idx) => {
                    const stBadge = VALIDATION_BADGES[lnk.verification_status] || {
                      label: translateVerificationStatusPt(lnk.verification_status),
                      cls: "bg-surface-container text-on-surface-variant",
                    };
                    const parsed = parseCommercialEvidence(lnk.evidence);
                    const humanRef = formatSourceReferenceHuman(lnk.source_reference);

                    return (
                      <div
                        key={`${lnk.link_kind}-${lnk.label}-${idx}`}
                        className="rounded border border-outline-variant/60 bg-surface-lowest p-3 space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface">
                            {getLinkKindLabel(lnk.link_kind, lnk.detail_kind)}: {lnk.label}
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`rounded-sm px-1.5 py-0.5 text-[10.5px] font-semibold ${stBadge.cls}`}>
                              {translateVerificationStatusPt(lnk.verification_status)}
                            </span>
                            {lnk.is_shared && (
                              <span className="rounded-sm bg-warning-container px-1.5 py-0.5 text-[10.5px] font-semibold text-on-warning-container">
                                Compartilhado com {lnk.shared_count} empresas
                              </span>
                            )}
                          </div>
                        </div>

                        <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-[11.5px] sm:grid-cols-2">
                          <div>
                            <dt className="font-semibold text-on-surface">Natureza</dt>
                            <dd>{getLinkKindLabel(lnk.link_kind, lnk.detail_kind)}</dd>
                          </div>
                          <div>
                            <dt className="font-semibold text-on-surface">Vigência</dt>
                            <dd>Não informada</dd>
                          </div>
                          <div>
                            <dt className="font-semibold text-on-surface">Origem</dt>
                            <dd>{translateCommercialSource(lnk.source)}</dd>
                          </div>
                          {(lnk.created_at || lnk.updated_at) && (
                            <div>
                              <dt className="font-semibold text-on-surface">Cadastro</dt>
                              <dd>
                                {lnk.updated_at
                                  ? `Atualizado em ${formatDateTimeBr(lnk.updated_at)}`
                                  : `Registrado em ${formatDateTimeBr(lnk.created_at)}`}
                              </dd>
                            </div>
                          )}
                          <div className="sm:col-span-2">
                            <dt className="font-semibold text-on-surface">
                              Fontes e documentos comprobatórios
                            </dt>
                            <dd className="mt-0.5">
                              {renderEvidenceBlock([parsed], humanRef)}
                            </dd>
                          </div>
                        </dl>
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11.5px]">
                <a
                  href={`/commercial-knowledge?q=${encodeURIComponent(cleanBrand)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                >
                  <span>Consultar no conhecimento comercial</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
