from typing import Optional

from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    CommercialResolutionResult,
    IdentityCandidate,
    ResolutionMatchType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import BusinessIdentityEntity
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    compact_commercial_text,
    normalize_commercial_text,
    validate_cnpj,
)

_MATCH_PRIORITY: dict[str, int] = {
    ResolutionMatchType.CNPJ_EXACT: 1,
    ResolutionMatchType.EXTERNAL_ID_EXACT: 2,
    ResolutionMatchType.NAME_EXACT: 3,
    ResolutionMatchType.NAME_NORMALIZED: 4,
    ResolutionMatchType.ALIAS_EXACT: 5,
    ResolutionMatchType.ALIAS_NORMALIZED: 6,
    ResolutionMatchType.ALIAS_COMPACT: 7,
    ResolutionMatchType.BRAND_EXACT: 8,
    ResolutionMatchType.BRAND_NORMALIZED: 9,
    ResolutionMatchType.BRAND_COMPACT: 10,
    ResolutionMatchType.NONE: 99,
}

_VERIFICATION_PRIORITY: dict[str, int] = {
    VerificationStatus.OFFICIAL_MATCH: 1,
    VerificationStatus.MANUAL_VERIFIED: 2,
    VerificationStatus.UNVERIFIED: 3,
    VerificationStatus.AMBIGUOUS: 4,
}


