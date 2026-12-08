import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as conferencesApi from "../api/conferences";
import type { Conference, ProposalImportPreviewResponse } from "../api/types";
import { NewConferencePage } from "./NewConferencePage";

vi.mock("../api/conferences", async () => {
  const actual = await vi.importActual<typeof import("../api/conferences")>(
    "../api/conferences",
  );
  return {
    ...actual,
    previewConferenceExcel: vi.fn(),
    importConferenceExcel: vi.fn(),
    listAllConferenceItems: vi.fn(),
    startConferenceSearch: vi.fn(),
  };
});

const MOCK_PREVIEW: ProposalImportPreviewResponse = {
  file_sha256: "abc123sha",
  preview_token: "tok123",
  filename: "planilha_generica.xlsx",
  source_system: "generic",
  can_confirm: true,
  requires_manual_intervention: false,
  effective_config: {
    sheet_name: "Itens",
    header_row: 4,
    column_mapping: {
      description: 0,
      item_number: null,
      brand: null,
      manufacturer: null,
      quantity: null,
      unit: null,
      price: null,
      model: null,
      commercial_code: null,
    },
    search_selection_mode: "ALL_ITEMS",
    selected_rows: [],
    generate_missing_item_numbers: true,
    included_doubtful_rows: [],
    number_convention: "AUTO",
    conference_domain: "MEDICAL_DEVICES",
  },
  sheets: [
    {
      name: "Capa",
      index: 0,
      is_active: true,
      row_count: 2,
      col_count: 1,
      detected_header_row: null,
      score: 0,
      is_recommended: false,
      source_system_hint: "generic",
      reason: "Sem cabeçalho compatível detectado",
    },
    {
      name: "Itens",
      index: 1,
      is_active: false,
      row_count: 6,
      col_count: 1,
      detected_header_row: 4,
      score: 65,
      is_recommended: true,
      source_system_hint: "generic",
      reason: "Cabeçalho na linha 4 (Descrição do produto) • ~2 linhas",
    },
  ],
  header_candidates: [4],
  columns: [
    {
      col_index: 0,
      column_letter: "A",
      raw_header: "Especificação",
      normalized_header: "especificacao",
      mapped_field: "description",
      confidence: "high",
      ambiguous_candidates: [],
    },
  ],
  summary: {
    total_items: 2,
    selected_for_search_items: 2,
    quoted_items: 0,
    unquoted_items: 2,
    incomplete_items: 0,
    ignored_rows_count: 1,
    doubtful_rows_count: 0,
    generated_item_numbers_count: 2,
    missing_item_numbers_count: 2,
    duplicate_item_numbers_count: 0,
    ambiguous_numbers_count: 0,
  },
  sample_items: [
    {
      row_order: 1,
      excel_row: 5,
      source_sheet_name: "Itens",
      item_number: "1",
      item_number_generated: true,
      is_duplicate_item_number: false,
      description: "SERINGA DESCARTAVEL 10ML",
      unit: null,
      quantity: null,
      offered_brand: null,
      unit_price: null,
      extra_manufacturer: null,
      extra_model: null,
      extra_commercial_code: null,
      is_quoted: false,
      selected_for_search: true,
      has_incomplete_data: false,
      warnings: [],
    },
  ],
  items: [
    {
      row_order: 1,
      excel_row: 5,
      source_sheet_name: "Itens",
      item_number: "1",
      item_number_generated: true,
      is_duplicate_item_number: false,
      description: "SERINGA DESCARTAVEL 10ML",
      unit: null,
      quantity: null,
      offered_brand: null,
      unit_price: null,
      extra_manufacturer: null,
      extra_model: null,
      extra_commercial_code: null,
      is_quoted: false,
      selected_for_search: true,
      has_incomplete_data: false,
      warnings: [],
    },
  ],
  ignored_rows: [
    {
      excel_row: 1,
      reason_code: "PRE_HEADER_TITLE",
      reason: "Linha anterior ao cabeçalho",
      raw_preview: "PREFEITURA TESTE",
    },
  ],
  doubtful_rows: [],
  ambiguities: [
    {
      code: "GENERATED_ITEM_NUMBERS",
      severity: "warning",
      message: "Numeração sequencial será gerada automaticamente para 2 itens.",
      field: "item_number",
    },
  ],
  duplicate_item_numbers: [],
};

