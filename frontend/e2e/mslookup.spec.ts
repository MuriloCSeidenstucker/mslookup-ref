import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TMP_DIR = path.resolve(__dirname, ".tmp");
const FIXTURE_E2E = path.join(TMP_DIR, "proposta_e2e.xlsx");
const FIXTURE_220 = path.join(TMP_DIR, "proposta_220_itens.xlsx");

test.describe.serial("MSLookup E2E — Fluxo completo isolado", () => {
  let conferenceUrl = "";

  test("importa proposta, executa pesquisa em lote, valida candidatos, decisões, persistência e exportação", async ({
    page,
  }, testInfo) => {
    const confName = `Pregão E2E Nova Ponte ${testInfo.project.name}`;
    await page.goto("/conferences/new");
    await page.getByLabel(/nome da conferência/i).fill(confName);
    await page.locator('input[type="file"]').setInputFiles(FIXTURE_E2E);
    await page.getByRole("button", { name: /importar proposta/i }).click();

    await expect(page.getByText("Proposta importada")).toBeVisible();
    await expect(page.getByText("Sistema identificado:")).toContainText("digitagrp");

    await page
      .getByRole("button", { name: /iniciar pesquisa na base anvisa/i })
      .click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);
    conferenceUrl = page.url();

    // Wait for item 1 candidates to appear
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(
      page.getByRole("heading", { name: /1 registro encontrado para este produto/i }),
    ).toBeVisible({ timeout: 20_000 });

    // Verify zero horizontal overflow
    const hasHorizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasHorizontalOverflow).toBe(false);

    // Candidate starts collapsed; expanding does NOT select it
    await expect(page.getByText("01.057.428/0001-33")).not.toBeVisible();
    await page.getByRole("button", { name: /expandir detalhes/i }).click();
    await expect(page.getByText("CNPJ: 01.057.428/0001-33")).toBeVisible();
    await expect(page.getByTestId("candidate-selection-panel")).not.toBeVisible();

    // Select candidate -> test save failure preservation -> then succeed
    await page.getByRole("button", { name: /selecionar registro/i }).click();
    await expect(page.getByTestId("candidate-selection-panel")).toBeVisible();
    await page.getByLabel(/observações internas/i).fill("Observação preservada");

    // Simulate transient save failure once
    await page.route("**/items/*/decision", async (route) => {
      if (route.request().method() === "PUT") {
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({
            errors: [{ title: "Internal Server Error", detail: "Falha simulada de rede." }],
          }),
        });
      } else {
        await route.continue();
      }
    });
    await page.getByRole("button", { name: /salvar e avançar/i }).click();
    await expect(page.getByRole("alert")).toContainText("Falha simulada");
    await expect(page.getByLabel(/observações internas/i)).toHaveValue("Observação preservada");

    // Unroute and save successfully
    await page.unroute("**/items/*/decision");
    await page.getByRole("button", { name: /salvar e avançar/i }).click();

    // Should advance to Item 2 (no candidates)
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await expect(
      page.getByRole("heading", { name: /nenhum candidato encontrado/i }).first(),
    ).toBeVisible({ timeout: 15_000 });

    // Complementary search on Item 2 (search for 'pinca')
    await page.getByLabel(/termos do produto/i).fill("pinca");
    await page.getByRole("button", { name: /pesquisar novamente/i }).click();
    await expect(page.getByText("PINCA ANATOMICA KOLPLAST")).toBeVisible();

    // Manual RDC exemption on Item 2 (requires justification; RDC alone must fail)
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("button", { name: "Isenção ou dispensa" }).click();
    await dialog.getByLabel(/rdc, in ou fundamentação/i).fill("RDC 751/2022");
    await dialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(dialog.getByRole("alert")).toContainText(/justificativa é obrigatória/i);

    await dialog
      .getByLabel(/justificativa \*/i)
      .fill("Produto dispensado conforme fundamentação técnica.");
    await dialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("Isento / Dispensado");

    // Reload page and confirm persistence from backend
    await page.reload();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("Isento / Dispensado");

    // Advance to Item 3 (long description + 25 candidates with pagination)
    await page.getByRole("button", { name: /^próximo$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 3");
    await expect(
      page.getByRole("heading", { name: /25 registros encontrados para este produto/i }),
    ).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /carregar mais registros/i }).click();
    await expect(page.getByText("CATETER PERIFERICO MEDPLUS MODELO 25")).toBeVisible();

    // Select candidate on Item 3 as NOTIFIED and save & advance
    await page
      .getByTestId("candidate-card-90000000001")
      .getByRole("button", { name: /expandir detalhes/i })
      .click();
    await page
      .getByTestId("candidate-card-90000000001")
      .getByRole("button", { name: /selecionar registro/i })
      .click();
    await page.getByRole("button", { name: "Notificação Anvisa" }).click();
    await page.getByRole("button", { name: /salvar e avançar/i }).click();

    // Item 4: Manual registration NOT in local base
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 4");
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog4 = page.getByRole("dialog");
    await dialog4.getByLabel(/número de regularização \*/i).fill("99999999999");
    await dialog4.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Registro manual não localizado na base local",
    );

    // Go to Item 5 via "Próximo" and skip it (single skip action)
    await page.getByRole("button", { name: /^próximo$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 5");
    await page.getByRole("button", { name: /pular item/i }).click();

    // Go to Review & Export while Item 5 is still pending -> partial export OK, finalize blocked
    await page.getByRole("link", { name: /revisão e exportação/i }).click();
    await expect(page.getByText(/itens cotados ainda pendentes \(1\)/i)).toBeVisible();

    const partialDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: /exportar parcial/i }).click();
    const partialDownload = await partialDownloadPromise;
    expect(partialDownload.suggestedFilename()).toMatch(/\.xlsx$/);

    await page.getByRole("button", { name: /finalizar conferência/i }).click();
    await expect(page.getByRole("alert")).toContainText(/itens cotados pendentes/i);

    // Fix Item 5 directly from pending list -> then finalize & export complete (Item 6 is unquoted and must NOT block!)
    await page.getByRole("link", { name: /^conferir$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 5");
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog5 = page.getByRole("dialog");
    await dialog5.getByRole("button", { name: "Não aplicável" }).click();
    await dialog5.getByLabel(/justificativa \*/i).fill("Não sujeito a registro de dispositivo.");
    await dialog5.getByRole("button", { name: "Salvar decisão" }).click();

    // Correct Item 1 decision to verify editing previous decision
    await page.getByRole("button", { name: /ver lista de itens/i }).click();
    const listDialog = page.getByRole("dialog");
    await listDialog.getByText(/seringa descartável 10ml/i).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await page.getByRole("button", { name: /corrigir decisão/i }).click();
    const editDialog = page.getByRole("dialog");
    await editDialog.getByLabel(/observações internas/i).fill("Decisão revisada");
    await editDialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(editDialog).not.toBeVisible();

    // Finalize & export complete
    await page.getByRole("link", { name: /revisão e exportação/i }).click();
    await page.getByRole("button", { name: /finalizar conferência/i }).click();
    await expect(page.getByText(/conferência finalizada/i)).toBeVisible();

    const completeDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: /exportar proposta completa/i }).click();
    const completeDownload = await completeDownloadPromise;
    expect(completeDownload.suggestedFilename()).toMatch(/\.xlsx$/);

    // Confirm resume from home page
    await page.goto("/");
    const confCard = page.locator("article", { hasText: confName });
    await expect(confCard).toBeVisible();
    await expect(confCard.getByText("Finalizada")).toBeVisible();
    expect(conferenceUrl).toContain("/conferences/");
  });

  test("suporta conferência com centenas de itens e consulta individual", async ({
    page,
  }, testInfo) => {
    await page.goto("/conferences/new");
    await page.getByLabel(/nome da conferência/i).fill(`Lote 220 Itens ${testInfo.project.name}`);
    await page.locator('input[type="file"]').setInputFiles(FIXTURE_220);
    await page.getByRole("button", { name: /importar proposta/i }).click();
    await expect(page.getByText("220")).toBeVisible();

    await page
      .getByRole("button", { name: /iniciar pesquisa na base anvisa/i })
      .click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);

    await page.getByRole("button", { name: /ver lista de itens/i }).click();
    const listDialog = page.getByRole("dialog");
    await listDialog.getByPlaceholder(/buscar por número/i).fill("215");
    await expect(listDialog.getByText("Item 215")).toBeVisible();
    await listDialog.getByText("Item 215").click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 215");

    // Individual lookup: Medical Devices & Drugs (with null active_ingredient)
    await page.goto("/lookup");
    await page.getByLabel(/termos do produto/i).fill("pinca");
    await page.getByRole("button", { name: /consultar dispositivos/i }).click();
    await expect(page.getByText("PINCA ANATOMICA KOLPLAST")).toBeVisible();

    await page.getByRole("button", { name: "Medicamentos" }).click();
    await page.getByLabel(/nome do medicamento/i).fill("DIPIRONA");
    await page.getByRole("button", { name: /consultar medicamentos/i }).click();
    await expect(page.getByText("DIPIRONA SODICA")).toBeVisible();
    await expect(page.getByText(/não informado na base oficial/i)).toBeVisible();
  });
});
