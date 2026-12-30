import json
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    BadRequestDomainError,
    ConferenceItemNotFoundError,
    ConferenceNotFoundError,
    NotFoundDomainError,
    OperationalMemoryUnavailableError,
)
from src.core.models.conferences import DecisionSource, SanitaryDecisionType
from src.core.models.operational_memory import (
    OPERATIONAL_COMPARISON_PROFILE_VERSION,
    AssociationOrigin,
    MemoryEventAction,
    MemoryEventEntityType,
    MemoryMatchClassification,
    OfficialPresenceStatus,
    OperationalCatalogSource,
    OperationalReviewStatus,
    SanitaryCategory,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.medical_device_entity import IngestionMetadataEntity
from src.infra.db.entities.operational_memory_entity import (
    OperationalMemoryEventEntity,
    OperationalProductEntity,
    OperationalProductObservationEntity,
    OperationalSanitaryAssociationEntity,
    has_operational_memory_tables,
)
from src.repositories.operational_memory_repository import OperationalMemoryRepository
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)
from src.utils.device_search_tokens import normalize_digits
from src.utils.normalizer import normalize_text
from src.utils.operational_product_identifier import (
    CONTROLLED_PHARMA_ALIASES,
    compare_technical_profiles,
    expand_controlled_memory_abbreviations,
    extract_comparison_technical_profile,
    extract_detailed_technical_profile,
    extract_memory_retrieval_tokens,
    find_missing_critical_attributes,
    find_unrequested_historical_attributes,
    identify_product,
    normalize_product_description,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _serialize_association(assoc: OperationalSanitaryAssociationEntity) -> dict:
    return {
        "id": assoc.id,
        "product_id": assoc.product_id,
        "registration_number": assoc.registration_number,
        "sanitary_category": assoc.sanitary_category,
        "origin": assoc.origin,
        "review_status": assoc.review_status,
        "official_presence_status": assoc.official_presence_status,
        "official_base": assoc.official_base,
        "base_source_updated_at": assoc.base_source_updated_at,
        "revaluation_reason": assoc.revaluation_reason,
        "conference_id": assoc.conference_id,
        "conference_item_id": assoc.conference_item_id,
        "decision_event_id": assoc.decision_event_id,
        "source_observation_id": assoc.source_observation_id,
        "brand_divergence_status": assoc.brand_divergence_status,
        "evidence": assoc.evidence,
        "notes": assoc.notes,
        "supersedes_association_id": assoc.supersedes_association_id,
        "related_presentation_registration": assoc.related_presentation_registration,
        "related_presentation_description": assoc.related_presentation_description,
        "sanitary_domain": assoc.sanitary_domain,
        "confirmed_at": assoc.confirmed_at.isoformat() if assoc.confirmed_at else None,
        "confirmed_by": assoc.confirmed_by,
        "is_active": assoc.is_active,
        "deactivated_at": (
            assoc.deactivated_at.isoformat() if assoc.deactivated_at else None
        ),
        "deactivation_reason": assoc.deactivation_reason,
    }


def _serialize_product(prod: OperationalProductEntity) -> dict:
    return {
        "id": prod.id,
        "identity_key": prod.identity_key,
        "domain": prod.domain,
        "original_description": prod.original_description,
        "normalized_description": prod.normalized_description,
        "offered_brand": prod.offered_brand,
        "normalized_brand": prod.normalized_brand,
        "commercial_identity_id": prod.commercial_identity_id,
        "commercial_identity_label": prod.commercial_identity_label,
        "commercial_resolution_status": prod.commercial_resolution_status,
        "technical_fingerprint": prod.technical_fingerprint,
        "comparison_fingerprint": prod.technical_fingerprint,
        "normalization_version": prod.normalization_version,
        "source": prod.source,
        "source_reference": prod.source_reference,
        "is_active": prod.is_active,
    }


def _has_official_tables(session: Session) -> bool:
    insp = inspect(session.connection())
    return insp.has_table("medical_devices") and insp.has_table("drugs")


def _has_commercial_tables(session: Session) -> bool:
    insp = inspect(session.connection())
    return insp.has_table("business_identities") and insp.has_table("business_aliases")


class OperationalMemoryService:
    def __init__(self, session: Session, *, auto_commit: bool = True):
        self.session = session
        self.auto_commit = auto_commit
        self.repo = OperationalMemoryRepository(session)

    def _require_tables(self) -> None:
        if not has_operational_memory_tables(self.session):
            raise OperationalMemoryUnavailableError(
                "Base de memória operacional ainda não foi aplicada ao banco de dados atual."
            )

    def _current_official_base_version(self, base: Optional[str]) -> Optional[str]:
        if base != "medical_devices":
            return None
        insp = inspect(self.session.connection())
        if not insp.has_table("ingestion_metadata"):
            return None
        row = self.session.get(IngestionMetadataEntity, "medical_devices")
        return row.source_updated_at if row is not None else None

    def get_status(self) -> dict:
        tables_available = has_operational_memory_tables(self.session)
        if not tables_available:
            return {
                "tables_available": False,
                "message": "Base de memória operacional ainda não foi aplicada ao banco de dados atual.",
                "summary": None,
            }
        return {
            "tables_available": True,
            "message": None,
            "summary": self.repo.get_summary_counts(),
        }

    def _finish_tx(self) -> None:
        if self.auto_commit:
            self.session.commit()
        else:
            self.session.flush()

    def _resolve_commercial_context(
        self,
        *,
        brand: Optional[str],
        manufacturer: Optional[str] = None,
        business_identifier: Optional[str] = None,
        domain_context: Optional[str] = None,
    ) -> tuple[Optional[str], Optional[str], str]:
        if not (brand or manufacturer or business_identifier):
            return None, None, "NOT_PROVIDED"
        if not _has_commercial_tables(self.session):
            return None, None, "COMMERCIAL_TABLES_UNAVAILABLE"
        resolver = CommercialIdentityResolverService(self.session)
        result = resolver.resolve(
            brand_or_lab=brand,
            manufacturer=manufacturer,
            business_identifier=business_identifier,
            domain_context=domain_context,
        )
        if not result.resolved:
            return None, None, "UNRESOLVED"
        if result.is_ambiguous:
            return None, None, "AMBIGUOUS"
        chosen = result.candidates[0]
        return chosen.identity_id, chosen.reference_name, "RESOLVED_SINGLE"

    def _lookup_official_status(
        self, registration_number: str
    ) -> tuple[str, Optional[str], Optional[str], Optional[str]]:
        if not _has_official_tables(self.session):
            return OfficialPresenceStatus.NOT_CHECKED, None, None, None
        lookup_svc = SanitaryRegistrationLookupService(self.session)
        res = lookup_svc.lookup(registration_number)
        if not res.found:
            return OfficialPresenceStatus.ABSENT, "ABSENT", None, None
        if res.is_ambiguous:
            snapshot_payload = {
                "ambiguous": True,
                "candidate_count": len(res.candidates),
                "candidates": [c.to_metadata_dict() for c in res.candidates[:5]],
            }
            return (
                OfficialPresenceStatus.PRESENT_AMBIGUOUS,
                res.base_match,
                json.dumps(snapshot_payload, ensure_ascii=False),
                None,
            )
        unique = res.candidates[0]
        snapshot_payload = unique.to_metadata_dict()
        base_ver = self._current_official_base_version(unique.base)
        snapshot_payload["base_source_updated_at"] = base_ver
        snapshot_json = json.dumps(snapshot_payload, ensure_ascii=False)
        return (
            OfficialPresenceStatus.PRESENT_SINGLE,
            unique.base,
            snapshot_json,
            base_ver or unique.validity_raw,
        )

    def _record_event(
        self,
        *,
        entity_type: str,
        entity_id: str,
        product_id: Optional[str],
        action: str,
        payload_before: Optional[dict],
        payload_after: Optional[dict],
        reason: Optional[str] = None,
        actor: Optional[str] = None,
    ) -> OperationalMemoryEventEntity:
        event = OperationalMemoryEventEntity(
            id=str(uuid.uuid4()),
            entity_type=entity_type,
            entity_id=entity_id,
            product_id=product_id,
            action=action,
            payload_before_json=(
                json.dumps(payload_before, ensure_ascii=False)
                if payload_before is not None
                else None
            ),
            payload_after_json=(
                json.dumps(payload_after, ensure_ascii=False)
                if payload_after is not None
                else None
            ),
            reason=reason,
            actor=actor,
        )
        return self.repo.add_event(event)

    def record_observation(
        self,
        *,
        description: str,
        brand: Optional[str] = None,
        manufacturer: Optional[str] = None,
        business_identifier: Optional[str] = None,
        domain: Optional[str] = None,
        official_base: Optional[str] = None,
        source: str = OperationalCatalogSource.CONFERENCE_HISTORY,
        source_reference: Optional[str] = None,
        conference_id: Optional[str] = None,
        conference_name: Optional[str] = None,
        conference_item_id: Optional[str] = None,
        item_number: Optional[str] = None,
        brand_divergence_status: Optional[str] = None,
        source_decision_type: Optional[str] = None,
        source_decision_source: Optional[str] = None,
        observed_registration_number: Optional[str] = None,
        notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        actor: Optional[str] = None,
    ) -> tuple[OperationalProductEntity, OperationalProductObservationEntity, bool]:
        self._require_tables()
        if not description or not description.strip():
            raise BadRequestDomainError("Descrição do produto é obrigatória.")

        try:
            if idempotency_key:
                existing_obs = self.repo.get_observation_by_idempotency_key(
                    idempotency_key
                )
                if existing_obs is not None:
                    existing_prod = self.repo.get_product_by_id(existing_obs.product_id)
                    if existing_prod is not None:
                        return existing_prod, existing_obs, False

            comm_id, comm_label, comm_status = self._resolve_commercial_context(
                brand=brand,
                manufacturer=manufacturer,
                business_identifier=business_identifier,
                domain_context=domain,
            )
            ident = identify_product(
                description=description,
                brand=brand,
                domain=domain,
                official_base=official_base,
                commercial_identity_id=comm_id,
            )

            product = self.repo.get_active_product_by_identity_key(ident.identity_key)
            if product is None:
                canonical_matches = self.repo.list_active_products_by_canonical_tuple(
                    normalized_description=ident.normalized_description,
                    normalized_brand=ident.normalized_brand,
                    technical_fingerprint=ident.technical_fingerprint,
                    normalization_version=ident.normalization_version,
                )
                if len(canonical_matches) == 1:
                    product = canonical_matches[0]
                elif len(canonical_matches) > 1:
                    domain_matches = [
                        p for p in canonical_matches if p.domain == ident.domain
                    ]
                    product = (
                        domain_matches[0] if domain_matches else canonical_matches[0]
                    )

            created_product = False
            if product is None:
                product = OperationalProductEntity(
                    id=str(uuid.uuid4()),
                    identity_key=ident.identity_key,
                    domain=ident.domain,
                    original_description=ident.original_description,
                    normalized_description=ident.normalized_description,
                    offered_brand=ident.offered_brand,
                    normalized_brand=ident.normalized_brand,
                    commercial_identity_id=comm_id,
                    commercial_identity_label=comm_label,
                    commercial_resolution_status=comm_status,
                    technical_features_json=json.dumps(
                        ident.technical_profile.to_dict(), ensure_ascii=False
                    ),
                    technical_fingerprint=ident.technical_fingerprint,
                    normalization_version=ident.normalization_version,
                    source=source,
                    source_reference=source_reference,
                    is_active=True,
                )
                self.repo.add_product(product)
                self._record_event(
                    entity_type=MemoryEventEntityType.PRODUCT,
                    entity_id=product.id,
                    product_id=product.id,
                    action=MemoryEventAction.CREATE_PRODUCT,
                    payload_before=None,
                    payload_after=_serialize_product(product),
                    reason=source_reference,
                    actor=actor,
                )
                created_product = True

            obs_reg = (
                observed_registration_number.strip()
                if observed_registration_number and observed_registration_number.strip()
                else None
            )
            observation = OperationalProductObservationEntity(
                id=str(uuid.uuid4()),
                product_id=product.id,
                idempotency_key=idempotency_key,
                conference_id=conference_id,
                conference_name=conference_name,
                conference_item_id=conference_item_id,
                item_number=item_number,
                observed_domain=ident.domain,
                observed_description=ident.original_description,
                normalized_description=ident.normalized_description,
                observed_brand=ident.offered_brand,
                normalized_brand=ident.normalized_brand,
                commercial_identity_id=comm_id,
                brand_divergence_status=brand_divergence_status,
                observed_technical_features_json=json.dumps(
                    ident.technical_profile.to_dict(), ensure_ascii=False
                ),
                technical_fingerprint=ident.technical_fingerprint,
                normalization_version=ident.normalization_version,
                source=source,
                source_decision_type=source_decision_type,
                source_decision_source=source_decision_source,
                observed_registration_number=obs_reg,
                notes=notes,
            )
            self.repo.add_observation(observation)
            self._record_event(
                entity_type=MemoryEventEntityType.OBSERVATION,
                entity_id=observation.id,
                product_id=product.id,
                action=MemoryEventAction.RECORD_OBSERVATION,
                payload_before=None,
                payload_after={
                    "observation_id": observation.id,
                    "product_id": product.id,
                    "conference_id": conference_id,
                    "conference_item_id": conference_item_id,
                    "observed_description": observation.observed_description,
                    "observed_brand": observation.observed_brand,
                    "observed_registration_number": obs_reg,
                    "source": source,
                },
                reason=source_reference,
                actor=actor,
            )
            self._finish_tx()
            return product, observation, created_product
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def _get_pharma_interpreter(self):
        cached = getattr(self, "_pharma_interpreter_cache", None)
        if cached is not None:
            return cached
        if not _has_official_tables(self.session):
            return None
        from src.services.pharmaceutical_interpreter_service import (
            PharmaceuticalInterpreterService,
        )
        from src.services.pharmaceutical_vocabulary_service import (
            PharmaceuticalVocabularyService,
        )

        vocab = getattr(self, "_pharma_vocab_cache", None)
        if vocab is None:
            vocab = PharmaceuticalVocabularyService.from_session(self.session)
            self._pharma_vocab_cache = vocab
        interp = PharmaceuticalInterpreterService(vocab)
        self._pharma_interpreter_cache = interp
        return interp

    def _extract_pharma_signals(self, text: str) -> dict:
        cache: dict[str, dict] = getattr(self, "_pharma_signals_cache", {})
        if not hasattr(self, "_pharma_signals_cache"):
            self._pharma_signals_cache = cache
        if text in cache:
            return cache[text]

        expanded, abbrevs = expand_controlled_memory_abbreviations(text or "")
        norm = normalize_text(expanded) or ""
        norm_for_interp = re.sub(r"([a-z])-(\d)", r"\1 \2", norm)
        tokens = set(norm_for_interp.split())
        alias_substances: set[str] = set()
        alias_tokens_used: list[str] = []
        for alias_key, targets in CONTROLLED_PHARMA_ALIASES.items():
            if alias_key in tokens:
                alias_substances.update(targets)
                alias_tokens_used.append(alias_key)

        interp = self._get_pharma_interpreter()
        substances: set[str] = set()
        hypotheses: set[str] = set()
        if interp is not None and norm_for_interp:
            profile = interp.interpret(norm_for_interp)
            substances = {
                getattr(s, "canonical_name", s) for s in profile.active_ingredients if s
            }
            hypotheses = {
                sub
                for h in profile.ingredient_hypotheses
                for sub in (
                    getattr(h, "canonical_name", None)
                    or getattr(h, "suggested_substance", None),
                )
                if sub
            }
            if not substances and alias_substances:
                prof_alias = interp.interpret(
                    f"{' '.join(sorted(alias_substances))} {norm_for_interp}"
                )
                substances = {
                    getattr(s, "canonical_name", s)
                    for s in prof_alias.active_ingredients
                    if s
                }

        result = {
            "substances": substances,
            "hypotheses": hypotheses,
            "alias_substances": alias_substances,
            "alias_tokens": alias_tokens_used,
            "abbreviations": abbrevs,
        }
        cache[text] = result
        return result

    def find_matching_products(
        self,
        *,
        description: str,
        brand: Optional[str] = None,
        domain: Optional[str] = None,
        include_inactive: bool = False,
        limit: int = 20,
    ) -> list[dict]:
        self._require_tables()
        if not description or not description.strip():
            return []

        comm_id, _, _ = self._resolve_commercial_context(
            brand=brand, domain_context=domain
        )
        req_ident = identify_product(
            description=description,
            brand=brand,
            domain=domain,
            commercial_identity_id=comm_id,
        )
        req_cmp_profile = extract_comparison_technical_profile(description)
        req_head, req_mem_tokens_list, req_abbrevs = extract_memory_retrieval_tokens(
            description
        )
        req_tokens = set(req_mem_tokens_list)
        req_expanded, _ = expand_controlled_memory_abbreviations(description)
        req_norm_expanded = normalize_product_description(req_expanded)

        req_is_med_context = (domain in {"DRUG", "DRUGS", "MEDICATION"}) or (
            req_ident.domain in {"DRUG", "UNDETERMINED"}
        )
        req_pharma = (
            self._extract_pharma_signals(description)
            if req_is_med_context
            else {
                "substances": set(),
                "hypotheses": set(),
                "alias_substances": set(),
                "alias_tokens": [],
                "abbreviations": req_abbrevs,
            }
        )

        candidates = self.repo.list_products(include_inactive=include_inactive)
        scored: list[dict] = []

        for prod in candidates:
            cand_cmp_profile = extract_comparison_technical_profile(
                prod.original_description
            )
            cand_head, cand_mem_tokens_list, _ = extract_memory_retrieval_tokens(
                prod.original_description
            )
            cand_tokens = set(cand_mem_tokens_list)
            cand_expanded, _ = expand_controlled_memory_abbreviations(
                prod.original_description
            )
            cand_norm_expanded = normalize_product_description(cand_expanded)

            same_norm_desc = (
                req_ident.normalized_description == prod.normalized_description
                or (bool(req_norm_expanded) and req_norm_expanded == cand_norm_expanded)
            )
            domain_compatible = (
                req_ident.domain == "UNDETERMINED"
                or prod.domain == "UNDETERMINED"
                or req_ident.domain == prod.domain
            )
            if not same_norm_desc and not domain_compatible:
                continue

            overlap_tokens = req_tokens & cand_tokens
            union_tokens = req_tokens | cand_tokens
            token_jaccard = (
                len(overlap_tokens) / len(union_tokens) if union_tokens else 0.0
            )
            req_coverage = len(overlap_tokens) / len(req_tokens) if req_tokens else 0.0
            head_match = bool(req_head and cand_head and req_head == cand_head)

            lexical_match = (
                same_norm_desc
                or token_jaccard >= 0.35
                or (head_match and len(overlap_tokens) >= 2)
                or (
                    head_match
                    and len(req_tokens) >= 2
                    and req_coverage >= 0.65
                    and (
                        len(overlap_tokens) >= 2
                        or bool(
                            req_cmp_profile.nominal_sizes
                            and cand_cmp_profile.nominal_sizes
                        )
                    )
                )
            )

            retrieval_strategy = (
                "EXACT_DESCRIPTION"
                if same_norm_desc
                else ("TOKEN_OVERLAP" if lexical_match else "")
            )
            retrieval_reason = (
                "Descrição normalizada idêntica."
                if same_norm_desc
                else (
                    "Sobreposição controlada de tokens técnicos."
                    if lexical_match
                    else ""
                )
            )
            used_hypothesis_retrieval = False

            if not lexical_match:
                cand_is_med = prod.domain in {"DRUG", "UNDETERMINED"}
                if (
                    req_is_med_context
                    and cand_is_med
                    and (
                        req_pharma["substances"]
                        or req_pharma["alias_substances"]
                        or req_pharma["hypotheses"]
                    )
                ):
                    cand_pharma = self._extract_pharma_signals(
                        prod.original_description
                    )
                    cand_subs = cand_pharma["substances"]
                    if cand_subs:
                        if (
                            req_pharma["substances"]
                            and req_pharma["substances"] == cand_subs
                        ):
                            if req_pharma["alias_substances"]:
                                retrieval_strategy = "PHARMA_CONTROLLED_ALIAS"
                                retrieval_reason = (
                                    f"Alias farmacêutico controlado ({', '.join(req_pharma['alias_tokens'])}) "
                                    f"para {', '.join(sorted(cand_subs))}."
                                )
                                used_hypothesis_retrieval = True
                            else:
                                retrieval_strategy = "PHARMA_ACTIVE_INGREDIENT"
                                retrieval_reason = f"Princípio(s) ativo(s) normalizado(s): {', '.join(sorted(cand_subs))}."
                                if req_pharma["abbreviations"]:
                                    used_hypothesis_retrieval = True
                        elif req_pharma["hypotheses"] and (
                            req_pharma["hypotheses"] & cand_subs
                        ):
                            retrieval_strategy = "PHARMA_ORTHOGRAPHIC_HYPOTHESIS"
                            retrieval_reason = f"Hipótese ortográfica para {', '.join(sorted(req_pharma['hypotheses'] & cand_subs))}."
                            used_hypothesis_retrieval = True

            if not retrieval_strategy:
                continue

            tech_matches, tech_conflicts = compare_technical_profiles(
                req_cmp_profile, cand_cmp_profile
            )

            same_brand: Optional[bool] = None
            if req_ident.normalized_brand and prod.normalized_brand:
                same_brand = req_ident.normalized_brand == prod.normalized_brand
            elif req_ident.normalized_brand is None and prod.normalized_brand is None:
                same_brand = True

            commercial_compatible = bool(
                comm_id
                and prod.commercial_identity_id
                and comm_id == prod.commercial_identity_id
            )

            canonical_fingerprint_match = (
                not used_hypothesis_retrieval
                and not tech_conflicts
                and (
                    prod.identity_key == req_ident.identity_key
                    or (
                        req_ident.normalized_description == prod.normalized_description
                        and prod.normalized_brand == req_ident.normalized_brand
                        and prod.technical_fingerprint == req_cmp_profile.fingerprint()
                        and prod.normalization_version
                        == req_ident.normalization_version
                    )
                )
            )
            if tech_conflicts:
                classification = MemoryMatchClassification.TECHNICAL_CONFLICT
            elif canonical_fingerprint_match:
                classification = MemoryMatchClassification.EXACT_FINGERPRINT
            elif same_brand is False:
                classification = MemoryMatchClassification.BRAND_CONFLICT
            elif (
                tech_matches
                or same_brand is True
                or retrieval_strategy == "PHARMA_ACTIVE_INGREDIENT"
            ):
                classification = MemoryMatchClassification.HYPOTHESIS_TEXTUAL_AND_TRAITS
            else:
                classification = MemoryMatchClassification.HYPOTHESIS_DESCRIPTION_ONLY

            score = round(
                (
                    100.0
                    if classification == MemoryMatchClassification.EXACT_FINGERPRINT
                    else 0.0
                )
                + (
                    40.0
                    if same_norm_desc
                    else (
                        28.0
                        if retrieval_strategy == "PHARMA_ACTIVE_INGREDIENT"
                        else (
                            22.0
                            if retrieval_strategy
                            in {
                                "PHARMA_CONTROLLED_ALIAS",
                                "PHARMA_ORTHOGRAPHIC_HYPOTHESIS",
                            }
                            else token_jaccard * 35.0
                        )
                    )
                )
                + (
                    20.0
                    if same_brand is True
                    else (-15.0 if same_brand is False else 0.0)
                )
                + (5.0 * len(tech_matches))
                - (30.0 * len(tech_conflicts))
                + (5.0 if commercial_compatible else 0.0),
                2,
            )
            scored.append(
                {
                    "product": _serialize_product(prod),
                    "classification": classification,
                    "is_hypothesis_only": classification
                    != MemoryMatchClassification.EXACT_FINGERPRINT,
                    "is_definitive_equivalence": False,
                    "comparison_profile_version": OPERATIONAL_COMPARISON_PROFILE_VERSION,
                    "comparison_fingerprint": cand_cmp_profile.fingerprint(),
                    "retrieval_strategy": retrieval_strategy,
                    "retrieval_reason": retrieval_reason,
                    "domain_compatible": domain_compatible,
                    "match_score": score,
                    "same_normalized_description": same_norm_desc,
                    "same_brand": same_brand,
                    "commercial_identity_compatible": commercial_compatible,
                    "token_overlap_ratio": round(token_jaccard, 3),
                    "technical_matches": tech_matches,
                    "technical_conflicts": tech_conflicts,
                    "req_cmp_profile": req_cmp_profile,
                    "cand_cmp_profile": cand_cmp_profile,
                    "used_hypothesis_retrieval": used_hypothesis_retrieval,
                }
            )

        scored.sort(
            key=lambda item: (
                (
                    0
                    if item["classification"]
                    == MemoryMatchClassification.EXACT_FINGERPRINT
                    else 1
                ),
                1 if item["technical_conflicts"] else 0,
                -item["match_score"],
                item["product"]["id"],
            )
        )
        return scored[:limit]

    def register_association(
        self,
        *,
        product_id: str,
        registration_number: str,
        sanitary_category: str = SanitaryCategory.NUMBER_PROVIDED,
        origin: str = AssociationOrigin.MANUAL_ENTRY,
        conference_id: Optional[str] = None,
        conference_item_id: Optional[str] = None,
        decision_event_id: Optional[str] = None,
        source_observation_id: Optional[str] = None,
        brand_divergence_status: Optional[str] = None,
        evidence: Optional[str] = None,
        notes: Optional[str] = None,
        confirm: bool = False,
        confirmed_by: Optional[str] = None,
        check_official: bool = True,
        idempotency_key: Optional[str] = None,
        related_presentation_registration: Optional[str] = None,
        related_presentation_description: Optional[str] = None,
        sanitary_domain: Optional[str] = None,
        actor: Optional[str] = None,
    ) -> tuple[OperationalSanitaryAssociationEntity, bool]:
        self._require_tables()
        product = self.repo.get_product_by_id(product_id)
        if product is None:
            raise NotFoundDomainError(
                f"Produto operacional '{product_id}' não encontrado."
            )

        if sanitary_category in {
            SanitaryCategory.EXEMPT,
            SanitaryCategory.NOT_APPLICABLE,
        }:
            raise BadRequestDomainError(
                "Decisões de isenção ou não aplicabilidade não devem ser registradas como associação sanitária reutilizável automática."
            )

        reg_text = (registration_number or "").strip()
        if not reg_text or not normalize_digits(reg_text):
            raise BadRequestDomainError(
                "Número de regularização textual com dígitos válidos é obrigatório."
            )

        if brand_divergence_status == "UNRESOLVED" and confirm:
            raise BadRequestDomainError(
                "Divergência comercial não resolvida impede a consolidação e confirmação automática da associação."
            )

        try:
            if idempotency_key:
                existing = self.repo.get_association_by_idempotency_key(idempotency_key)
                if existing is not None:
                    return existing, False

            existing_match = self.repo.find_matching_association(
                product_id=product_id,
                registration_number=reg_text,
                sanitary_category=sanitary_category,
                origin=origin,
                conference_item_id=conference_item_id,
            )
            if existing_match is not None:
                return existing_match, False

            if confirm and origin == AssociationOrigin.EXTERNAL_SPREADSHEET:
                raise BadRequestDomainError(
                    "Associações oriundas de planilhas externas exigem revisão operacional explícita antes da confirmação."
                )

            review_status = (
                OperationalReviewStatus.OPERATIONAL_CONFIRMED
                if confirm
                else OperationalReviewStatus.UNREVIEWED_REFERENCE
            )

            official_presence = OfficialPresenceStatus.NOT_CHECKED
            official_base: Optional[str] = None
            official_snapshot_json: Optional[str] = None
            official_checked_at: Optional[datetime] = None
            base_source_updated_at: Optional[str] = None
            if check_official:
                (
                    official_presence,
                    official_base,
                    official_snapshot_json,
                    base_source_updated_at,
                ) = self._lookup_official_status(reg_text)
                official_checked_at = _utc_now()

            confirmed_at = _utc_now() if confirm else None
            assoc = OperationalSanitaryAssociationEntity(
                id=str(uuid.uuid4()),
                product_id=product_id,
                registration_number=reg_text,
                sanitary_category=sanitary_category,
                origin=origin,
                review_status=review_status,
                official_presence_status=official_presence,
                official_base=official_base,
                official_snapshot_json=official_snapshot_json,
                official_checked_at=official_checked_at,
                base_source_updated_at=base_source_updated_at,
                conference_id=conference_id,
                conference_item_id=conference_item_id,
                decision_event_id=decision_event_id,
                source_observation_id=source_observation_id,
                brand_divergence_status=brand_divergence_status,
                related_presentation_registration=related_presentation_registration,
                related_presentation_description=related_presentation_description,
                sanitary_domain=sanitary_domain,
                evidence=evidence,
                notes=notes,
                confirmed_at=confirmed_at,
                confirmed_by=confirmed_by if confirm else None,
                is_active=True,
                idempotency_key=idempotency_key,
            )
            self.repo.add_association(assoc)
            self._record_event(
                entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                entity_id=assoc.id,
                product_id=product_id,
                action=MemoryEventAction.CREATE_ASSOCIATION,
                payload_before=None,
                payload_after=_serialize_association(assoc),
                reason=evidence or notes,
                actor=actor or confirmed_by,
            )
            self._finish_tx()
            return assoc, True
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def list_associations(
        self,
        *,
        product_id: Optional[str] = None,
        registration_number: Optional[str] = None,
        review_status: Optional[str] = None,
        origin: Optional[str] = None,
        include_inactive: bool = False,
    ) -> list[dict]:
        self._require_tables()
        reg_filter = (
            registration_number.strip()
            if registration_number and registration_number.strip()
            else None
        )
        rows = self.repo.list_associations(
            product_id=product_id,
            registration_number=reg_filter,
            review_status=review_status,
            origin=origin,
            include_inactive=include_inactive,
        )
        results: list[dict] = []
        for assoc in rows:
            prod = self.repo.get_product_by_id(assoc.product_id)
            item = _serialize_association(assoc)
            item["product"] = _serialize_product(prod) if prod is not None else None
            results.append(item)
        return results

    def confirm_association(
        self,
        *,
        association_id: str,
        evidence: str,
        actor: str,
        notes: Optional[str] = None,
        check_official: bool = True,
    ) -> OperationalSanitaryAssociationEntity:
        self._require_tables()
        if not evidence or not evidence.strip():
            raise BadRequestDomainError(
                "Evidência ou justificativa é obrigatória para confirmar uma associação operacional."
            )
        if not actor or not actor.strip():
            raise BadRequestDomainError("Identificação do operador é obrigatória.")

        assoc = self.repo.get_association_by_id(association_id)
        if assoc is None:
            raise NotFoundDomainError(
                f"Associação sanitária '{association_id}' não encontrada."
            )
        if not assoc.is_active:
            raise BadRequestDomainError(
                "Não é possível confirmar uma associação desativada."
            )
        if assoc.brand_divergence_status == "UNRESOLVED":
            raise BadRequestDomainError(
                "Não é possível confirmar associação com divergência comercial não resolvida."
            )

        try:
            before = _serialize_association(assoc)
            if check_official:
                (
                    official_presence,
                    official_base,
                    official_snapshot_json,
                    base_source_updated_at,
                ) = self._lookup_official_status(assoc.registration_number)
                assoc.official_presence_status = official_presence
                assoc.official_base = official_base
                assoc.official_snapshot_json = official_snapshot_json
                assoc.official_checked_at = _utc_now()
                assoc.base_source_updated_at = base_source_updated_at

            assoc.review_status = OperationalReviewStatus.OPERATIONAL_CONFIRMED
            assoc.revaluation_reason = None
            assoc.evidence = evidence.strip()
            if notes is not None:
                assoc.notes = notes.strip() or None
            assoc.confirmed_at = _utc_now()
            assoc.confirmed_by = actor.strip()
            assoc.updated_at = _utc_now()
            self.session.flush()

            self._record_event(
                entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                entity_id=assoc.id,
                product_id=assoc.product_id,
                action=MemoryEventAction.CONFIRM_ASSOCIATION,
                payload_before=before,
                payload_after=_serialize_association(assoc),
                reason=evidence.strip(),
                actor=actor.strip(),
            )
            self._finish_tx()
            return assoc
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def correct_association(
        self,
        *,
        association_id: str,
        new_registration_number: str,
        reason: str,
        actor: str,
        new_sanitary_category: Optional[str] = None,
        evidence: Optional[str] = None,
        confirm_new: bool = False,
        check_official: bool = True,
    ) -> tuple[
        OperationalSanitaryAssociationEntity, OperationalSanitaryAssociationEntity
    ]:
        self._require_tables()
        if not reason or not reason.strip():
            raise BadRequestDomainError("Motivo da correção é obrigatório.")
        reg_text = (new_registration_number or "").strip()
        if not reg_text or not normalize_digits(reg_text):
            raise BadRequestDomainError(
                "Novo número de regularização textual com dígitos válidos é obrigatório."
            )

        old_assoc = self.repo.get_association_by_id(association_id)
        if old_assoc is None:
            raise NotFoundDomainError(
                f"Associação sanitária '{association_id}' não encontrada."
            )
        if not old_assoc.is_active:
            raise BadRequestDomainError("A associação selecionada já está inativa.")
        if old_assoc.brand_divergence_status == "UNRESOLVED" and confirm_new:
            raise BadRequestDomainError(
                "Divergência comercial não resolvida impede confirmação automática da correção."
            )

        try:
            before_old = _serialize_association(old_assoc)
            now = _utc_now()
            old_assoc.is_active = False
            old_assoc.review_status = OperationalReviewStatus.CORRECTED
            old_assoc.deactivated_at = now
            old_assoc.deactivation_reason = reason.strip()
            old_assoc.updated_at = now
            self.session.flush()

            official_presence = OfficialPresenceStatus.NOT_CHECKED
            official_base: Optional[str] = None
            official_snapshot_json: Optional[str] = None
            official_checked_at: Optional[datetime] = None
            base_source_updated_at: Optional[str] = None
            if check_official:
                (
                    official_presence,
                    official_base,
                    official_snapshot_json,
                    base_source_updated_at,
                ) = self._lookup_official_status(reg_text)
                official_checked_at = now

            new_assoc = OperationalSanitaryAssociationEntity(
                id=str(uuid.uuid4()),
                product_id=old_assoc.product_id,
                registration_number=reg_text,
                sanitary_category=new_sanitary_category or old_assoc.sanitary_category,
                origin=AssociationOrigin.CORRECTION,
                review_status=(
                    OperationalReviewStatus.OPERATIONAL_CONFIRMED
                    if confirm_new
                    else OperationalReviewStatus.UNREVIEWED_REFERENCE
                ),
                official_presence_status=official_presence,
                official_base=official_base,
                official_snapshot_json=official_snapshot_json,
                official_checked_at=official_checked_at,
                base_source_updated_at=base_source_updated_at,
                conference_id=old_assoc.conference_id,
                conference_item_id=old_assoc.conference_item_id,
                decision_event_id=old_assoc.decision_event_id,
                source_observation_id=old_assoc.source_observation_id,
                brand_divergence_status=old_assoc.brand_divergence_status,
                related_presentation_registration=old_assoc.related_presentation_registration,
                related_presentation_description=old_assoc.related_presentation_description,
                sanitary_domain=old_assoc.sanitary_domain,
                evidence=(evidence or reason).strip(),
                supersedes_association_id=old_assoc.id,
                confirmed_at=now if confirm_new else None,
                confirmed_by=actor.strip() if confirm_new else None,
                is_active=True,
            )
            self.repo.add_association(new_assoc)

            self._record_event(
                entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                entity_id=old_assoc.id,
                product_id=old_assoc.product_id,
                action=MemoryEventAction.CORRECT_ASSOCIATION,
                payload_before=before_old,
                payload_after={
                    "superseded_association": _serialize_association(old_assoc),
                    "new_association": _serialize_association(new_assoc),
                },
                reason=reason.strip(),
                actor=actor.strip(),
            )
            self._finish_tx()
            return old_assoc, new_assoc
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def deactivate_association(
        self,
        *,
        association_id: str,
        reason: str,
        actor: str,
    ) -> OperationalSanitaryAssociationEntity:
        self._require_tables()
        if not reason or not reason.strip():
            raise BadRequestDomainError("Motivo da desativação é obrigatório.")

        assoc = self.repo.get_association_by_id(association_id)
        if assoc is None:
            raise NotFoundDomainError(
                f"Associação sanitária '{association_id}' não encontrada."
            )
        if not assoc.is_active:
            return assoc

        try:
            before = _serialize_association(assoc)
            now = _utc_now()
            assoc.is_active = False
            assoc.review_status = OperationalReviewStatus.DEACTIVATED
            assoc.deactivated_at = now
            assoc.deactivation_reason = reason.strip()
            assoc.updated_at = now
            self.session.flush()

            self._record_event(
                entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                entity_id=assoc.id,
                product_id=assoc.product_id,
                action=MemoryEventAction.DEACTIVATE_ASSOCIATION,
                payload_before=before,
                payload_after=_serialize_association(assoc),
                reason=reason.strip(),
                actor=actor.strip(),
            )
            self._finish_tx()
            return assoc
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def revaluate_against_official_bases(
        self,
        *,
        product_id: Optional[str] = None,
        actor: str = "system_revaluation",
    ) -> dict:
        self._require_tables()
        if not _has_official_tables(self.session):
            return {
                "checked_count": 0,
                "flagged_for_revaluation": 0,
                "unchanged_count": 0,
                "message": "Bases oficiais ausentes neste banco.",
            }

        associations = self.repo.list_associations(
            product_id=product_id, include_inactive=False
        )
        flagged = 0
        unchanged = 0
        now = _utc_now()

        try:
            for assoc in associations:
                before = _serialize_association(assoc)
                (
                    new_presence,
                    new_base,
                    new_snapshot_json,
                    new_validity,
                ) = self._lookup_official_status(assoc.registration_number)

                changed_to_risk = (
                    assoc.official_presence_status
                    == OfficialPresenceStatus.PRESENT_SINGLE
                    and new_presence
                    in {
                        OfficialPresenceStatus.ABSENT,
                        OfficialPresenceStatus.PRESENT_AMBIGUOUS,
                    }
                ) or (
                    assoc.review_status == OperationalReviewStatus.OPERATIONAL_CONFIRMED
                    and new_presence
                    in {
                        OfficialPresenceStatus.ABSENT,
                        OfficialPresenceStatus.PRESENT_AMBIGUOUS,
                    }
                )

                snapshot_changed = (
                    assoc.official_snapshot_json is not None
                    and new_snapshot_json is not None
                    and assoc.official_snapshot_json != new_snapshot_json
                )

                assoc.official_presence_status = new_presence
                if new_base and new_base != "ABSENT":
                    assoc.official_base = new_base
                elif assoc.official_base is None:
                    assoc.official_base = new_base
                if new_snapshot_json is not None:
                    assoc.official_snapshot_json = new_snapshot_json
                assoc.official_checked_at = now
                if new_validity is not None:
                    assoc.base_source_updated_at = new_validity
                assoc.updated_at = now

                if changed_to_risk or (
                    snapshot_changed
                    and assoc.review_status
                    == OperationalReviewStatus.OPERATIONAL_CONFIRMED
                ):
                    reason = (
                        f"Presença oficial alterada para {new_presence}"
                        if changed_to_risk
                        else "Metadados oficiais do registro sofreram alteração"
                    )
                    assoc.review_status = OperationalReviewStatus.PENDING_REVALUATION
                    assoc.revaluation_reason = reason
                    flagged += 1
                    self._record_event(
                        entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                        entity_id=assoc.id,
                        product_id=assoc.product_id,
                        action=MemoryEventAction.MARK_PENDING_REVALUATION,
                        payload_before=before,
                        payload_after=_serialize_association(assoc),
                        reason=reason,
                        actor=actor,
                    )
                else:
                    unchanged += 1
                    self._record_event(
                        entity_type=MemoryEventEntityType.SANITARY_ASSOCIATION,
                        entity_id=assoc.id,
                        product_id=assoc.product_id,
                        action=MemoryEventAction.REVALIDATE_OFFICIAL,
                        payload_before=before,
                        payload_after=_serialize_association(assoc),
                        reason="Reavaliação oficial sem divergência crítica",
                        actor=actor,
                    )

            self._finish_tx()
            return {
                "checked_count": len(associations),
                "flagged_for_revaluation": flagged,
                "unchanged_count": unchanged,
            }
        except Exception:
            if self.auto_commit:
                self.session.rollback()
            raise

    def get_history(
        self,
        *,
        product_id: Optional[str] = None,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> list[dict]:
        self._require_tables()
        events = self.repo.list_events(
            product_id=product_id,
            entity_id=entity_id,
            entity_type=entity_type,
        )
        return [
            {
                "id": ev.id,
                "entity_type": ev.entity_type,
                "entity_id": ev.entity_id,
                "product_id": ev.product_id,
                "action": ev.action,
                "payload_before": (
                    json.loads(ev.payload_before_json)
                    if ev.payload_before_json
                    else None
                ),
                "payload_after": (
                    json.loads(ev.payload_after_json) if ev.payload_after_json else None
                ),
                "reason": ev.reason,
                "actor": ev.actor,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in events
        ]

    def detect_duplicates_and_conflicts(self) -> dict:
        self._require_tables()
        products = self.repo.list_products(include_inactive=False)
        associations = self.repo.list_associations(include_inactive=False)

        by_desc_and_brand: dict[tuple[str, str], list[OperationalProductEntity]] = {}
        by_desc_only: dict[str, list[OperationalProductEntity]] = {}
        for prod in products:
            by_desc_and_brand.setdefault(
                (prod.normalized_description, prod.normalized_brand or ""), []
            ).append(prod)
            by_desc_only.setdefault(prod.normalized_description, []).append(prod)

        potential_duplicate_groups: list[dict] = []
        for (norm_desc, norm_brand), group in by_desc_and_brand.items():
            if len(group) > 1:
                potential_duplicate_groups.append(
                    {
                        "normalized_description": norm_desc,
                        "normalized_brand": norm_brand or None,
                        "distinct_domains": sorted({p.domain for p in group}),
                        "product_ids": [p.id for p in group],
                        "technical_fingerprints": [
                            p.technical_fingerprint for p in group
                        ],
                    }
                )

        technical_variant_groups: list[dict] = []
        brand_variant_groups: list[dict] = []
        for norm_desc, group in by_desc_only.items():
            if len(group) <= 1:
                continue
            brands = {p.normalized_brand or "" for p in group}
            fingerprints = {p.technical_fingerprint for p in group}
            if len(fingerprints) > 1:
                technical_variant_groups.append(
                    {
                        "normalized_description": norm_desc,
                        "distinct_fingerprints": sorted(fingerprints),
                        "product_ids": [p.id for p in group],
                    }
                )
            if len(brands) > 1:
                brand_variant_groups.append(
                    {
                        "normalized_description": norm_desc,
                        "distinct_brands": sorted(b or "<SEM_MARCA>" for b in brands),
                        "product_ids": [p.id for p in group],
                    }
                )

        assoc_by_prod: dict[str, list[OperationalSanitaryAssociationEntity]] = {}
        assoc_by_reg: dict[str, list[OperationalSanitaryAssociationEntity]] = {}
        for assoc in associations:
            assoc_by_prod.setdefault(assoc.product_id, []).append(assoc)
            assoc_by_reg.setdefault(assoc.registration_number, []).append(assoc)

        product_association_conflicts: list[dict] = []
        for prod_id, assoc_list in assoc_by_prod.items():
            distinct_regs = sorted({a.registration_number for a in assoc_list})
            pending_reval = [
                a.id
                for a in assoc_list
                if a.review_status == OperationalReviewStatus.PENDING_REVALUATION
            ]
            if len(distinct_regs) > 1 or pending_reval:
                product_association_conflicts.append(
                    {
                        "product_id": prod_id,
                        "distinct_registration_numbers": distinct_regs,
                        "association_ids": [a.id for a in assoc_list],
                        "pending_revaluation_ids": pending_reval,
                    }
                )

        shared_registration_numbers: list[dict] = []
        for reg_num, assoc_list in assoc_by_reg.items():
            prod_ids = sorted({a.product_id for a in assoc_list})
            if len(prod_ids) > 1:
                shared_registration_numbers.append(
                    {
                        "registration_number": reg_num,
                        "product_count": len(prod_ids),
                        "product_ids": prod_ids,
                    }
                )

        return {
            "products_total": len(products),
            "active_associations_total": len(associations),
            "potential_duplicate_groups": potential_duplicate_groups,
            "technical_variant_groups": technical_variant_groups,
            "brand_variant_groups": brand_variant_groups,
            "product_association_conflicts": product_association_conflicts,
            "shared_registration_numbers": shared_registration_numbers,
        }

    def list_products(
        self,
        *,
        q: Optional[str] = None,
        filter_mode: str = "all",
        domain: Optional[str] = None,
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        if not has_operational_memory_tables(self.session):
            return {
                "tables_available": False,
                "message": "Base de memória operacional ainda não foi aplicada ao banco de dados atual.",
                "total": 0,
                "page": page,
                "page_size": page_size,
                "count": 0,
                "items": [],
            }
        rows, total = self.repo.search_products(
            q=q,
            filter_mode=filter_mode,
            domain=domain,
            include_inactive=include_inactive,
            page=page,
            page_size=page_size,
        )
        items: list[dict] = []
        for prod in rows:
            assocs = self.repo.list_associations(
                product_id=prod.id, include_inactive=include_inactive
            )
            active_assocs = [a for a in assocs if a.is_active]
            distinct_regs = {a.registration_number for a in active_assocs}
            obs_list = self.repo.list_observations_for_product(prod.id)
            item_dict = _serialize_product(prod)
            item_dict["technical_features"] = json.loads(
                prod.technical_features_json or "{}"
            )
            item_dict["observations_count"] = len(obs_list)
            item_dict["active_associations_count"] = len(active_assocs)
            item_dict["distinct_registrations_count"] = len(distinct_regs)
            item_dict["has_conflicts"] = len(distinct_regs) > 1
            item_dict["has_pending_revaluation"] = any(
                a.review_status == OperationalReviewStatus.PENDING_REVALUATION
                for a in active_assocs
            )
            item_dict["confirmed_count"] = sum(
                1
                for a in active_assocs
                if a.review_status == OperationalReviewStatus.OPERATIONAL_CONFIRMED
            )
            item_dict["unreviewed_count"] = sum(
                1
                for a in active_assocs
                if a.review_status == OperationalReviewStatus.UNREVIEWED_REFERENCE
            )
            item_dict["absent_official_count"] = sum(
                1
                for a in active_assocs
                if a.official_presence_status == OfficialPresenceStatus.ABSENT
            )
            item_dict["associations"] = [_serialize_association(a) for a in assocs]
            items.append(item_dict)

        return {
            "tables_available": True,
            "message": None,
            "total": total,
            "page": page,
            "page_size": page_size,
            "count": len(items),
            "items": items,
        }

    def get_product_detail(self, product_id: str) -> dict:
        self._require_tables()
        prod = self.repo.get_product_by_id(product_id)
        if prod is None:
            raise NotFoundDomainError(
                f"Produto operacional '{product_id}' não encontrado."
            )
        observations = self.repo.list_observations_for_product(product_id)
        assocs = self.repo.list_associations(
            product_id=product_id, include_inactive=True
        )
        official_cache: dict[
            str, tuple[str, Optional[str], Optional[dict], Optional[str]]
        ] = {}
        serialized_assocs: list[dict] = []
        for assoc in assocs:
            payload = _serialize_association(assoc)
            payload["created_at"] = (
                assoc.created_at.isoformat() if assoc.created_at else None
            )
            payload["updated_at"] = (
                assoc.updated_at.isoformat() if assoc.updated_at else None
            )
            payload["official_snapshot"] = (
                json.loads(assoc.official_snapshot_json)
                if assoc.official_snapshot_json
                else None
            )
            if assoc.registration_number not in official_cache:
                cur_pres, cur_base, cur_snap_json, cur_ver = (
                    self._lookup_official_status(assoc.registration_number)
                )
                official_cache[assoc.registration_number] = (
                    cur_pres,
                    cur_base,
                    json.loads(cur_snap_json) if cur_snap_json else None,
                    cur_ver,
                )
            cur_pres, cur_base, cur_snap, cur_ver = official_cache[
                assoc.registration_number
            ]
            payload["current_official_presence"] = cur_pres
            payload["current_official_base"] = cur_base
            payload["current_official_snapshot"] = cur_snap
            payload["current_base_source_updated_at"] = cur_ver
            payload["snapshot_differs_from_current"] = bool(
                assoc.official_presence_status != OfficialPresenceStatus.NOT_CHECKED
                and (
                    assoc.official_presence_status != cur_pres
                    or assoc.official_snapshot_json
                    != (json.dumps(cur_snap, ensure_ascii=False) if cur_snap else None)
                )
            )
            serialized_assocs.append(payload)

        active_regs = {a.registration_number for a in assocs if a.is_active}
        prod_dict = _serialize_product(prod)
        prod_dict["technical_features"] = json.loads(
            prod.technical_features_json or "{}"
        )
        prod_dict["created_at"] = (
            prod.created_at.isoformat() if prod.created_at else None
        )
        prod_dict["updated_at"] = (
            prod.updated_at.isoformat() if prod.updated_at else None
        )

        return {
            "product": prod_dict,
            "has_conflicts": len(active_regs) > 1,
            "observations": [
                {
                    "id": obs.id,
                    "product_id": obs.product_id,
                    "conference_id": obs.conference_id,
                    "conference_name": obs.conference_name,
                    "conference_item_id": obs.conference_item_id,
                    "item_number": obs.item_number,
                    "observed_domain": obs.observed_domain,
                    "observed_description": obs.observed_description,
                    "observed_brand": obs.observed_brand,
                    "commercial_identity_id": obs.commercial_identity_id,
                    "brand_divergence_status": obs.brand_divergence_status,
                    "technical_fingerprint": obs.technical_fingerprint,
                    "source": obs.source,
                    "source_decision_type": obs.source_decision_type,
                    "source_decision_source": obs.source_decision_source,
                    "observed_registration_number": obs.observed_registration_number,
                    "notes": obs.notes,
                    "observed_at": (
                        obs.observed_at.isoformat() if obs.observed_at else None
                    ),
                }
                for obs in observations
            ],
            "associations": serialized_assocs,
            "history": self.get_history(product_id=product_id),
        }

    def capture_conference_decision(
        self,
        *,
        conference: ConferenceEntity,
        item: ConferenceItemEntity,
        decision_event: Optional[ConferenceDecisionEventEntity] = None,
        confirm_in_catalog: bool = False,
        confirmation_evidence: Optional[str] = None,
        actor: str = "conference_decision",
    ) -> dict:
        if not has_operational_memory_tables(self.session):
            return {"captured": False, "tables_available": False}
        if item.decision_source == DecisionSource.AUTOMATED_HIGH_CONFIDENCE.value:
            return {
                "captured": False,
                "tables_available": True,
                "skipped_reason": "AUTOMATED_HIGH_CONFIDENCE",
            }

        prev_auto_commit = self.auto_commit
        self.auto_commit = False
        result_payload: dict
        try:
            with self.session.begin_nested():
                existing_item_assocs = self.repo.list_associations_by_conference_item(
                    item.id, include_inactive=False
                )
                dtype = item.decision_type

                if dtype == SanitaryDecisionType.PENDING.value:
                    deactivated_count = 0
                    for old_a in existing_item_assocs:
                        self.deactivate_association(
                            association_id=old_a.id,
                            reason="Decisão da conferência de origem limpa para PENDING",
                            actor=actor,
                        )
                        deactivated_count += 1
                    result_payload = {
                        "captured": True,
                        "tables_available": True,
                        "action": "CLEARED_ITEM_OCCURRENCE",
                        "deactivated_count": deactivated_count,
                    }
                elif dtype in (
                    SanitaryDecisionType.EXEMPT.value,
                    SanitaryDecisionType.NOT_APPLICABLE.value,
                    SanitaryDecisionType.OTHER.value,
                ):
                    obs_key = (
                        f"conf_obs:{item.id}:{decision_event.id}"
                        if decision_event is not None
                        else f"conf_obs:{item.id}:{dtype}:{item.brand_divergence_status or ''}"
                    )
                    prod, obs, _ = self.record_observation(
                        description=item.description,
                        brand=item.offered_brand,
                        manufacturer=item.extra_manufacturer,
                        domain=(
                            "DRUGS"
                            if (
                                item.item_domain == "MEDICATION"
                                or (
                                    not item.item_domain
                                    and conference.conference_domain == "MEDICATIONS"
                                )
                            )
                            else None
                        ),
                        source=OperationalCatalogSource.CONFERENCE_HISTORY,
                        source_reference=f"conference:{conference.id}:item:{item.item_number}",
                        conference_id=conference.id,
                        conference_name=conference.name,
                        conference_item_id=item.id,
                        item_number=item.item_number,
                        brand_divergence_status=item.brand_divergence_status,
                        source_decision_type=dtype,
                        source_decision_source=item.decision_source,
                        notes=item.notes,
                        idempotency_key=obs_key,
                        actor=actor,
                    )
                    deactivated_count = 0
                    for old_a in existing_item_assocs:
                        self.deactivate_association(
                            association_id=old_a.id,
                            reason=f"Decisão da conferência alterada para {dtype}",
                            actor=actor,
                        )
                        deactivated_count += 1
                    result_payload = {
                        "captured": True,
                        "tables_available": True,
                        "action": "OBSERVATION_ONLY_NON_NUMBERED",
                        "product_id": prod.id,
                        "observation_id": obs.id,
                        "deactivated_count": deactivated_count,
                    }
                else:
                    result_payload = self._capture_numbered_decision(
                        conference=conference,
                        item=item,
                        decision_event=decision_event,
                        existing_item_assocs=existing_item_assocs,
                        confirm_in_catalog=confirm_in_catalog,
                        confirmation_evidence=confirmation_evidence,
                        actor=actor,
                    )
            if prev_auto_commit:
                self.session.commit()
            return result_payload
        except Exception:
            if prev_auto_commit:
                self.session.rollback()
            raise
        finally:
            self.auto_commit = prev_auto_commit

    def _capture_numbered_decision(
        self,
        *,
        conference: ConferenceEntity,
        item: ConferenceItemEntity,
        decision_event: Optional[ConferenceDecisionEventEntity],
        existing_item_assocs: list[OperationalSanitaryAssociationEntity],
        confirm_in_catalog: bool,
        confirmation_evidence: Optional[str],
        actor: str,
    ) -> dict:
        dtype = item.decision_type
        reg_raw = (item.selected_registration_number or "").strip()
        if not reg_raw or not normalize_digits(reg_raw):
            return {
                "captured": False,
                "tables_available": True,
                "reason": "MISSING_REGISTRATION_NUMBER",
            }

        origin = (
            AssociationOrigin.EXTERNAL_SPREADSHEET
            if item.decision_source == DecisionSource.EXTERNAL_SPREADSHEET.value
            else (
                AssociationOrigin.CONFERENCE_SELECTION
                if item.decision_source == DecisionSource.CANDIDATE_SELECTION.value
                else AssociationOrigin.MANUAL_ENTRY
            )
        )
        cat = (
            SanitaryCategory.REGISTERED
            if dtype == SanitaryDecisionType.REGISTERED.value
            else (
                SanitaryCategory.NOTIFIED
                if dtype == SanitaryDecisionType.NOTIFIED.value
                else SanitaryCategory.NUMBER_PROVIDED
            )
        )

        obs_key = (
            f"conf_obs:{item.id}:{decision_event.id}"
            if decision_event is not None
            else f"conf_obs:{item.id}:{reg_raw}:{item.brand_divergence_status or ''}"
        )
        prod, obs, _ = self.record_observation(
            description=item.description,
            brand=item.offered_brand,
            manufacturer=item.extra_manufacturer,
            domain=(
                "DRUGS"
                if (
                    item.item_domain == "MEDICATION"
                    or (
                        not item.item_domain
                        and conference.conference_domain == "MEDICATIONS"
                    )
                )
                else None
            ),
            source=(
                OperationalCatalogSource.EXTERNAL_SPREADSHEET
                if origin == AssociationOrigin.EXTERNAL_SPREADSHEET
                else OperationalCatalogSource.CONFERENCE_HISTORY
            ),
            source_reference=f"conference:{conference.id}:item:{item.item_number}",
            conference_id=conference.id,
            conference_name=conference.name,
            conference_item_id=item.id,
            item_number=item.item_number,
            brand_divergence_status=item.brand_divergence_status,
            source_decision_type=dtype,
            source_decision_source=item.decision_source,
            observed_registration_number=reg_raw,
            notes=item.notes,
            idempotency_key=obs_key,
            actor=actor,
        )

        if item.brand_divergence_status == "UNRESOLVED":
            for old_a in existing_item_assocs:
                self.deactivate_association(
                    association_id=old_a.id,
                    reason="Divergência comercial não resolvida impede consolidação no catálogo",
                    actor=actor,
                )
            return {
                "captured": True,
                "tables_available": True,
                "action": "BLOCKED_BY_BRAND_DIVERGENCE",
                "product_id": prod.id,
                "observation_id": obs.id,
            }

        should_confirm = bool(
            confirm_in_catalog and origin != AssociationOrigin.EXTERNAL_SPREADSHEET
        )
        same_item_same_reg = next(
            (
                a
                for a in existing_item_assocs
                if a.product_id == prod.id
                and a.registration_number == reg_raw
                and a.sanitary_category == cat
                and a.origin == origin
            ),
            None,
        )

        if same_item_same_reg is not None:
            assoc = same_item_same_reg
            for other_a in existing_item_assocs:
                if other_a.id != assoc.id:
                    self.deactivate_association(
                        association_id=other_a.id,
                        reason="Substituída por decisão atualizada no item da conferência",
                        actor=actor,
                    )
            if (
                should_confirm
                and assoc.review_status != OperationalReviewStatus.OPERATIONAL_CONFIRMED
            ):
                assoc = self.confirm_association(
                    association_id=assoc.id,
                    evidence=(
                        confirmation_evidence
                        or item.justification
                        or f"Confirmado explicitamente durante a conferência {conference.name} (item {item.item_number})"
                    ),
                    actor=actor,
                )
        elif existing_item_assocs:
            primary_old = existing_item_assocs[0]
            for extra_old in existing_item_assocs[1:]:
                self.deactivate_association(
                    association_id=extra_old.id,
                    reason="Substituída por correção da decisão na conferência",
                    actor=actor,
                )
            _, assoc = self.correct_association(
                association_id=primary_old.id,
                new_registration_number=reg_raw,
                reason=f"Decisão do item {item.item_number} alterada na conferência {conference.name}",
                actor=actor,
                new_sanitary_category=cat,
                evidence=(
                    confirmation_evidence
                    or item.justification
                    or f"Decisão atualizada na conferência {conference.name} (item {item.item_number})"
                ),
                confirm_new=should_confirm,
                check_official=True,
            )
        else:
            assoc_key = (
                f"conf_assoc:{item.id}:{decision_event.id}"
                if decision_event is not None
                else f"conf_assoc:{conference.id}:{item.id}:{reg_raw}:{uuid.uuid4()}"
            )
            assoc, _ = self.register_association(
                product_id=prod.id,
                registration_number=reg_raw,
                sanitary_category=cat,
                origin=origin,
                conference_id=conference.id,
                conference_item_id=item.id,
                decision_event_id=decision_event.id if decision_event else None,
                source_observation_id=obs.id,
                brand_divergence_status=item.brand_divergence_status,
                related_presentation_registration=item.selected_presentation_registration_number,
                related_presentation_description=item.selected_presentation_description,
                sanitary_domain=item.item_domain or conference.conference_domain,
                evidence=(
                    confirmation_evidence
                    or item.justification
                    or f"Capturado da conferência {conference.name} (item {item.item_number})"
                ),
                notes=item.notes,
                confirm=should_confirm,
                confirmed_by=actor if should_confirm else None,
                check_official=True,
                idempotency_key=assoc_key,
                actor=actor,
            )

        if same_item_same_reg is not None:
            assoc.related_presentation_registration = (
                item.selected_presentation_registration_number
            )
            assoc.related_presentation_description = (
                item.selected_presentation_description
            )
            assoc.sanitary_domain = item.item_domain or conference.conference_domain

        return {
            "captured": True,
            "tables_available": True,
            "action": "CAPTURED",
            "product_id": prod.id,
            "observation_id": obs.id,
            "association_id": assoc.id,
            "review_status": assoc.review_status,
        }

    def get_references_for_conference_item(
        self, conference_id: str, item_id: str
    ) -> dict:
        conference = self.session.get(ConferenceEntity, conference_id)
        if conference is None:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )
        item = self.session.scalar(
            select(ConferenceItemEntity).where(
                ConferenceItemEntity.conference_id == conference_id,
                ConferenceItemEntity.id == item_id,
            )
        )
        if item is None:
            raise ConferenceItemNotFoundError(
                f"Item {item_id} não encontrado na conferência {conference_id}."
            )

        if not has_operational_memory_tables(self.session):
            return {
                "tables_available": False,
                "message": "Memória operacional indisponível neste banco.",
                "conference_id": conference.id,
                "item_id": item.id,
                "blocked_by_brand_divergence": item.brand_divergence_status
                == "UNRESOLVED",
                "excluded_self_references_count": 0,
                "total_references": 0,
                "recommended_references": [],
                "unreviewed_references": [],
                "conflicting_references": [],
                "absent_from_official_references": [],
                "pending_revaluation_references": [],
                "insufficient_or_incompatible_references": [],
            }

        is_med_item = item.item_domain == "MEDICATION" or (
            not item.item_domain and conference.conference_domain == "MEDICATIONS"
        )
        matches = self.find_matching_products(
            description=item.description,
            brand=item.offered_brand,
            domain="DRUG" if is_med_item else None,
            include_inactive=False,
            limit=25,
        )

        active_assocs_all = self.repo.list_associations(include_inactive=False)
        product_regs_map: dict[str, set[str]] = {}
        for a in active_assocs_all:
            product_regs_map.setdefault(a.product_id, set()).add(a.registration_number)

        recommended_references: list[dict] = []
        unreviewed_references: list[dict] = []
        conflicting_references: list[dict] = []
        absent_from_official_references: list[dict] = []
        pending_revaluation_references: list[dict] = []
        insufficient_or_incompatible_references: list[dict] = []

        excluded_self_count = 0
        current_item_reg = (item.selected_registration_number or "").strip()
        is_unresolved_div = item.brand_divergence_status == "UNRESOLVED"
        official_cache: dict[
            str, tuple[str, Optional[str], Optional[dict], Optional[str]]
        ] = {}

        for match in matches:
            prod_data = match["product"]
            prod_id = prod_data["id"]
            assocs = self.repo.list_associations(
                product_id=prod_id, include_inactive=False
            )
            if not assocs:
                continue
            observations = self.repo.list_observations_for_product(prod_id)
            obs_by_id = {o.id: o for o in observations}
            obs_by_item = {
                o.conference_item_id: o for o in observations if o.conference_item_id
            }

            req_cmp = match["req_cmp_profile"]
            cand_cmp = match["cand_cmp_profile"]
            missing_attrs = find_missing_critical_attributes(req_cmp, cand_cmp)
            unrequested_attrs = find_unrequested_historical_attributes(
                req_cmp, cand_cmp
            )

            has_product_reg_conflict = len(product_regs_map.get(prod_id, set())) > 1
            tech_conflicts = list(match["technical_conflicts"])
            same_brand = match["same_brand"]

            if is_med_item:
                pharma_conflicts, pharma_missing = (
                    self._inspect_pharmaceutical_comparison(
                        item.description, prod_data["original_description"]
                    )
                )
                for pconf in pharma_conflicts:
                    if pconf not in tech_conflicts:
                        tech_conflicts.append(pconf)
                for pmiss in pharma_missing:
                    if pmiss not in missing_attrs:
                        missing_attrs.append(pmiss)

            if tech_conflicts:
                compatibility_status = "INCOMPATIBLE"
            elif missing_attrs:
                compatibility_status = "INSUFFICIENT_INFO"
            else:
                compatibility_status = "COMPATIBLE"

            missing_warning: Optional[str] = None
            if missing_attrs:
                missing_warning = (
                    "Informação insuficiente no histórico para atributo crítico exigido pelo edital "
                    f"({', '.join(missing_attrs)}). Confirmação operacional anterior não comprova este requisito."
                )

            for assoc in assocs:
                if (
                    assoc.conference_item_id == item.id
                    and current_item_reg
                    and assoc.registration_number == current_item_reg
                ):
                    excluded_self_count += 1
                    continue

                if assoc.registration_number not in official_cache:
                    cur_pres, cur_base, cur_snap_json, cur_ver = (
                        self._lookup_official_status(assoc.registration_number)
                    )
                    official_cache[assoc.registration_number] = (
                        cur_pres,
                        cur_base,
                        json.loads(cur_snap_json) if cur_snap_json else None,
                        cur_ver,
                    )
                cur_pres, cur_base, cur_snap, cur_ver = official_cache[
                    assoc.registration_number
                ]

                src_obs = (
                    obs_by_id.get(assoc.source_observation_id)
                    if assoc.source_observation_id
                    else None
                )
                if src_obs is None and assoc.conference_item_id:
                    src_obs = obs_by_item.get(assoc.conference_item_id)
                if src_obs is None and observations:
                    src_obs = observations[0]

                is_same_conference = assoc.conference_id == conference.id
                source_conf_name = (
                    src_obs.conference_name
                    if src_obs and src_obs.conference_name
                    else None
                )
                if source_conf_name is None and assoc.conference_id:
                    conf_ent = self.session.get(ConferenceEntity, assoc.conference_id)
                    source_conf_name = conf_ent.name if conf_ent is not None else None

                reuse_block_reason: Optional[str] = None
                eligibility_status = "BLOCKED"
                if is_unresolved_div:
                    reuse_block_reason = "Divergência comercial não resolvida (UNRESOLVED) bloqueia reutilização direta neste item."
                elif compatibility_status == "INCOMPATIBLE":
                    reuse_block_reason = f"Incompatibilidade técnica detectada: {', '.join(tech_conflicts)}."
                elif same_brand is False:
                    reuse_block_reason = "Marca diferente da informada no item atual."
                elif compatibility_status == "INSUFFICIENT_INFO":
                    reuse_block_reason = (
                        "Informação insuficiente no histórico para atributo crítico exigido pelo edital "
                        f"({', '.join(missing_attrs)}). Requer validação humana completa."
                    )
                elif not assoc.is_active or assoc.review_status in {
                    OperationalReviewStatus.CORRECTED,
                    OperationalReviewStatus.DEACTIVATED,
                }:
                    reuse_block_reason = "Associação histórica desativada ou corrigida."
                elif assoc.review_status == OperationalReviewStatus.PENDING_REVALUATION:
                    reuse_block_reason = "Associação pendente de reavaliação após mudança nas bases oficiais."
                elif has_product_reg_conflict:
                    reuse_block_reason = "Produto possui múltiplos registros conflitantes no histórico operacional."
                elif cur_pres == OfficialPresenceStatus.ABSENT:
                    reuse_block_reason = "Registro ausente das bases locais atuais da ANVISA; requer conferência direta no portal."
                elif cur_pres == OfficialPresenceStatus.NOT_CHECKED:
                    reuse_block_reason = "Presença sanitária na base local ainda não verificada; requer conferência direta no portal."
                elif cur_pres == OfficialPresenceStatus.PRESENT_AMBIGUOUS:
                    reuse_block_reason = "Número sanitário possui correspondência ambígua na base local; requer validação humana explícita."
                elif match["retrieval_strategy"] == "PHARMA_ORTHOGRAPHIC_HYPOTHESIS":
                    eligibility_status = "REQUIRES_HUMAN_REVIEW"
                    reuse_block_reason = "Referência recuperada por hipótese ortográfica; exige confirmação humana explícita."
                elif (
                    assoc.review_status != OperationalReviewStatus.OPERATIONAL_CONFIRMED
                ):
                    eligibility_status = "REQUIRES_HUMAN_REVIEW"
                    reuse_block_reason = "Referência histórica ainda não revisada operacionalmente; não elegível para recomendação direta."
                else:
                    eligibility_status = "ELIGIBLE_RECOMMENDED"

                can_direct_reuse = eligibility_status == "ELIGIBLE_RECOMMENDED"
                effective_classification = (
                    MemoryMatchClassification.TECHNICAL_CONFLICT
                    if compatibility_status == "INCOMPATIBLE"
                    else match["classification"]
                )

                ref_entry = {
                    "association_id": assoc.id,
                    "product_id": prod_id,
                    "registration_number": assoc.registration_number,
                    "related_presentation_registration": assoc.related_presentation_registration,
                    "related_presentation_description": assoc.related_presentation_description,
                    "sanitary_domain": assoc.sanitary_domain,
                    "sanitary_category": assoc.sanitary_category,
                    "origin": assoc.origin,
                    "review_status": assoc.review_status,
                    "classification": effective_classification,
                    "match_score": match["match_score"],
                    "is_definitive_equivalence": False,
                    "comparison_profile_version": match["comparison_profile_version"],
                    "retrieval_strategy": match["retrieval_strategy"],
                    "retrieval_reason": match["retrieval_reason"],
                    "technical_compatibility_status": compatibility_status,
                    "eligibility_status": eligibility_status,
                    "source_conference_id": assoc.conference_id,
                    "source_conference_name": source_conf_name,
                    "source_item_id": assoc.conference_item_id,
                    "source_item_number": src_obs.item_number if src_obs else None,
                    "is_same_conference": is_same_conference,
                    "source_description": (
                        src_obs.observed_description
                        if src_obs
                        else prod_data["original_description"]
                    ),
                    "source_brand": (
                        src_obs.observed_brand
                        if src_obs
                        else prod_data["offered_brand"]
                    ),
                    "historical_official_presence": assoc.official_presence_status,
                    "historical_official_base": assoc.official_base,
                    "historical_base_source_updated_at": assoc.base_source_updated_at,
                    "current_official_presence": cur_pres,
                    "current_official_base": cur_base,
                    "current_base_source_updated_at": cur_ver,
                    "current_commercial_name": (
                        cur_snap.get("commercial_name") if cur_snap else None
                    ),
                    "current_holder_name": (
                        cur_snap.get("holder_name") if cur_snap else None
                    ),
                    "evidence": assoc.evidence,
                    "notes": assoc.notes,
                    "confirmed_by": assoc.confirmed_by,
                    "confirmed_at": (
                        assoc.confirmed_at.isoformat() if assoc.confirmed_at else None
                    ),
                    "technical_matches": match["technical_matches"],
                    "technical_conflicts": tech_conflicts,
                    "missing_critical_attributes": missing_attrs,
                    "unrequested_historical_attributes": unrequested_attrs,
                    "missing_technical_attributes_warning": missing_warning,
                    "brand_compatible": same_brand,
                    "commercial_identity_compatible": match[
                        "commercial_identity_compatible"
                    ],
                    "has_product_reg_conflict": has_product_reg_conflict,
                    "can_direct_reuse": can_direct_reuse,
                    "reuse_block_reason": reuse_block_reason,
                }

                if (
                    compatibility_status in {"INCOMPATIBLE", "INSUFFICIENT_INFO"}
                    or same_brand is False
                ):
                    insufficient_or_incompatible_references.append(ref_entry)
                elif assoc.review_status == OperationalReviewStatus.PENDING_REVALUATION:
                    pending_revaluation_references.append(ref_entry)
                elif (
                    has_product_reg_conflict
                    or cur_pres == OfficialPresenceStatus.PRESENT_AMBIGUOUS
                ):
                    conflicting_references.append(ref_entry)
                elif cur_pres == OfficialPresenceStatus.ABSENT:
                    absent_from_official_references.append(ref_entry)
                elif (
                    assoc.review_status != OperationalReviewStatus.OPERATIONAL_CONFIRMED
                    or cur_pres == OfficialPresenceStatus.NOT_CHECKED
                    or match["retrieval_strategy"] == "PHARMA_ORTHOGRAPHIC_HYPOTHESIS"
                ):
                    unreviewed_references.append(ref_entry)
                else:
                    recommended_references.append(ref_entry)

        def _sort_refs(bucket: list[dict]) -> list[dict]:
            return sorted(
                bucket,
                key=lambda r: (
                    (
                        0
                        if r["review_status"]
                        == OperationalReviewStatus.OPERATIONAL_CONFIRMED
                        else 1
                    ),
                    (
                        0
                        if r["current_official_presence"]
                        == OfficialPresenceStatus.PRESENT_SINGLE
                        else 1
                    ),
                    0 if r["brand_compatible"] is True else 1,
                    0 if r["commercial_identity_compatible"] else 1,
                    -r["match_score"],
                    1 if r["is_same_conference"] else 0,
                ),
            )

        recommended_references = _sort_refs(recommended_references)
        unreviewed_references = _sort_refs(unreviewed_references)
        conflicting_references = _sort_refs(conflicting_references)
        absent_from_official_references = _sort_refs(absent_from_official_references)
        pending_revaluation_references = _sort_refs(pending_revaluation_references)
        insufficient_or_incompatible_references = _sort_refs(
            insufficient_or_incompatible_references
        )
        total_refs = (
            len(recommended_references)
            + len(unreviewed_references)
            + len(conflicting_references)
            + len(absent_from_official_references)
            + len(pending_revaluation_references)
            + len(insufficient_or_incompatible_references)
        )

        return {
            "tables_available": True,
            "message": None,
            "conference_id": conference.id,
            "item_id": item.id,
            "blocked_by_brand_divergence": is_unresolved_div,
            "excluded_self_references_count": excluded_self_count,
            "total_references": total_refs,
            "recommended_references": recommended_references,
            "unreviewed_references": unreviewed_references,
            "conflicting_references": conflicting_references,
            "absent_from_official_references": absent_from_official_references,
            "pending_revaluation_references": pending_revaluation_references,
            "insufficient_or_incompatible_references": insufficient_or_incompatible_references,
        }

    def _inspect_pharmaceutical_comparison(
        self,
        left_desc: str,
        right_desc: str,
    ) -> tuple[list[str], list[str]]:
        from src.core.models.pharmaceutical import ComparisonAttributeStatus
        from src.services.pharmaceutical_comparator_service import (
            PharmaceuticalComparatorService,
        )

        try:
            interp = self._get_pharma_interpreter()
            if interp is None:
                return [], []
            left_exp, _ = expand_controlled_memory_abbreviations(left_desc or "")
            right_exp, _ = expand_controlled_memory_abbreviations(right_desc or "")
            left_clean = re.sub(r"([a-zA-Z])-(\d)", r"\1 \2", left_exp)
            right_clean = re.sub(r"([a-zA-Z])-(\d)", r"\1 \2", right_exp)
            left_prof = interp.interpret(left_clean)
            right_prof = interp.interpret(right_clean)
            cmp_svc = PharmaceuticalComparatorService()
            res = cmp_svc.compare(left_prof, right_prof)
            conflicts: list[str] = []
            missing: list[str] = []
            for attr_name in (
                "active_ingredients",
                "concentration_and_dose",
                "pharmaceutical_form",
                "release_type",
            ):
                attr = res.attributes.get(attr_name)
                if not attr:
                    continue
                if attr.status == ComparisonAttributeStatus.INCOMPATIBLE:
                    conflicts.append(
                        f"Incompatibilidade farmacêutica ({attr_name}): {attr.reason}"
                    )
                elif attr.status == ComparisonAttributeStatus.UNKNOWN:
                    if (
                        attr_name == "concentration_and_dose"
                        and left_prof.concentrations
                        and not right_prof.concentrations
                    ):
                        missing.append("concentrations")
                    elif (
                        attr_name == "pharmaceutical_form"
                        and left_prof.pharmaceutical_form
                        and not right_prof.pharmaceutical_form
                    ):
                        missing.append("dosage_forms")
            return conflicts, missing
        except Exception:
            return [], []

    def _check_pharmaceutical_ref_conflicts(
        self,
        left_desc: str,
        right_desc: str,
    ) -> list[str]:
        conflicts, _ = self._inspect_pharmaceutical_comparison(left_desc, right_desc)
        return conflicts
