import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as commercialApi from "../api/commercialKnowledge";
import type { ConferenceItem } from "../api/types";
import { ContextualCommercialModal } from "./ContextualCommercialModal";

vi.mock("../api/commercialKnowledge", () => ({
  getCommercialStatus: vi.fn(),
  listCommercialIdentities: vi.fn(),
  previewCommercialResolution: vi.fn(),
  createContextualCommercialAssociation: vi.fn(),
}));

const BASE_ITEM: ConferenceItem = {
  id: "item-1",
  conference_id: "conf-1",
  row_order: 1,
  item_number: "15",
  description: "Seringa descartável 10ml",
  unit: "UN",
  quantity: "100",
  offered_brand: "DESCARPACK",
  original_offered_brand: "DESCARPACK",
  brand_divergence_status: null,
  candidates_brand_warning: null,
  unit_price: "1.50",
  extra_manufacturer: null,
  extra_model: null,
  extra_commercial_code: null,
  is_quoted: true,
  has_incomplete_data: false,
  selected_for_search: true,
  search_status: "CANDIDATES_AVAILABLE",
  search_terms_used: null,
  search_error: null,
  candidate_count: 1,
  last_searched_at: null,
  review_status: "AWAITING_REVIEW",
  decision_type: "PENDING",
  decision_source: null,
  selected_registration_number: null,
  selected_process_number: null,
  selected_candidate_id: null,
  selected_commercial_name: null,
  selected_technical_name: null,
  selected_holder_name: null,
  selected_manufacturer_name: null,
  selected_model: null,
  selected_validity: null,
  manual_unverified: false,
  normative_act: null,
  normative_article: null,
  justification: null,
  supporting_link: null,
  notes: null,
  custom_export_text: null,
  export_preview_text: "",
  official_verified: false,
  official_verified_at: null,
  base_change_alert: null,
  decided_at: null,
  updated_at: null,
  next_pending_item_id: null,
};

describe("ContextualCommercialModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(commercialApi.getCommercialStatus).mockResolvedValue({
      tables_available: true,
      commercial_integration_enabled: false,
      message: null,
      summary: {
        identities_total: 1,
        unverified_identities: 0,
        ambiguous_aliases: 0,
        unresolved_relationships: 0,
        brands_total: 0,
      },
    });
  });

  it("blocks contextual registration when brand_divergence_status is UNRESOLVED", async () => {
    render(
      <ContextualCommercialModal
        open={true}
        conferenceId="conf-1"
        item={{ ...BASE_ITEM, brand_divergence_status: "UNRESOLVED" }}
        candidates={[]}
        onClose={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    expect(
      await screen.findByTestId("contextual-divergence-blocked"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /confirmar cadastro comercial/i }),
    ).not.toBeInTheDocument();
  });

  it("submits contextual brand association with new identity and explicit evidence", async () => {
    const onSaved = vi.fn();
    vi.mocked(commercialApi.createContextualCommercialAssociation).mockResolvedValue({
      association_kind: "BRAND",
      identity: {
        id: "id-new",
        cnpj: "01057428000133",
        reference_name: "DESCARPACK LTDA",
        country: "BRASIL",
        source: "OPERATOR_CURATION",
        status: "ACTIVE",
        verification_status: "MANUAL_VERIFIED",
        is_active: true,
        is_official: false,
      },
      created_identity: true,
      record_id: "assoc-1",
      term: "DESCARPACK",
      is_shared: false,
      shared_identities: [],
    });

    render(
      <ContextualCommercialModal
        open={true}
        conferenceId="conf-1"
        item={BASE_ITEM}
        candidates={[]}
        onClose={vi.fn()}
        onSaved={onSaved}
      />,
    );

    await screen.findByRole("button", { name: "Cadastrar nova" });
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar nova" }));
    fireEvent.change(screen.getByPlaceholderText("Razão social / nome *"), {
      target: { value: "DESCARPACK LTDA" },
    });
    fireEvent.change(screen.getByPlaceholderText("CNPJ (opcional)"), {
      target: { value: "01057428000133" },
    });
    fireEvent.change(screen.getByPlaceholderText("Ex.: Rótulo, catálogo, proposta..."), {
      target: { value: "Catálogo conferido" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: /confirmar cadastro comercial/i }),
    );

    await waitFor(() => {
      expect(commercialApi.createContextualCommercialAssociation).toHaveBeenCalledWith(
        expect.objectContaining({
          conference_id: "conf-1",
          item_id: "item-1",
          association_kind: "BRAND",
          term: "DESCARPACK",
          evidence: "Catálogo conferido",
        }),
      );
      expect(onSaved).toHaveBeenCalled();
    });
  });
});
