from decimal import Decimal

from src.core.models.pharmaceutical import (
    AttributeComparisonResult,
    ComparisonAttributeStatus,
    ConcentrationComponent,
    ConcentrationDimension,
    PharmaceuticalComparisonResult,
    PharmaceuticalProfile,
)
from src.services.pharmaceutical_conversion_service import (
    PharmaceuticalConversionService,
)

_COMPATIBLE_FORM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"COMPRIMIDO", "COMPRIMIDO_REVESTIDO"}),
)


class PharmaceuticalComparatorService:
    def __init__(
        self, conversion_service: PharmaceuticalConversionService | None = None
    ):
        self.__converter = conversion_service or PharmaceuticalConversionService()

    def compare(
        self,
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> PharmaceuticalComparisonResult:
        attributes: dict[str, AttributeComparisonResult] = {}

        if not left.is_medication_likely or not right.is_medication_likely:
            status = (
                ComparisonAttributeStatus.NOT_APPLICABLE
                if not left.is_medication_likely and not right.is_medication_likely
                else ComparisonAttributeStatus.INCOMPATIBLE
            )
            reason = (
                "Ambos os itens apresentam indicadores de não medicamento."
                if status == ComparisonAttributeStatus.NOT_APPLICABLE
                else "Um dos itens possui indicador de não medicamento."
            )
            attributes["medication_nature"] = AttributeComparisonResult(
                attribute="medication_nature",
                status=status,
                left_value="MED" if left.is_medication_likely else "NON_MED",
                right_value="MED" if right.is_medication_likely else "NON_MED",
                reason=reason,
                evidence=[
                    *left.non_medication_indicators,
                    *right.non_medication_indicators,
                ],
            )
            return PharmaceuticalComparisonResult(
                overall_status=status,
                attributes=attributes,
                incompatible_attributes=(
                    ["medication_nature"]
                    if status == ComparisonAttributeStatus.INCOMPATIBLE
                    else []
                ),
                ambiguous_attributes=[],
                unknown_attributes=[],
                summary=reason,
                is_regulatory_equivalence=False,
                notes=[
                    "Comparação estritamente técnica; não constitui equivalência regulatória."
                ],
            )

        attributes["active_ingredients"] = self._compare_active_ingredients(left, right)
        attributes["concentration_and_dose"] = self._compare_concentrations(left, right)
        attributes["pharmaceutical_form"] = self._compare_pharmaceutical_form(
            left, right
        )
        attributes["release_type"] = self._compare_release_type(left, right)
        attributes["administration_route"] = self._compare_route(left, right)
        attributes["container_type"] = self._compare_simple_equal(
            "container_type",
            left.container_type,
            right.container_type,
            label="Recipiente",
        )
        attributes["volume_per_container"] = self._compare_volume(left, right)
        attributes["units_per_package"] = self._compare_simple_equal(
            "units_per_package",
            str(left.units_per_package) if left.units_per_package is not None else None,
            (
                str(right.units_per_package)
                if right.units_per_package is not None
                else None
            ),
            label="Quantidade por embalagem",
        )

        incompatible = [
            name
            for name, item in attributes.items()
            if item.status == ComparisonAttributeStatus.INCOMPATIBLE
        ]
        ambiguous = [
            name
            for name, item in attributes.items()
            if item.status == ComparisonAttributeStatus.AMBIGUOUS
        ]
        unknown = [
            name
            for name, item in attributes.items()
            if item.status == ComparisonAttributeStatus.UNKNOWN
        ]

        if incompatible:
            overall = ComparisonAttributeStatus.INCOMPATIBLE
            summary = f"Incompatibilidade identificada em: {', '.join(incompatible)}."
        elif ambiguous:
            overall = ComparisonAttributeStatus.AMBIGUOUS
            summary = f"Comparação ambígua ou dependente de confirmação em: {', '.join(ambiguous)}."
        elif any(
            core in unknown
            for core in (
                "active_ingredients",
                "concentration_and_dose",
                "pharmaceutical_form",
            )
        ):
            overall = ComparisonAttributeStatus.UNKNOWN
            summary = f"Atributos essenciais ausentes/desconhecidos para comparação: {', '.join(unknown)}."
        else:
            overall = ComparisonAttributeStatus.COMPATIBLE
            summary = "Perfis técnicos compatíveis nos atributos identificados (sem equivalência regulatória)."

        notes = [
            "Comparação estritamente semântica/técnica entre perfis extraídos; não constitui confirmação ou equivalência regulatória.",
        ]
        if (
            "volume_per_container" in incompatible
            or "units_per_package" in incompatible
        ):
            notes.append(
                "Divergência dimensional de embalagem/volume foi diferenciada da concentração do princípio ativo."
            )

        return PharmaceuticalComparisonResult(
            overall_status=overall,
            attributes=attributes,
            incompatible_attributes=incompatible,
            ambiguous_attributes=ambiguous,
            unknown_attributes=unknown,
            summary=summary,
            is_regulatory_equivalence=False,
            notes=notes,
        )

    @staticmethod
    def _compare_active_ingredients(
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        left_exact = sorted({item.canonical_name for item in left.active_ingredients})
        right_exact = sorted({item.canonical_name for item in right.active_ingredients})
        left_hyp = sorted({item.canonical_name for item in left.ingredient_hypotheses})
        right_hyp = sorted(
            {item.canonical_name for item in right.ingredient_hypotheses}
        )

        left_display = ", ".join(left_exact or [f"~{x}" for x in left_hyp]) or None
        right_display = ", ".join(right_exact or [f"~{x}" for x in right_hyp]) or None

        if not left_exact and not right_exact:
            if left_hyp or right_hyp:
                return AttributeComparisonResult(
                    attribute="active_ingredients",
                    status=ComparisonAttributeStatus.AMBIGUOUS,
                    left_value=left_display,
                    right_value=right_display,
                    reason="Apenas hipóteses aproximadas identificadas; substâncias não confirmadas.",
                    evidence=[
                        *(f"esq:{h}" for h in left_hyp),
                        *(f"dir:{h}" for h in right_hyp),
                    ],
                )
            return AttributeComparisonResult(
                attribute="active_ingredients",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=None,
                right_value=None,
                reason="Princípio ativo ausente em ambas as descrições.",
            )

        if not left_exact or not right_exact:
            exact_side = set(left_exact or right_exact)
            hyp_side = set(right_hyp if left_exact else left_hyp)
            if hyp_side & exact_side:
                return AttributeComparisonResult(
                    attribute="active_ingredients",
                    status=ComparisonAttributeStatus.AMBIGUOUS,
                    left_value=left_display,
                    right_value=right_display,
                    reason="Um dos lados possui apenas hipótese aproximada/variante compatível sem confirmação exata.",
                    evidence=[f"intersecao_hipotese={sorted(hyp_side & exact_side)}"],
                )
            if hyp_side:
                return AttributeComparisonResult(
                    attribute="active_ingredients",
                    status=ComparisonAttributeStatus.INCOMPATIBLE,
                    left_value=left_display,
                    right_value=right_display,
                    reason="Hipótese identificada diverge da substância exata do outro perfil.",
                )
            return AttributeComparisonResult(
                attribute="active_ingredients",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=left_display,
                right_value=right_display,
                reason="Princípio ativo não identificado em um dos perfis.",
            )

        if left_exact == right_exact:
            return AttributeComparisonResult(
                attribute="active_ingredients",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=left_display,
                right_value=right_display,
                reason="Conjunto exato de princípios ativos compatível preservando variantes químicas.",
                evidence=[f"iguais={left_exact}"],
            )

        return AttributeComparisonResult(
            attribute="active_ingredients",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=left_display,
            right_value=right_display,
            reason="Conjuntos de princípios ativos ou variantes químicas distintos.",
            evidence=[
                f"somente_esquerda={sorted(set(left_exact) - set(right_exact))}",
                f"somente_direita={sorted(set(right_exact) - set(left_exact))}",
            ],
        )

    def _canonical_signature(
        self,
        component: ConcentrationComponent,
    ) -> tuple[str, Decimal | None, str | None]:
        if (
            not component.is_supported
            or component.dimension == ConcentrationDimension.UNSUPPORTED
        ):
            return (
                "UNSUPPORTED",
                component.numerator_value,
                component.numerator_unit.lower(),
            )
        conv = self.__converter.normalize_concentration_to_canonical(component)
        if (
            conv.converted
            and conv.target_value is not None
            and conv.target_unit is not None
        ):
            return (
                f"CANONICAL:{conv.target_unit}",
                conv.target_value,
                conv.target_unit,
            )
        if component.dimension == ConcentrationDimension.PERCENTAGE:
            return ("PERCENTAGE_UNKNOWN_BASE", component.numerator_value, "%")
        return (
            component.dimension.value,
            component.numerator_value,
            component.numerator_unit.lower(),
        )

    def _compare_concentrations(
        self,
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        left_all = [*left.concentrations, *left.unit_quantities]
        right_all = [*right.concentrations, *right.unit_quantities]

        left_str = "; ".join(c.raw_text for c in left_all) or None
        right_str = "; ".join(c.raw_text for c in right_all) or None

        if not left_all and not right_all:
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=None,
                right_value=None,
                reason="Nenhuma concentração ou dose identificada em ambos os perfis.",
            )
        if not left_all or not right_all:
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=left_str,
                right_value=right_str,
                reason="Concentração ou dose ausente em um dos perfis.",
            )

        if any(
            c.ambiguity_note and "agrupada" in c.ambiguity_note.lower()
            for c in [*left_all, *right_all]
        ):
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.AMBIGUOUS,
                left_value=left_str,
                right_value=right_str,
                reason="Concentração agrupada de múltiplas substâncias sem mapeamento posicional inequívoco.",
            )

        left_sigs = sorted(self._canonical_signature(c) for c in left_all)
        right_sigs = sorted(self._canonical_signature(c) for c in right_all)

        has_pct_unknown = any(
            sig[0] == "PERCENTAGE_UNKNOWN_BASE" for sig in [*left_sigs, *right_sigs]
        )
        if has_pct_unknown:
            if left_sigs == right_sigs:
                return AttributeComparisonResult(
                    attribute="concentration_and_dose",
                    status=ComparisonAttributeStatus.COMPATIBLE,
                    left_value=left_str,
                    right_value=right_str,
                    reason="Valores percentuais nominais idênticos (sem base p/v ou p/p explícita para conversão em massa).",
                )
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.AMBIGUOUS,
                left_value=left_str,
                right_value=right_str,
                reason="Porcentagem sem base de expressão conhecida (p/v vs p/p) impede conversão segura para comparação.",
            )

        if any(sig[0] == "UNSUPPORTED" for sig in [*left_sigs, *right_sigs]):
            if left_sigs == right_sigs:
                return AttributeComparisonResult(
                    attribute="concentration_and_dose",
                    status=ComparisonAttributeStatus.COMPATIBLE,
                    left_value=left_str,
                    right_value=right_str,
                    reason="Expressões em unidades não convertíveis coincidem literalmente em valor e unidade.",
                )
            left_units = {sig[2] for sig in left_sigs}
            right_units = {sig[2] for sig in right_sigs}
            if left_units == right_units:
                return AttributeComparisonResult(
                    attribute="concentration_and_dose",
                    status=ComparisonAttributeStatus.INCOMPATIBLE,
                    left_value=left_str,
                    right_value=right_str,
                    reason="Valores numéricos distintos na mesma unidade não suportada.",
                )
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.AMBIGUOUS,
                left_value=left_str,
                right_value=right_str,
                reason="Comparação envolve unidade não suportada sem regra de conversão dimensional.",
            )

        left_dims = {sig[0] for sig in left_sigs}
        right_dims = {sig[0] for sig in right_sigs}
        if left_dims != right_dims:
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.INCOMPATIBLE,
                left_value=left_str,
                right_value=right_str,
                reason=f"Dimensões farmacêuticas incompatíveis ({sorted(left_dims)} vs {sorted(right_dims)}).",
            )

        if left_sigs == right_sigs:

            def _norm_repr(value: str | None) -> str:
                return (
                    (value or "")
                    .lower()
                    .replace(",", ".")
                    .replace(" ", "")
                    .replace(";", "")
                )

            if _norm_repr(left_str) == _norm_repr(right_str):
                reason = "Concentração/dose idêntica."
            else:
                reason = (
                    f"{right_str} — equivalente a {left_str} "
                    "(mesma concentração/dose após normalização decimal)."
                )
            return AttributeComparisonResult(
                attribute="concentration_and_dose",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=left_str,
                right_value=right_str,
                reason=reason,
                evidence=[f"canonico={left_sigs}"],
            )

        return AttributeComparisonResult(
            attribute="concentration_and_dose",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=left_str,
            right_value=right_str,
            reason="Concentrações/doses divergentes após normalização dimensional.",
            evidence=[f"esq={left_sigs}", f"dir={right_sigs}"],
        )

    @staticmethod
    def _compare_pharmaceutical_form(
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        lf = left.pharmaceutical_form
        rf = right.pharmaceutical_form
        if any(
            "Formas farmacêuticas conflitantes" in amb
            for amb in [*left.ambiguities, *right.ambiguities]
        ):
            return AttributeComparisonResult(
                attribute="pharmaceutical_form",
                status=ComparisonAttributeStatus.AMBIGUOUS,
                left_value=lf,
                right_value=rf,
                reason="Uma das descrições declara múltiplas formas farmacêuticas conflitantes.",
            )
        if not lf and not rf:
            return AttributeComparisonResult(
                attribute="pharmaceutical_form",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=None,
                right_value=None,
                reason="Forma farmacêutica ausente em ambas as descrições.",
            )
        if not lf or not rf:
            return AttributeComparisonResult(
                attribute="pharmaceutical_form",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=lf,
                right_value=rf,
                reason="Forma farmacêutica ausente em uma das descrições.",
            )
        if lf == rf:
            return AttributeComparisonResult(
                attribute="pharmaceutical_form",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=lf,
                right_value=rf,
                reason="Forma farmacêutica idêntica.",
            )
        for group in _COMPATIBLE_FORM_GROUPS:
            if lf in group and rf in group:
                return AttributeComparisonResult(
                    attribute="pharmaceutical_form",
                    status=ComparisonAttributeStatus.COMPATIBLE,
                    left_value=lf,
                    right_value=rf,
                    reason=f"Formas pertencentes à mesma família sólida ({lf} / {rf}), sujeito a verificação de revestimento.",
                )
        return AttributeComparisonResult(
            attribute="pharmaceutical_form",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=lf,
            right_value=rf,
            reason=f"Formas farmacêuticas incompatíveis ({lf} vs {rf}).",
        )

    @staticmethod
    def _compare_release_type(
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        lr = left.release_type.value if left.release_type else None
        rr = right.release_type.value if right.release_type else None
        if lr is None and rr is None:
            return AttributeComparisonResult(
                attribute="release_type",
                status=ComparisonAttributeStatus.NOT_APPLICABLE,
                left_value=None,
                right_value=None,
                reason="Nenhum tipo de liberação especial especificado.",
            )
        if lr is None or rr is None:
            return AttributeComparisonResult(
                attribute="release_type",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=lr,
                right_value=rr,
                reason="Tipo de liberação especificado apenas em uma das descrições.",
            )
        if lr == rr:
            return AttributeComparisonResult(
                attribute="release_type",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=lr,
                right_value=rr,
                reason="Tipo de liberação idêntico.",
            )
        return AttributeComparisonResult(
            attribute="release_type",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=lr,
            right_value=rr,
            reason=f"Tipos de liberação incompatíveis ({lr} vs {rr}).",
        )

    @staticmethod
    def _compare_route(
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        lr = left.administration_route
        rr = right.administration_route
        if not lr and not rr:
            return AttributeComparisonResult(
                attribute="administration_route",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=None,
                right_value=None,
                reason="Via de administração não especificada.",
            )
        if not lr or not rr:
            return AttributeComparisonResult(
                attribute="administration_route",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=lr,
                right_value=rr,
                reason="Via de administração especificada apenas em um perfil.",
            )
        if lr == rr:
            return AttributeComparisonResult(
                attribute="administration_route",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=lr,
                right_value=rr,
                reason="Via de administração compatível.",
            )
        route_abbrev = {
            "INTRAVENOSA": "IV",
            "INTRAMUSCULAR": "IM",
            "SUBCUTANEA": "SC",
        }
        if "/" in lr or "/" in rr:
            left_parts = set(lr.split("/")) if "/" in lr else {route_abbrev.get(lr, lr)}
            right_parts = (
                set(rr.split("/")) if "/" in rr else {route_abbrev.get(rr, rr)}
            )
            if left_parts & right_parts:
                return AttributeComparisonResult(
                    attribute="administration_route",
                    status=ComparisonAttributeStatus.AMBIGUOUS,
                    left_value=lr,
                    right_value=rr,
                    reason="Há sobreposição parcial em múltiplas vias declaradas; confirmar exclusividade.",
                )
        return AttributeComparisonResult(
            attribute="administration_route",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=lr,
            right_value=rr,
            reason=f"Vias de administração incompatíveis ({lr} vs {rr}).",
        )

    def _compare_volume(
        self,
        left: PharmaceuticalProfile,
        right: PharmaceuticalProfile,
    ) -> AttributeComparisonResult:
        lv = left.volume_per_container
        lu = left.volume_unit
        rv = right.volume_per_container
        ru = right.volume_unit
        if lv is None and rv is None:
            return AttributeComparisonResult(
                attribute="volume_per_container",
                status=ComparisonAttributeStatus.NOT_APPLICABLE,
                left_value=None,
                right_value=None,
                reason="Volume por recipiente não aplicável/ausente em ambos.",
            )
        l_disp = f"{lv} {lu}" if lv is not None else None
        r_disp = f"{rv} {ru}" if rv is not None else None
        if lv is None or rv is None or not lu or not ru:
            return AttributeComparisonResult(
                attribute="volume_per_container",
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=l_disp,
                right_value=r_disp,
                reason="Volume por recipiente informado apenas em uma das descrições.",
            )
        l_ml = self.__converter.convert_volume(lv, lu, "ml")
        r_ml = self.__converter.convert_volume(rv, ru, "ml")
        if l_ml.converted and r_ml.converted and l_ml.target_value == r_ml.target_value:
            return AttributeComparisonResult(
                attribute="volume_per_container",
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=l_disp,
                right_value=r_disp,
                reason="Volume por recipiente equivalente.",
            )
        return AttributeComparisonResult(
            attribute="volume_per_container",
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=l_disp,
            right_value=r_disp,
            reason=f"Volumes por recipiente distintos ({l_disp} vs {r_disp}).",
        )

    @staticmethod
    def _compare_simple_equal(
        attr_name: str,
        left_val: str | None,
        right_val: str | None,
        *,
        label: str,
    ) -> AttributeComparisonResult:
        if left_val is None and right_val is None:
            return AttributeComparisonResult(
                attribute=attr_name,
                status=ComparisonAttributeStatus.NOT_APPLICABLE,
                left_value=None,
                right_value=None,
                reason=f"{label} não informado em ambos.",
            )
        if left_val is None or right_val is None:
            return AttributeComparisonResult(
                attribute=attr_name,
                status=ComparisonAttributeStatus.UNKNOWN,
                left_value=left_val,
                right_value=right_val,
                reason=f"{label} informado apenas em um dos perfis.",
            )
        if left_val == right_val:
            return AttributeComparisonResult(
                attribute=attr_name,
                status=ComparisonAttributeStatus.COMPATIBLE,
                left_value=left_val,
                right_value=right_val,
                reason=f"{label} compatível.",
            )
        return AttributeComparisonResult(
            attribute=attr_name,
            status=ComparisonAttributeStatus.INCOMPATIBLE,
            left_value=left_val,
            right_value=right_val,
            reason=f"{label} incompatível ({left_val} vs {right_val}).",
        )
