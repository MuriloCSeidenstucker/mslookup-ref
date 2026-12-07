import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import BadRequestDomainError, NotFoundDomainError
from src.core.models.operational_memory import (
    AssociationOrigin,
    MemoryEventAction,
    MemoryEventEntityType,
    MemoryMatchClassification,
    OfficialPresenceStatus,
    OperationalCatalogSource,
    OperationalReviewStatus,
    SanitaryCategory,
)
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
from src.utils.device_search_tokens import extract_product_tokens_v2, normalize_digits
from src.utils.operational_product_identifier import (
    compare_technical_profiles,
    deserialize_technical_profile,
    identify_product,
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
            raise BadRequestDomainError(
                "Tabelas de memória operacional ainda não foram inicializadas neste banco."
            )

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
        snapshot_json = json.dumps(unique.to_metadata_dict(), ensure_ascii=False)
        return (
            OfficialPresenceStatus.PRESENT_SINGLE,
            unique.base,
            snapshot_json,
            unique.validity_raw,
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
        req_tokens = set(req_ident.core_tokens)
        _, req_all_v2 = extract_product_tokens_v2(description)
        req_head = req_all_v2[0] if req_all_v2 else None

        candidates = self.repo.list_products(include_inactive=include_inactive)
        scored: list[dict] = []

        for prod in candidates:
            cand_profile = deserialize_technical_profile(
                json.loads(prod.technical_features_json or "{}")
            )
            _, cand_all_v2 = extract_product_tokens_v2(prod.original_description)
            cand_tokens = set(cand_all_v2)
            cand_head = cand_all_v2[0] if cand_all_v2 else None

            same_norm_desc = (
                req_ident.normalized_description == prod.normalized_description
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
            head_match = bool(req_head and cand_head and req_head == cand_head)

            if (
                not same_norm_desc
                and token_jaccard < 0.35
                and not (head_match and len(overlap_tokens) >= 2)
            ):
                continue

            tech_matches, tech_conflicts = compare_technical_profiles(
                req_ident.technical_profile, cand_profile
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
                prod.identity_key == req_ident.identity_key
                or (
                    same_norm_desc
                    and prod.normalized_brand == req_ident.normalized_brand
                    and prod.technical_fingerprint == req_ident.comparison_fingerprint
                    and prod.normalization_version == req_ident.normalization_version
                )
            )
            if canonical_fingerprint_match:
                classification = MemoryMatchClassification.EXACT_FINGERPRINT
            elif tech_conflicts:
                classification = MemoryMatchClassification.TECHNICAL_CONFLICT
            elif same_brand is False:
                classification = MemoryMatchClassification.BRAND_CONFLICT
            elif tech_matches or same_brand is True:
                classification = MemoryMatchClassification.HYPOTHESIS_TEXTUAL_AND_TRAITS
            else:
                classification = MemoryMatchClassification.HYPOTHESIS_DESCRIPTION_ONLY

            score = round(
                (
                    100.0
                    if classification == MemoryMatchClassification.EXACT_FINGERPRINT
                    else 0.0
                )
                + (40.0 if same_norm_desc else token_jaccard * 35.0)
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
                    "comparison_fingerprint": req_ident.comparison_fingerprint,
                    "domain_compatible": domain_compatible,
                    "match_score": score,
                    "same_normalized_description": same_norm_desc,
                    "same_brand": same_brand,
                    "commercial_identity_compatible": commercial_compatible,
                    "token_overlap_ratio": round(token_jaccard, 3),
                    "technical_matches": tech_matches,
                    "technical_conflicts": tech_conflicts,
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
                assoc.official_base = new_base
                assoc.official_snapshot_json = new_snapshot_json
                assoc.official_checked_at = now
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
