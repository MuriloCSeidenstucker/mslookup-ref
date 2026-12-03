import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Candidate, ConferenceItem } from "../api/types";
import { CandidateCard } from "./CandidateCard";
import {
  ComplementarySearchBox,
  extractEditableSearchDefaults,
} from "./ComplementarySearchBox";
import { ManualDecisionModal } from "./ManualDecisionModal";

const SAMPLE_CANDIDATE: Candidate = {
  id: "cand-1",
  item_id: "item-1",
  rank_order: 1,
  registration_number: "10237610014",
  process_number: "250000179809554",
  commercial_name: "PINCA ANATOMICA KOLPLAST",
  technical_name: "Pincas",
  risk_class: "I",
  holder_cnpj: "12345678000199",
  holder_name: "KOLPLAST CI LTDA",
  manufacturers: [{ manufacturer_name: "KOLPLAST CI LTDA", manufacturer_country: "BRASIL" }],
  models: ["MOD-14"],
  publication_date: null,
  validity_raw: "VIGENTE",
  validity_date: null,
  is_indeterminate_validity: true,
  source_updated_at: "11/30/2026 19:00:00",
  match_evidences: ["frase_exata_nome_comercial"],
  official_portal_url: "https://consultas.anvisa.gov.br/#/saude/",
  official_detail_url: "https://consultas.anvisa.gov.br/#/saude/250000179809554/",
  official_url_verified: false,
};

const SAMPLE_ITEM: ConferenceItem = {
  id: "item-1",
  conference_id: "conf-1",
  row_order: 1,
  item_number: "1",
  description: "Pinça anatômica estéril",
  unit: "UN",
  quantity: "10",
  offered_brand: "Kolplast",
  unit_price: "25.00",
  extra_manufacturer: null,
  extra_model: null,
  extra_commercial_code: null,
  is_quoted: true,
  has_incomplete_data: false,
  selected_for_search: true,
  search_status: "NOT_FOUND",
  search_terms_used: "produto=[pinca]",
  search_error: null,
  candidate_count: 0,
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
  export_preview_text: "Pendente de conferência sanitária",
  official_verified: false,
  official_verified_at: null,
  base_change_alert: null,
  decided_at: null,
  updated_at: null,
  next_pending_item_id: null,
};

describe("CandidateCard", () => {
  it("selects directly via circular button without expanding, copies without selecting, and allows framing inside details", () => {
    const onToggleSelect = vi.fn();
    const onSaveWithFraming = vi.fn();
    render(
      <CandidateCard
        candidate={SAMPLE_CANDIDATE}
        isSelected={false}
        onToggleSelect={onToggleSelect}
        onSaveWithFraming={onSaveWithFraming}
      />,
    );

    expect(screen.getByText("PINCA ANATOMICA KOLPLAST")).toBeInTheDocument();
    expect(screen.getByText("10237610014")).toBeInTheDocument();
    expect(screen.queryByText("12.345.678/0001-99")).not.toBeInTheDocument();

    // Copy button available collapsed without selecting
    fireEvent.click(screen.getByRole("button", { name: /copiar número 10237610014/i }));
    expect(onToggleSelect).not.toHaveBeenCalled();

    // Direct selection via circular button
    fireEvent.click(screen.getByTestId("candidate-select-circle-10237610014"));
    expect(onToggleSelect).toHaveBeenCalledWith(SAMPLE_CANDIDATE);

    // Expanding details does not select; allows choosing framing
    fireEvent.click(screen.getByRole("button", { name: /expandir detalhes/i }));
    expect(onToggleSelect).toHaveBeenCalledTimes(1);
    expect(screen.getByText("CNPJ: 12.345.678/0001-99")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Notificação" }));
    fireEvent.click(screen.getByRole("button", { name: /salvar seleção/i }));
    expect(onSaveWithFraming).toHaveBeenCalledWith(SAMPLE_CANDIDATE, "NOTIFIED");
  });

  it("disables selection controls while saving to prevent double click", () => {
    render(
      <CandidateCard
        candidate={SAMPLE_CANDIDATE}
        isSelected={false}
        saving={true}
        onToggleSelect={vi.fn()}
        onSaveWithFraming={vi.fn()}
      />,
    );
    expect(screen.getByTestId("candidate-select-circle-10237610014")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /expandir detalhes/i }));
    expect(screen.getByRole("button", { name: /salvando/i })).toBeDisabled();
  });
});

describe("ComplementarySearchBox", () => {
  it("renders visible editable terms and separates manufacturer and model", () => {
    const onSearch = vi.fn().mockResolvedValue(undefined);
    const defaults = extractEditableSearchDefaults(
      "produto=[luva, procedimento]; marca=[SOFT AID]",
      "(Exclusivo ME) - LUVA PARA PROCEDIMENTO",
      "SOFT AID",
    );
    expect(defaults).toEqual({ query: "luva procedimento", brand: "SOFT AID" });

    render(
      <ComplementarySearchBox
        initialQuery={defaults.query}
        initialBrand={defaults.brand}
        searchTermsUsed="produto=[luva, procedimento]; marca=[SOFT AID]"
        loading={false}
        onSearch={onSearch}
      />,
    );

    const qInput = screen.getByLabelText(/termos do produto/i) as HTMLInputElement;
    const brandInput = screen.getByLabelText(/^marca$/i) as HTMLInputElement;
    expect(qInput.value).toBe("luva procedimento");
    expect(brandInput.value).toBe("SOFT AID");

    fireEvent.click(screen.getByRole("button", { name: /campos avançados/i }));
    fireEvent.change(screen.getByLabelText(/^fabricante$/i), {
      target: { value: "EMBRAST" },
    });
    fireEvent.change(screen.getByLabelText(/^modelo$/i), {
      target: { value: "VINIL M" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^pesquisar$/i }));

    expect(onSearch).toHaveBeenCalledWith(
      expect.objectContaining({
        q: "luva procedimento",
        brand: "SOFT AID",
        manufacturer: "EMBRAST",
        model: "VINIL M",
      }),
    );
  });
});

describe("ManualDecisionModal", () => {
  it("allows EXEMPT without justification and collapses complementary fields by default", () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <ManualDecisionModal
        open={true}
        item={SAMPLE_ITEM}
        saving={false}
        errorMessage={null}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );

    expect(screen.queryByLabelText(/justificativa/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Isento / Dispensado" }));
    const rdcInput = screen.getByLabelText(/rdc ou referência normativa/i) as HTMLInputElement;
    expect(rdcInput.value).toBe("");

    fireEvent.change(rdcInput, { target: { value: "RDC 751/2022" } });
    const exportField = screen.getByLabelText(/texto que será exportado/i) as HTMLTextAreaElement;
    expect(exportField.value).toBe("ISENTO — RDC 751/2022");

    fireEvent.click(screen.getByRole("button", { name: "Salvar decisão" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        decision_type: "EXEMPT",
        normative_act: "RDC 751/2022",
        justification: null,
        custom_export_text: null,
      }),
    );
  });

  it("requires export text only for OTHER and preserves custom text", () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <ManualDecisionModal
        open={true}
        item={SAMPLE_ITEM}
        saving={false}
        errorMessage={null}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Outra informação" }));
    fireEvent.click(screen.getByRole("button", { name: "Salvar decisão" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/informe o texto/i);

    fireEvent.change(screen.getByLabelText(/texto que será exportado/i), {
      target: { value: "Produto sujeito a legislação específica." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Salvar decisão" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        decision_type: "OTHER",
        custom_export_text: "Produto sujeito a legislação específica.",
      }),
    );
  });
});
