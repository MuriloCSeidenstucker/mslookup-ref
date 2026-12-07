import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { OperationalMemoryReferencesCard } from "./OperationalMemoryReferencesCard";

describe("OperationalMemoryReferencesCard", () => {
  it("renders unavailable banner without blocking UI when tables are missing", () => {
    render(
      <OperationalMemoryReferencesCard
        loading={false}
        onUseReference={vi.fn()}
        data={{
          tables_available: false,
          message: "Memória operacional indisponível neste banco.",
          conference_id: "c1",
          item_id: "i1",
          blocked_by_brand_divergence: false,
          excluded_self_references_count: 0,
          total_references: 0,
          recommended_references: [],
          unreviewed_references: [],
          conflicting_references: [],
          absent_from_official_references: [],
          pending_revaluation_references: [],
          insufficient_or_incompatible_references: [],
        }}
      />,
    );

    expect(
      screen.getByText("Memória operacional indisponível neste banco."),
    ).toBeInTheDocument();
  });

  it("separates prioritized vs unreviewed/conflicting references and requires explicit action", () => {
    const onUse = vi.fn();
    render(
      <OperationalMemoryReferencesCard
        loading={false}
        onUseReference={onUse}
        data={{
          tables_available: true,
          message: null,
          conference_id: "c1",
          item_id: "i1",
          blocked_by_brand_divergence: false,
          excluded_self_references_count: 1,
          total_references: 2,
          recommended_references: [
            {
              association_id: "a1",
              product_id: "p1",
              registration_number: "80010000001",
              sanitary_category: "REGISTERED",
              origin: "CONFERENCE_SELECTION",
              review_status: "OPERATIONAL_CONFIRMED",
              classification: "EXACT_FINGERPRINT",
              match_score: 165,
              is_definitive_equivalence: false,
              source_conference_id: "c0",
              source_conference_name: "Conferência Prévia",
              source_item_id: "i0",
              source_item_number: "4",
              is_same_conference: false,
              source_description: "Seringa descartável 10ml sem agulha",
              source_brand: "Descarpack",
              historical_official_presence: "PRESENT_SINGLE",
              historical_official_base: "medical_devices",
              historical_base_source_updated_at: "12/01/2026 19:00:00",
              current_official_presence: "PRESENT_SINGLE",
              current_official_base: "medical_devices",
              current_base_source_updated_at: "12/01/2026 19:00:00",
              current_commercial_name: "SERINGA DESCARPACK",
              current_holder_name: "DESCARPACK LTDA",
              evidence: "Confirmada em conferência anterior",
              notes: null,
              confirmed_by: "op1",
              confirmed_at: null,
              technical_matches: ["spec[ml]:10"],
              technical_conflicts: [],
              missing_technical_attributes_warning: null,
              brand_compatible: true,
              commercial_identity_compatible: false,
              has_product_reg_conflict: false,
              can_direct_reuse: true,
              reuse_block_reason: null,
            },
          ],
          unreviewed_references: [
            {
              association_id: "a2",
              product_id: "p2",
              registration_number: "80020000002",
              sanitary_category: "NUMBER_PROVIDED",
              origin: "EXTERNAL_SPREADSHEET",
              review_status: "UNREVIEWED_REFERENCE",
              classification: "HYPOTHESIS_TEXTUAL_AND_TRAITS",
              match_score: 70,
              is_definitive_equivalence: false,
              source_conference_id: "c-ext",
              source_conference_name: "Planilha Externa",
              source_item_id: "ix",
              source_item_number: "9",
              is_same_conference: false,
              source_description: "Seringa descartável 10ml",
              source_brand: "Descarpack",
              historical_official_presence: "PRESENT_SINGLE",
              historical_official_base: "medical_devices",
              historical_base_source_updated_at: "12/01/2026 19:00:00",
              current_official_presence: "PRESENT_SINGLE",
              current_official_base: "medical_devices",
              current_base_source_updated_at: "12/01/2026 19:00:00",
              current_commercial_name: null,
              current_holder_name: null,
              evidence: null,
              notes: null,
              confirmed_by: null,
              confirmed_at: null,
              technical_matches: [],
              technical_conflicts: [],
              missing_technical_attributes_warning: null,
              brand_compatible: true,
              commercial_identity_compatible: false,
              has_product_reg_conflict: false,
              can_direct_reuse: true,
              reuse_block_reason: null,
            },
          ],
          conflicting_references: [],
          absent_from_official_references: [],
          pending_revaluation_references: [],
          insufficient_or_incompatible_references: [],
        }}
      />,
    );

    expect(screen.getByText("80010000001")).toBeInTheDocument();
    expect(screen.getByText(/Prioritárias \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Não revisadas \(1\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Revisar e aplicar/i }));
    expect(onUse).toHaveBeenCalledTimes(1);
    expect(onUse.mock.calls[0][0].registration_number).toBe("80010000001");

    fireEvent.click(screen.getByRole("button", { name: /Não revisadas \(1\)/ }));
    expect(screen.getByText("80020000002")).toBeInTheDocument();
  });
});
