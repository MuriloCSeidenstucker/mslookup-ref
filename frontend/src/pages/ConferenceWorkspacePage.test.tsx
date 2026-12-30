import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as conferencesApi from "../api/conferences";
import * as operationalMemoryApi from "../api/operationalMemory";
import type {
  Candidate,
  CandidateListResponse,
  Conference,
  ConferenceItem,
  ConferenceProgress,
} from "../api/types";
import { ConferenceWorkspacePage } from "./ConferenceWorkspacePage";

function buildSummary() {
  return {
    total_items: 2,
    quoted_items: 2,
    unquoted_items: 0,
    quoted_decided: 0,
    quoted_pending: 2,
    official_verified: 0,
    base_change_alerts: 0,
    selected_for_search_count: 2,
    by_search_status: { CANDIDATES_AVAILABLE: 1, SEARCH_ERROR: 1 },
    by_review_status: { AWAITING_REVIEW: 2 },
    by_decision_type: { PENDING: 2 },
    by_decision_type_quoted: { PENDING: 2 },
  };
}

function buildConference(): Conference {
  return {
    id: "conf-1",
    name: "Conferência Teste",
    source_filename: "teste.xlsx",
    source_system: "generic_excel",
    conference_domain: "MEDICATIONS",
    status: "IN_REVIEW",
    total_items: 2,
    quoted_items: 2,
    incomplete_items: 0,
    search_total: 2,
    search_processed: 1,
    search_running: false,
    last_base_updated_at: "12/01/2026 19:00:00",
    imported_at: "2026-12-08T10:00:00Z",
    updated_at: "2026-12-08T10:00:00Z",
    summary: buildSummary(),
  };
}

function buildItem(overrides: Partial<ConferenceItem>): ConferenceItem {
  return {
    id: "item-1",
    conference_id: "conf-1",
    row_order: 1,
    source_sheet_name: "Plan1",
    source_row_number: 2,
    item_number: "016",
    item_number_generated: false,
    has_duplicate_item_number: false,
    description: "ALENDRONATO DE SÓDIO 70 MG COMPRIMIDO",
    unit: "CP",
    quantity: "1000",
    offered_brand: "Delta",
    original_offered_brand: "Delta",
    brand_divergence_status: null,
    candidates_brand_warning: null,
    unit_price: "2.8",
    extra_manufacturer: null,
    extra_model: null,
    extra_commercial_code: null,
    is_quoted: true,
    has_incomplete_data: false,
    selected_for_search: true,
    item_domain: "MEDICATION",
    search_status: "SEARCH_ERROR",
    search_terms_used: "medicamento=[ALENDRONATO]; marca=[Delta]",
    search_error: "'concentration_and_dose'",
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
    selected_presentation_registration_number: null,
    selected_presentation_id: null,
    selected_presentation_description: null,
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
    ...overrides,
  };
}

function buildProgress(): ConferenceProgress {
  return {
    conference_id: "conf-1",
    status: "IN_REVIEW",
    search_running: false,
    search_total: 2,
    search_processed: 1,
    search_pending: 0,
    summary: buildSummary(),
  };
}

