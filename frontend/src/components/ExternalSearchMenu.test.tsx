import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  buildGoogleSearchQuery,
  ExternalSearchMenu,
} from "./ExternalSearchMenu";

describe("ExternalSearchMenu (direct Google search)", () => {
  it("builds dynamic query including brand when present and omitting when absent", () => {
    expect(
      buildGoogleSearchQuery("AMOXICILINA 250 MG/5ML", "NEO QUIMICA"),
    ).toBe("registro anvisa AMOXICILINA 250 MG/5ML NEO QUIMICA");
    expect(buildGoogleSearchQuery("DIPIRONA 500 MG", null)).toBe(
      "registro anvisa DIPIRONA 500 MG",
    );
    expect(buildGoogleSearchQuery("DIPIRONA 500 MG", "   ")).toBe(
      "registro anvisa DIPIRONA 500 MG",
    );
  });

  it("renders a single direct link opening Google in a new tab with no dropdown or copy actions", () => {
    render(
      <ExternalSearchMenu
        description="ATROPINA, SULFATO 0,250 MG/ML"
        offeredBrand="FARMACE"
      />,
    );

    const link = screen.getByRole("link", { name: /Pesquisar no Google/i });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAttribute(
      "href",
      `https://www.google.com/search?q=${encodeURIComponent(
        "registro anvisa ATROPINA, SULFATO 0,250 MG/ML FARMACE",
      )}`,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.queryByText(/Copiar pesquisa/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Copiar descrição/i)).not.toBeInTheDocument();
  });
});
