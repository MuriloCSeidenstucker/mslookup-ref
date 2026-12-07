from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Literal


class IngredientMatchKind(str, Enum):
    EXACT = "EXACT"
    INVERTED_SALT = "INVERTED_SALT"
    CLINICAL_SOLUTION_ALIAS = "CLINICAL_SOLUTION_ALIAS"
    APPROXIMATE_HYPOTHESIS = "APPROXIMATE_HYPOTHESIS"
    UNRESOLVED = "UNRESOLVED"


class ConcentrationDimension(str, Enum):
    MASS = "MASS"
    MASS_CONCENTRATION = "MASS_CONCENTRATION"
    ACTIVITY = "ACTIVITY"
    ACTIVITY_CONCENTRATION = "ACTIVITY_CONCENTRATION"
    MASS_PER_DOSE = "MASS_PER_DOSE"
    PERCENTAGE = "PERCENTAGE"
    VOLUME = "VOLUME"
    UNSUPPORTED = "UNSUPPORTED"


class ReleaseType(str, Enum):
    IMMEDIATE = "IMMEDIATE"
    EXTENDED = "EXTENDED"
    DELAYED = "DELAYED"
    CONTROLLED = "CONTROLLED"
    MODIFIED = "MODIFIED"


class ProfileCompleteness(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    MINIMAL = "MINIMAL"
    NON_MEDICATION = "NON_MEDICATION"


class ComparisonAttributeStatus(str, Enum):
    COMPATIBLE = "COMPATIBLE"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNKNOWN = "UNKNOWN"
    AMBIGUOUS = "AMBIGUOUS"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class VocabularyEntry:
    canonical_name: str
    normalized_name: str
    original_names: tuple[str, ...]
    source: str
    vocabulary_version: str
    is_compound: bool
    word_count: int
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class ActiveIngredientMatch:
    canonical_name: str
    normalized_name: str
    original_source_name: str
    matched_text: str
    match_kind: IngredientMatchKind
    confidence: Literal["EXACT", "HYPOTHESIS"]
    similarity: float | None
    is_hypothesis: bool
    chemical_variant_preserved: bool
    evidence: str


@dataclass(frozen=True)
class ConcentrationComponent:
    raw_text: str
    numerator_value: Decimal
    numerator_unit: str
    denominator_value: Decimal | None
    denominator_unit: str | None
    dimension: ConcentrationDimension
    percentage_base: str | None = None
    is_supported: bool = True
    ambiguity_note: str | None = None


@dataclass(frozen=True)
class ExtractedEvidence:
    field_name: str
    raw_span: str
    rule_name: str
    detail: str


@dataclass
class PharmaceuticalProfile:
    original_description: str
    normalized_description: str
    source_kind: Literal["BID_DESCRIPTION", "ANVISA_PRESENTATION", "MIXED"]
    is_medication_likely: bool
    completeness: ProfileCompleteness
    non_medication_indicators: list[str] = field(default_factory=list)
    active_ingredients: list[ActiveIngredientMatch] = field(default_factory=list)
    ingredient_hypotheses: list[ActiveIngredientMatch] = field(default_factory=list)
    commercial_name_informed: str | None = None
    concentrations: list[ConcentrationComponent] = field(default_factory=list)
    unit_quantities: list[ConcentrationComponent] = field(default_factory=list)
    unsupported_expressions: list[str] = field(default_factory=list)
    pharmaceutical_form: str | None = None
    pharmaceutical_form_raw: str | None = None
    administration_route: str | None = None
    administration_route_raw: str | None = None
    container_type: str | None = None
    container_type_raw: str | None = None
    volume_per_container: Decimal | None = None
    volume_unit: str | None = None
    net_weight_per_container: Decimal | None = None
    net_weight_unit: str | None = None
    units_per_package: int | None = None
    package_hierarchy: list[str] = field(default_factory=list)
    release_type: ReleaseType | None = None
    additional_characteristics: list[str] = field(default_factory=list)
    accessories: list[str] = field(default_factory=list)
    regulatory_status_suffix: str | None = None
    evidences: list[ExtractedEvidence] = field(default_factory=list)
    unknown_attributes: list[str] = field(default_factory=list)
    ambiguities: list[str] = field(default_factory=list)
    has_ambiguities: bool = False
    concentration_substance_mapping_status: str = "NOT_APPLICABLE"


@dataclass(frozen=True)
class ConversionResult:
    converted: bool
    target_value: Decimal | None
    target_unit: str | None
    factor: Decimal | None
    justification: str
    blocked_reason: str | None = None


@dataclass(frozen=True)
class AttributeComparisonResult:
    attribute: str
    status: ComparisonAttributeStatus
    left_value: str | None
    right_value: str | None
    reason: str
    evidence: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PharmaceuticalComparisonResult:
    overall_status: ComparisonAttributeStatus
    attributes: dict[str, AttributeComparisonResult]
    incompatible_attributes: list[str]
    ambiguous_attributes: list[str]
    unknown_attributes: list[str]
    summary: str
    is_regulatory_equivalence: Literal[False] = False
    notes: list[str] = field(default_factory=list)