function buildDrugCandidate(itemId: string): Candidate {
  return {
    id: "cand-1",
    item_id: itemId,
    rank_order: 1,
    candidate_domain: "MEDICATION",
    registration_number: "142590006",
    process_number: "",
    commercial_name: "DORMEC",
    technical_name: "acido acetilsalicilico",
    risk_class: "Similar",
    holder_cnpj: "08055634000153",
    holder_name: "IMEC - INDÚSTRIA DE MEDICAMENTOS CUSTÓDIA LTDA",
    manufacturers: [],
    models: [],
    publication_date: null,
    validity_raw: "Ativo",
    validity_date: null,
    is_indeterminate_validity: true,
    source_updated_at: "12/01/2026 19:00:00",
    match_evidences: ["Princípio ativo compatível"],
    official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
    official_detail_url: null,
    official_url_verified: false,
    extra_details: {
      domain: "MEDICATION",
      classification: "SIMILAR",
      classification_label: "Similar",
      ingredient_match_status: "MATCH",
      commercial_match_status: "MATCH",
      commercial_match_label: "Correspondência comercial",
      commercial_group: "MATCHED_LAB_OR_BRAND",
      commercial_evidence: [],
      commercial_is_ambiguous: false,
      commercial_ambiguity_reason: null,
      registration_status: "Ativo",
      registration_status_label: "Ativo",
      registration_statuses_all: ["Ativo"],
      has_status_divergence: false,
      data_divergences: [],
      presentations_table_available: true,
      presentations_available: true,
      presentations_status: "AVAILABLE",
      presentations_status_label: "Disponível",
      historical_presentations_only: false,
      concentration_summary: "100 mg",
      pharmaceutical_form_summary: "COMPRIMIDO",
      summary_presentation_description: "100 MG COM CT 20 STR X 10",
      summary_presentation_registration_number: "1425900060065",
      has_multiple_equally_relevant_presentations: false,
      equally_relevant_presentations_count: 0,
      matched_presentation: null,
      presentations: [
        {
          presentation_id: "pres-1",
          presentation_registration_number: "1425900060065",
          ggrem_code: null,
          original_description: "100 MG COM CT 20 STR X 10",
          source_origin: "CMED_ANVISA_CSV",
          source_version: "cmed_ta_preco_2026-10-09",
          is_historical: false,
          commercialization_status: "Ativa na CMED",
          absent_from_latest_source: false,
          compatibility_status: "PARCIAL",
          compatibility_label: "Compatibilidade parcial",
          compatible_attributes: [],
          incompatible_attributes: [],
          ambiguous_attributes: [],
          unknown_attributes: [],
          extracted_summary: {},
          evidences: [],
        },
      ],
      query_extracted: {
        active_ingredients: ["acido acetilsalicilico"],
        ingredient_hypotheses: [],
        concentrations: ["100 mg"],
        pharmaceutical_form: "COMPRIMIDO",
        administration_route: "ORAL",
        unknown_attributes: [],
        ambiguities: [],
        is_medication_likely: true,
      },
      source_origin: "CMED_ANVISA_CSV",
      source_origin_label: "CMED / ANVISA",
      requires_human_review: false,
      is_regulatory_equivalence: false,
      auto_selected: false,
    },
  };
}