const MOCK_IMPORTED: Conference = {
  id: "conf-gen-1",
  name: "Conferencia Generica",
  source_filename: "planilha_generica.xlsx",
  source_system: "generic",
  source_sheet_name: "Itens",
  header_row_number: 4,
  conference_domain: "MEDICAL_DEVICES",
  status: "IMPORTED",
  total_items: 2,
  quoted_items: 0,
  incomplete_items: 0,
  search_total: 0,
  search_processed: 0,
  search_running: false,
  last_base_updated_at: null,
  imported_at: "2026-12-08T10:00:00Z",
  updated_at: "2026-12-08T10:00:00Z",
  summary: {
    total_items: 2,
    quoted_items: 0,
    quoted_decided: 0,
    quoted_pending: 0,
    unquoted_items: 2,
    official_verified: 0,
    base_change_alerts: 0,
    selected_for_search_count: 2,
    selected_awaiting_search: 2,
    selected_search_error: 0,
    by_search_status: { AWAITING_SEARCH: 2 },
    by_review_status: { AWAITING_REVIEW: 2 },
    by_decision_type: { PENDING: 2 },
  },
};

describe("NewConferencePage flexible import preview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(conferencesApi.previewConferenceExcel).mockResolvedValue(MOCK_PREVIEW);
    vi.mocked(conferencesApi.importConferenceExcel).mockResolvedValue(MOCK_IMPORTED);
  });

  it("loads preview on file selection, allows structure adjustments, and confirms with preview token", async () => {
    const { container } = render(
      <MemoryRouter>
        <NewConferencePage />
      </MemoryRouter>,
    );

    expect(
      screen.getByText(/ou uma planilha genérica com descrições de produtos/i),
    ).toBeInTheDocument();

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const testFile = new File(["dummy"], "planilha_generica.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.change(fileInput, { target: { files: [testFile] } });

    await screen.findByText("Estrutura identificada");
    expect(screen.getByText("SERINGA DESCARTAVEL 10ML")).toBeInTheDocument();
    expect(
      screen.getByText(/Numeração sequencial será gerada automaticamente/i),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /Ajustar aba, cabeçalho e colunas/i }),
    );
    expect(screen.getByLabelText("Aba da planilha")).toHaveValue("Itens");
    expect(screen.getByLabelText("Linha do cabeçalho")).toHaveValue(4);

    fireEvent.click(screen.getByRole("button", { name: /Importar proposta/i }));

    await screen.findByText("Proposta importada");
    expect(conferencesApi.importConferenceExcel).toHaveBeenCalledWith(
      testFile,
      "",
      "MEDICAL_DEVICES",
      expect.objectContaining({
        sheet_name: "Itens",
        header_row: 4,
        expected_file_sha256: "abc123sha",
        preview_token: "tok123",
      }),
    );
    expect(
      screen.getByText((_, el) => el?.textContent === "2 itens selecionados para pesquisa automática."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Iniciar pesquisa na base ANVISA/i }),
    ).toBeEnabled();
  });

  it("automatically expands column mapping when description column is missing", async () => {
    vi.mocked(conferencesApi.previewConferenceExcel).mockResolvedValueOnce({
      ...MOCK_PREVIEW,
      can_confirm: false,
      requires_manual_intervention: true,
      effective_config: {
        ...MOCK_PREVIEW.effective_config,
        column_mapping: {
          ...MOCK_PREVIEW.effective_config.column_mapping,
          description: null,
        },
      },
      summary: { ...MOCK_PREVIEW.summary, total_items: 0, selected_for_search_items: 0 },
      sample_items: [],
      items: [],
      ambiguities: [
        {
          code: "MISSING_DESCRIPTION_COLUMN",
          severity: "blocking",
          field: "description",
          message: "Nenhuma coluna de Descrição do produto foi reconhecida automaticamente.",
        },
      ],
    });

    const { container } = render(
      <MemoryRouter>
        <NewConferencePage />
      </MemoryRouter>,
    );

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const testFile = new File(["dummy"], "sem_desc.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.change(fileInput, { target: { files: [testFile] } });

    await screen.findByText(/Nenhuma coluna de Descrição do produto/i);
    expect(screen.getByLabelText("Coluna para Descrição do produto")).toBeVisible();
    expect(screen.getByRole("button", { name: /Importar proposta/i })).toBeDisabled();

    await waitFor(() => {
      expect(conferencesApi.previewConferenceExcel).toHaveBeenCalledTimes(1);
    });
  });
});
