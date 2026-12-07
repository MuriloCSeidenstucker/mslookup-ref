import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as memApi from "../api/operationalMemory";
import { OperationalMemoryPage } from "./OperationalMemoryPage";

vi.mock("../api/operationalMemory", () => ({
  getOperationalMemoryStatus: vi.fn(),
  listOperationalProducts: vi.fn(),
  getOperationalProductDetail: vi.fn(),
  confirmOperationalAssociation: vi.fn(),
  correctOperationalAssociation: vi.fn(),
  deactivateOperationalAssociation: vi.fn(),
  revaluateOperationalMemory: vi.fn(),
}));

describe("OperationalMemoryPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows unavailable state when tables are not applied", async () => {
    vi.mocked(memApi.getOperationalMemoryStatus).mockResolvedValue({
      tables_available: false,
      message: "Memória operacional ainda não aplicada.",
      summary: null,
    });
    vi.mocked(memApi.listOperationalProducts).mockResolvedValue({
      tables_available: false,
      message: "Memória operacional ainda não aplicada.",
      total: 0,
      page: 1,
      page_size: 20,
      count: 0,
      items: [],
    });

    render(
      <MemoryRouter>
        <OperationalMemoryPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText(/Memória operacional indisponível neste banco/i),
    ).toBeInTheDocument();
  });

  it("renders summary, filtered products and opens detail drawer", async () => {
    vi.mocked(memApi.getOperationalMemoryStatus).mockResolvedValue({
      tables_available: true,
      message: null,
      summary: {
        products_total: 12,
        observations_total: 15,
        associations_total: 14,
        unreviewed_associations: 9,
        confirmed_associations: 4,
        pending_revaluation_associations: 1,
        absent_official_associations: 2,
        conflicting_products_count: 1,
        events_total: 20,
      },
    });
    vi.mocked(memApi.listOperationalProducts).mockResolvedValue({
      tables_available: true,
      message: null,
      total: 1,
      page: 1,
      page_size: 20,
      count: 1,
      items: [
        {
          id: "prod-1",
          identity_key: "k1",
          domain: "MEDICAL_DEVICE",
          original_description: "Seringa descartável 10ml sem agulha",
          normalized_description: "seringa descartavel 10ml sem agulha",
          offered_brand: "DESCARPACK",
          normalized_brand: "descarpack",
          commercial_identity_id: null,
          commercial_identity_label: null,
          commercial_resolution_status: "UNRESOLVED",
          technical_fingerprint: "specs=10ml",
          comparison_fingerprint: "specs=10ml",
          normalization_version: "op_mem_norm_v1",
          source: "CONFERENCE_HISTORY",
          source_reference: null,
          is_active: true,
          technical_features: { specs: ["10ml"] },
          observations_count: 2,
          active_associations_count: 1,
          distinct_registrations_count: 1,
          has_conflicts: false,
          has_pending_revaluation: false,
          confirmed_count: 0,
          unreviewed_count: 1,
          absent_official_count: 0,
          associations: [
            {
              id: "assoc-1",
              product_id: "prod-1",
              registration_number: "80000000001",
              sanitary_category: "REGISTERED",
              origin: "EXTERNAL_SPREADSHEET",
              review_status: "UNREVIEWED_REFERENCE",
              official_presence_status: "PRESENT_SINGLE",
              official_base: "medical_devices",
              base_source_updated_at: "12/01/2026 19:00:00",
              revaluation_reason: null,
              conference_id: "c1",
              conference_item_id: "i1",
              decision_event_id: null,
              source_observation_id: "o1",
              brand_divergence_status: null,
              evidence: "Planilha",
              notes: null,
              supersedes_association_id: null,
              confirmed_at: null,
              confirmed_by: null,
              is_active: true,
              deactivated_at: null,
              deactivation_reason: null,
            },
          ],
        },
      ],
    });
    vi.mocked(memApi.getOperationalProductDetail).mockResolvedValue({
      product: {
        id: "prod-1",
        identity_key: "k1",
        domain: "MEDICAL_DEVICE",
        original_description: "Seringa descartável 10ml sem agulha",
        normalized_description: "seringa descartavel 10ml sem agulha",
        offered_brand: "DESCARPACK",
        normalized_brand: "descarpack",
        commercial_identity_id: null,
        commercial_identity_label: null,
        commercial_resolution_status: "UNRESOLVED",
        technical_fingerprint: "specs=10ml",
        comparison_fingerprint: "specs=10ml",
        normalization_version: "op_mem_norm_v1",
        source: "CONFERENCE_HISTORY",
        source_reference: null,
        is_active: true,
        technical_features: { specs: ["10ml"] },
        created_at: null,
        updated_at: null,
      },
      has_conflicts: false,
      observations: [],
      associations: [],
      history: [],
    });

    render(
      <MemoryRouter>
        <OperationalMemoryPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText("Seringa descartável 10ml sem agulha"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("Seringa descartável 10ml sem agulha"));
    await waitFor(() =>
      expect(memApi.getOperationalProductDetail).toHaveBeenCalledWith("prod-1"),
    );
    expect(
      await screen.findByText("Produto na Memória Operacional"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Características técnicas identificadas"),
    ).toBeInTheDocument();
    expect(screen.getByText("Especificações / medidas")).toBeInTheDocument();
    expect(screen.getByText("10ml")).toBeInTheDocument();

    const detailsEl = screen
      .getByText("Detalhes técnicos")
      .closest("details");
    expect(detailsEl).not.toBeNull();
    expect(detailsEl?.open).toBe(false);
  });
});
