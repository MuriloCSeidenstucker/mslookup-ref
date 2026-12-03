import { describe, expect, it } from "vitest";
import {
  buildExportPreviewText,
  formatCnpj,
  formatEvidenceLabel,
} from "./sanitary";

describe("buildExportPreviewText", () => {
  it("formats registered and notified decisions with model and unverified notice", () => {
    expect(
      buildExportPreviewText({
        decision_type: "REGISTERED",
        registration_number: "10330660112",
        model: "Luer Lock",
        manual_unverified: true,
      }),
    ).toBe(
      "Registro ANVISA nº 10330660112 | Modelo: Luer Lock (informação manual pendente de verificação na base)",
    );

    expect(
      buildExportPreviewText({
        decision_type: "NOTIFIED",
        registration_number: "80000000001",
      }),
    ).toBe("Notificação ANVISA nº 80000000001");

    expect(
      buildExportPreviewText({
        decision_type: "NUMBER_PROVIDED",
        registration_number: "08003400137",
      }),
    ).toBe("Regularização ANVISA nº 08003400137");
  });

  it("formats exempt and not applicable decisions cleanly", () => {
    expect(
      buildExportPreviewText({
        decision_type: "EXEMPT",
      }),
    ).toBe("ISENTO");

    expect(
      buildExportPreviewText({
        decision_type: "EXEMPT",
        normative_act: "RDC 751/2022",
        normative_article: "Art. 14",
      }),
    ).toBe("ISENTO — RDC 751/2022 (Art. 14)");

    expect(
      buildExportPreviewText({
        decision_type: "NOT_APPLICABLE",
      }),
    ).toBe("NÃO APLICÁVEL");
  });

  it("prioritizes custom_export_text and distinguishes unquoted pending", () => {
    expect(
      buildExportPreviewText({
        decision_type: "OTHER",
        justification: "Motivo",
        custom_export_text: "Texto customizado final",
      }),
    ).toBe("Texto customizado final");

    expect(
      buildExportPreviewText({ decision_type: "PENDING", is_quoted: false }),
    ).toBe("Item não cotado");
  });
});

describe("formatters", () => {
  it("formats 14-digit CNPJ and humanizes evidence labels", () => {
    expect(formatCnpj("12345678000199")).toBe("12.345.678/0001-99");
    expect(formatEvidenceLabel("marca_em:detentor+fabricante")).toBe(
      "Marca em detentor, fabricante",
    );
  });
});
