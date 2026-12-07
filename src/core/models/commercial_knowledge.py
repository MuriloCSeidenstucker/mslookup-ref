from dataclasses import dataclass, field
from enum import StrEnum
from typing import Optional


class IdentityStatus(StrEnum):
    ACTIVE = "ACTIVE"
    HISTORICAL = "HISTORICAL"
    PROVISIONAL = "PROVISIONAL"
    UNVERIFIED = "UNVERIFIED"


class BusinessNameType(StrEnum):
    LEGAL_NAME = "LEGAL_NAME"
    TRADE_NAME = "TRADE_NAME"
    PREVIOUS_NAME = "PREVIOUS_NAME"
    OFFICIAL_VARIANT = "OFFICIAL_VARIANT"
    LEGACY_INDETERMINATE = "LEGACY_INDETERMINATE"


class AliasKind(StrEnum):
    ABBREVIATION = "ABBREVIATION"
    SPELLING_VARIANT = "SPELLING_VARIANT"
    PUNCTUATION_VARIANT = "PUNCTUATION_VARIANT"
    QUOTATION_NAME = "QUOTATION_NAME"
    LEGACY_ABBREVIATION = "LEGACY_ABBREVIATION"


class VerificationStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    OFFICIAL_MATCH = "OFFICIAL_MATCH"
    MANUAL_VERIFIED = "MANUAL_VERIFIED"
    AMBIGUOUS = "AMBIGUOUS"


class RelationshipType(StrEnum):
    LEGACY_UNTYPED = "LEGACY_UNTYPED"
    CORPORATE_CONTROL = "CORPORATE_CONTROL"
    ECONOMIC_GROUP = "ECONOMIC_GROUP"
    CORPORATE_ACQUISITION = "CORPORATE_ACQUISITION"
    CORPORATE_MERGER_SUCCESSION = "CORPORATE_MERGER_SUCCESSION"
    CORPORATE_SPIN_OFF = "CORPORATE_SPIN_OFF"
    PORTFOLIO_ASSET_TRANSFER = "PORTFOLIO_ASSET_TRANSFER"
    COMMERCIAL_PARTNERSHIP = "COMMERCIAL_PARTNERSHIP"
    COMMERCIAL_REPRESENTATION = "COMMERCIAL_REPRESENTATION"
    HOLDER_MANUFACTURER = "HOLDER_MANUFACTURER"
    OTHER = "OTHER"


class ValidityStatus(StrEnum):
    UNKNOWN = "UNKNOWN"
    ACTIVE = "ACTIVE"
    ENDED = "ENDED"


class EvidenceScope(StrEnum):
    GLOBAL_GROUP = "GLOBAL_GROUP"
    NATIONAL_OPERATION = "NATIONAL_OPERATION"
    BRAZILIAN_LEGAL_ENTITIES = "BRAZILIAN_LEGAL_ENTITIES"
    SPECIFIC_BRANDS = "SPECIFIC_BRANDS"
    SPECIFIC_PRODUCTS = "SPECIFIC_PRODUCTS"
    SANITARY_REGISTRATIONS = "SANITARY_REGISTRATIONS"
    UNDETERMINED = "UNDETERMINED"


class KnowledgeSource(StrEnum):
    LEGACY_DICTIONARY = "LEGACY_DICTIONARY"
    ANVISA_DRUGS = "ANVISA_DRUGS"
    ANVISA_MEDICAL_DEVICES = "ANVISA_MEDICAL_DEVICES"
    OPERATOR_CURATION = "OPERATOR_CURATION"
    CONFERENCE_HISTORY = "CONFERENCE_HISTORY"


class CurationEntityType(StrEnum):
    IDENTITY = "IDENTITY"
    NAME = "NAME"
    ALIAS = "ALIAS"
    BRAND_ASSOCIATION = "BRAND_ASSOCIATION"
    RELATIONSHIP = "RELATIONSHIP"


class CurationAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    CONFIRM = "CONFIRM"
    MARK_AMBIGUOUS = "MARK_AMBIGUOUS"
    DEACTIVATE = "DEACTIVATE"
    REACTIVATE = "REACTIVATE"
    END_RELATIONSHIP = "END_RELATIONSHIP"
    REVIEW_RELATIONSHIP = "REVIEW_RELATIONSHIP"
    RESOLVE_RELATIONSHIP = "RESOLVE_RELATIONSHIP"
    CONTEXTUAL_CREATE = "CONTEXTUAL_CREATE"


class ResolutionMatchType(StrEnum):
    CNPJ_EXACT = "CNPJ_EXACT"
    EXTERNAL_ID_EXACT = "EXTERNAL_ID_EXACT"
    NAME_EXACT = "NAME_EXACT"
    NAME_NORMALIZED = "NAME_NORMALIZED"
    ALIAS_EXACT = "ALIAS_EXACT"
    ALIAS_NORMALIZED = "ALIAS_NORMALIZED"
    ALIAS_COMPACT = "ALIAS_COMPACT"
    BRAND_EXACT = "BRAND_EXACT"
    BRAND_NORMALIZED = "BRAND_NORMALIZED"
    BRAND_COMPACT = "BRAND_COMPACT"
    NONE = "NONE"


@dataclass
class IdentityCandidate:
    identity_id: str
    cnpj: Optional[str]
    external_id_type: Optional[str]
    external_id_value: Optional[str]
    reference_name: str
    country: Optional[str]
    status: str
    match_type: str
    matched_value: str
    evidence_source: str
    verification_status: str
    brand_name: Optional[str] = None
    brand_evidence: Optional[str] = None


@dataclass
class CommercialResolutionResult:
    query_brand_or_lab: Optional[str]
    query_manufacturer: Optional[str]
    query_business_identifier: Optional[str]
    domain_context: Optional[str]
    candidates: list[IdentityCandidate] = field(default_factory=list)
    is_ambiguous: bool = False
    ambiguity_reason: Optional[str] = None
    resolved: bool = False


@dataclass
class LegacyImportReport:
    batch_id: Optional[str]
    file_path: str
    file_sha256: str
    dry_run: bool
    entries_read: int
    distinct_cnpjs: int
    identities_created: int
    identities_reused: int
    identities_preserved_official: int
    names_created: int
    aliases_created: int
    relationships_created: int
    relationships_unresolved_target: int
    duplicate_cnpjs: list[dict] = field(default_factory=list)
    redundant_compact_aliases: list[dict] = field(default_factory=list)
    ambiguous_aliases: list[dict] = field(default_factory=list)
    unresolved_links: list[dict] = field(default_factory=list)
    invalid_entries: list[dict] = field(default_factory=list)
    consolidated_duplicate_aliases: list[dict] = field(default_factory=list)
    consolidated_relationships: list[dict] = field(default_factory=list)
