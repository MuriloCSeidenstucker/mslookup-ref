import re

from src.core.models.conferences import ConferenceDomain, ItemDomain
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.utils.normalizer import normalize_text

_STRONG_DEVICE_TOKENS = frozenset(
    {
        "luva",
        "luvas",
        "seringa",
        "cateter",
        "sonda",
        "equipo",
        "curativo",
        "gaze",
        "atadura",
        "agulha",
        "scalp",
        "bisturi",
        "protese",
        "ortese",
        "eletrodo",
        "sensor",
        "glicosimetro",
        "glicosimetros",
        "fita",
        "tira",
        "mascara",
        "avental",
        "touca",
        "sapatilha",
        "coletor",
        "tubo",
        "lanca",
        "lanceta",
        "compressa",
        "esparadrapo",
        "micropore",
        "canula",
        "dreno",
        "pinça",
        "pinca",
        "tesoura",
        "termometro",
        "oximetro",
        "estetoscopio",
        "esfigmomanometro",
    }
)

_PHARMA_CONTEXT_RE = re.compile(
    r"\b(comprimido|capsula|ampola|frasco-ampola|suspensao|solucao injetavel|xarope|pomada|mg/ml|mcg|mg|ui)\b"
)


def suggest_item_domain(
    *,
    description: str,
    conference_domain: str | None,
    interpreter: PharmaceuticalInterpreterService,
) -> str:
    conf_dom = (conference_domain or ConferenceDomain.MEDICAL_DEVICES.value).upper()
    if conf_dom == ConferenceDomain.MEDICAL_DEVICES.value:
        return ItemDomain.MEDICAL_DEVICE.value

    norm = normalize_text(description) or ""
    tokens = set(re.findall(r"[a-z0-9]+", norm))
    device_hits = tokens & _STRONG_DEVICE_TOKENS
    profile = interpreter.interpret(description)

    if conf_dom == ConferenceDomain.MEDICATIONS.value:
        if not profile.is_medication_likely or (
            device_hits
            and not profile.active_ingredients
            and not profile.ingredient_hypotheses
        ):
            return ItemDomain.INDETERMINATE.value
        return ItemDomain.MEDICATION.value

    if not profile.is_medication_likely:
        if device_hits:
            return ItemDomain.MEDICAL_DEVICE.value
        return ItemDomain.INDETERMINATE.value

    has_drug_substance = bool(
        profile.active_ingredients or profile.ingredient_hypotheses
    )
    has_pharma_signal = bool(
        profile.concentrations
        or profile.unit_quantities
        or profile.pharmaceutical_form
        or _PHARMA_CONTEXT_RE.search(norm)
    )

    if device_hits and not profile.active_ingredients and not has_pharma_signal:
        return ItemDomain.MEDICAL_DEVICE.value
    if has_drug_substance and not (device_hits and "seringa preenchida" not in norm):
        return ItemDomain.MEDICATION.value
    if device_hits and not has_drug_substance:
        return ItemDomain.MEDICAL_DEVICE.value
    if has_pharma_signal and not device_hits:
        return ItemDomain.MEDICATION.value
    return ItemDomain.INDETERMINATE.value


def effective_item_domain(
    *,
    item_domain: str | None,
    conference_domain: str | None,
) -> str:
    if item_domain:
        return item_domain
    if conference_domain == ConferenceDomain.MEDICATIONS.value:
        return ItemDomain.MEDICATION.value
    if conference_domain == ConferenceDomain.MIXED.value:
        return ItemDomain.INDETERMINATE.value
    return ItemDomain.MEDICAL_DEVICE.value
