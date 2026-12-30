import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as commercialApi from "../api/commercialKnowledge";
import {
  formatSourceReferenceHuman,
  humanizeAmbiguityReason,
  parseCommercialEvidence,
} from "../utils/sanitary";
import {
  CommercialLinkInline,
  isDirectNominalBrandMatch,
  shouldDisplayCommercialLink,
} from "./CommercialLinkInline";

const FORBIDDEN_RAW_TOKENS = [
  "LEGACY_DICTIONARY",
  "LEGACY_UNTYPED",
  "MANUAL_VERIFIED",
  "OFFICIAL_MATCH",
  "UNVERIFIED",
  "UNDETERMINED",
  "HOLDER_TOKEN_OVERLAP",
  "LEGACY_ABBREVIATION",
  "legacy_linked:",
  "laboratories.json#",
  "Matched 2 distinct business identities",
];

function expectNoRawTokens(text: string) {
  for (const token of FORBIDDEN_RAW_TOKENS) {
    expect(text).not.toContain(token);
  }
}

describe("CommercialLinkInline (UX-11 + UX-12)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("suppresses redundant direct nominal matches such as BLAU -> BLAU FARMACÊUTICA S.A. and TEUTO", () => {
    expect(
      isDirectNominalBrandMatch("BLAU", "58430828000160 - BLAU FARMACÊUTICA S.A."),
    ).toBe(true);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "BLAU",
        holderName: "58430828000160 - BLAU FARMACÊUTICA S.A.",
        commercialMatchStatus: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
        commercialIsAmbiguous: false,
      }),
    ).toBe(false);

    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "UNIAO QUIMICA",
        holderName: "60665981000118 - UNIÃO QUÍMICA FARMACÊUTICA NACIONAL S/A",
        commercialMatchStatus: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
        commercialIsAmbiguous: false,
      }),
    ).toBe(false);

    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "TEUTO",
        holderName: "17159229000176 - LABORATÓRIO TEUTO BRASILEIRO S/A",
        commercialMatchStatus: "OFFICIAL_OR_CURATED_CNPJ",
        commercialIsAmbiguous: false,
      }),
    ).toBe(false);

    const { container } = render(
      <CommercialLinkInline
        offeredBrand="BLAU"
        holderName="58430828000160 - BLAU FARMACÊUTICA S.A."
        holderCnpj="58430828000160"
        commercialMatchStatus="LEGACY_UNVERIFIED_ALIAS_CNPJ"
        commercialIsAmbiguous={false}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("preserves short acronyms, substring non-matches, ambiguous aliases, and partial token overlaps", () => {
    expect(isDirectNominalBrandMatch("SANDO", "SANDOZ DO BRASIL LTDA")).toBe(false);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "JP",
        holderName: "55972087000150 - JP INDUSTRIA FARMACEUTICA S/A",
        commercialMatchStatus: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
        commercialIsAmbiguous: false,
      }),
    ).toBe(true);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "EMS",
        holderName: "57507378000365 - EMS S/A",
        commercialMatchStatus: "AMBIGUOUS_ALIAS_CNPJ",
        commercialIsAmbiguous: true,
      }),
    ).toBe(true);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "NEO QUIMICA",
        holderName: "72593791000111 - NOVA QUIMICA FARMACÊUTICA S/A",
        commercialMatchStatus: "HOLDER_TOKEN_OVERLAP",
        commercialIsAmbiguous: false,
      }),
    ).toBe(true);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "DELTA",
        holderName: "33173097000274 - CELLERA FARMACEUTICA S.A.",
        commercialMatchStatus: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
        commercialIsAmbiguous: false,
      }),
    ).toBe(true);
    expect(
      shouldDisplayCommercialLink({
        offeredBrand: "DELTA",
        holderName: "33173097000274 - CELLERA FARMACEUTICA S.A.",
        commercialMatchStatus: "UNMATCHED",
        commercialIsAmbiguous: false,
      }),
    ).toBe(false);
  });

  it("renders NEO QUIMICA — BRAINFARMA consolidated verified link in natural pt-BR without raw enums", async () => {
    vi.spyOn(commercialApi, "getCommercialLinkContext").mockResolvedValue({
      tables_available: true,
      term: "NEO QUIMICA",
      holder_cnpj: "05161069000110",
      holder_name: "BRAINFARMA INDÚSTRIA QUÍMICA E FARMACÊUTICA S.A",
      matched: true,
      match_classification: "CONFIRMED_LINK",
      term_is_ambiguous: false,
      term_identity_count: 1,
      term_resolved_identities: [
        {
          id: "id-neo",
          cnpj: "29785870000103",
          reference_name: "LABORATÓRIO NEO QUÍMICA COMÉRCIO E INDÚSTRIA LTDA",
          country: "BRASIL",
          source: "LEGACY_DICTIONARY",
          status: "ACTIVE",
          verification_status: "UNVERIFIED",
          is_active: true,
          is_official: false,
        },
      ],
      identity: null,
      links: [],
      consolidated_relationships: [
        {
          relationship_type: "LEGACY_UNTYPED",
          relationship_type_detail: null,
          verification_status: "MANUAL_VERIFIED",
          validity_status: "UNKNOWN",
          evidence_scope: "UNDETERMINED",
          scope_detail: null,
          temporal_reference: null,
          event_date: null,
          valid_from: null,
          valid_until: null,
          source: "LEGACY_DICTIONARY",
          source_label: "LEGACY_DICTIONARY",
          source_identity_name: "BRAINFARMA INDÚSTRIA QUÍMICA E FARMACÊUTICA S.A",
          source_identity_cnpj: "05161069000110",
          target_identity_name: "LABORATÓRIO NEO QUÍMICA COMÉRCIO E INDÚSTRIA LTDA",
          target_identity_cnpj: "29785870000103",
          is_bidirectional: true,
          direction_count: 2,
          evidences: [
            "legacy_linked:laboratories.json#43:NEO->BRAIN | A Brainfarma é a fabricante farmacêutica vinculada à marca Neo Química.",
          ],
          created_at: null,
          updated_at: null,
        },
      ],
      relationships: [],
    });

    render(
      <CommercialLinkInline
        offeredBrand="NEO QUIMICA"
        holderName="05161069000110 - BRAINFARMA INDÚSTRIA QUÍMICA E FARMACÊUTICA S.A"
        holderCnpj="05161069000110"
        commercialMatchStatus="HOLDER_TOKEN_OVERLAP"
        commercialIsAmbiguous={false}
      />,
    );

    expect(screen.getByTestId("commercial-link-inline")).toHaveTextContent(
      /Hipótese de correspondência/,
    );

    fireEvent.click(screen.getByRole("button", { name: /Detalhes do vínculo/i }));
    await waitFor(() => {
      expect(screen.getByTestId("commercial-link-details")).toBeInTheDocument();
    });

    const renderedText = screen.getByTestId("commercial-link-inline").textContent || "";
    expect(renderedText).toContain("Vínculo verificado");
    expect(renderedText).toContain("Verificado manualmente");
    expect(renderedText).toContain("Dicionário comercial histórico");
    expect(renderedText).toContain("Vínculo comercial herdado (natureza ainda não detalhada)");
    expect(renderedText).toContain("A Brainfarma é a fabricante farmacêutica vinculada à marca Neo Química.");
    expect(renderedText).toContain("Vínculo registrado nos dois sentidos");
    expect(renderedText).toContain(
      "Verificação cadastral manual não equivale a comprovação documental, vigência confirmada ou equivalência sanitária.",
    );
    expect(renderedText).toContain("Consultar no conhecimento comercial");
    expect(renderedText).not.toContain("HYPERA");
    expectNoRawTokens(renderedText);
  });

  it("displays DELTA — CELLERA historical unverified alias without leaking internal tokens", async () => {
    const spy = vi
      .spyOn(commercialApi, "getCommercialLinkContext")
      .mockResolvedValue({
        tables_available: true,
        term: "DELTA",
        holder_cnpj: "33173097000274",
        holder_name: "CELLERA FARMACEUTICA S.A.",
        matched: true,
        match_classification: "UNVERIFIED_LINK",
        term_is_ambiguous: false,
        term_identity_count: 1,
        term_resolved_identities: [],
        identity: null,
        links: [
          {
            link_kind: "ALIAS",
            label: "delta",
            detail_kind: "LEGACY_ABBREVIATION",
            source: "LEGACY_DICTIONARY",
            source_reference: "laboratories.json#85:CELLERA FARMACÊUTICA S.A.",
            evidence: null,
            verification_status: "UNVERIFIED",
            is_shared: false,
            shared_count: 1,
            created_at: "2026-12-07T14:25:10+00:00",
            updated_at: "2026-12-07T14:25:10+00:00",
          },
        ],
        consolidated_relationships: [],
        relationships: [],
      });

    render(
      <CommercialLinkInline
        offeredBrand="DELTA"
        holderName="33173097000274 - CELLERA FARMACEUTICA S.A."
        holderCnpj="33173097000274"
        commercialMatchStatus="LEGACY_UNVERIFIED_ALIAS_CNPJ"
        commercialIsAmbiguous={false}
      />,
    );

    expect(screen.getByTestId("commercial-link-inline")).toHaveTextContent(
      /DELTA — CELLERA FARMACEUTICA S\.A\./,
    );
    expect(screen.queryByTestId("commercial-link-details")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Detalhes do vínculo/i }));
    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith({
        term: "DELTA",
        holder_cnpj: "33173097000274",
        holder_name: "CELLERA FARMACEUTICA S.A.",
      });
    });

    const renderedText = screen.getByTestId("commercial-link-inline").textContent || "";
    expect(renderedText).toContain("Dicionário comercial histórico");
    expect(renderedText).toContain("Pendente de verificação");
    expect(renderedText).toContain("Sigla ou abreviação herdada");
    expect(renderedText).toContain("Nenhum documento ou link comprobatório registrado.");
    expectNoRawTokens(renderedText);
  });

  it("distinguishes textual hypothesis (no link) and ambiguous identity (EMS)", async () => {
    vi.spyOn(commercialApi, "getCommercialLinkContext").mockResolvedValueOnce({
      tables_available: true,
      term: "NEO QUIMICA",
      holder_cnpj: "44010437000181",
      holder_name: "CAZI QUIMICA FARMACEUTICA",
      matched: false,
      match_classification: "TEXT_HYPOTHESIS_ONLY",
      term_is_ambiguous: false,
      term_identity_count: 1,
      term_resolved_identities: [],
      identity: null,
      links: [],
      consolidated_relationships: [],
      relationships: [],
    });

    const { unmount } = render(
      <CommercialLinkInline
        offeredBrand="NEO QUIMICA"
        holderName="44010437000181 - CAZI QUIMICA FARMACEUTICA"
        holderCnpj="44010437000181"
        commercialMatchStatus="HOLDER_TOKEN_OVERLAP"
        commercialIsAmbiguous={false}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Detalhes do vínculo/i }));
    await waitFor(() => {
      expect(screen.getByTestId("commercial-link-details")).toBeInTheDocument();
    });
    expect(screen.getByTestId("commercial-link-inline")).toHaveTextContent(
      /não comprova vínculo comercial/i,
    );
    expectNoRawTokens(screen.getByTestId("commercial-link-inline").textContent || "");
    unmount();

    vi.spyOn(commercialApi, "getCommercialLinkContext").mockResolvedValueOnce({
      tables_available: true,
      term: "EMS",
      holder_cnpj: "57507378000365",
      holder_name: "EMS S/A",
      matched: true,
      match_classification: "AMBIGUOUS_IDENTITY",
      term_is_ambiguous: true,
      term_identity_count: 2,
      term_resolved_identities: [
        {
          id: "id-1",
          cnpj: "00923140000131",
          reference_name: "EMS SIGMA PHARMA LTDA",
          country: "BRASIL",
          source: "ANVISA_DRUGS",
          status: "ACTIVE",
          verification_status: "OFFICIAL_MATCH",
          is_active: true,
          is_official: true,
        },
        {
          id: "id-2",
          cnpj: "57507378000365",
          reference_name: "EMS S/A",
          country: "BRASIL",
          source: "ANVISA_DRUGS",
          status: "ACTIVE",
          verification_status: "OFFICIAL_MATCH",
          is_active: true,
          is_official: true,
        },
      ],
      identity: null,
      links: [],
      consolidated_relationships: [],
      relationships: [],
    });

    render(
      <CommercialLinkInline
        offeredBrand="EMS"
        holderName="57507378000365 - EMS S/A"
        holderCnpj="57507378000365"
        commercialMatchStatus="AMBIGUOUS_ALIAS_CNPJ"
        commercialIsAmbiguous={true}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Detalhes do vínculo/i }));
    await waitFor(() => {
      expect(screen.getByTestId("commercial-link-details")).toBeInTheDocument();
    });
    const emsText = screen.getByTestId("commercial-link-inline").textContent || "";
    expect(emsText).toContain("Identidade ambígua");
    expect(emsText).toContain("2 empresas distintas cadastradas");
    expect(emsText).toContain("EMS SIGMA PHARMA LTDA");
    expect(emsText).toContain("00.923.140/0001-31");
    expectNoRawTokens(emsText);
  });

  it("humanizes ambiguity reasons, legacy references, and extracts real URLs", () => {
    expect(
      humanizeAmbiguityReason(
        "Matched 2 distinct business identities without deterministic tie-breaker",
        "EMS",
      ),
    ).toBe(
      'O termo "EMS" corresponde a 2 empresas distintas sem desempate automático. Confira o detentor oficial antes de decidir.',
    );
    expect(formatSourceReferenceHuman("laboratories.json#85:CELLERA")).toBeNull();
    expect(formatSourceReferenceHuman("DOU nº 123/2025")).toBe("DOU nº 123/2025");

    const parsed = parseCommercialEvidence(
      "legacy_linked:laboratories.json#1:A->B | Comunicado oficial https://exemplo.gov.br/doc.pdf",
    );
    expect(parsed.text).toContain("Comunicado oficial");
    expect(parsed.text).not.toContain("legacy_linked:");
    expect(parsed.urls).toEqual(["https://exemplo.gov.br/doc.pdf"]);
  });
});
