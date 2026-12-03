import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as conferencesApi from "../api/conferences";
import type { Conference } from "../api/types";
import { HomePage } from "./HomePage";

vi.mock("../api/conferences", async () => {
  const actual = await vi.importActual<typeof import("../api/conferences")>(
    "../api/conferences",
  );
  return {
    ...actual,
    listConferences: vi.fn(),
    renameConference: vi.fn(),
    deleteConference: vi.fn(),
  };
});

const CONF_NOVA_PONTE: Conference = {
  id: "conf-np",
  name: "PP 058/2026 — Nova Ponte",
  source_filename: "nova_ponte.xlsx",
  source_system: "digitagrp",
  status: "IN_REVIEW",
  total_items: 831,
  quoted_items: 607,
  incomplete_items: 1,
  search_total: 607,
  search_processed: 607,
  search_running: false,
  last_base_updated_at: "12/01/2026 19:00:00",
  imported_at: "2026-12-02T12:00:00Z",
  updated_at: "2026-12-02T12:00:00Z",
  summary: null,
};

const CONF_TESTE: Conference = {
  ...CONF_NOVA_PONTE,
  id: "conf-test",
  name: "Conferencia Teste Temporaria",
  source_filename: "teste.xlsx",
  total_items: 5,
  quoted_items: 4,
};

describe("HomePage contextual actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(conferencesApi.listConferences).mockResolvedValue([
      CONF_NOVA_PONTE,
      CONF_TESTE,
    ]);
  });

  it("opens contextual menu with open, rename, and delete actions", async () => {
    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );

    await screen.findByText("Conferencia Teste Temporaria");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Ações da conferência Conferencia Teste Temporaria",
      }),
    );

    expect(
      screen.getByRole("menuitem", { name: "Abrir conferência" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Importar resultados" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Renomear conferência" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Excluir conferência" }),
    ).toBeInTheDocument();
  });

  it("exibe botão Iniciar pesquisa quando há itens aguardando pesquisa", async () => {
    vi.mocked(conferencesApi.listConferences).mockResolvedValue([
      {
        ...CONF_NOVA_PONTE,
        status: "IMPORTED",
        summary: {
          total_items: 10,
          quoted_items: 8,
          quoted_decided: 0,
          quoted_pending: 8,
          official_verified: 0,
          base_change_alerts: 0,
          by_search_status: { AWAITING_SEARCH: 8 },
          by_review_status: { AWAITING_REVIEW: 10 },
          by_decision_type: { PENDING: 10 },
        },
      },
    ]);

    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );

    expect(await screen.findByText("8 não pesquisados")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /iniciar pesquisa/i })).toBeInTheDocument();
  });

  it("renames a conference and updates the list immediately", async () => {
    vi.mocked(conferencesApi.renameConference).mockResolvedValue({
      ...CONF_TESTE,
      name: "Conferencia Renomeada",
    });

    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );

    await screen.findByText("Conferencia Teste Temporaria");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Ações da conferência Conferencia Teste Temporaria",
      }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Renomear conferência" }));

    const input = screen.getByLabelText("Nome da conferência");
    fireEvent.change(input, { target: { value: "Conferencia Renomeada" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar nome" }));

    await waitFor(() => {
      expect(conferencesApi.renameConference).toHaveBeenCalledWith(
        "conf-test",
        "Conferencia Renomeada",
      );
    });
    expect(await screen.findByText("Conferencia Renomeada")).toBeInTheDocument();
    expect(screen.getByText("PP 058/2026 — Nova Ponte")).toBeInTheDocument();
  });

  it("preserves conference when deletion fails and removes it on success", async () => {
    vi.mocked(conferencesApi.deleteConference)
      .mockRejectedValueOnce(new Error("Falha simulada ao excluir."))
      .mockResolvedValueOnce({ deleted: true, id: "conf-test" });

    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );

    await screen.findByText("Conferencia Teste Temporaria");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Ações da conferência Conferencia Teste Temporaria",
      }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Excluir conferência" }));

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Conferencia Teste Temporaria");
    expect(dialog).toHaveTextContent(/permanente/i);

    fireEvent.click(screen.getByRole("button", { name: "Excluir conferência" }));
    expect(await screen.findByText("Falha simulada ao excluir.")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Conferencia Teste Temporaria" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Excluir conferência" }));

    await waitFor(() => {
      expect(
        screen.queryByText("Conferencia Teste Temporaria"),
      ).not.toBeInTheDocument();
    });
    expect(screen.getByText("PP 058/2026 — Nova Ponte")).toBeInTheDocument();
  });
});
