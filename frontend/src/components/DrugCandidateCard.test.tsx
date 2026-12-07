import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import * as drugsApi from "../api/drugs";
import * as medDevicesApi from "../api/medicalDevices";
import type { Candidate, DrugCandidateExtraDetails } from "../api/types";
import { LookupPage } from "../pages/LookupPage";
import { CandidateCard } from "./CandidateCard";
import { DrugCandidateCard } from "./DrugCandidateCard";
import { GroupedDrugCandidatesList } from "./GroupedDrugCandidatesList";

const SAMPLE_DRUG_DETAILS: DrugCandidateExtraDetails = {
  domain: "MEDICATION",
  classification: "COMPATIBLE",
  classification_label: "Compatível",
  ingredient_match_status: "EXACT",
  commercial_match_status: "AMBIGUOUS",
  commercial_evidence: ["Marca informada possui vínculo comercial ambíguo"],
  commercial_is_ambiguous: true,
  commercial_ambiguity_reason: "Múltiplas empresas associadas à marca.",
  registration_status: "Ativo",
  registration_statuses_all: ["Ativo", "Inativo"],
  has_status_divergence: true,
  data_divergences: ["Registro possui vínculos ativos e inativos simultaneamente na base ANVISA."],
  presentations_available: true,
  historical_presentations_only: false,
  matched_presentation: {
    presentation_id: "pres-1",
    presentation_registration_number: "1023508910013",
    ggrem_code: "111111111111111",
    original_description: "500 MG CAP DURA CT BL AL PLAS TRANS X 21",
    source_origin: "CMED",
    source_version: "CMED_2026_01",
    is_historical: false,
    commercialization_status: "Sim",
    absent_from_latest_source: false,
    compatibility_status: "COMPATIBLE",
    compatibility_label: "Compatível",
    compatible_attributes: [
      {
        attribute: "concentracao",
        candidate_value: "500 mg",
        query_value: "500 mg",
        reason: "Compatível",
      },
    ],
    incompatible_attributes: [],
    ambiguous_attributes: [],
    unknown_attributes: [],
    extracted_summary: { concentracao: "500 mg" },
    evidences: ["Forma compatível"],
  },
  presentations: [
    {
      presentation_id: "pres-1",
      presentation_registration_number: "1023508910013",
      ggrem_code: "111111111111111",
      original_description: "500 MG CAP DURA CT BL AL PLAS TRANS X 21",
      source_origin: "CMED",
      source_version: "CMED_2026_01",
      is_historical: false,
      commercialization_status: "Sim",
      absent_from_latest_source: false,
      compatibility_status: "COMPATIBLE",
      compatibility_label: "Compatível",
      compatible_attributes: [],
      incompatible_attributes: [],
      ambiguous_attributes: [],
      unknown_attributes: [],
      extracted_summary: {},
      evidences: [],
    },
    {
      presentation_id: "pres-2",
      presentation_registration_number: "1023508910021",
      ggrem_code: "111111111111112",
      original_description: "250 MG/5 ML PO SUS OR CT FR VD AMB X 60 ML",
      source_origin: "CMED",
      source_version: "CMED_2026_01",
      is_historical: true,
      commercialization_status: "Não",
      absent_from_latest_source: true,
      compatibility_status: "INCOMPATIBLE",
      compatibility_label: "Incompatível",
      compatible_attributes: [],
      incompatible_attributes: [
        {
          attribute: "concentracao",
          candidate_value: "250 mg/5 ml",
          query_value: "500 mg",
          reason: "Concentração divergente",
        },
      ],
      ambiguous_attributes: [],
      unknown_attributes: [],
      extracted_summary: {},
      evidences: [],
    },
  ],
  query_extracted: {
    active_ingredients: ["amoxicilina trihidratada"],
    ingredient_hypotheses: [
      {
        matched_text: "amoxilina",
        suggested_substance: "amoxicilina",
        evidence: "Similaridade ortográfica",
      },
    ],
    concentrations: ["500 MG"],
    pharmaceutical_form: "cápsula",
    administration_route: "oral",
    unknown_attributes: ["embalagem"],
    ambiguities: [],
  },
  source_origin: "ANVISA_DRUGS",
  requires_human_review: true,
  is_regulatory_equivalence: false,
  auto_selected: false,
};

