import json
from decimal import Decimal
from pathlib import Path

from src.core.models.pharmaceutical import (
    ComparisonAttributeStatus,
    IngredientMatchKind,
    ProfileCompleteness,
    ReleaseType,
)
from src.services.pharmaceutical_comparator_service import (
    PharmaceuticalComparatorService,
)
from src.services.pharmaceutical_conversion_service import (
    PharmaceuticalConversionService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)

SEED_ACTIVE_INGREDIENTS = [
    "cloreto de sodio",
    "citrato de sodio",
    "acetato de sodio",
    "bicarbonato de sodio",
    "lactato de sodio",
    "cloreto de potassio",
    "cloreto de calcio",
    "glicose",
    "amoxicilina",
    "amoxicilina tri-hidratada",
    "clavulanato de potassio",
    "cloridrato de prometazina",
    "prometazina",
    "cloreto de suxametonio",
    "dipirona",
    "dipirona monoidratada",
    "alfaepoetina",
    "dipropionato de beclometasona",
    "colagenase",
    "cloranfenicol",
    "nitrato de cerio",
    "sulfadiazina",
    "acetato de dexametasona",
    "dexametasona",
    "heparina sodica suina",
    "heparina sodica bovina",
    "colecalciferol",
    "lidocaina",
    "carvedilol",
    "levotiroxina sodica",
    "salbutamol",
    "dimenidrinato",
    "cloridrato de piridoxina",
    "piridoxina",
    "frutose",
    "cefalexina",
    "cefadroxila",
    "metformina",
    "cloridrato de metformina",
]

SEED_PRODUCT_NAMES = [
    "amoxil",
    "novalgina",
    "plasil",
]


def _build_services() -> tuple[
    PharmaceuticalVocabularyService,
    PharmaceuticalInterpreterService,
    PharmaceuticalConversionService,
    PharmaceuticalComparatorService,
]:
    vocab = PharmaceuticalVocabularyService.from_raw_records(
        active_ingredients=SEED_ACTIVE_INGREDIENTS,
        product_names=SEED_PRODUCT_NAMES,
        source="TEST_OFFICIAL_SEED",
    )
    interpreter = PharmaceuticalInterpreterService(vocab)
    converter = PharmaceuticalConversionService()
    comparator = PharmaceuticalComparatorService(converter)
    return vocab, interpreter, converter, comparator


def test_vocabulary_preserves_chemical_variants_and_compound_boundaries():
    vocab, _, _, _ = _build_services()
    assert vocab.get_entry("amoxicilina") is not None
    assert vocab.get_entry("amoxicilina tri-hidratada") is not None
    assert vocab.get_entry("amoxicilina") != vocab.get_entry(
        "amoxicilina tri-hidratada"
    )
    assert vocab.get_entry("cloreto de sodio") != vocab.get_entry("citrato de sodio")
    assert vocab.get_entry("cloreto") is None
    assert vocab.get_entry("sodio") is None

    exact, _, brand = vocab.match_text("NOVALGINA DIPIRONA 500MG COMPRIMIDO")
    assert [a.canonical_name for a in exact] == ["dipirona"]
    assert brand == "novalgina"