class CommercialIdentityResolverService:
    def __init__(self, session: Session):
        self.session = session
        self.repo = CommercialKnowledgeRepository(session)

    def resolve(
        self,
        *,
        brand_or_lab: Optional[str] = None,
        manufacturer: Optional[str] = None,
        business_identifier: Optional[str] = None,
        domain_context: Optional[str] = None,
    ) -> CommercialResolutionResult:
        candidates_by_identity: dict[str, tuple[IdentityCandidate, bool]] = {}

        if business_identifier and business_identifier.strip():
            self._collect_identifier_matches(
                business_identifier.strip(), candidates_by_identity
            )

        if not candidates_by_identity:
            if brand_or_lab and brand_or_lab.strip():
                self._collect_term_matches(brand_or_lab.strip(), candidates_by_identity)
            if manufacturer and manufacturer.strip():
                self._collect_term_matches(manufacturer.strip(), candidates_by_identity)

        ordered = sorted(
            candidates_by_identity.values(),
            key=lambda item: (
                _MATCH_PRIORITY.get(item[0].match_type, 99),
                _VERIFICATION_PRIORITY.get(item[0].verification_status, 99),
                item[0].cnpj or "",
                item[0].reference_name,
            ),
        )
        candidates = [item[0] for item in ordered]
        explicit_ambiguous = any(item[1] for item in ordered)

        is_ambiguous = len(candidates) > 1 or explicit_ambiguous
        ambiguity_reason: Optional[str] = None
        if len(candidates) > 1:
            ambiguity_reason = f"Matched {len(candidates)} distinct business identities without deterministic tie-breaker"
        elif explicit_ambiguous:
            ambiguity_reason = "Matched evidence record is flagged as AMBIGUOUS"

        return CommercialResolutionResult(
            query_brand_or_lab=brand_or_lab,
            query_manufacturer=manufacturer,
            query_business_identifier=business_identifier,
            domain_context=domain_context,
            candidates=candidates,
            is_ambiguous=is_ambiguous,
            ambiguity_reason=ambiguity_reason,
            resolved=len(candidates) > 0,
        )

    def _collect_identifier_matches(
        self,
        identifier: str,
        out: dict[str, tuple[IdentityCandidate, bool]],
    ) -> None:
        cnpj_digits = validate_cnpj(identifier)
        if cnpj_digits:
            identity = self.repo.get_by_cnpj(cnpj_digits)
            if identity is not None and identity.is_active:
                self._register_candidate(
                    out,
                    identity=identity,
                    match_type=ResolutionMatchType.CNPJ_EXACT,
                    matched_value=cnpj_digits,
                    evidence_source=identity.source,
                    verification_status=identity.verification_status,
                    evidence_ambiguous=identity.verification_status
                    == VerificationStatus.AMBIGUOUS,
                )
            return

        for identity in self.repo.get_by_external_id(identifier):
            if not identity.is_active:
                continue
            self._register_candidate(
                out,
                identity=identity,
                match_type=ResolutionMatchType.EXTERNAL_ID_EXACT,
                matched_value=identity.external_id_value or identifier,
                evidence_source=identity.source,
                verification_status=identity.verification_status,
                evidence_ambiguous=identity.verification_status
                == VerificationStatus.AMBIGUOUS,
            )

    def _collect_term_matches(
        self,
        term: str,
        out: dict[str, tuple[IdentityCandidate, bool]],
    ) -> None:
        norm = normalize_commercial_text(term)
        comp = compact_commercial_text(term)
        if not norm:
            return

        is_short_token = len(norm) <= 3 or len(comp) <= 3

        for name_ent, identity in self.repo.find_names_by_normalized(norm):
            match_type = (
                ResolutionMatchType.NAME_EXACT
                if name_ent.name.strip().casefold() == term.casefold()
                else ResolutionMatchType.NAME_NORMALIZED
            )
            self._register_candidate(
                out,
                identity=identity,
                match_type=match_type,
                matched_value=name_ent.name,
                evidence_source=name_ent.source,
                verification_status=name_ent.verification_status,
                evidence_ambiguous=name_ent.verification_status
                == VerificationStatus.AMBIGUOUS,
            )

        if not is_short_token and comp:
            for name_ent, identity in self.repo.find_names_by_compact(comp):
                self._register_candidate(
                    out,
                    identity=identity,
                    match_type=ResolutionMatchType.NAME_NORMALIZED,
                    matched_value=name_ent.name,
                    evidence_source=name_ent.source,
                    verification_status=name_ent.verification_status,
                    evidence_ambiguous=name_ent.verification_status
                    == VerificationStatus.AMBIGUOUS,
                )

        for alias_ent, identity in self.repo.find_aliases_by_normalized(norm):
            match_type = (
                ResolutionMatchType.ALIAS_EXACT
                if alias_ent.alias.strip().casefold() == term.casefold()
                else ResolutionMatchType.ALIAS_NORMALIZED
            )
            self._register_candidate(
                out,
                identity=identity,
                match_type=match_type,
                matched_value=alias_ent.alias,
                evidence_source=alias_ent.source,
                verification_status=alias_ent.verification_status,
                evidence_ambiguous=alias_ent.verification_status
                == VerificationStatus.AMBIGUOUS,
            )

        if not is_short_token and comp:
            for alias_ent, identity in self.repo.find_aliases_by_compact(comp):
                self._register_candidate(
                    out,
                    identity=identity,
                    match_type=ResolutionMatchType.ALIAS_COMPACT,
                    matched_value=alias_ent.alias,
                    evidence_source=alias_ent.source,
                    verification_status=alias_ent.verification_status,
                    evidence_ambiguous=alias_ent.verification_status
                    == VerificationStatus.AMBIGUOUS,
                )

        for (
            brand_ent,
            assoc_ent,
            identity,
        ) in self.repo.find_brand_associations_by_normalized(norm):
            match_type = (
                ResolutionMatchType.BRAND_EXACT
                if brand_ent.brand_name.strip().casefold() == term.casefold()
                else ResolutionMatchType.BRAND_NORMALIZED
            )
            self._register_candidate(
                out,
                identity=identity,
                match_type=match_type,
                matched_value=brand_ent.brand_name,
                evidence_source=assoc_ent.source,
                verification_status=assoc_ent.verification_status,
                brand_name=brand_ent.brand_name,
                brand_evidence=assoc_ent.evidence_type,
                evidence_ambiguous=assoc_ent.verification_status
                == VerificationStatus.AMBIGUOUS,
            )

        if not is_short_token and comp:
            for (
                brand_ent,
                assoc_ent,
                identity,
            ) in self.repo.find_brand_associations_by_compact(comp):
                self._register_candidate(
                    out,
                    identity=identity,
                    match_type=ResolutionMatchType.BRAND_COMPACT,
                    matched_value=brand_ent.brand_name,
                    evidence_source=assoc_ent.source,
                    verification_status=assoc_ent.verification_status,
                    brand_name=brand_ent.brand_name,
                    brand_evidence=assoc_ent.evidence_type,
                    evidence_ambiguous=assoc_ent.verification_status
                    == VerificationStatus.AMBIGUOUS,
                )

    @staticmethod
    def _register_candidate(
        out: dict[str, tuple[IdentityCandidate, bool]],
        *,
        identity: BusinessIdentityEntity,
        match_type: str,
        matched_value: str,
        evidence_source: str,
        verification_status: str,
        evidence_ambiguous: bool,
        brand_name: Optional[str] = None,
        brand_evidence: Optional[str] = None,
    ) -> None:
        candidate = IdentityCandidate(
            identity_id=identity.id,
            cnpj=identity.cnpj,
            external_id_type=identity.external_id_type,
            external_id_value=identity.external_id_value,
            reference_name=identity.reference_name,
            country=identity.country,
            status=identity.status,
            match_type=match_type,
            matched_value=matched_value,
            evidence_source=evidence_source,
            verification_status=verification_status,
            brand_name=brand_name,
            brand_evidence=brand_evidence,
        )
        existing = out.get(identity.id)
        if existing is None:
            out[identity.id] = (candidate, evidence_ambiguous)
            return

        current_cand, current_ambiguous = existing
        new_rank = _MATCH_PRIORITY.get(candidate.match_type, 99)
        old_rank = _MATCH_PRIORITY.get(current_cand.match_type, 99)
        if new_rank < old_rank:
            out[identity.id] = (candidate, current_ambiguous or evidence_ambiguous)
        elif evidence_ambiguous and not current_ambiguous:
            out[identity.id] = (current_cand, True)
