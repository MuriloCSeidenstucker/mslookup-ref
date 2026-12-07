from decimal import Decimal

from src.core.models.pharmaceutical import (
    ConcentrationComponent,
    ConcentrationDimension,
    ConversionResult,
)

_MASS_FACTORS_TO_MG: dict[str, Decimal] = {
    "mcg": Decimal("0.001"),
    "mg": Decimal("1"),
    "g": Decimal("1000"),
    "kg": Decimal("1000000"),
}

_VOLUME_FACTORS_TO_ML: dict[str, Decimal] = {
    "ml": Decimal("1"),
    "l": Decimal("1000"),
}


class PharmaceuticalConversionService:
    @staticmethod
    def convert_mass(value: Decimal, from_unit: str, to_unit: str) -> ConversionResult:
        src = from_unit.strip().lower()
        dst = to_unit.strip().lower()
        if src not in _MASS_FACTORS_TO_MG or dst not in _MASS_FACTORS_TO_MG:
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Unidade não suportada para conversão de massa.",
                blocked_reason=f"Conversão não suportada entre '{from_unit}' e '{to_unit}'.",
            )
        factor = _MASS_FACTORS_TO_MG[src] / _MASS_FACTORS_TO_MG[dst]
        return ConversionResult(
            converted=True,
            target_value=(value * factor).normalize(),
            target_unit=dst,
            factor=factor,
            justification=f"1 {src} = {factor.normalize()} {dst}",
        )

    @staticmethod
    def convert_volume(
        value: Decimal, from_unit: str, to_unit: str
    ) -> ConversionResult:
        src = from_unit.strip().lower()
        dst = to_unit.strip().lower()
        if src not in _VOLUME_FACTORS_TO_ML or dst not in _VOLUME_FACTORS_TO_ML:
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Unidade não suportada para conversão de volume.",
                blocked_reason=f"Conversão não suportada entre '{from_unit}' e '{to_unit}'.",
            )
        factor = _VOLUME_FACTORS_TO_ML[src] / _VOLUME_FACTORS_TO_ML[dst]
        return ConversionResult(
            converted=True,
            target_value=(value * factor).normalize(),
            target_unit=dst,
            factor=factor,
            justification=f"1 {src} = {factor.normalize()} {dst}",
        )

    @staticmethod
    def convert_percentage(
        value: Decimal,
        *,
        base_expression: str | None,
    ) -> ConversionResult:
        normalized_base = (base_expression or "UNKNOWN").strip().upper()
        if normalized_base in {"W_V", "P_V", "M_V", "W/V", "P/V", "M/V"}:
            return ConversionResult(
                converted=True,
                target_value=(value * Decimal("10")).normalize(),
                target_unit="mg/ml",
                factor=Decimal("10"),
                justification="Conversão percentual p/v explícita: 1% p/v = 10 mg/ml.",
            )
        if normalized_base in {"W_W", "P_P", "M_M", "W/W", "P/P", "M/M"}:
            return ConversionResult(
                converted=True,
                target_value=(value * Decimal("10")).normalize(),
                target_unit="mg/g",
                factor=Decimal("10"),
                justification="Conversão percentual p/p explícita: 1% p/p = 10 mg/g.",
            )
        return ConversionResult(
            converted=False,
            target_value=None,
            target_unit=None,
            factor=None,
            justification="Conversão percentual bloqueada por ausência de base explícita.",
            blocked_reason="Não é permitido converter porcentagem para mg/ml ou mg/g sem conhecer sua base de expressão (p/v vs p/p).",
        )

    @staticmethod
    def convert_ui_to_mass(
        value: Decimal,
        *,
        substance_factor_mg_per_ui: Decimal | None = None,
        substance_name: str | None = None,
    ) -> ConversionResult:
        if substance_factor_mg_per_ui is None or substance_factor_mg_per_ui <= 0:
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Conversão UI -> massa bloqueada sem fator específico da substância.",
                blocked_reason="UI (Unidade Internacional) depende de atividade biológica e não pode ser convertida em massa sem fator específico comprovado.",
            )
        label = substance_name or "substância informada"
        return ConversionResult(
            converted=True,
            target_value=(value * substance_factor_mg_per_ui).normalize(),
            target_unit="mg",
            factor=substance_factor_mg_per_ui,
            justification=f"Conversão UI -> mg com fator explícito ({substance_factor_mg_per_ui} mg/UI) para {label}.",
        )

    @classmethod
    def normalize_concentration_to_canonical(
        cls,
        component: ConcentrationComponent,
    ) -> ConversionResult:
        if (
            not component.is_supported
            or component.dimension == ConcentrationDimension.UNSUPPORTED
        ):
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Expressão não suportada preservada sem conversão.",
                blocked_reason=f"Unidade '{component.numerator_unit}' não suportada para conversão automática.",
            )

        num_unit = component.numerator_unit.lower()
        den_unit = (
            component.denominator_unit.lower() if component.denominator_unit else None
        )
        den_value = component.denominator_value or Decimal("1")

        if component.dimension == ConcentrationDimension.PERCENTAGE:
            return cls.convert_percentage(
                component.numerator_value, base_expression=component.percentage_base
            )

        if component.dimension == ConcentrationDimension.MASS and den_unit is None:
            return cls.convert_mass(component.numerator_value, num_unit, "mg")

        if (
            component.dimension == ConcentrationDimension.MASS_CONCENTRATION
            and den_unit in _VOLUME_FACTORS_TO_ML
        ):
            mass_conv = cls.convert_mass(component.numerator_value, num_unit, "mg")
            vol_conv = cls.convert_volume(den_value, den_unit, "ml")
            if (
                not mass_conv.converted
                or not vol_conv.converted
                or not vol_conv.target_value
            ):
                return ConversionResult(
                    converted=False,
                    target_value=None,
                    target_unit=None,
                    factor=None,
                    justification="Falha ao normalizar concentração massa/volume.",
                    blocked_reason="Unidade incompatível.",
                )
            mg_per_ml = (mass_conv.target_value / vol_conv.target_value).normalize()
            return ConversionResult(
                converted=True,
                target_value=mg_per_ml,
                target_unit="mg/ml",
                factor=(
                    mg_per_ml / component.numerator_value
                    if component.numerator_value
                    else None
                ),
                justification=f"Normalização dimensional equivalente a {mg_per_ml} mg/ml.",
            )

        if (
            component.dimension == ConcentrationDimension.MASS_CONCENTRATION
            and den_unit in _MASS_FACTORS_TO_MG
        ):
            num_mg = cls.convert_mass(component.numerator_value, num_unit, "mg")
            den_g = cls.convert_mass(den_value, den_unit, "g")
            if not num_mg.converted or not den_g.converted or not den_g.target_value:
                return ConversionResult(
                    converted=False,
                    target_value=None,
                    target_unit=None,
                    factor=None,
                    justification="Falha ao normalizar concentração massa/massa.",
                    blocked_reason="Unidade incompatível.",
                )
            mg_per_g = (num_mg.target_value / den_g.target_value).normalize()
            return ConversionResult(
                converted=True,
                target_value=mg_per_g,
                target_unit="mg/g",
                factor=None,
                justification=f"Normalização dimensional equivalente a {mg_per_g} mg/g.",
            )

        if (
            component.dimension == ConcentrationDimension.MASS_PER_DOSE
            and den_unit in {"dose", "jato"}
        ):
            mass_conv = cls.convert_mass(component.numerator_value, num_unit, "mcg")
            if mass_conv.converted and mass_conv.target_value is not None:
                per_actuation = (mass_conv.target_value / den_value).normalize()
                target_unit = f"mcg/{den_unit}"
                return ConversionResult(
                    converted=True,
                    target_value=per_actuation,
                    target_unit=target_unit,
                    factor=mass_conv.factor,
                    justification=f"Normalização equivalente a {per_actuation} {target_unit}.",
                )

        if (
            component.dimension == ConcentrationDimension.ACTIVITY
            and num_unit == "ui"
            and den_unit is None
        ):
            return ConversionResult(
                converted=True,
                target_value=component.numerator_value.normalize(),
                target_unit="ui",
                factor=Decimal("1"),
                justification="Atividade biológica em UI preservada sem conversão em massa.",
            )

        if (
            component.dimension == ConcentrationDimension.ACTIVITY_CONCENTRATION
            and num_unit in {"ui", "u"}
            and den_unit in _VOLUME_FACTORS_TO_ML
        ):
            vol_conv = cls.convert_volume(den_value, den_unit, "ml")
            if vol_conv.converted and vol_conv.target_value:
                per_ml = (component.numerator_value / vol_conv.target_value).normalize()
                return ConversionResult(
                    converted=True,
                    target_value=per_ml,
                    target_unit=f"{num_unit}/ml",
                    factor=None,
                    justification=f"Concentração de atividade normalizada para {per_ml} {num_unit}/ml.",
                )

        if (
            component.dimension == ConcentrationDimension.ACTIVITY_CONCENTRATION
            and num_unit in {"ui", "u"}
            and den_unit in _MASS_FACTORS_TO_MG
        ):
            mass_g = cls.convert_mass(den_value, den_unit, "g")
            if mass_g.converted and mass_g.target_value:
                per_g = (component.numerator_value / mass_g.target_value).normalize()
                return ConversionResult(
                    converted=True,
                    target_value=per_g,
                    target_unit=f"{num_unit}/g",
                    factor=None,
                    justification=f"Concentração de atividade normalizada para {per_g} {num_unit}/g.",
                )

        return ConversionResult(
            converted=False,
            target_value=None,
            target_unit=None,
            factor=None,
            justification="Dimensão sem conversão automática adicional.",
            blocked_reason=f"Dimensão '{component.dimension.value}' não possui conversão canônica direta.",
        )

    @classmethod
    def compute_total_active_in_container(
        cls,
        component: ConcentrationComponent,
        *,
        container_volume: Decimal | None,
        container_volume_unit: str | None,
    ) -> ConversionResult:
        if (
            container_volume is None
            or container_volume <= 0
            or not container_volume_unit
        ):
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Volume do recipiente ausente.",
                blocked_reason="Não é possível calcular quantidade total no recipiente sem volume identificado.",
            )
        vol_ml = cls.convert_volume(container_volume, container_volume_unit, "ml")
        if not vol_ml.converted or vol_ml.target_value is None:
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Unidade de volume do recipiente incompatível.",
                blocked_reason=vol_ml.blocked_reason,
            )

        norm_conc = cls.normalize_concentration_to_canonical(component)
        if (
            not norm_conc.converted
            or norm_conc.target_value is None
            or not norm_conc.target_unit
        ):
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Concentração não permite multiplicação direta por volume.",
                blocked_reason=norm_conc.blocked_reason,
            )
        if norm_conc.target_unit not in {"mg/ml", "ui/ml"}:
            return ConversionResult(
                converted=False,
                target_value=None,
                target_unit=None,
                factor=None,
                justification="Apenas concentrações por mL permitem cálculo de total por volume do recipiente.",
                blocked_reason=f"Unidade normalizada '{norm_conc.target_unit}' não é por volume.",
            )

        total = (norm_conc.target_value * vol_ml.target_value).normalize()
        target_unit = "mg" if norm_conc.target_unit == "mg/ml" else "ui"
        return ConversionResult(
            converted=True,
            target_value=total,
            target_unit=target_unit,
            factor=vol_ml.target_value,
            justification=(
                f"{norm_conc.target_value} {norm_conc.target_unit} x {vol_ml.target_value} ml "
                f"= {total} {target_unit} por recipiente."
            ),
        )