describe("DrugCandidateCard & Medication Lookup", () => {
  it("starts collapsed (Progressive Disclosure), avoids raw enums operationally, and allows presentation selection", () => {
    const onSaveWithFraming = vi.fn();
    render(
      <DrugCandidateCard
        mode="conference"
        item={{
          id: "cand-med-1",
          registration_number: "102350891",
          product_name: "AMOXICILINA",
          active_ingredient: "AMOXICILINA TRIHIDRATADA",
          regulatory_category: "Genérico",
          registration_holder: "EMS S/A",
          holder_cnpj: "57507378000365",
          registration_status: "Ativo / Inativo",
          match_evidences: ["Substância compatível"],
          official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
          official_detail_url:
            "https://consultas.anvisa.gov.br/#/medicamentos/q/?numeroRegistro=102350891",
          extra_details: {
            ...SAMPLE_DRUG_DETAILS,
            commercial_match_status: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
            presentations_table_available: true,
            presentations_status: "COMPATIBLE",
          },
        }}
        onToggleSelect={vi.fn()}
        onSaveWithFraming={onSaveWithFraming}
      />,
    );

    expect(screen.getByText(/Divergente na base/i)).toBeInTheDocument();
    expect(screen.getByText("Copiar registro")).toBeInTheDocument();
    expect(screen.getByText("Selecionar registro")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Consultar na Anvisa/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Genérico/)).toBeInTheDocument();
    expect(screen.getByText(/500 mg/i)).toBeInTheDocument();
    expect(
      screen.getByText(/500 MG CAP DURA CT BL AL PLAS TRANS X 21/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/111111111111111/)).not.toBeInTheDocument();
    expect(screen.queryByText(/1023508910021/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /expandir detalhes/i }));
    expect(screen.getByText(/111111111111111/)).toBeInTheDocument();
    expect(screen.getByText(/1023508910021/)).toBeInTheDocument();
    expect(screen.getByText(/Vínculo comercial herdado/i)).toBeInTheDocument();
    expect(screen.getByText(/Ausente na extração CMED mais recente/i)).toBeInTheDocument();
    expect(screen.getByText(/Similaridade ortográfica/)).toBeInTheDocument();
    expect(
      screen.getByText(/não equivale a intercambiabilidade ou confirmação regulatória/i),
    ).toBeInTheDocument();

    const useButtons = screen.getAllByRole("button", { name: "Usar esta apresentação" });
    fireEvent.click(useButtons[0]);
    expect(onSaveWithFraming).toHaveBeenCalledWith(
      "REGISTERED",
      expect.objectContaining({
        presentation_registration_number: "1023508910013",
      }),
    );
  });

  it("humanizes internal evidences, differentiates requested/unrequested/not-applicable attributes, and flags equally relevant presentations", () => {
    render(
      <DrugCandidateCard
        mode="lookup"
        item={{
          registration_number: "143810181",
          product_name: "ACICLOVIR",
          active_ingredient: "aciclovir",
          regulatory_category: "Genérico",
          registration_holder: "02814497000107 - CIMED INDUSTRIA S.A",
          match_evidences: [
            "Registro local sem active_ingredient informado.",
            "Princípios ativos compatíveis: ['aciclovir'].",
          ],
          official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
          official_detail_url: null,
          extra_details: {
            ...SAMPLE_DRUG_DETAILS,
            commercial_match_status: "LEGACY_UNVERIFIED_ALIAS_CNPJ",
            commercial_evidence: [
              "CNPJ 02814497000107 resolvido via dicionário legado UNVERIFIED ('CIMED INDUSTRIA S.A').",
            ],
            concentration_summary: "50 mg/g",
            pharmaceutical_form_summary: "creme",
            summary_presentation_description: "50 MG/G CREM DERM CT BG AL X 10 G",
            summary_presentation_registration_number: "1438101810018",
            has_multiple_equally_relevant_presentations: true,
            equally_relevant_presentations_count: 2,
            presentations: [
              {
                ...SAMPLE_DRUG_DETAILS.matched_presentation!,
                presentation_registration_number: "1438101810018",
                original_description: "50 MG/G CREM DERM CT BG AL X 10 G",
                requested_unverified_attributes: [
                  {
                    attribute: "Via de administração",
                    query_value: "tópica",
                    candidate_value: null,
                    reason: "Solicitado na descrição, mas não verificado nesta apresentação.",
                  },
                ],
                unrequested_candidate_attributes: [
                  {
                    attribute: "Embalagem / acondicionamento",
                    query_value: null,
                    candidate_value: "bisnaga alumínio",
                    reason: "Informação adicional constante na apresentação do candidato.",
                  },
                ],
                not_applicable_attributes: [
                  {
                    attribute: "Concentração líquida",
                    query_value: null,
                    candidate_value: null,
                    reason: "Atributo não aplicável à forma farmacêutica.",
                  },
                ],
              },
            ],
            matched_presentation: {
              ...SAMPLE_DRUG_DETAILS.matched_presentation!,
              presentation_registration_number: "1438101810018",
              original_description: "50 MG/G CREM DERM CT BG AL X 10 G",
              requested_unverified_attributes: [
                {
                  attribute: "Via de administração",
                  query_value: "tópica",
                  candidate_value: null,
                  reason: "Solicitado na descrição, mas não verificado nesta apresentação.",
                },
              ],
              unrequested_candidate_attributes: [
                {
                  attribute: "Embalagem / acondicionamento",
                  query_value: null,
                  candidate_value: "bisnaga alumínio",
                  reason: "Informação adicional constante na apresentação do candidato.",
                },
              ],
              not_applicable_attributes: [
                {
                  attribute: "Concentração líquida",
                  query_value: null,
                  candidate_value: null,
                  reason: "Atributo não aplicável à forma farmacêutica.",
                },
              ],
            },
            query_extracted: {
              ...SAMPLE_DRUG_DETAILS.query_extracted!,
              unknown_attributes: ["Via de administração"],
              raw_unknown_attributes: ["via_administracao"],
            },
          },
        }}
      />,
    );

    expect(
      screen.getByText(/Há 2 apresentações igualmente relevantes/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Consultar na Anvisa/i }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /expandir detalhes/i }));

    expect(screen.getByText(/Solicitados sem verificação nesta apresentação/i)).toBeInTheDocument();
    expect(screen.getByText(/Atributos adicionais da apresentação/i)).toBeInTheDocument();
    expect(screen.queryByText(/Atributo não aplicável/i)).not.toBeInTheDocument();

    const card = screen.getByTestId("drug-candidate-card-143810181");
    const visibleSummary = card.textContent || "";
    expect(visibleSummary).toContain("CNPJ 02814497000107 associado via dicionário legado pendente de verificação");
    expect(visibleSummary).toContain("Registro local sem princípio ativo informado.");
    expect(visibleSummary).toContain("Princípios ativos compatíveis: aciclovir.");
    expect(visibleSummary).toContain("Atributos não identificados na descrição: Via de administração");
    const detailsEl = card.querySelector("details");
    expect(detailsEl).not.toBeNull();
    expect(detailsEl?.hasAttribute("open")).toBe(false);
  });

  it("hides all conference selection actions in standalone lookup mode", () => {
    render(
      <DrugCandidateCard
        mode="lookup"
        item={{
          registration_number: "102350891",
          product_name: "AMOXICILINA",
          active_ingredient: "AMOXICILINA TRIHIDRATADA",
          regulatory_category: "Genérico",
          registration_holder: "EMS S/A",
          match_evidences: [],
          official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
          official_detail_url: null,
          extra_details: {
            ...SAMPLE_DRUG_DETAILS,
            presentations_table_available: true,
            presentations_status: "NO_PRESENTATIONS_FOR_REGISTRATION",
            presentations_available: false,
            presentations: [],
          },
        }}
      />,
    );

    expect(screen.queryByRole("button", { name: /Selecionar registro/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /expandir detalhes/i }));
    expect(
      screen.getByText(/Base CMED carregada no sistema, porém nenhuma apresentação vinculada/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Usar esta apresentação/i })).not.toBeInTheDocument();
  });

  it("delegates medication Candidate to DrugCandidateCard via CandidateCard", () => {
    const medCand: Candidate = {
      id: "cand-med-2",
      item_id: "item-med",
      rank_order: 1,
      candidate_domain: "MEDICATION",
      registration_number: "102350891",
      process_number: "",
      commercial_name: "AMOXICILINA",
      technical_name: "AMOXICILINA TRIHIDRATADA",
      risk_class: "Genérico",
      holder_cnpj: "57507378000365",
      holder_name: "EMS S/A",
      manufacturers: [],
      models: [],
      publication_date: null,
      validity_raw: "Ativo",
      validity_date: null,
      is_indeterminate_validity: false,
      source_updated_at: "ANVISA_DRUGS",
      match_evidences: [],
      official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
      official_detail_url: null,
      official_url_verified: false,
      extra_details: SAMPLE_DRUG_DETAILS,
    };

    render(
      <CandidateCard
        candidate={medCand}
        isSelected={false}
        onToggleSelect={vi.fn()}
        onSaveWithFraming={vi.fn()}
      />,
    );

    expect(screen.getByTestId("drug-candidate-card-102350891")).toBeInTheDocument();
  });

  it("supports grouped direct lookup and standalone specialized lookup inside LookupPage", async () => {
    vi.spyOn(medDevicesApi, "getMedicalDevicesMetadata").mockResolvedValue({
      medical_devices: null,
      medical_device_models: null,
    });
    const groupedSpy = vi.spyOn(drugsApi, "searchDrugsGrouped").mockResolvedValue({
      distinct_registrations_count: 2,
      raw_rows_count: 9,
      returned_count: 2,
      truncated_by_limit: false,
      data: [
        {
          registration_number: "143810181",
          product_name: "ACICLOVIR",
          product_names: ["ACICLOVIR"],
          active_ingredient: "aciclovir",
          active_ingredients: ["aciclovir"],
          registration_holder: "02814497000107 - CIMED INDUSTRIA S.A",
          registration_holders: ["02814497000107 - CIMED INDUSTRIA S.A"],
          regulatory_category: "Genérico",
          regulatory_categories: ["Genérico"],
          registration_statuses: ["Ativo"],
          registration_status_label: "Ativo",
          has_status_divergence: false,
          has_data_divergence: false,
          data_divergences: [],
          expiration_date: null,
          expiration_dates: [],
          occurrence_count: 8,
        },
        {
          registration_number: "143810093",
          product_name: "ACICLOVIR",
          product_names: ["ACICLOVIR"],
          active_ingredient: "aciclovir",
          active_ingredients: ["aciclovir"],
          registration_holder: "02814497000107 - CIMED INDUSTRIA S.A",
          registration_holders: ["02814497000107 - CIMED INDUSTRIA S.A"],
          regulatory_category: "Genérico",
          regulatory_categories: ["Genérico"],
          registration_statuses: ["Inativo"],
          registration_status_label: "Inativo",
          has_status_divergence: false,
          has_data_divergence: false,
          data_divergences: [],
          expiration_date: null,
          expiration_dates: [],
          occurrence_count: 1,
        },
      ],
    });
    const specSpy = vi.spyOn(drugsApi, "searchDrugsSpecialized").mockResolvedValue({
      query_description: "AMOXILINA 500 MG",
      brand_or_lab: "EMS",
      total_candidates_evaluated: 25,
      count: 1,
      presentations_table_available: true,
      warnings: [],
      query_extracted: SAMPLE_DRUG_DETAILS.query_extracted,
      candidates: [
        {
          registration_number: "102350891",
          product_name: "AMOXICILINA",
          active_ingredient: "AMOXICILINA TRIHIDRATADA",
          regulatory_category: "Genérico",
          registration_holder: "EMS S/A",
          holder_cnpj: "57507378000365",
          registration_status: "Ativo",
          match_evidences: ["Substância compatível"],
          official_portal_url: "https://consultas.anvisa.gov.br/#/medicamentos/",
          official_detail_url: null,
          official_url_verified: false,
          extra_details: {
            ...SAMPLE_DRUG_DETAILS,
            presentations_table_available: true,
            presentations_status: "COMPATIBLE",
          },
        },
      ],
    });

    render(
      <MemoryRouter>
        <LookupPage />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Medicamentos" }));
    fireEvent.change(screen.getByLabelText(/Nome do medicamento/i), {
      target: { value: "ACICLOVIR" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar medicamentos/i }));
    await waitFor(() => expect(groupedSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByText(/2 registros sanitários distintos/i)).toBeInTheDocument();
    expect(screen.getByText(/8 linhas agrupadas na base/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Pesquisa especializada" }));
    expect(screen.queryByLabelText(/Informações complementares/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Campos complementares opcionais/i }));
    expect(screen.getByLabelText(/Informações complementares/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Descrição técnica do medicamento/i), {
      target: { value: "AMOXILINA 500 MG" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Executar pesquisa especializada/i }));

    await waitFor(() => expect(specSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("drug-candidate-card-102350891")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Exibir mais candidatos/i })).toBeInTheDocument();
  });

  it("renders always-visible Anvisa link on collapsed medical device CandidateCard", () => {
    render(
      <CandidateCard
        candidate={{
          id: "cand-dm-1",
          item_id: "item-dm",
          rank_order: 1,
          candidate_domain: "MEDICAL_DEVICE",
          registration_number: "10237610014",
          process_number: "25351.000001/2020-11",
          commercial_name: "PINCA ANATOMICA KOLPLAST",
          technical_name: "Pinca cirurgica",
          risk_class: "I",
          holder_cnpj: "12345678000199",
          holder_name: "KOLPLAST",
          manufacturers: [],
          models: [],
          publication_date: null,
          validity_raw: "Vigente",
          validity_date: null,
          is_indeterminate_validity: false,
          source_updated_at: "2026-01-01",
          match_evidences: ["Nome técnico compatível"],
          official_portal_url: "https://consultas.anvisa.gov.br/#/saude/",
          official_detail_url: null,
          official_url_verified: false,
          extra_details: null,
        }}
        isSelected={false}
        onToggleSelect={vi.fn()}
        onSaveWithFraming={vi.fn()}
      />,
    );

    const anvisaLink = screen.getByRole("link", { name: /Consultar na Anvisa/i });
    expect(anvisaLink).toBeVisible();
    expect(anvisaLink).toHaveAttribute("href", "https://consultas.anvisa.gov.br/#/saude/");
  });

  it("groups candidates into matched, possible, and collapsed other labs when brand/lab is provided", () => {
    const mkItem = (reg: string, holder: string, group: "MATCHED_LAB_OR_BRAND" | "POSSIBLE_COMMERCIAL_MATCH" | "OTHER_LABS") => ({
      registration_number: reg,
      holder,
      extra_details: {
        ...SAMPLE_DRUG_DETAILS,
        commercial_group: group,
      },
    });

    const items = [
      mkItem("111", "CIMED", "MATCHED_LAB_OR_BRAND"),
      mkItem("222", "MEDLEY", "POSSIBLE_COMMERCIAL_MATCH"),
      mkItem("333", "OUTRO LAB", "OTHER_LABS"),
    ];

    render(
      <GroupedDrugCandidatesList
        candidates={items}
        brandOrLab="CIMED"
        renderCandidate={(cand) => (
          <div key={cand.registration_number} data-testid={`item-${cand.registration_number}`}>
            {cand.holder}
          </div>
        )}
      />,
    );

    expect(screen.getByTestId("drug-group-matched")).toBeInTheDocument();
    expect(screen.getByTestId("drug-group-possible")).toBeInTheDocument();
    expect(screen.getByTestId("drug-group-others")).toBeInTheDocument();
    expect(screen.getByTestId("item-111")).toBeInTheDocument();
    expect(screen.getByTestId("item-222")).toBeInTheDocument();
    expect(screen.queryByTestId("item-333")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Exibir outros laboratórios ou marcas \(1\)/i }));
    expect(screen.getByTestId("item-333")).toBeInTheDocument();
  });

  it("alerts clearly when commercial matches are empty and keeps flat list when no brand/lab is given", () => {
    const items = [
      {
        registration_number: "999",
        extra_details: {
          ...SAMPLE_DRUG_DETAILS,
          commercial_group: "OTHER_LABS" as const,
        },
      },
    ];

    const { rerender } = render(
      <GroupedDrugCandidatesList
        candidates={items}
        brandOrLab="INEXISTENTE"
        renderCandidate={(cand) => (
          <div key={cand.registration_number} data-testid={`item-${cand.registration_number}`}>
            {cand.registration_number}
          </div>
        )}
      />,
    );

    expect(screen.getByTestId("no-commercial-match-banner")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ver outros laboratórios \(1\)/i }));
    expect(screen.getByTestId("item-999")).toBeInTheDocument();

    rerender(
      <GroupedDrugCandidatesList
        candidates={[
          {
            registration_number: "999",
            extra_details: {
              ...SAMPLE_DRUG_DETAILS,
              commercial_group: "UNGROUPED",
            },
          },
        ]}
        brandOrLab=""
        renderCandidate={(cand) => (
          <div key={cand.registration_number} data-testid={`item-${cand.registration_number}`}>
            {cand.registration_number}
          </div>
        )}
      />,
    );

    expect(screen.queryByTestId("drug-group-matched")).not.toBeInTheDocument();
    expect(screen.getByTestId("item-999")).toBeInTheDocument();
  });
});
