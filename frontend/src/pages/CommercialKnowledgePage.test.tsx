import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as commercialApi from "../api/commercialKnowledge";
import { CommercialKnowledgePage } from "./CommercialKnowledgePage";

vi.mock("../api/commercialKnowledge", () => ({
  getCommercialStatus: vi.fn(),
  listCommercialIdentities: vi.fn(),
  getCommercialIdentityDetail: vi.fn(),
  createCommercialIdentity: vi.fn(),
  updateCommercialIdentity: vi.fn(),
  deactivateCommercialIdentity: vi.fn(),
  reactivateCommercialIdentity: vi.fn(),
  addCommercialName: vi.fn(),
  updateCommercialName: vi.fn(),
  deactivateCommercialName: vi.fn(),
  addCommercialAlias: vi.fn(),
  updateCommercialAlias: vi.fn(),
  deactivateCommercialAlias: vi.fn(),
  addCommercialBrandAssociation: vi.fn(),
  updateCommercialBrandAssociation: vi.fn(),
  deactivateCommercialBrandAssociation: vi.fn(),
  listPendingCommercialRelationships: vi.fn(),
  createCommercialRelationship: vi.fn(),
  resolveCommercialRelationship: vi.fn(),
  endCommercialRelationship: vi.fn(),
  updateCommercialRelationship: vi.fn(),
  deactivateCommercialRelationship: vi.fn(),
  previewCommercialResolution: vi.fn(),
}));

describe("CommercialKnowledgePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows degraded status banner when commercial tables are unavailable", async () => {
    vi.mocked(commercialApi.getCommercialStatus).mockResolvedValue({
      tables_available: false,
      commercial_integration_enabled: false,
      message: "Base de conhecimento comercial não aplicada ao banco atual.",
      summary: null,
    });
    vi.mocked(commercialApi.listCommercialIdentities).mockResolvedValue({
      tables_available: false,
      commercial_integration_enabled: false,
      message: "Base de conhecimento comercial não aplicada ao banco atual.",
      total: 0,
      page: 1,
      page_size: 15,
      count: 0,
      items: [],
    });

    render(
      <MemoryRouter>
        <CommercialKnowledgePage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByTestId("commercial-tables-unavailable"),
    ).toBeInTheDocument();
  });

  it("renders identities, opens detail panel, and creates an alias", async () => {
    vi.mocked(commercialApi.getCommercialStatus).mockResolvedValue({
      tables_available: true,
      commercial_integration_enabled: false,
      message: null,
      summary: {
        identities_total: 2,
        unverified_identities: 1,
        ambiguous_aliases: 1,
        unresolved_relationships: 0,
        brands_total: 1,
      },
    });
    vi.mocked(commercialApi.listCommercialIdentities).mockResolvedValue({
      tables_available: true,
      commercial_integration_enabled: false,
      message: null,
      total: 1,
      page: 1,
      page_size: 15,
      count: 1,
      items: [
        {
          id: "id-1",
          cnpj: "01057428000133",
          external_id_type: null,
          external_id_value: null,
          reference_name: "DESCARPACK ARTIGOS HOSPITALARES LTDA",
          country: "BRASIL",
          source: "ANVISA_MEDICAL_DEVICES",
          status: "ACTIVE",
          verification_status: "OFFICIAL_MATCH",
          is_active: true,
          is_official: true,
          names_count: 1,
          aliases_count: 1,
          brands_count: 1,
          unresolved_relationships_count: 0,
          has_ambiguous_aliases: true,
          aliases_preview: ["DESCARPACK"],
          brands_preview: ["DESCARPACK"],
          updated_at: null,
        },
      ],
    });
    vi.mocked(commercialApi.getCommercialIdentityDetail).mockResolvedValue({
      identity: {
        id: "id-1",
        cnpj: "01057428000133",
        external_id_type: null,
        external_id_value: null,
        reference_name: "DESCARPACK ARTIGOS HOSPITALARES LTDA",
        country: "BRASIL",
        source: "ANVISA_MEDICAL_DEVICES",
        status: "ACTIVE",
        verification_status: "OFFICIAL_MATCH",
        is_active: true,
        is_official: true,
        source_updated_at: "12/01/2026 19:00:00",
        last_official_sync_at: null,
        deactivated_at: null,
        deactivation_reason: null,
        created_at: null,
        updated_at: null,
      },
      names: [
        {
          id: "n-1",
          identity_id: "id-1",
          name: "DESCARPACK ARTIGOS HOSPITALARES LTDA",
          name_type: "LEGAL_NAME",
          source: "ANVISA_MEDICAL_DEVICES",
          verification_status: "OFFICIAL_MATCH",
          is_primary: true,
          source_reference: null,
          is_active: true,
          is_official: true,
          deactivated_at: null,
          deactivation_reason: null,
          created_at: null,
        },
      ],
      aliases: [],
      brands: [],
      relationships_from: [],
      relationships_to: [],
      curation_events: [],
    });
    vi.mocked(commercialApi.addCommercialAlias).mockResolvedValue({
      alias: {
        id: "a-1",
        identity_id: "id-1",
        alias: "DESCARP",
        alias_kind: "ABBREVIATION",
        source: "OPERATOR_CURATION",
        source_reference: "Proposta",
        evidence: "Proposta",
        verification_status: "MANUAL_VERIFIED",
        is_active: true,
        is_official: false,
        deactivated_at: null,
        deactivation_reason: null,
        is_shared: false,
        shared_identities: [],
        created_at: null,
      },
      is_shared: false,
      shared_identities: [],
    });

    render(
      <MemoryRouter>
        <CommercialKnowledgePage />
      </MemoryRouter>,
    );

    await screen.findByText("DESCARPACK ARTIGOS HOSPITALARES LTDA");
    expect(screen.getByText("Alias compartilhado/ambíguo")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Abrir detalhes" }));
    await screen.findByTestId("identity-detail-panel");
    expect(
      screen.getByText(/Identidade oficial da ANVISA protegida contra sobrescrita/i),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Novo alias / abreviação..."), {
      target: { value: "DESCARP" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Adicionar alias" }));

    await waitFor(() => {
      expect(commercialApi.addCommercialAlias).toHaveBeenCalledWith(
        "id-1",
        expect.objectContaining({ alias: "DESCARP" }),
      );
    });
  });
});
