from decimal import Decimal

import pytest

from src.core.models.pharmaceutical import (
    ActiveIngredientMatch,
    ComparisonAttributeStatus,
    ConcentrationComponent,
    ConcentrationDimension,
    IngredientMatchKind,
    PharmaceuticalProfile,
    ProfileCompleteness,
    ReleaseType,
)
from src.services.pharmaceutical_comparator_service import (
    PharmaceuticalComparatorService,
)


def _profile(
    *,
    ingredients: list[str],
    concentrations: list[ConcentrationComponent],
    form: str | None = "SOLUCAO_ORAL",
    route: str | None = "ORAL",
    volume: Decimal | None = None,
    volume_unit: str | None = None,
    release_type: ReleaseType | None = None,
) -> PharmaceuticalProfile:
    return PharmaceuticalProfile(
        original_description="test",
        normalized_description="test",
        source_kind="BID_DESCRIPTION",
        is_medication_likely=True,
        completeness=ProfileCompleteness.COMPLETE,
        active_ingredients=[
            ActiveIngredientMatch(
                canonical_name=ing,
                normalized_name=ing,
                original_source_name=ing,
                matched_text=ing,
                match_kind=IngredientMatchKind.EXACT,
                confidence="EXACT",
                similarity=1.0,
                is_hypothesis=False,
                chemical_variant_preserved=True,
                evidence="exact",
            )
            for ing in ingredients
        ],
        ingredient_hypotheses=[],
        concentrations=concentrations,
        unit_quantities=[],
        pharmaceutical_form=form,
        administration_route=route,
        volume_per_container=volume,
        volume_unit=volume_unit,
        container_type="FRASCO" if volume is not None else None,
        units_per_package=None,
        release_type=release_type,
        non_medication_indicators=[],
        unknown_attributes=[],
        unsupported_expressions=[],
        ambiguities=[],
    )


def _conc(
    raw: str,
    num: str,
    num_unit: str,
    den: str | None = None,
    den_unit: str | None = None,
    dim: ConcentrationDimension = ConcentrationDimension.MASS_CONCENTRATION,
    pct_base: str | None = None,
    supported: bool = True,
) -> ConcentrationComponent:
    return ConcentrationComponent(
        raw_text=raw,
        numerator_value=Decimal(num),
        numerator_unit=num_unit,
        denominator_value=Decimal(den) if den is not None else None,
        denominator_unit=den_unit,
        dimension=dim,
        percentage_base=pct_base,
        is_supported=supported,
    )


@pytest.mark.parametrize(
    ("left_c", "right_c"),
    [
        (
            _conc("15 mg/5 ml", "15", "mg", "5", "ml"),
            _conc("3 mg/ml", "3", "mg", "1", "ml"),
        ),
        (
            _conc("250 mg/5 ml", "250", "mg", "5", "ml"),
            _conc("50 mg/ml", "50", "mg", "1", "ml"),
        ),
        (
            _conc("100 mg/ml", "100", "mg", "1", "ml"),
            _conc("300 mg/3 ml", "300", "mg", "3", "ml"),
        ),
        (
            _conc("0,5 g", "0.5", "g", dim=ConcentrationDimension.MASS),
            _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS),
        ),
    ],
)
def test_equivalent_concentrations_show_compact_explanation(left_c, right_c):
    cmp_svc = PharmaceuticalComparatorService()
    res = cmp_svc.compare(
        _profile(ingredients=["cloridrato de ambroxol"], concentrations=[left_c]),
        _profile(ingredients=["cloridrato de ambroxol"], concentrations=[right_c]),
    )
    conc_attr = res.attributes["concentration_and_dose"]
    assert conc_attr.status == ComparisonAttributeStatus.COMPATIBLE
    assert "equivalente a" in conc_attr.reason
    assert right_c.raw_text in conc_attr.reason
    assert left_c.raw_text in conc_attr.reason
    assert res.overall_status == ComparisonAttributeStatus.COMPATIBLE
    assert res.is_regulatory_equivalence is False


