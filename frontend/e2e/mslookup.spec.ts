import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TMP_DIR = path.resolve(__dirname, ".tmp");
const FIXTURE_E2E = path.join(TMP_DIR, "proposta_e2e.xlsx");
const FIXTURE_220 = path.join(TMP_DIR, "proposta_220_itens.xlsx");
const FIXTURE_DISC = path.join(TMP_DIR, "proposta_descontinua_e2e.xlsx");
const FIXTURE_EXT = path.join(TMP_DIR, "resultados_externos_e2e.xlsx");
const FIXTURE_GENERIC = path.join(TMP_DIR, "proposta_generica_e2e.xlsx");

test.describe.serial("MSLookup E2E — Fluxo completo isolado", () => {
  let conferenceUrl = "";

  test("importa proposta, executa pesquisa em lote, seleção direta sem expandir, navegação sem alterar estado, salto exato e exportação", async ({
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
      page.getByRole("heading", { name: /1 candidato disponibilizado/i }),
    ).toBeVisible({ timeout: 20_000 });

    const hasHorizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasHorizontalOverflow).toBe(false);

    // Candidate starts collapsed; copy works without selecting
    await expect(page.getByText("01.057.428/0001-33")).not.toBeVisible();
    await page.getByRole("button", { name: /copiar número 80000000001/i }).click();
    await expect(page.getByTestId("saved-decision-banner")).toHaveCount(0);

    // Simulate transient save failure on direct circular selection: must stay on Item 1 without false selection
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
    await page.getByTestId("candidate-select-circle-80000000001").click();
    await expect(page.getByRole("alert")).toContainText("Falha simulada");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(page.getByTestId("saved-decision-banner")).toHaveCount(0);

    // Unroute and select directly via circular button WITHOUT expanding details -> stays on Item 1
    await page.unroute("**/items/*/decision");
    await page.getByTestId("candidate-select-circle-80000000001").click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 80000000001",
    );
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");

    // Reload page and confirm persistence
    await page.reload();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 80000000001",
    );

    // Toggle circular button again removes selection, then re-selects
    await page.getByTestId("candidate-select-circle-80000000001").click();
    await expect(page.getByTestId("saved-decision-banner")).toHaveCount(0);
    await page.getByTestId("candidate-select-circle-80000000001").click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("80000000001");

    // Navigate with "Próximo item" -> Item 2 (does NOT change Item 1 or mark PENDING_REVISION)
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await expect(
      page.getByRole("heading", { name: /nenhum candidato encontrado/i }).first(),
    ).toBeVisible({ timeout: 15_000 });

    // Complementary search box is visible and editable; search for 'pinca'
    await page.getByLabel(/termos do produto/i).fill("pinca");
    await page.getByLabel(/^marca$/i).fill("");
    await page.getByRole("button", { name: /^pesquisar$/i }).click();
    await expect(page.getByText("PINCA ANATOMICA KOLPLAST")).toBeVisible();

    // Manual EXEMPT with RDC only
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

    // Advance to Item 3 (25 candidates pagination) and inspect in drawer to save as NOTIFIED
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 3");
    await expect(
      page.getByRole("heading", { name: /25 candidatos disponibilizados/i }),
    ).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /carregar mais registros/i }).click();
    await expect(page.getByText("CATETER PERIFERICO MEDPLUS MODELO 25")).toBeVisible();

    const candCard3 = page.getByTestId("candidate-card-90000000001");
    await candCard3.getByRole("button", { name: /ver detalhes/i }).click();
    const drawer3 = page.getByTestId("candidate-detail-drawer");
    await expect(drawer3).toBeVisible();
    await drawer3.getByRole("button", { name: /^selecionar registro$/i }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText("90000000001");
    await page.getByRole("button", { name: /corrigir decisão/i }).click();
    const notifDialog = page.getByRole("dialog");
    await notifDialog.getByRole("button", { name: "Notificação Anvisa" }).click();
    await notifDialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Notificação ANVISA nº 90000000001",
    );

    // Navigate to Item 4 and enter manual registration NOT in local base
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 4");
    await page.getByRole("button", { name: /definir manualmente/i }).click();
    const dialog4 = page.getByRole("dialog");
    await dialog4.getByLabel(/número de regularização \*/i).fill("99999999999");
    await dialog4.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Número não localizado na base local",
    );

    // Navigate to Item 5 and back to Item 4 -> Item 5 remains PENDING without PENDING_REVISION
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 5");
    await page.getByRole("button", { name: /^item anterior$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 4");

    // Go to Review & Export while Item 5 is still pending -> export allowed freely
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

    // Jump directly to Item 1 via "Ir ao item" and edit notes
    await page.getByLabel(/ir ao item/i).fill("1");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await page.getByRole("button", { name: /corrigir decisão/i }).click();
    const editDialog = page.getByRole("dialog");
    await editDialog.getByRole("button", { name: /informações complementares/i }).click();
    await editDialog.getByLabel(/observações/i).fill("Decisão revisada");
    await editDialog.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(editDialog).not.toBeVisible();

    // Return to Review & Export -> repeated export still works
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

    await page
      .getByRole("button", { name: `Ações da conferência ${renamedConfName}` })
      .click();
    await page.getByRole("menuitem", { name: "Excluir conferência" }).click();
    const deleteDialog = page.getByRole("dialog");
    await deleteDialog.getByRole("button", { name: "Excluir conferência" }).click();
    await expect(deleteDialog).not.toBeVisible();
    await expect(page.locator("article", { hasText: renamedConfName })).toHaveCount(0);
  });

  test("retoma pesquisa em lote fora da importação, navega em numeração descontínua e importa resultados externos", async ({
    page,
  }, testInfo) => {
    const confName = `Descontinua E2E ${testInfo.project.name}`;
    await page.goto("/conferences/new");
    await page.getByLabel(/nome da conferência/i).fill(confName);
    await page.locator('input[type="file"]').setInputFiles(FIXTURE_DISC);
    await page.getByRole("button", { name: /importar proposta/i }).click();
    await expect(page.getByText("Proposta importada")).toBeVisible();

    // Leave without starting batch search
    await page.getByRole("button", { name: /abrir conferência sem pesquisar agora/i }).click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);

    // Go back to HomePage and verify "Iniciar pesquisa" is available there too
    await page.goto("/");
    const confCard = page.locator("article", { hasText: confName });
    await expect(confCard).toContainText("5 não pesquisados");
    await confCard.getByRole("button", { name: /iniciar pesquisa/i }).click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);

    await expect(
      page.getByTestId("hero-item-number"),
    ).toHaveText("Item 1");
    await expect(
      page.getByRole("heading", { name: /1 candidato disponibilizado/i }),
    ).toBeVisible({ timeout: 20_000 });

    await page.getByLabel(/ir ao item/i).fill("53");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByRole("alert")).toContainText('Item "53" não encontrado');
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");

    await page.getByLabel(/ir ao item/i).fill("54");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 54");
    await expect(page.getByTestId("sequence-position")).toHaveText("Posição 5 de 5");

    // External results import via Review & Export -> Preview -> Apply
    await page.getByRole("link", { name: /revisão e exportação/i }).click();
    await page.getByRole("button", { name: /importar resultados/i }).click();
    const extDialog = page.getByRole("dialog");
    await extDialog.locator('input[type="file"]').setInputFiles(FIXTURE_EXT);
    await extDialog.getByRole("button", { name: /analisar prévia/i }).click();

    await expect(extDialog).toContainText("Divergências de marca (1)");
    await expect(extDialog).toContainText("Ausentes da conferência");
    await extDialog.getByRole("button", { name: /confirmar e aplicar importação/i }).click();
    await expect(extDialog).toContainText("Decisões aplicadas: 4");
    await extDialog.getByRole("button", { name: "Concluir" }).click();

    // Verify imported decision preserved on Item 54 and re-search preserves decision
    await page.getByRole("link", { name: /voltar para a conferência/i }).click();
    await page.getByLabel(/ir ao item/i).fill("54");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 10237610014",
    );
    await page.getByRole("button", { name: /refinar pesquisa/i }).click();
    await page.getByRole("button", { name: /repetir busca automática/i }).click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 10237610014",
    );
  });

  test("suporta conferência com centenas de itens e consulta individual", async ({
    page,
  }, testInfo) => {
    await page.goto("/conferences/new");
    await page.getByLabel(/nome da conferência/i).fill(`Lote 220 Itens ${testInfo.project.name}`);
    await page.locator('input[type="file"]').setInputFiles(FIXTURE_220);
    await page.getByRole("button", { name: /importar proposta/i }).click();
    await expect(page.getByText("Proposta importada")).toBeVisible();
    await expect(page.getByText("220", { exact: true })).toBeVisible();

    await page
      .getByRole("button", { name: /iniciar pesquisa na base anvisa/i })
      .click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);

    await page.getByRole("button", { name: /ver lista de itens/i }).click();
    const listDialog = page.getByRole("dialog");
    await listDialog.getByPlaceholder(/buscar por número/i).fill("215");
    await expect(listDialog.getByText("Item 215")).toHaveCount(0);
    await listDialog.getByRole("button", { name: "Todos" }).click();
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

  test("gerencia conhecimento comercial, detecta ambiguidades e realiza cadastro contextual", async ({
    page,
  }, testInfo) => {
    const aliasText = `JP PHARMA ${testInfo.project.name}`;
    const newCompanyName = `DESCARPACK CURADA ${testInfo.project.name} LTDA`;

    await page.goto("/");
    await page.getByRole("link", { name: "Conhecimento comercial" }).click();
    await page.waitForURL(/\/commercial-knowledge/);

    await expect(
      page.getByRole("heading", { name: "Conhecimento comercial" }),
    ).toBeVisible();
    await expect(page.getByText("JP INDUSTRIA FARMACEUTICA S.A.")).toBeVisible();

    await page
      .getByPlaceholder(/Prévia de resolução determinística/i)
      .fill("JP");
    await page.getByRole("button", { name: "Testar resolução" }).click();
    await expect(page.getByText(/Ambiguidade detectada/i)).toBeVisible();

    const jpCard = page.locator("article", {
      hasText: "JP INDUSTRIA FARMACEUTICA S.A.",
    });
    await jpCard.getByRole("button", { name: "Abrir detalhes" }).click();
    await expect(page.getByTestId("identity-detail-panel")).toBeVisible();

    await page
      .getByPlaceholder("Novo alias / abreviação...")
      .fill(aliasText);
    await page.getByRole("button", { name: "Adicionar alias" }).click();
    await expect(
      page.getByTestId("identity-detail-panel").getByText(aliasText, { exact: true }),
    ).toBeVisible();

    await page.getByRole("button", { name: "Fechar detalhes" }).click();
    await expect(page.getByTestId("identity-detail-panel")).not.toBeVisible();

    await page
      .getByRole("button", { name: /^Vínculos a revisar \(\d+\)$/ })
      .click();
    await expect(
      page.getByText(/Vínculos legados não tipificados não são utilizados/i),
    ).toBeVisible();

    // Contextual commercial creation preserves sanitary decision on Item 1
    await page.goto("/conferences/conf-e2e-4c");
    await page.getByLabel(/ir ao item/i).fill("1");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 80000000001",
    );

    await page.getByTestId("open-contextual-commercial-btn").click();
    const ctxDialog = page.getByRole("dialog");
    await expect(ctxDialog).toBeVisible();
    await ctxDialog.getByRole("button", { name: "Cadastrar nova" }).click();
    await ctxDialog.getByPlaceholder("Razão social / nome *").fill(newCompanyName);
    await ctxDialog
      .getByPlaceholder("Ex.: Rótulo, catálogo, proposta...")
      .fill(`Conferido E2E ${testInfo.project.name}`);
    await ctxDialog
      .getByRole("button", { name: /confirmar cadastro comercial/i })
      .click();
    await expect(ctxDialog).not.toBeVisible();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "Regularização ANVISA nº 80000000001",
    );

    // Item 2 has brand_divergence_status = UNRESOLVED -> contextual modal must block
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await page.getByTestId("open-contextual-commercial-btn").click();
    await expect(page.getByTestId("contextual-divergence-blocked")).toBeVisible();
    await page.getByRole("dialog").getByRole("button", { name: "Fechar" }).last().click();
  });

  test("reutiliza memória operacional com confirmação explícita e consulta catálogo mínimo", async ({
    page,
  }) => {
    await page.goto("/conferences/conf-e2e-5b");
    await page.getByLabel(/ir ao item/i).fill("1");
    await page.getByLabel(/ir ao item/i).press("Enter");
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");

    const memSection = page.getByLabel("Memória operacional do produto");
    await expect(memSection).toBeVisible();
    await expect(memSection).toContainText("80698130001");
    await expect(memSection).toContainText("Conferência Histórica E2E");

    // Reutilizar exige confirmação explícita via fluxo canônico ManualDecisionModal
    await memSection.getByRole("button", { name: /Revisar e aplicar/i }).click();
    const modal = page.getByRole("dialog");
    await expect(modal).toBeVisible();
    await expect(modal.getByPlaceholder(/10330660112/i)).toHaveValue("80698130001");
    await modal.getByRole("button", { name: "Salvar decisão" }).click();
    await expect(modal).not.toBeVisible();

    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "80698130001",
    );

    // Navegar mantendo estado e verificar página do catálogo operacional
    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await page.getByRole("button", { name: /^item anterior$/i }).click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "80698130001",
    );

    await page.goto("/");
    await page.getByRole("link", { name: "Memória operacional" }).click();
    await page.waitForURL(/\/operational-memory/);
    await expect(
      page.getByRole("heading", { name: "Memória Operacional" }),
    ).toBeVisible();
    await expect(
      page.getByText("Atadura de crepe 15cm x 1,8m"),
    ).toBeVisible();

    await page.getByText("Atadura de crepe 15cm x 1,8m").click();
    const drawer = page.getByRole("dialog", {
      name: "Detalhes do produto operacional",
    });
    await expect(drawer).toBeVisible();
    await expect(
      drawer.getByText("Características técnicas identificadas"),
    ).toBeVisible();
    const techDetails = drawer.locator("details", { hasText: "Detalhes técnicos" });
    await expect(techDetails).not.toHaveAttribute("open", "");
    await techDetails.locator("summary").click();
    await expect(techDetails).toHaveAttribute("open", "");

    const panel = page.getByTestId("operational-product-detail-panel");
    const noHorizontalOverflow = await panel.evaluate(
      (el) => el.scrollWidth <= el.clientWidth,
    );
    expect(noHorizontalOverflow).toBe(true);

    await page
      .getByRole("button", { name: /Reavaliar base atual/i })
      .click();
    await expect(drawer).toContainText("80698130001");
  });

  test("executa conferência mista (Fase 6C) com apresentação CMED e consulta especializada isolada", async ({
    page,
  }) => {
    await page.goto("/lookup");
    await page.getByRole("button", { name: "Medicamentos" }).click();
    await page.getByRole("button", { name: "Pesquisa especializada" }).click();
    await page
      .getByLabel(/Descrição técnica do medicamento/i)
      .fill("PARACETAMOL 500 MG COMPRIMIDO");
    await page
      .getByRole("button", { name: /Executar pesquisa especializada/i })
      .click();
    const specCard = page.getByTestId("drug-candidate-card-126750312");
    await expect(specCard).toBeVisible();
    await expect(specCard.getByRole("link", { name: /Consultar na Anvisa/i })).toBeVisible();
    await expect(specCard.getByRole("button", { name: /Selecionar registro/i })).toHaveCount(0);
    await expect(specCard).not.toContainText("Apresentações farmacêuticas");
    const lookupOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(lookupOverflow).toBeLessThanOrEqual(1);
    await specCard.getByRole("button", { name: /expandir detalhes/i }).click();
    await expect(specCard).toContainText("1267503120015");
    await expect(specCard).toContainText("Apresentações farmacêuticas");

    await page.goto("/conferences/new");
    await page.getByPlaceholder(/Nova Ponte/i).fill("Conferencia Mista E2E");
    await page.getByLabel("Domínio da conferência").selectOption("MIXED");
    const mixedPath = path.join(TMP_DIR, "proposta_mista_e2e.xlsx");
    await page.locator('input[type="file"]').setInputFiles(mixedPath);
    await page.getByRole("button", { name: /importar proposta/i }).click();
    await expect(page.getByText("Proposta importada")).toBeVisible();
    await page.getByRole("button", { name: /iniciar pesquisa/i }).click();
    await page.waitForURL(/\/conferences\/[a-z0-9-]+$/i);

    await expect(page.getByTestId("quick-export-excel-btn")).toBeVisible();
    await expect(page.getByTestId("conference-guidance-line")).toBeVisible();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    const medCard = page.getByTestId("drug-candidate-card-126750312");
    await expect(medCard).toBeVisible({ timeout: 10000 });
    await expect(medCard.getByRole("link", { name: /Consultar na Anvisa/i })).toBeVisible();
    const confOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(confOverflow).toBeLessThanOrEqual(1);
    await medCard.getByRole("button", { name: /ver detalhes/i }).click();
    const medDrawer = page.getByTestId("candidate-detail-drawer");
    await expect(medDrawer).toBeVisible();
    await medDrawer.getByRole("button", { name: "Selecionar apres." }).first().click();
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "126750312",
    );
    await expect(page.getByTestId("saved-decision-banner")).toContainText(
      "1267503120015",
    );
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");

    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 2");
    await expect(
      page.getByText("PINCA ANATOMICA KOLPLAST", { exact: true }),
    ).toBeVisible({
      timeout: 10000,
    });
    const dmArticle = page.locator("article").filter({ hasText: "10237610014" }).first();
    await expect(dmArticle.getByRole("link", { name: /Consultar na Anvisa/i }).first()).toBeVisible();

    await page
      .getByRole("navigation", { name: "Navegação entre itens" })
      .getByRole("button", { name: /^próximo item$/i })
      .click();
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 3");
    await expect(page.getByText(/Domínio indeterminado: selecione manualmente/i)).toBeVisible();
    await page.getByRole("button", { name: "Definir como Medicamento" }).click();
    await expect(page.getByLabel("Domínio do item")).toHaveValue("MEDICATION");
  });

  test("importa planilha genérica multi-aba com cabeçalho na 4ª linha via prévia", async ({
    page,
  }) => {
    await page.goto("/conferences/new");
    await page.getByLabel(/nome da conferência/i).fill("Generica Flexivel E2E");
    await page.locator('input[type="file"]').setInputFiles(FIXTURE_GENERIC);

    await expect(page.getByText("Estrutura identificada")).toBeVisible();
    await expect(page.getByText(/Itens_Cotacao/)).toBeVisible();
    await expect(page.getByText(/Linha 4/)).toBeVisible();
    await expect(page.getByText("PINCA ANATOMICA KOLPLAST ESTERIL")).toBeVisible();

    await page.getByRole("button", { name: /importar proposta/i }).click();
    await expect(page.getByText("Proposta importada")).toBeVisible();
    await expect(page.getByText("Sistema identificado:")).toContainText("generic");

    await page
      .getByRole("button", { name: /iniciar pesquisa na base anvisa/i })
      .click();
    await page.waitForURL(/\/conferences\/[a-f0-9-]+/);
    await expect(page.getByTestId("hero-item-number")).toHaveText("Item 1");
    await expect(
      page.getByText("PINCA ANATOMICA KOLPLAST", { exact: true }),
    ).toBeVisible({
      timeout: 10_000,
    });
  });
});