def test_sodium_salts_and_clinical_fluids_are_distinct():
    _, interpreter, _, comparator = _build_services()

    nacl = interpreter.interpret("CLORETO DE SODIO 0,9% P/V SOLUCAO INJETAVEL 100ML")
    citrate = interpreter.interpret("CITRATO DE SODIO 4% P/V SOLUCAO INJETAVEL 100ML")
    res_salts = comparator.compare(nacl, citrate)
    assert res_salts.overall_status == ComparisonAttributeStatus.INCOMPATIBLE
    assert (
        res_salts.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert res_salts.is_regulatory_equivalence is False

    sf = interpreter.interpret("SORO FISIOLOGICO 0,9% P/V SOLUCAO INJETAVEL 500ML")
    sgf = interpreter.interpret("SORO GLICOFISIOLOGICO SOLUCAO INJETAVEL 500ML")
    res_soro = comparator.compare(sf, sgf)
    assert (
        res_soro.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert res_soro.overall_status == ComparisonAttributeStatus.INCOMPATIBLE

    ringer = interpreter.interpret("SOLUCAO DE RINGER SIMPLES SOLUCAO INJETAVEL 500ML")
    ringer_lac = interpreter.interpret(
        "SOLUCAO DE RINGER COM LACTATO SOLUCAO INJETAVEL 500ML"
    )
    res_ringer = comparator.compare(ringer, ringer_lac)
    assert (
        res_ringer.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )


def test_single_substance_associations_and_inverted_salts():
    _, interpreter, _, comparator = _build_services()

    single = interpreter.interpret("AMOXICILINA 500MG CAPSULA")
    assoc = interpreter.interpret(
        "AMOXICILINA + CLAVULANATO DE POTASSIO 50+12,5 MG/ML PO PARA SUSPENSAO ORAL"
    )
    assoc_rev = interpreter.interpret(
        "CLAVULANATO DE POTASSIO + AMOXICILINA 12,5+50 MG/ML PO PARA SUSPENSAO ORAL"
    )

    assert [a.canonical_name for a in assoc.active_ingredients] == [
        "clavulanato de potassio",
        "amoxicilina",
    ] or set(a.canonical_name for a in assoc.active_ingredients) == {
        "amoxicilina",
        "clavulanato de potassio",
    }
    assert (
        comparator.compare(single, assoc).attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert (
        comparator.compare(assoc, assoc_rev).attributes["active_ingredients"].status
        == ComparisonAttributeStatus.COMPATIBLE
    )

    inv_prom = interpreter.interpret("PROMETAZINA 25MG, CLORIDRATO")
    assert [a.canonical_name for a in inv_prom.active_ingredients] == [
        "cloridrato de prometazina"
    ]
    assert (
        inv_prom.active_ingredients[0].match_kind == IngredientMatchKind.INVERTED_SALT
    )

    inv_sux = interpreter.interpret(
        "SUXAMETONIO CLORETO, DOSAGEM: 100 MG, INDICACAO: INJETAVEL"
    )
    assert [a.canonical_name for a in inv_sux.active_ingredients] == [
        "cloreto de suxametonio"
    ]
    assert inv_sux.active_ingredients[0].match_kind == IngredientMatchKind.INVERTED_SALT


def test_misspellings_become_explicit_hypotheses_without_silent_correction():
    _, interpreter, _, comparator = _build_services()

    typo = interpreter.interpret("AMOXILINA 500MG CAPSULA")
    exact = interpreter.interpret("AMOXICILINA 500MG CAPSULA")

    assert typo.original_description == "AMOXILINA 500MG CAPSULA"
    assert typo.active_ingredients == []
    assert len(typo.ingredient_hypotheses) == 1
    assert typo.ingredient_hypotheses[0].canonical_name == "amoxicilina"
    assert typo.ingredient_hypotheses[0].is_hypothesis is True
    assert typo.ambiguities

    cmp_res = comparator.compare(typo, exact)
    assert (
        cmp_res.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.AMBIGUOUS
    )
    assert cmp_res.overall_status == ComparisonAttributeStatus.AMBIGUOUS


def test_concentrations_decimals_units_and_dimensional_conversions():
    _, interpreter, converter, comparator = _build_services()

    c5 = interpreter.interpret("CARVEDILOL 5 MG COMPRIMIDO")
    c25 = interpreter.interpret("CARVEDILOL 25 MG COMPRIMIDO")
    c50_ml = interpreter.interpret("DIPIRONA 50 MG/ML SOLUCAO ORAL 20ML")

    assert (
        comparator.compare(c5, c25).attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert (
        comparator.compare(c5, c50_ml).attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    comma_half = interpreter.interpret("CARVEDILOL 0,5 MG COMPRIMIDO")
    dot_half = interpreter.interpret("CARVEDILOL 0.5 MG COMPRIMIDO")
    assert comma_half.unit_quantities[0].numerator_value == Decimal("0.5")
    assert dot_half.unit_quantities[0].numerator_value == Decimal("0.5")
    assert (
        comparator.compare(comma_half, dot_half).overall_status
        == ComparisonAttributeStatus.COMPATIBLE
    )

    conv_g = converter.convert_mass(Decimal("1"), "g", "mg")
    assert conv_g.converted and conv_g.target_value == Decimal("1000")
    conv_mg = converter.convert_mass(Decimal("1"), "mg", "mcg")
    assert conv_mg.converted and conv_mg.target_value == Decimal("1000")

    amox_ratio = interpreter.interpret("AMOXICILINA 250MG/5ML SUSPENSAO ORAL 150ML")
    amox_ml = interpreter.interpret("AMOXICILINA 50MG/ML SUSPENSAO ORAL 150ML")
    assert (
        comparator.compare(amox_ratio, amox_ml).overall_status
        == ComparisonAttributeStatus.COMPATIBLE
    )

    epo_ratio = interpreter.interpret(
        "ALFAEPOETINA SERINGA PREENCHIDA DE 0,4 ML COM 4.000 UI/0,4 ML"
    )
    epo_ml = interpreter.interpret(
        "ALFAEPOETINA SERINGA PREENCHIDA DE 0,4 ML COM 10.000 UI/ML"
    )
    assert (
        comparator.compare(epo_ratio, epo_ml)
        .attributes["concentration_and_dose"]
        .status
        == ComparisonAttributeStatus.COMPATIBLE
    )

    becl = interpreter.interpret(
        "DIPROPIONATO DE BECLOMETASONA 250 MCG/DOSE AEROSSOL ORAL"
    )
    assert becl.concentrations[0].numerator_value == Decimal("250")
    assert becl.concentrations[0].denominator_unit == "dose"

    cream = interpreter.interpret("ACETATO DE DEXAMETASONA CREME 1MG//G TUBO 10 G")
    assert cream.concentrations[0].numerator_value == Decimal("1")
    assert cream.concentrations[0].denominator_unit == "g"
    assert cream.net_weight_per_container == Decimal("10")
    assert cream.net_weight_unit == "g"


def test_percentages_and_ui_safety_rules():
    _, interpreter, converter, comparator = _build_services()

    blocked_pct = converter.convert_percentage(Decimal("2"), base_expression="UNKNOWN")
    assert blocked_pct.converted is False
    assert blocked_pct.blocked_reason is not None

    known_pct = converter.convert_percentage(Decimal("2"), base_expression="W_V")
    assert known_pct.converted is True
    assert known_pct.target_value == Decimal("20")
    assert known_pct.target_unit == "mg/ml"

    lido_unknown_pct = interpreter.interpret("LIDOCAINA 2% SOLUCAO INJETAVEL")
    lido_known_pct = interpreter.interpret("LIDOCAINA 2% P/V SOLUCAO INJETAVEL")
    lido_mg_ml = interpreter.interpret("LIDOCAINA 20 MG/ML SOLUCAO INJETAVEL")

    assert (
        comparator.compare(lido_known_pct, lido_mg_ml)
        .attributes["concentration_and_dose"]
        .status
        == ComparisonAttributeStatus.COMPATIBLE
    )
    assert (
        comparator.compare(lido_unknown_pct, lido_mg_ml)
        .attributes["concentration_and_dose"]
        .status
        == ComparisonAttributeStatus.AMBIGUOUS
    )

    blocked_ui = converter.convert_ui_to_mass(Decimal("5000"))
    assert blocked_ui.converted is False
    assert blocked_ui.blocked_reason is not None

    d_ui = interpreter.interpret("COLECALCIFEROL 50.000 UI CAPSULA")
    d_mg = interpreter.interpret("COLECALCIFEROL 50 MG CAPSULA")
    assert (
        comparator.compare(d_ui, d_mg).attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )


def test_container_volume_total_active_and_multipack_separation():
    _, interpreter, converter, comparator = _build_services()

    amp2 = interpreter.interpret(
        "DIPIRONA 500 MG/ML SOLUCAO INJETAVEL CX 50 AMP X 2 ML"
    )
    amp5 = interpreter.interpret(
        "DIPIRONA 500 MG/ML SOLUCAO INJETAVEL CX 10 AMP X 5 ML"
    )
    total_only = interpreter.interpret("DIPIRONA 1000 MG AMPOLA")

    assert amp2.volume_per_container == Decimal("2")
    assert amp2.units_per_package == 50
    total_calc = converter.compute_total_active_in_container(
        amp2.concentrations[0],
        container_volume=amp2.volume_per_container,
        container_volume_unit=amp2.volume_unit,
    )
    assert total_calc.converted is True
    assert total_calc.target_value == Decimal("1000")
    assert total_calc.target_unit == "mg"

    cmp_amps = comparator.compare(amp2, amp5)
    assert (
        cmp_amps.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.COMPATIBLE
    )
    assert (
        cmp_amps.attributes["volume_per_container"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert (
        cmp_amps.attributes["units_per_package"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    cmp_total_vs_conc = comparator.compare(amp2, total_only)
    assert (
        cmp_total_vs_conc.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )


def test_forms_release_types_incomplete_contradictory_unsupported_and_non_medications():
    _, interpreter, _, comparator = _build_services()

    tab = interpreter.interpret("DIPIRONA 500 MG COMPRIMIDO")
    inj = interpreter.interpret("DIPIRONA 500 MG SOLUCAO INJETAVEL")
    assert (
        comparator.compare(tab, inj).attributes["pharmaceutical_form"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    er = interpreter.interpret("METFORMINA 500 MG COMPRIMIDO LIBERACAO PROLONGADA XR")
    dr = interpreter.interpret("METFORMINA 500 MG COMPRIMIDO LIBERACAO RETARDADA")
    unspec = interpreter.interpret("METFORMINA 500 MG COMPRIMIDO")
    assert er.release_type == ReleaseType.EXTENDED
    assert dr.release_type == ReleaseType.DELAYED
    assert (
        comparator.compare(er, dr).attributes["release_type"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert (
        comparator.compare(er, unspec).attributes["release_type"].status
        == ComparisonAttributeStatus.UNKNOWN
    )

    incomplete = interpreter.interpret("NITRATO DE CERIO + SULFADIAZINA")
    assert incomplete.completeness == ProfileCompleteness.PARTIAL
    assert "concentracao_ou_quantidade" in incomplete.unknown_attributes
    assert "forma_farmaceutica" in incomplete.unknown_attributes

    contradictory = interpreter.interpret(
        "DIPIRONA 500 MG COMPRIMIDO SOLUCAO INJETAVEL"
    )
    assert any("conflitantes" in amb.lower() for amb in contradictory.ambiguities)
    assert (
        comparator.compare(contradictory, tab).attributes["pharmaceutical_form"].status
        == ComparisonAttributeStatus.AMBIGUOUS
    )

    unsupported = interpreter.interpret(
        "CLORETO DE POTASSIO 10 MEQ/ML SOLUCAO INJETAVEL"
    )
    assert unsupported.unsupported_expressions == ["10 meq/ml"]
    assert unsupported.concentrations[0].is_supported is False

    non_med_1 = interpreter.interpret("GLICOSIMETROS (MEDIDOR DE GLICOSE)")
    non_med_2 = interpreter.interpret(
        "FITA PARA TESTES DE GLICEMIA COMPATIVEL PARA O APARELHO ACCU-CHEK ACTIVE"
    )
    non_med_3 = interpreter.interpret("SERINGA DESCARTAVEL 10 ML")
    for non_med in (non_med_1, non_med_2, non_med_3):
        assert non_med.is_medication_likely is False
        assert non_med.completeness == ProfileCompleteness.NON_MEDICATION


def test_representative_legacy_corpus_samples_smoke():
    legacy_pres_path = Path(
        "D:/projects/mslookup_legacy_knowledge/samples/presentations_sample.json"
    )
    if not legacy_pres_path.exists():
        return
    _, interpreter, _, _ = _build_services()
    with legacy_pres_path.open(encoding="utf-8") as handle:
        samples = json.load(handle)["samples"]
    assert len(samples) == 14
    parsed = [
        interpreter.interpret(
            item["text"]
            if isinstance(item, dict) and "text" in item
            else item["presentation"]
        )
        for item in samples
    ]
    assert all(p.is_medication_likely for p in parsed)
    assert all(p.concentrations or p.unit_quantities for p in parsed)
    assert all(p.pharmaceutical_form is not None for p in parsed)


def test_phase_6a_consolidation_abbreviations_jato_accessory_dedup_and_ambiguity_separation():
    _, interpreter, _, comparator = _build_services()

    xpe = interpreter.interpret(
        "AMOXICILINA 40 MG/ML XPE CT FR VD AMB X 120 ML + COP Ativo"
    )
    assert xpe.pharmaceutical_form == "XAROPE"
    assert xpe.volume_per_container == Decimal("120")

    cm = interpreter.interpret("CARVEDILOL 100 MG CM CT BL AL PLAS INC X 500 Ativo")
    assert cm.pharmaceutical_form == "COMPRIMIDO"
    assert cm.units_per_package == 500

    cm_measure = interpreter.interpret("SONDA NASOGASTRICA 50 CM")
    assert cm_measure.is_medication_likely is False
    assert cm_measure.pharmaceutical_form is None

    gran = interpreter.interpret(
        "ACETILCISTEINA 200 MG GRAN CT 4 ENV AL PLAS PE X 5 G Ativo"
    )
    assert gran.pharmaceutical_form == "GRANULADO"

    jato = interpreter.interpret(
        "SALBUTAMOL 100 MCG/JATO DOSE SUS AER CT TB AL X 200 JATOS Ativo"
    )
    assert len(jato.concentrations) == 1
    assert jato.concentrations[0].numerator_value == Decimal("100")
    assert jato.concentrations[0].denominator_unit == "jato"
    assert jato.units_per_package == 200

    becl_dose = interpreter.interpret(
        "DIPROPIONATO DE BECLOMETASONA 250 MCG/DOSE AEROSSOL ORAL"
    )
    becl_jato = interpreter.interpret(
        "DIPROPIONATO DE BECLOMETASONA 250 MCG/JATO AEROSSOL ORAL"
    )
    assert (
        comparator.compare(becl_dose, becl_jato)
        .attributes["concentration_and_dose"]
        .status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    with_syringe = interpreter.interpret(
        "50MG/ML + 5MG/ML SOL INJ CT AMP VD AMB X 1 ML + SERINGA Ativo"
    )
    assert with_syringe.is_medication_likely is True
    assert with_syringe.accessories == ["seringa"]
    assert with_syringe.pharmaceutical_form == "SOLUCAO_INJETAVEL"
    assert len(with_syringe.concentrations) == 2

    epo_dup = interpreter.interpret(
        "ALFAEPOETINA SERINGA PREENCHIDA DE 0,4 ML COM 4.000 UI/0,4 ML (10.000 UI/ML)"
    )
    assert len(epo_dup.concentrations) == 1
    assert any(
        ev.rule_name == "equivalent_restatement_deduplicated"
        for ev in epo_dup.evidences
    )

    typo_complete = interpreter.interpret(
        "AMOXILINA + CLAVULANATO DE POTASSIO 50+12,5 MG/ML PO PARA SUSPENSAO ORAL"
    )
    assert typo_complete.completeness == ProfileCompleteness.COMPLETE
    assert typo_complete.has_ambiguities is True
    assert (
        typo_complete.concentration_substance_mapping_status
        == "AMBIGUOUS_MULTI_COMPONENT"
    )

    amb_num = interpreter.interpret("DIPIRONA 1.250 MG COMPRIMIDO")
    assert amb_num.has_ambiguities is True
    assert any("Separador decimal/milhar" in amb for amb in amb_num.ambiguities)