def test_identical_concentration_does_not_emit_redundant_conversion():
    cmp_svc = PharmaceuticalComparatorService()
    res = cmp_svc.compare(
        _profile(
            ingredients=["dipirona"],
            concentrations=[
                _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="COMPRIMIDO",
        ),
        _profile(
            ingredients=["dipirona"],
            concentrations=[
                _conc("500 MG", "500", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="COMPRIMIDO",
        ),
    )
    conc_attr = res.attributes["concentration_and_dose"]
    assert conc_attr.status == ComparisonAttributeStatus.COMPATIBLE
    assert "equivalente a" not in conc_attr.reason
    assert "idêntica" in conc_attr.reason.lower()


def test_ambroxol_real_case_keeps_form_incompatibility_despite_equivalent_concentration():
    cmp_svc = PharmaceuticalComparatorService()
    res = cmp_svc.compare(
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("15 mg/5 ml", "15", "mg", "5", "ml")],
            form="SOLUCAO_ORAL",
            route="ORAL",
            volume=Decimal("120"),
            volume_unit="ml",
        ),
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("3 mg/ml", "3", "mg", "1", "ml")],
            form="XAROPE",
            route=None,
            volume=Decimal("120"),
            volume_unit="ml",
        ),
    )
    assert (
        res.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.COMPATIBLE
    )
    assert "3 mg/ml — equivalente a 15 mg/5 ml" in (
        res.attributes["concentration_and_dose"].reason
    )
    assert (
        res.attributes["volume_per_container"].status
        == ComparisonAttributeStatus.COMPATIBLE
    )
    assert (
        res.attributes["pharmaceutical_form"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert res.overall_status == ComparisonAttributeStatus.INCOMPATIBLE
    assert res.incompatible_attributes == ["pharmaceutical_form"]


def test_negative_cases_divergent_concentration_volume_combo_units_pct_salt_route_release():
    cmp_svc = PharmaceuticalComparatorService()

    # Divergent concentration
    div_conc = cmp_svc.compare(
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("15 mg/5 ml", "15", "mg", "5", "ml")],
        ),
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("30 mg/5 ml", "30", "mg", "5", "ml")],
        ),
    )
    assert (
        div_conc.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    # Divergent total volume despite equivalent concentration
    div_vol = cmp_svc.compare(
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("15 mg/5 ml", "15", "mg", "5", "ml")],
            volume=Decimal("120"),
            volume_unit="ml",
        ),
        _profile(
            ingredients=["cloridrato de ambroxol"],
            concentrations=[_conc("3 mg/ml", "3", "mg", "1", "ml")],
            volume=Decimal("100"),
            volume_unit="ml",
        ),
    )
    assert (
        div_vol.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.COMPATIBLE
    )
    assert (
        div_vol.attributes["volume_per_container"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
    assert div_vol.overall_status == ComparisonAttributeStatus.INCOMPATIBLE

    # Active ingredient combination mismatch
    combo = cmp_svc.compare(
        _profile(
            ingredients=["amoxicilina"],
            concentrations=[
                _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="CAPSULA",
        ),
        _profile(
            ingredients=["amoxicilina", "clavulanato de potassio"],
            concentrations=[
                _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS),
                _conc("125 mg", "125", "mg", dim=ConcentrationDimension.MASS),
            ],
            form="COMPRIMIDO",
        ),
    )
    assert (
        combo.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    # Incompatible units (UI vs mg)
    ui_vs_mg = cmp_svc.compare(
        _profile(
            ingredients=["insulina humana"],
            concentrations=[
                _conc("100 ui", "100", "ui", dim=ConcentrationDimension.ACTIVITY)
            ],
            form="SOLUCAO_INJETAVEL",
        ),
        _profile(
            ingredients=["insulina humana"],
            concentrations=[
                _conc("100 mg", "100", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="SOLUCAO_INJETAVEL",
        ),
    )
    assert (
        ui_vs_mg.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    # Percentage without known base vs mg/ml
    pct_unknown = cmp_svc.compare(
        _profile(
            ingredients=["lidocaina"],
            concentrations=[
                _conc(
                    "2 %",
                    "2",
                    "%",
                    dim=ConcentrationDimension.PERCENTAGE,
                    pct_base=None,
                )
            ],
            form="SOLUCAO_INJETAVEL",
        ),
        _profile(
            ingredients=["lidocaina"],
            concentrations=[_conc("20 mg/ml", "20", "mg", "1", "ml")],
            form="SOLUCAO_INJETAVEL",
        ),
    )
    assert (
        pct_unknown.attributes["concentration_and_dose"].status
        == ComparisonAttributeStatus.AMBIGUOUS
    )

    # Salt difference
    salt_diff = cmp_svc.compare(
        _profile(
            ingredients=["amoxicilina"],
            concentrations=[
                _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="CAPSULA",
        ),
        _profile(
            ingredients=["amoxicilina tri-hidratada"],
            concentrations=[
                _conc("500 mg", "500", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="CAPSULA",
        ),
    )
    assert (
        salt_diff.attributes["active_ingredients"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    # Route difference
    route_diff = cmp_svc.compare(
        _profile(
            ingredients=["dipirona"],
            concentrations=[_conc("500 mg/ml", "500", "mg", "1", "ml")],
            form="SOLUCAO_INJETAVEL",
            route="INTRAVENOSA",
        ),
        _profile(
            ingredients=["dipirona"],
            concentrations=[_conc("500 mg/ml", "500", "mg", "1", "ml")],
            form="SOLUCAO_INJETAVEL",
            route="INTRAMUSCULAR",
        ),
    )
    assert (
        route_diff.attributes["administration_route"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )

    # Release type difference
    rel_diff = cmp_svc.compare(
        _profile(
            ingredients=["verapamil"],
            concentrations=[
                _conc("120 mg", "120", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="COMPRIMIDO",
            release_type=ReleaseType.EXTENDED,
        ),
        _profile(
            ingredients=["verapamil"],
            concentrations=[
                _conc("120 mg", "120", "mg", dim=ConcentrationDimension.MASS)
            ],
            form="COMPRIMIDO",
            release_type=ReleaseType.IMMEDIATE,
        ),
    )
    assert (
        rel_diff.attributes["release_type"].status
        == ComparisonAttributeStatus.INCOMPATIBLE
    )
