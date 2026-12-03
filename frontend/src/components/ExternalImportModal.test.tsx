import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as conferencesApi from "../api/conferences";
import type { ExternalImportPreviewResponse } from "../api/types";
import { ExternalImportModal } from "./ExternalImportModal";

const MOCK_PREVIEW: ExternalImportPreviewResponse = {
  conference_id: "conf-1",
  conference_name: "Nova Ponte",
  filename: "nova_ponte.xlsx",
  sheet_name: "Proposta_DigitaGRP",
  summary: {
    total_spreadsheet_rows: 1,
    matched_items: 1,
    exact_matches: 0,
    unmatched_items: 0,
    duplicate_items: 0,
    brand_divergences: 1,
    description_divergences: 0,
    decision_conflicts: 0,
    numbered_items: 1,
    in_medical_devices: 1,
    in_drugs: 0,
    absent_from_bases: 0,
    exempt_declarations: 0,
    other_text_items: 0,
    empty_sanitary_items: 0,
    invisible_char_occurrences: 0,
    numeric_storage_warnings: 0,
    already_applied_items: 1,
    ready_to_apply_directly: 0,
  },
  brand_divergences: [
    {
      excel_row: 6,
      item_number: "5",
      item_id: "item-5",
      match_status: "BRAND_DIVERGENCE",
      external_kind: "NUMBER",
      base_match: "MEDICAL_DEVICES",
      raw_sanitary: "80698130001",
      normalized_sanitary: "80698130001",
      had_invisible_chars: false,
      stored_as_text: true,
      stored_as_numeric: false,
      numeric_warning: null,
      spreadsheet_description: "ATADURA DE CREPE 15CM X 1,8M",
      conference_description:
        "ATADURA DE CREPE 15CM X 1,8M CONFECCIONADA EM TECIDO MISTO ALGODAO E POLIESTER COM BORDAS DEVIDAMENTE ACABADAS PARA EVITAR DESFIAMENTO EM ROLO",
      spreadsheet_brand: "ERIMAX",
      conference_brand: "NATHY",
      original_offered_brand: null,
      brand_divergence_status: null,
      base_commercial_name: "ATADURA DE CREPE ERIMAX",
      base_holder_name: "ERIMAX INDUSTRIA LTDA",
      existing_decision_type: "NUMBER_PROVIDED",
      existing_registration_number: "80698130001",
      existing_decision_source: "EXTERNAL_SPREADSHEET",
      target_decision_type: "NUMBER_PROVIDED",
      already_applied: true,
    },
  ],
  description_divergences: [],
  decision_conflicts: [],
  unmatched_items: [],
  duplicate_items: [],
  numeric_warnings: [],
};

describe("ExternalImportModal", () => {
  it("renders complete divergence context, expands long description, and sends explicit brand resolution", async () => {
    vi.spyOn(conferencesApi, "previewExternalResultsImport").mockResolvedValue(
      MOCK_PREVIEW,
    );
    const applySpy = vi
      .spyOn(conferencesApi, "applyExternalResultsImport")
      .mockResolvedValue({
        import_id: "imp-1",
        conference_id: "conf-1",
        filename: "nova_ponte.xlsx",
        imported_at: "2026-12-03T10:30:00Z",
        applied_count: 1,
        updated_brands_count: 1,
        skipped_unchanged: 0,
        skipped_empty: 0,
        skipped_conflict_or_divergence: 0,
        skipped_unmatched: 0,
        skipped_duplicate: 0,
        summary: {
          total_items: 1,
          quoted_items: 1,
          quoted_decided: 1,
          quoted_pending: 0,
          official_verified: 0,
          base_change_alerts: 0,
          by_search_status: {},
          by_review_status: {},
          by_decision_type: {},
        },
      });

    const onClose = vi.fn();
    const onApplied = vi.fn();
    render(
      <ExternalImportModal
        open={true}
        conferenceId="conf-1"
        onClose={onClose}
        onApplied={onApplied}
      />,
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["xlsx"], "nova_ponte.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar prévia/i }));

    await waitFor(() => {
      expect(screen.getByText(/Divergências de marca \(1\)/i)).toBeInTheDocument();
    });

    expect(screen.getByText("Item 5")).toBeInTheDocument();
    expect(screen.getByText("ATADURA DE CREPE ERIMAX")).toBeInTheDocument();
    expect(screen.getByText("NATHY")).toBeInTheDocument();
    expect(screen.getByText("ERIMAX")).toBeInTheDocument();
    expect(screen.getByText("80698130001")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /ver descrição completa/i }));
    expect(screen.getByText(/EVITAR DESFIAMENTO EM ROLO/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /atualizar marca e importar/i }));
    fireEvent.click(screen.getByRole("button", { name: /confirmar e aplicar/i }));

    await waitFor(() => {
      expect(applySpy).toHaveBeenCalledTimes(1);
    });
    expect(applySpy.mock.calls[0][2].item_actions["5"]).toBe(
      "update_brand_and_apply",
    );
    expect(screen.getByText(/Marcas atualizadas: 1/i)).toBeInTheDocument();
  });
});
