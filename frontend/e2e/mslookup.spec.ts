import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TMP_DIR = path.resolve(__dirname, ".tmp");
const FIXTURE_E2E = path.join(TMP_DIR, "proposta_e2e.xlsx");
const FIXTURE_220 = path.join(TMP_DIR, "proposta_220_itens.xlsx");

test.describe.serial("MSLookup E2E — Fluxo completo isolado", () => {
  let conferenceUrl = "";

  test("importa proposta, executa pesquisa em lote, seleção direta e avanço, definições manuais, persistência e exportação livre", async ({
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

    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(
      page.getByRole("heading", { name: /1 registro encontrado para este produto/i }),
    ).toBeVisible({ timeout: 20_000 });

    const hasHorizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasHorizontalOverflow).toBe(false);

    // Candidate starts collapsed; expanding does NOT select it
    await expect(page.getByText("01.057.428/0001-33")).not.toBeVisible();
    await page.getByRole("button", { name: /expandir detalhes/i }).click();
    await expect(page.getByText("CNPJ: 01.057.428/0001-33")).toBeVisible();

    // Simulate transient save failure on direct "Selecionar e avançar": must stay on Item 1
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
    await page.getByRole("button", { name: /selecionar e avançar/i }).click();
    await expect(page.getByRole("alert")).toContainText("Falha simulada");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");

    // Unroute and succeed directly -> advances automatically to Item 2
    await page.unroute("**/items/*/decision");
    await page.getByRole("button", { name: /selecionar e avançar/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await expect(
      page.getByRole("heading", { name: /nenhum candidato encontrado/i }).first(),
    ).toBeVisible({ timeout: 15_000 });

    // Complementary search on Item 2 (search for 'pinca')
    await page.getByLabel(/termos do produto/i).fill("pinca");
    await page.getByRole("button", { name: /pesquisar novamente/i }).click();
    await expect(page.getByText("PINCA ANATOMICA KOLPLAST")).toBeVisible();

    // Manual EXEMPT with RDC only (NO mandatory justification)
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("button", { name: "Isento / Dispensado" }).click();
    await dialog.getByLabel(/rdc ou referência normativa/i).fill("RDC 751/2022");
    await expect(dialog.getByLabel(/texto que será exportado/i)).toHaveValue(
      "ISENTO — RDC 751/2022",
    );
    await dialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("ISENTO — RDC 751/2022");

    // Reload page and confirm persistence
    await page.reload();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("ISENTO — RDC 751/2022");

    // Advance to Item 3 (25 candidates pagination) and select directly as NOTIFIED
    await page.getByRole("button", { name: /^próximo$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 3");
    await expect(
      page.getByRole("heading", { name: /25 registros encontrados para este produto/i }),
    ).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /carregar mais registros/i }).click();
    await expect(page.getByText("CATETER PERIFERICO MEDPLUS MODELO 25")).toBeVisible();

    const candCard3 = page.getByTestId("candidate-card-90000000001");
    await candCard3.getByRole("button", { name: /expandir detalhes/i }).click();
    await candCard3.getByRole("button", { name: "Notificação" }).click();
    await candCard3.getByRole("button", { name: /selecionar e avançar/i }).click();

    // Item 4: Manual registration NOT in local base
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 4");
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog4 = page.getByRole("dialog");
    await dialog4.getByLabel(/número de regularização \*/i).fill("99999999999");
    await dialog4.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Registro manual não localizado na base local",
    );

    // Go to Item 5 and skip it
    await page.getByRole("button", { name: /^próximo$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 5");
    await page.getByRole("button", { name: /pular item/i }).click();

    // Go to Review & Export while Item 5 is still pending -> single "Gerar relatório Excel" allowed freely!
    await page.getByRole("link", { name: /revisão e exportação/i }).click();
    await expect(
      page.getByText(/existem 1 itens cotados pendentes\. o relatório será gerado/i),
    ).toBeVisible();

    const partialDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: /gerar relatório excel/i }).click();
    const partialDownload = await partialDownloadPromise;
    expect(partialDownload.suggestedFilename()).toMatch(/\.xlsx$/);

    // Navigate to pending items list from Review page
    await page.getByRole("link", { name: /ver itens pendentes/i }).click();
    const pendingListDialog = page.getByRole("dialog");
    await expect(pendingListDialog).toBeVisible();
    await pendingListDialog.getByText("Item 5").click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 5");

    // Define Item 5 as NOT_APPLICABLE without justification
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog5 = page.getByRole("dialog");
    await dialog5.getByRole("button", { name: "Não aplicável" }).click();
    await expect(dialog5.getByLabel(/texto que será exportado/i)).toHaveValue("NÃO APLICÁVEL");
    await dialog5.getByRole("button", { name: "Salvar decisão" }).click();

    // Edit Item 1 complementary notes via collapsible section
    await page.getByRole("button", { name: /ver lista de itens/i }).click();
    const listDialog = page.getByRole("dialog");
    await listDialog.getByText(/seringa descartável 10ml/i).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await page.getByRole("button", { name: /corrigir decisão/i }).click();
    const editDialog = page.getByRole("dialog");
    await editDialog.getByRole("button", { name: /informações complementares/i }).click();
    await editDialog.getByLabel(/observações/i).fill("Decisão revisada");
    await editDialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(editDialog).not.toBeVisible();

    // Return to Review & Export -> repeated export still works and status stays consistent
    await page.getByRole("link", { name: /revisão e exportação/i }).click();
    const completeDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: /gerar relatório excel/i }).click();
    const completeDownload = await completeDownloadPromise;
    expect(completeDownload.suggestedFilename()).toMatch(/\.xlsx$/);

    await page.goto("/");
    const confCard = page.locator("article", { hasText: confName });
    await expect(confCard).toBeVisible();
    expect(conferenceUrl).toContain("/conferences/");

    const renamedConfName = `${confName} Renomeada`;
    await page
      .getByRole("button", { name: `Ações da conferência ${confName}` })
      .click();
    await page.getByRole("menuitem", { name: "Renomear conferência" }).click();
    const renameDialog = page.getByRole("dialog");
    await renameDialog.getByLabel("Nome da conferência").fill(renamedConfName);
    await renameDialog.getByRole("button", { name: "Salvar nome" }).click();
    await expect(renameDialog).not.toBeVisible();
    await expect(page.locator("article", { hasText: renamedConfName })).toBeVisible();

    await page.reload();
    await expect(page.locator("article", { hasText: renamedConfName })).toBeVisible();

    await page
      .getByRole("button", { name: `Ações da conferência ${renamedConfName}` })
      .click();
    await page.getByRole("menuitem", { name: "Excluir conferência" }).click();
    const deleteDialog = page.getByRole("dialog");
    await expect(deleteDialog).toContainText(renamedConfName);
    await expect(deleteDialog).toContainText(/permanente/i);
    await deleteDialog.getByRole("button", { name: "Excluir conferência" }).click();
    await expect(deleteDialog).not.toBeVisible();
    await expect(page.locator("article", { hasText: renamedConfName })).toHaveCount(0);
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