function renderWorkspace(initialPath = "/conferences/conf-1") {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route path="/conferences/:conferenceId" element={<ConferenceWorkspacePage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("ConferenceWorkspacePage states and selection safety", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(conferencesApi, "getConference").mockResolvedValue(buildConference());
    vi.spyOn(conferencesApi, "getConferenceProgress").mockResolvedValue(buildProgress());
    vi.spyOn(operationalMemoryApi, "getConferenceItemOperationalReferences").mockResolvedValue({
      available: true,
      unavailable_reason: null,
      operational_product: null,
      recommended_references: [],
      unreviewed_references: [],
      conflicting_references: [],
    } as never);
  });

  it("renders SEARCH_ERROR distinctly without using 'Sem registro'", async () => {
    const errorItem = buildItem({ id: "item-16", item_number: "016", search_status: "SEARCH_ERROR" });
    vi.spyOn(conferencesApi, "listAllConferenceItems").mockResolvedValue([errorItem]);
    vi.spyOn(conferencesApi, "getConferenceItem").mockResolvedValue(errorItem);
    vi.spyOn(conferencesApi, "listItemCandidates").mockResolvedValue({
      item_id: "item-16",
      total_found: 0,
      evaluated_count: 0,
      retrieved_count: 0,
      stored_candidates: 0,
      page: 1,
      page_size: 100,
      count: 0,
      candidates: [],
    });

    renderWorkspace();

    await waitFor(() => {
      expect(screen.getAllByText(/Pesquisa com falha/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/concentration_and_dose/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Repetir busca$/i })).toBeInTheDocument();
    expect(screen.queryByText(/Sem registro/i)).not.toBeInTheDocument();
  });

  it("renders AWAITING_SEARCH state distinctly with start search action", async () => {
    const awaitingItem = buildItem({
      id: "item-20",
      item_number: "020",
      search_status: "AWAITING_SEARCH",
      search_error: null,
    });
    vi.spyOn(conferencesApi, "listAllConferenceItems").mockResolvedValue([awaitingItem]);
    vi.spyOn(conferencesApi, "getConferenceItem").mockResolvedValue(awaitingItem);
    vi.spyOn(conferencesApi, "listItemCandidates").mockResolvedValue({
      item_id: "item-20",
      total_found: 0,
      evaluated_count: 0,
      retrieved_count: 0,
      stored_candidates: 0,
      page: 1,
      page_size: 100,
      count: 0,
      candidates: [],
    });

    renderWorkspace();

    await waitFor(() => {
      expect(screen.getAllByText(/Pesquisa ainda não realizada/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByRole("button", { name: /Pesquisar este item/i })).toBeInTheDocument();
    expect(screen.queryByText(/Sem registro/i)).not.toBeInTheDocument();
  });

  it("displays clarified evaluated vs stored counters and does not show saved state when API save fails", async () => {
    const cand = buildDrugCandidate("item-2");
    const item = buildItem({
      id: "item-2",
      item_number: "2",
      description: "ACIDO ACETILSALICÍLICO 100 MG COMPRIMIDO",
      offered_brand: "Imec",
      search_status: "CANDIDATES_AVAILABLE",
      search_error: null,
      candidate_count: 1316,
    });
    const listResponse: CandidateListResponse = {
      item_id: "item-2",
      total_found: 1316,
      evaluated_count: 1316,
      retrieved_count: 250,
      stored_candidates: 52,
      page: 1,
      page_size: 100,
      count: 1,
      candidates: [cand],
    };

    vi.spyOn(conferencesApi, "listAllConferenceItems").mockResolvedValue([item]);
    vi.spyOn(conferencesApi, "getConferenceItem").mockResolvedValue(item);
    vi.spyOn(conferencesApi, "listItemCandidates").mockResolvedValue(listResponse);
    vi.spyOn(conferencesApi, "saveItemDecision").mockRejectedValue(
      new Error("Falha ao persistir decisão"),
    );

    renderWorkspace();

    await waitFor(() => {
      expect(screen.getByText(/52 candidatos disponibilizados/i)).toBeInTheDocument();
    });
    expect(screen.queryByTestId("search-scope-details")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Alcance da busca/i }));
    expect(screen.getByTestId("search-scope-details")).toHaveTextContent(/1\.316/);
    expect(screen.getByTestId("search-scope-details")).toHaveTextContent(/250/);

    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockRejectedValue(new Error("denied")) },
      configurable: true,
    });
    fireEvent.click(screen.getByRole("button", { name: /Copiar número 142590006/i }));
    await waitFor(() => {
      expect(screen.getByText(/Falha ao copiar/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("candidate-select-circle-142590006"));

    await waitFor(() => {
      expect(screen.getByText(/Falha ao persistir decisão/i)).toBeInTheDocument();
    });
    expect(screen.queryByTestId("saved-decision-banner")).not.toBeInTheDocument();
  });

  it("skips out-of-scope item 12 in sequential and keyboard navigation, syncs sidebar scroll, and enforces explicit inclusion", async () => {
    const item11 = buildItem({
      id: "item-11",
      row_order: 11,
      item_number: "11",
      description: "ACIDO TRANEXAMICO 50 MG/ML",
      offered_brand: "HIPOLABOR",
      is_quoted: true,
      selected_for_search: true,
      search_status: "CANDIDATES_AVAILABLE",
      search_error: null,
      candidate_count: 1,
    });
    const item12 = buildItem({
      id: "item-12",
      row_order: 12,
      item_number: "12",
      description: "ACIDO TRICLOROACETICO 85% NAO COTADO",
      offered_brand: null,
      unit_price: null,
      is_quoted: false,
      selected_for_search: false,
      search_status: "CANDIDATES_AVAILABLE",
      search_error: null,
      candidate_count: 1,
    });
    const item13 = buildItem({
      id: "item-13",
      row_order: 13,
      item_number: "13",
      description: "ACIDO VALPROICO 250 MG",
      offered_brand: "BIOLAB",
      is_quoted: true,
      selected_for_search: true,
      search_status: "CANDIDATES_AVAILABLE",
      search_error: null,
      candidate_count: 1,
    });
    const allItems = [item11, item12, item13];
    const itemsMap: Record<string, ConferenceItem> = {
      "item-11": item11,
      "item-12": item12,
      "item-13": item13,
    };

    const scopeSummary = (included12: boolean) => ({
      total_items: 3,
      quoted_items: 2,
      quoted_decided: 0,
      quoted_pending: 2,
      unquoted_items: 1,
      official_verified: 0,
      base_change_alerts: 0,
      selected_for_search_count: included12 ? 3 : 2,
      selected_awaiting_search: 0,
      selected_search_error: 0,
      in_scope_items: included12 ? 3 : 2,
      out_of_scope_items: included12 ? 0 : 1,
      in_scope_decided: 0,
      in_scope_pending: included12 ? 3 : 2,
      out_of_scope_decided: 0,
      in_scope_pending_revision: 0,
      in_scope_no_candidates: 0,
      by_search_status: { CANDIDATES_AVAILABLE: 3 },
      by_review_status: { AWAITING_REVIEW: 3 },
      by_decision_type: { PENDING: 3 },
      by_decision_type_quoted: { PENDING: 2 },
      by_decision_type_in_scope: { PENDING: included12 ? 3 : 2 },
    });

    vi.spyOn(conferencesApi, "getConference").mockResolvedValue({
      ...buildConference(),
      total_items: 3,
      quoted_items: 2,
      summary: scopeSummary(false),
    });
    const progressSpy = vi
      .spyOn(conferencesApi, "getConferenceProgress")
      .mockResolvedValue({
        conference_id: "conf-1",
        status: "IN_REVIEW",
        search_running: false,
        search_total: 2,
        search_processed: 2,
        search_pending: 0,
        summary: scopeSummary(false),
      });
    vi.spyOn(conferencesApi, "listAllConferenceItems").mockResolvedValue(allItems);
    vi.spyOn(conferencesApi, "getConferenceItem").mockImplementation(
      async (_confId, itemId) => itemsMap[itemId],
    );
    vi.spyOn(conferencesApi, "listItemCandidates").mockImplementation(
      async (_confId, itemId) => ({
        item_id: itemId,
        total_found: 1,
        evaluated_count: 1,
        retrieved_count: 1,
        stored_candidates: 1,
        page: 1,
        page_size: 100,
        count: 1,
        candidates: [buildDrugCandidate(itemId)],
      }),
    );
    const saveSpy = vi.spyOn(conferencesApi, "saveItemDecision");
    const updateSelSpy = vi
      .spyOn(conferencesApi, "updateItemsSearchSelection")
      .mockImplementation(async (_confId, _ids, selected) => {
        itemsMap["item-12"] = { ...item12, selected_for_search: selected };
        progressSpy.mockResolvedValue({
          conference_id: "conf-1",
          status: "IN_REVIEW",
          search_running: false,
          search_total: 3,
          search_processed: 3,
          search_pending: 0,
          summary: scopeSummary(selected),
        });
        return { updated: 1, selected_for_search: selected };
      });

    const scrollSpy = vi.fn();
    Element.prototype.scrollIntoView = scrollSpy;

    renderWorkspace("/conferences/conf-1?item=item-11");

    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 11");
    });

    // Progress reflects effective scope (2 items, not 3)
    expect(screen.getByTestId("completion-progress")).toHaveTextContent("0 de 2");

    // Sidebar defaults to in-scope only (item 12 hidden)
    const sidebar = screen.getByLabelText("Fila de itens para conferência");
    expect(sidebar).toHaveTextContent("ITEM 11");
    expect(sidebar).not.toHaveTextContent("ITEM 12");
    expect(sidebar).toHaveTextContent("ITEM 13");

    // Sequential forward skips 12 -> 13
    fireEvent.click(screen.getByRole("button", { name: /Próximo item/i }));
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 13");
    });
    expect(scrollSpy).toHaveBeenCalled();

    // Sequential inverse skips 12 -> 11
    fireEvent.click(screen.getByRole("button", { name: /Item anterior/i }));
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 11");
    });

    // Keyboard shortcut skips 12 -> 13 and back -> 11
    fireEvent.keyDown(window, { key: "ArrowDown", altKey: true });
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 13");
    });
    fireEvent.keyDown(window, { key: "ArrowUp", altKey: true });
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 11");
    });

    // Reopening sidebar triggers scroll sync
    scrollSpy.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /Recolher lista de itens/i }));
    fireEvent.click(screen.getByRole("button", { name: /Alternar barra lateral de itens/i }));
    await waitFor(() => {
      expect(scrollSpy).toHaveBeenCalled();
    });

    // Jumping directly to out-of-scope item 12 preserves active filter ("Em escopo")
    // and displays unambiguous out-of-scope banner blocking selection
    fireEvent.change(screen.getByLabelText("Ir ao item"), {
      target: { value: "12" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Ir$/i }));
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 12");
    });
    expect(screen.getByTestId("out-of-scope-banner")).toBeInTheDocument();
    expect(screen.getByTestId("candidate-select-circle-142590006")).toBeDisabled();
    fireEvent.click(screen.getByTestId("candidate-select-circle-142590006"));
    expect(saveSpy).not.toHaveBeenCalled();
    // Active filter stays "Em escopo" (item 12 still absent from sidebar)
    expect(
      screen.getByLabelText("Fila de itens para conferência"),
    ).not.toHaveTextContent("ITEM 12");

    // Out-of-scope tab shows item 12 explicitly
    fireEvent.click(screen.getByRole("button", { name: /Fora do escopo \(1\)/i }));
    expect(screen.getByLabelText("Fila de itens para conferência")).toHaveTextContent(
      "ITEM 12",
    );

    // Explicit inclusion unlocks item 12 and updates progress denominator to 3
    fireEvent.click(screen.getByTestId("include-in-scope-btn"));
    await waitFor(() => {
      expect(updateSelSpy).toHaveBeenCalledWith("conf-1", ["item-12"], true);
    });
    await waitFor(() => {
      expect(screen.queryByTestId("out-of-scope-banner")).not.toBeInTheDocument();
    });
    expect(screen.getByTestId("completion-progress")).toHaveTextContent("0 de 3");
  });

  it("does not scroll sidebar when current item is already visible inside container", async () => {
    const item = buildItem({
      id: "item-1",
      item_number: "1",
      search_status: "CANDIDATES_AVAILABLE",
      search_error: null,
    });
    vi.spyOn(conferencesApi, "listAllConferenceItems").mockResolvedValue([item]);
    vi.spyOn(conferencesApi, "getConferenceItem").mockResolvedValue(item);
    vi.spyOn(conferencesApi, "listItemCandidates").mockResolvedValue({
      item_id: "item-1",
      total_found: 0,
      evaluated_count: 0,
      retrieved_count: 0,
      stored_candidates: 0,
      page: 1,
      page_size: 100,
      count: 0,
      candidates: [],
    });

    const scrollSpy = vi.fn();
    Element.prototype.scrollIntoView = scrollSpy;
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(
      function (this: Element) {
        if (this.getAttribute("aria-label") === "Fila de itens para conferência") {
          return {
            top: 100,
            bottom: 600,
            height: 500,
            left: 0,
            right: 280,
            width: 280,
            x: 0,
            y: 100,
            toJSON: () => ({}),
          } as DOMRect;
        }
        return {
          top: 150,
          bottom: 220,
          height: 70,
          left: 0,
          right: 280,
          width: 280,
          x: 0,
          y: 150,
          toJSON: () => ({}),
        } as DOMRect;
      },
    );

    renderWorkspace("/conferences/conf-1?item=item-1");
    await waitFor(() => {
      expect(screen.getByTestId("hero-item-number")).toHaveTextContent("Item 1");
    });
    expect(scrollSpy).not.toHaveBeenCalled();
  });
});
