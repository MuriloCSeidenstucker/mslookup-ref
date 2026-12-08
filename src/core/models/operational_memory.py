from dataclasses import dataclass, field
from enum import StrEnum
from typing import Optional


class ProductDomain(StrEnum):
    DRUG = "DRUG"
    MEDICAL_DEVICE = "MEDICAL_DEVICE"
    UNDETERMINED = "UNDETERMINED"


class OperationalCatalogSource(StrEnum):
    CONFERENCE_HISTORY = "CONFERENCE_HISTORY"
    EXTERNAL_SPREADSHEET = "EXTERNAL_SPREADSHEET"
    MANUAL_CURATION = "MANUAL_CURATION"


class AssociationOrigin(StrEnum):
    EXTERNAL_SPREADSHEET = "EXTERNAL_SPREADSHEET"
    CONFERENCE_SELECTION = "CONFERENCE_SELECTION"
    MANUAL_ENTRY = "MANUAL_ENTRY"
    OPERATOR_REVIEW = "OPERATOR_REVIEW"
    CORRECTION = "CORRECTION"


class OperationalReviewStatus(StrEnum):
    UNREVIEWED_REFERENCE = "UNREVIEWED_REFERENCE"
    OPERATIONAL_CONFIRMED = "OPERATIONAL_CONFIRMED"
    PENDING_REVALUATION = "PENDING_REVALUATION"
    CORRECTED = "CORRECTED"
    DEACTIVATED = "DEACTIVATED"


class SanitaryCategory(StrEnum):
    REGISTERED = "REGISTERED"
    NOTIFIED = "NOTIFIED"
    EXEMPT = "EXEMPT"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    OTHER = "OTHER"
    NUMBER_PROVIDED = "NUMBER_PROVIDED"
    UNKNOWN = "UNKNOWN"


class OfficialPresenceStatus(StrEnum):
    ABSENT = "ABSENT"
    PRESENT_SINGLE = "PRESENT_SINGLE"
    PRESENT_AMBIGUOUS = "PRESENT_AMBIGUOUS"
    NOT_CHECKED = "NOT_CHECKED"


class MemoryMatchClassification(StrEnum):
    EXACT_FINGERPRINT = "EXACT_FINGERPRINT"
    HYPOTHESIS_TEXTUAL_AND_TRAITS = "HYPOTHESIS_TEXTUAL_AND_TRAITS"
    HYPOTHESIS_DESCRIPTION_ONLY = "HYPOTHESIS_DESCRIPTION_ONLY"
    TECHNICAL_CONFLICT = "TECHNICAL_CONFLICT"
    BRAND_CONFLICT = "BRAND_CONFLICT"


class MemoryEventEntityType(StrEnum):
    PRODUCT = "PRODUCT"
    OBSERVATION = "OBSERVATION"
    SANITARY_ASSOCIATION = "SANITARY_ASSOCIATION"


class MemoryEventAction(StrEnum):
    CREATE_PRODUCT = "CREATE_PRODUCT"
    DEACTIVATE_PRODUCT = "DEACTIVATE_PRODUCT"
    RECORD_OBSERVATION = "RECORD_OBSERVATION"
    CREATE_ASSOCIATION = "CREATE_ASSOCIATION"
    CONFIRM_ASSOCIATION = "CONFIRM_ASSOCIATION"
    CORRECT_ASSOCIATION = "CORRECT_ASSOCIATION"
    DEACTIVATE_ASSOCIATION = "DEACTIVATE_ASSOCIATION"
    MARK_PENDING_REVALUATION = "MARK_PENDING_REVALUATION"
    REVALIDATE_OFFICIAL = "REVALIDATE_OFFICIAL"


@dataclass
class TechnicalProfile:
    materials: list[str] = field(default_factory=list)
    concentrations: list[str] = field(default_factory=list)
    dosage_forms: list[str] = field(default_factory=list)
    specs: list[str] = field(default_factory=list)
    nominal_sizes: list[str] = field(default_factory=list)
    sterility: Optional[str] = None
    latex: Optional[str] = None
    powder: Optional[str] = None
    surgical_scope: Optional[str] = None
    patient_group: Optional[str] = None
    reusability: Optional[str] = None
    extra_traits: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = {
            "materials": sorted(set(self.materials)),
            "concentrations": sorted(set(self.concentrations)),
            "dosage_forms": sorted(set(self.dosage_forms)),
            "specs": sorted(set(self.specs)),
            "sterility": self.sterility,
            "latex": self.latex,
            "powder": self.powder,
            "surgical_scope": self.surgical_scope,
            "patient_group": self.patient_group,
            "reusability": self.reusability,
            "extra_traits": sorted(set(self.extra_traits)),
        }
        if self.nominal_sizes:
            data["nominal_sizes"] = sorted(set(self.nominal_sizes))
        return data

    def fingerprint(self) -> str:
        payload = self.to_dict()
        parts: list[str] = []
        for key in (
            "materials",
            "concentrations",
            "dosage_forms",
            "specs",
            "nominal_sizes",
            "extra_traits",
        ):
            vals = payload.get(key) or []
            if vals:
                parts.append(f"{key}={','.join(vals)}")
        for key in (
            "sterility",
            "latex",
            "powder",
            "surgical_scope",
            "patient_group",
            "reusability",
        ):
            val = payload.get(key)
            if val:
                parts.append(f"{key}={val}")
        return "|".join(parts) if parts else "none"


OPERATIONAL_NORMALIZATION_VERSION = "op_mem_norm_v1"
OPERATIONAL_COMPARISON_PROFILE_VERSION = "op_mem_cmp_v2"


@dataclass
class ProductIdentification:
    domain: str
    original_description: str
    normalized_description: str
    offered_brand: Optional[str]
    normalized_brand: Optional[str]
    core_tokens: list[str]
    technical_profile: TechnicalProfile
    technical_fingerprint: str
    comparison_fingerprint: str
    normalization_version: str
    identity_key: str
