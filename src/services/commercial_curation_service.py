from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    BadRequestDomainError,
    CommercialKnowledgeUnavailableError,
    NotFoundDomainError,
)
from src.core.models.commercial_knowledge import (
    AliasKind,
    BusinessNameType,
    CurationAction,
    CurationEntityType,
    EvidenceScope,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    ValidityStatus,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BrandBusinessAssociationEntity,
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    CommercialBrandEntity,
    CommercialCurationEventEntity,
)
from src.infra.db.entities.conference_entity import ConferenceItemEntity
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    compact_commercial_text,
    normalize_commercial_text,
    validate_cnpj,
)
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.commercial_search_bridge_service import (
    has_commercial_knowledge_tables,
    invalidate_commercial_device_cache,
    is_commercial_integration_enabled,
)

_OFFICIAL_SOURCES = {
    KnowledgeSource.ANVISA_DRUGS.value,
    KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
}

_ALLOWED_CURATION_VERIFICATIONS = {
    VerificationStatus.MANUAL_VERIFIED.value,
    VerificationStatus.UNVERIFIED.value,
    VerificationStatus.AMBIGUOUS.value,
}

_ALLOWED_MANUAL_NAME_TYPES = {
    BusinessNameType.TRADE_NAME.value,
    BusinessNameType.PREVIOUS_NAME.value,
    BusinessNameType.LEGACY_INDETERMINATE.value,
}

_ALLOWED_MANUAL_RELATIONSHIP_TYPES = {
    RelationshipType.CORPORATE_CONTROL.value,
    RelationshipType.ECONOMIC_GROUP.value,
    RelationshipType.CORPORATE_ACQUISITION.value,
    RelationshipType.CORPORATE_MERGER_SUCCESSION.value,
    RelationshipType.CORPORATE_SPIN_OFF.value,
    RelationshipType.PORTFOLIO_ASSET_TRANSFER.value,
    RelationshipType.COMMERCIAL_PARTNERSHIP.value,
    RelationshipType.COMMERCIAL_REPRESENTATION.value,
    RelationshipType.HOLDER_MANUFACTURER.value,
    RelationshipType.OTHER.value,
}

_SYMMETRIC_RELATIONSHIP_TYPES = {
    RelationshipType.ECONOMIC_GROUP.value,
    RelationshipType.CORPORATE_SPIN_OFF.value,
    RelationshipType.COMMERCIAL_PARTNERSHIP.value,
    RelationshipType.LEGACY_UNTYPED.value,
    RelationshipType.OTHER.value,
}

_ALLOWED_VALIDITY_STATUSES = {v.value for v in ValidityStatus}
_ALLOWED_EVIDENCE_SCOPES = {s.value for s in EvidenceScope}


def _validate_validity_status(value: str) -> str:
    clean = (value or "").strip()
    if clean not in _ALLOWED_VALIDITY_STATUSES:
        raise BadRequestDomainError(f"Vigência inválida: {value}")
    return clean


def _validate_evidence_scope(value: str) -> str:
    clean = (value or "").strip()
    if clean not in _ALLOWED_EVIDENCE_SCOPES:
        raise BadRequestDomainError(f"Abrangência da evidência inválida: {value}")
    return clean


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat()
    return value.isoformat()


def _is_official_identity(identity: BusinessIdentityEntity) -> bool:
    return (
        identity.source in _OFFICIAL_SOURCES
        or identity.last_official_sync_at is not None
        or identity.verification_status == VerificationStatus.OFFICIAL_MATCH.value
    )


def _is_official_record(source: str, verification_status: str) -> bool:
    return (
        source in _OFFICIAL_SOURCES
        or verification_status == VerificationStatus.OFFICIAL_MATCH.value
    )


def _validate_curation_verification(verification_status: str) -> str:
    clean = (verification_status or "").strip()
    if clean == VerificationStatus.OFFICIAL_MATCH.value:
        raise BadRequestDomainError(
            "OFFICIAL_MATCH é exclusivo das bases oficiais da ANVISA; utilize MANUAL_VERIFIED, UNVERIFIED ou AMBIGUOUS."
        )
    if clean not in _ALLOWED_CURATION_VERIFICATIONS:
        raise BadRequestDomainError(
            f"Status de verificação inválido para curadoria: {verification_status}"
        )
    return clean


def _serialize_identity_brief(identity: BusinessIdentityEntity) -> dict:
    return {
        "id": identity.id,
        "cnpj": identity.cnpj,
        "reference_name": identity.reference_name,
        "country": identity.country,
        "source": identity.source,
        "status": identity.status,
        "verification_status": identity.verification_status,
        "is_active": identity.is_active,
        "is_official": _is_official_identity(identity),
    }


class CommercialCurationService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = CommercialKnowledgeRepository(session)
        self.__resolver = CommercialIdentityResolverService(session)

    def _require_tables(self) -> None:
        if not has_commercial_knowledge_tables(self.__session):
            raise CommercialKnowledgeUnavailableError(
                "Base de conhecimento comercial ainda não aplicada ao banco de dados atual."
            )

    def _commit_and_invalidate(self) -> None:
        self.__session.commit()
        invalidate_commercial_device_cache(self.__session.get_bind())

    def get_status(self) -> dict:
        tables_available = has_commercial_knowledge_tables(self.__session)
        integration_enabled = is_commercial_integration_enabled()
        if not tables_available:
            return {
                "tables_available": False,
                "commercial_integration_enabled": integration_enabled,
                "message": "Base de conhecimento comercial não aplicada ao banco atual.",
                "summary": None,
            }
        return {
            "tables_available": True,
            "commercial_integration_enabled": integration_enabled,
            "message": None,
            "summary": self.__repo.get_summary_counts(),
        }

    def list_identities(
        self,
        *,
        q: Optional[str] = None,
        search_type: str = "all",
        source: Optional[str] = None,
        verification_status: Optional[str] = None,
        pending_filter: str = "all",
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        integration_enabled = is_commercial_integration_enabled()
        if not has_commercial_knowledge_tables(self.__session):
            return {
                "tables_available": False,
                "commercial_integration_enabled": integration_enabled,
                "message": "Base de conhecimento comercial não aplicada ao banco atual.",
                "total": 0,
                "page": page,
                "page_size": page_size,
                "count": 0,
                "items": [],
            }

        identities, total = self.__repo.search_identities(
            q=q,
            search_type=search_type,
            source=source,
            verification_status=verification_status,
            pending_filter=pending_filter,
            include_inactive=include_inactive,
            page=page,
            page_size=page_size,
        )
        shared_alias_norms = self.__repo.get_shared_alias_norms()

        items = []
        for identity in identities:
            names = self.__repo.list_names_for_identity(identity.id, active_only=True)
            aliases = self.__repo.list_aliases_for_identity(
                identity.id, active_only=True
            )
            brands = self.__repo.list_brand_associations_for_identity(
                identity.id, active_only=True
            )
            rels_from = self.__repo.list_relationships_from(
                identity.id, active_only=True
            )
            unresolved_count = sum(
                1 for rel in rels_from if rel.target_identity_id is None
            )
            has_ambiguous_aliases = any(
                a.alias_normalized in shared_alias_norms
                or a.verification_status == VerificationStatus.AMBIGUOUS.value
                for a in aliases
            )
            items.append(
                {
                    "id": identity.id,
                    "cnpj": identity.cnpj,
                    "external_id_type": identity.external_id_type,
                    "external_id_value": identity.external_id_value,
                    "reference_name": identity.reference_name,
                    "country": identity.country,
                    "source": identity.source,
                    "status": identity.status,
                    "verification_status": identity.verification_status,
                    "is_active": identity.is_active,
                    "is_official": _is_official_identity(identity),
                    "names_count": len(names),
                    "aliases_count": len(aliases),
                    "brands_count": len(brands),
                    "unresolved_relationships_count": unresolved_count,
                    "has_ambiguous_aliases": has_ambiguous_aliases,
                    "aliases_preview": [a.alias for a in aliases[:5]],
                    "brands_preview": [b.brand_name for b, _ in brands[:5]],
                    "updated_at": _format_dt(identity.updated_at),
                }
            )

        return {
            "tables_available": True,
            "commercial_integration_enabled": integration_enabled,
            "message": None,
            "total": total,
            "page": page,
            "page_size": page_size,
            "count": len(items),
            "items": items,
        }

    def get_identity_detail(
        self, identity_id: str, *, include_inactive: bool = False
    ) -> dict:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )

        active_only = not include_inactive
        names = self.__repo.list_names_for_identity(
            identity.id, active_only=active_only
        )
        aliases = self.__repo.list_aliases_for_identity(
            identity.id, active_only=active_only
        )
        brand_rows = self.__repo.list_brand_associations_for_identity(
            identity.id, active_only=active_only
        )
        rels_from = self.__repo.list_relationships_from(
            identity.id, active_only=active_only
        )
        rels_to = self.__repo.list_relationships_to(
            identity.id, active_only=active_only
        )
        events = self.__repo.list_curation_events_for_identity(identity.id, limit=50)

        alias_items = []
        for alias_ent in aliases:
            shared = (
                self.__repo.list_active_identities_for_alias_norm(
                    alias_ent.alias_normalized, exclude_identity_id=identity.id
                )
                if alias_ent.is_active
                else []
            )
            alias_items.append(
                {
                    "id": alias_ent.id,
                    "identity_id": alias_ent.identity_id,
                    "alias": alias_ent.alias,
                    "alias_kind": alias_ent.alias_kind,
                    "source": alias_ent.source,
                    "source_reference": alias_ent.source_reference,
                    "evidence": alias_ent.evidence,
                    "verification_status": alias_ent.verification_status,
                    "is_active": alias_ent.is_active,
                    "is_official": _is_official_record(
                        alias_ent.source, alias_ent.verification_status
                    ),
                    "deactivated_at": _format_dt(alias_ent.deactivated_at),
                    "deactivation_reason": alias_ent.deactivation_reason,
                    "is_shared": len(shared) > 0,
                    "shared_identities": [_serialize_identity_brief(s) for s in shared],
                    "created_at": _format_dt(alias_ent.created_at),
                }
            )

        brand_items = []
        for brand_ent, assoc_ent in brand_rows:
            shared_brand = (
                self.__repo.list_active_identities_for_brand_norm(
                    brand_ent.brand_name_normalized, exclude_identity_id=identity.id
                )
                if assoc_ent.is_active
                else []
            )
            brand_items.append(
                {
                    "id": assoc_ent.id,
                    "brand_id": brand_ent.id,
                    "brand_name": brand_ent.brand_name,
                    "identity_id": assoc_ent.identity_id,
                    "evidence_type": assoc_ent.evidence_type,
                    "evidence_detail": assoc_ent.evidence_detail,
                    "source": assoc_ent.source,
                    "verification_status": assoc_ent.verification_status,
                    "is_active": assoc_ent.is_active,
                    "is_official": _is_official_record(
                        assoc_ent.source, assoc_ent.verification_status
                    ),
                    "deactivated_at": _format_dt(assoc_ent.deactivated_at),
                    "deactivation_reason": assoc_ent.deactivation_reason,
                    "is_shared": len(shared_brand) > 0,
                    "shared_identities": [
                        _serialize_identity_brief(s) for s in shared_brand
                    ],
                    "created_at": _format_dt(assoc_ent.created_at),
                }
            )

        return {
            "identity": {
                "id": identity.id,
                "cnpj": identity.cnpj,
                "external_id_type": identity.external_id_type,
                "external_id_value": identity.external_id_value,
                "reference_name": identity.reference_name,
                "country": identity.country,
                "source": identity.source,
                "status": identity.status,
                "verification_status": identity.verification_status,
                "is_active": identity.is_active,
                "is_official": _is_official_identity(identity),
                "source_updated_at": identity.source_updated_at,
                "last_official_sync_at": _format_dt(identity.last_official_sync_at),
                "deactivated_at": _format_dt(identity.deactivated_at),
                "deactivation_reason": identity.deactivation_reason,
                "created_at": _format_dt(identity.created_at),
                "updated_at": _format_dt(identity.updated_at),
            },
            "names": [
                {
                    "id": n.id,
                    "identity_id": n.identity_id,
                    "name": n.name,
                    "name_type": n.name_type,
                    "source": n.source,
                    "verification_status": n.verification_status,
                    "is_primary": n.is_primary,
                    "source_reference": n.source_reference,
                    "is_active": n.is_active,
                    "is_official": _is_official_record(n.source, n.verification_status),
                    "deactivated_at": _format_dt(n.deactivated_at),
                    "deactivation_reason": n.deactivation_reason,
                    "created_at": _format_dt(n.created_at),
                }
                for n in names
            ],
            "aliases": alias_items,
            "brands": brand_items,
            "relationships_from": [
                self.serialize_relationship(rel) for rel in rels_from
            ],
            "relationships_to": [self.serialize_relationship(rel) for rel in rels_to],
            "curation_events": [self._serialize_event(ev) for ev in events],
        }

    def serialize_relationship(
        self, rel: BusinessRelationshipEntity, *, include_reciprocal: bool = True
    ) -> dict:
        src = self.__repo.get_identity(rel.source_identity_id)
        tgt = (
            self.__repo.get_identity(rel.target_identity_id)
            if rel.target_identity_id
            else None
        )
        reciprocals = []
        if include_reciprocal and rel.target_identity_id:
            for rec in self.__repo.find_reciprocal_relationships(
                rel.source_identity_id, rel.target_identity_id
            ):
                if rec.id == rel.id:
                    continue
                reciprocals.append(
                    {
                        "id": rec.id,
                        "source_identity_id": rec.source_identity_id,
                        "target_identity_id": rec.target_identity_id,
                        "relationship_type": rec.relationship_type,
                        "relationship_type_detail": rec.relationship_type_detail,
                        "verification_status": rec.verification_status,
                        "validity_status": rec.validity_status,
                        "evidence_scope": rec.evidence_scope,
                        "source": rec.source,
                        "evidence": rec.evidence,
                    }
                )
        return {
            "id": rel.id,
            "source_identity_id": rel.source_identity_id,
            "source_identity_name": src.reference_name if src else None,
            "source_identity_cnpj": src.cnpj if src else None,
            "target_identity_id": rel.target_identity_id,
            "target_identity_name": tgt.reference_name if tgt else None,
            "target_identity_cnpj": tgt.cnpj if tgt else None,
            "unresolved_target_name": rel.unresolved_target_name,
            "relationship_type": rel.relationship_type,
            "relationship_type_detail": rel.relationship_type_detail,
            "is_symmetric_type": rel.relationship_type in _SYMMETRIC_RELATIONSHIP_TYPES,
            "source": rel.source,
            "evidence": rel.evidence,
            "verification_status": rel.verification_status,
            "validity_status": rel.validity_status,
            "evidence_scope": rel.evidence_scope,
            "scope_detail": rel.scope_detail,
            "temporal_reference": rel.temporal_reference,
            "is_event": rel.is_event,
            "event_date": rel.event_date,
            "valid_from": rel.valid_from,
            "valid_until": rel.valid_until,
            "ended_at": _format_dt(rel.ended_at),
            "end_reason": rel.end_reason,
            "is_active": rel.is_active,
            "is_official": _is_official_record(rel.source, rel.verification_status),
            "deactivated_at": _format_dt(rel.deactivated_at),
            "deactivation_reason": rel.deactivation_reason,
            "reciprocal_relationships": reciprocals,
            "created_at": _format_dt(rel.created_at),
            "updated_at": _format_dt(rel.updated_at),
        }

    @staticmethod
    def _serialize_event(ev: CommercialCurationEventEntity) -> dict:
        return {
            "id": ev.id,
            "entity_type": ev.entity_type,
            "entity_id": ev.entity_id,
            "identity_id": ev.identity_id,
            "action": ev.action,
            "evidence": ev.evidence,
            "reason": ev.reason,
            "context_conference_id": ev.context_conference_id,
            "context_item_id": ev.context_item_id,
            "created_at": _format_dt(ev.created_at),
        }

    def create_identity(
        self,
        *,
        reference_name: str,
        cnpj: Optional[str] = None,
        country: Optional[str] = None,
        external_id_type: Optional[str] = None,
        external_id_value: Optional[str] = None,
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
        evidence: Optional[str] = None,
        context_conference_id: Optional[str] = None,
        context_item_id: Optional[str] = None,
        action: str = CurationAction.CREATE.value,
    ) -> BusinessIdentityEntity:
        self._require_tables()
        clean_name = (reference_name or "").strip()
        if not clean_name:
            raise BadRequestDomainError("Nome empresarial de referência é obrigatório.")
        ver_status = _validate_curation_verification(verification_status)
        clean_country = (country or "").strip() or None
        clean_ext_type = (external_id_type or "").strip() or None
        clean_ext_val = (external_id_value or "").strip() or None

        cnpj_digits: Optional[str] = None
        if cnpj and cnpj.strip():
            cnpj_digits = validate_cnpj(cnpj.strip())
            if not cnpj_digits:
                raise BadRequestDomainError(
                    "CNPJ inválido. Informe 14 dígitos válidos."
                )
            existing = self.__repo.get_by_cnpj(cnpj_digits)
            if existing is not None:
                raise BadRequestDomainError(
                    f"Já existe identidade cadastrada para o CNPJ {cnpj_digits}: {existing.reference_name}."
                )
        else:
            norm_name = normalize_commercial_text(clean_name)
            norm_country = normalize_commercial_text(clean_country)
            for cand in self.__repo.find_identities_by_reference_name_norm(norm_name):
                if (
                    cand.is_active
                    and cand.cnpj is None
                    and normalize_commercial_text(cand.country) == norm_country
                ):
                    raise BadRequestDomainError(
                        f"Já existe identidade ativa sem CNPJ com o mesmo nome e país: {cand.reference_name}."
                    )

        now = _now_utc()
        try:
            identity = self.__repo.create_identity(
                cnpj=cnpj_digits,
                external_id_type=clean_ext_type,
                external_id_value=clean_ext_val,
                reference_name=clean_name,
                country=clean_country,
                source=KnowledgeSource.OPERATOR_CURATION.value,
                status=(
                    IdentityStatus.ACTIVE.value
                    if ver_status == VerificationStatus.MANUAL_VERIFIED.value
                    else IdentityStatus.UNVERIFIED.value
                ),
                verification_status=ver_status,
                now=now,
            )
            self.__repo.ensure_name(
                identity_id=identity.id,
                name=clean_name,
                name_type=BusinessNameType.TRADE_NAME.value,
                source=KnowledgeSource.OPERATOR_CURATION.value,
                verification_status=ver_status,
                is_primary=True,
                observed_at=now,
                source_reference=(evidence or "").strip() or None,
            )
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.IDENTITY.value,
                entity_id=identity.id,
                identity_id=identity.id,
                action=action,
                new_state=_serialize_identity_brief(identity),
                evidence=(evidence or "").strip() or None,
                context_conference_id=context_conference_id,
                context_item_id=context_item_id,
            )
            self._commit_and_invalidate()
            return identity
        except Exception:
            self.__session.rollback()
            raise

    def update_identity(
        self,
        identity_id: str,
        *,
        reference_name: Optional[str] = None,
        cnpj: Optional[str] = None,
        country: Optional[str] = None,
        external_id_type: Optional[str] = None,
        external_id_value: Optional[str] = None,
        verification_status: Optional[str] = None,
        evidence: Optional[str] = None,
    ) -> BusinessIdentityEntity:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if _is_official_identity(identity):
            raise BadRequestDomainError(
                "Identidade oficial da ANVISA não pode ser sobrescrita manualmente. Adicione nomes, aliases ou associações complementares."
            )

        prev_state = _serialize_identity_brief(identity)
        if reference_name is not None:
            clean_name = reference_name.strip()
            if not clean_name:
                raise BadRequestDomainError(
                    "Nome empresarial de referência não pode ser vazio."
                )
            identity.reference_name = clean_name
            identity.reference_name_normalized = normalize_commercial_text(clean_name)

        if cnpj is not None:
            clean_cnpj = cnpj.strip()
            if clean_cnpj:
                cnpj_digits = validate_cnpj(clean_cnpj)
                if not cnpj_digits:
                    raise BadRequestDomainError(
                        "CNPJ inválido. Informe 14 dígitos válidos."
                    )
                existing = self.__repo.get_by_cnpj(cnpj_digits)
                if existing is not None and existing.id != identity.id:
                    raise BadRequestDomainError(
                        f"CNPJ {cnpj_digits} já pertence a {existing.reference_name}."
                    )
                identity.cnpj = cnpj_digits
            else:
                identity.cnpj = None

        if country is not None:
            identity.country = country.strip() or None
        if external_id_type is not None:
            identity.external_id_type = external_id_type.strip() or None
        if external_id_value is not None:
            identity.external_id_value = external_id_value.strip() or None

        if verification_status is not None:
            ver_status = _validate_curation_verification(verification_status)
            identity.verification_status = ver_status
            if ver_status == VerificationStatus.MANUAL_VERIFIED.value:
                identity.status = IdentityStatus.ACTIVE.value

        identity.last_seen_at = _now_utc()

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.IDENTITY.value,
                entity_id=identity.id,
                identity_id=identity.id,
                action=CurationAction.UPDATE.value,
                previous_state=prev_state,
                new_state=_serialize_identity_brief(identity),
                evidence=(evidence or "").strip() or None,
            )
            self._commit_and_invalidate()
            return identity
        except Exception:
            self.__session.rollback()
            raise

    def deactivate_identity(
        self, identity_id: str, *, reason: str
    ) -> BusinessIdentityEntity:
        self._require_tables()
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError("Informe o motivo da desativação.")
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if _is_official_identity(identity):
            raise BadRequestDomainError(
                "Identidade oficial da ANVISA não pode ser desativada manualmente."
            )
        if not identity.is_active:
            raise BadRequestDomainError("Esta identidade já está desativada.")

        prev_state = _serialize_identity_brief(identity)
        now = _now_utc()
        identity.is_active = False
        identity.deactivated_at = now
        identity.deactivation_reason = clean_reason

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.IDENTITY.value,
                entity_id=identity.id,
                identity_id=identity.id,
                action=CurationAction.DEACTIVATE.value,
                previous_state=prev_state,
                new_state=_serialize_identity_brief(identity),
                reason=clean_reason,
            )
            self._commit_and_invalidate()
            return identity
        except Exception:
            self.__session.rollback()
            raise

    def reactivate_identity(
        self, identity_id: str, *, reason: Optional[str] = None
    ) -> BusinessIdentityEntity:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if _is_official_identity(identity):
            raise BadRequestDomainError(
                "Identidade oficial da ANVISA não é gerenciada por reativação manual."
            )
        if identity.is_active:
            raise BadRequestDomainError("Esta identidade já está ativa.")

        prev_state = _serialize_identity_brief(identity)
        identity.is_active = True
        identity.deactivated_at = None
        identity.deactivation_reason = None

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.IDENTITY.value,
                entity_id=identity.id,
                identity_id=identity.id,
                action=CurationAction.REACTIVATE.value,
                previous_state=prev_state,
                new_state=_serialize_identity_brief(identity),
                reason=(reason or "").strip() or None,
            )
            self._commit_and_invalidate()
            return identity
        except Exception:
            self.__session.rollback()
            raise

    def add_name(
        self,
        identity_id: str,
        *,
        name: str,
        name_type: str,
        evidence: Optional[str] = None,
        is_historical_change_confirmed: bool = False,
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
    ) -> BusinessNameEntity:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if not identity.is_active:
            raise BadRequestDomainError(
                "Não é possível adicionar nome a uma identidade desativada."
            )

        clean_name = (name or "").strip()
        if not clean_name:
            raise BadRequestDomainError("Nome alternativo não pode ser vazio.")
        clean_type = (name_type or "").strip()
        if clean_type not in _ALLOWED_MANUAL_NAME_TYPES:
            raise BadRequestDomainError(
                f"Tipo de nome não permitido para curadoria manual: {name_type}. Use TRADE_NAME, PREVIOUS_NAME ou LEGACY_INDETERMINATE."
            )
        clean_evidence = (evidence or "").strip() or None
        if clean_type == BusinessNameType.PREVIOUS_NAME.value and (
            not is_historical_change_confirmed or not clean_evidence
        ):
            raise BadRequestDomainError(
                "Registrar PREVIOUS_NAME exige confirmação explícita da alteração histórica e evidência documental."
            )

        ver_status = _validate_curation_verification(verification_status)
        norm = normalize_commercial_text(clean_name)

        existing_all = self.__repo.list_names_for_identity(
            identity.id, active_only=False
        )
        for item in existing_all:
            if (
                item.is_active
                and item.name_normalized == norm
                and item.name_type == clean_type
            ):
                raise BadRequestDomainError(
                    "Este nome já está ativo com a mesma classificação nesta empresa."
                )

        now = _now_utc()
        try:
            reactivated: Optional[BusinessNameEntity] = None
            for item in existing_all:
                if (
                    not item.is_active
                    and item.name == clean_name
                    and item.name_type == clean_type
                    and item.source == KnowledgeSource.OPERATOR_CURATION.value
                ):
                    reactivated = item
                    break

            if reactivated is not None:
                reactivated.is_active = True
                reactivated.deactivated_at = None
                reactivated.deactivation_reason = None
                reactivated.verification_status = ver_status
                reactivated.source_reference = clean_evidence
                reactivated.observed_at = now
                entity = reactivated
                action = CurationAction.REACTIVATE.value
            else:
                entity, _ = self.__repo.ensure_name(
                    identity_id=identity.id,
                    name=clean_name,
                    name_type=clean_type,
                    source=KnowledgeSource.OPERATOR_CURATION.value,
                    verification_status=ver_status,
                    is_primary=False,
                    observed_at=now,
                    source_reference=clean_evidence,
                )
                action = CurationAction.CREATE.value

            self.__session.flush()
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.NAME.value,
                entity_id=entity.id,
                identity_id=identity.id,
                action=action,
                new_state={
                    "name": entity.name,
                    "name_type": entity.name_type,
                    "verification_status": entity.verification_status,
                },
                evidence=clean_evidence,
            )
            self._commit_and_invalidate()
            return entity
        except Exception:
            self.__session.rollback()
            raise

    def update_name(
        self,
        name_id: str,
        *,
        name: Optional[str] = None,
        name_type: Optional[str] = None,
        verification_status: Optional[str] = None,
        evidence: Optional[str] = None,
        is_historical_change_confirmed: bool = False,
    ) -> BusinessNameEntity:
        self._require_tables()
        entity = self.__repo.get_name(name_id)
        if entity is None:
            raise NotFoundDomainError(f"Nome empresarial não encontrado: {name_id}")
        if _is_official_record(entity.source, entity.verification_status):
            raise BadRequestDomainError(
                "Nomes provenientes de fontes oficiais da ANVISA não podem ser alterados manualmente."
            )

        prev = {
            "name": entity.name,
            "name_type": entity.name_type,
            "verification_status": entity.verification_status,
            "source_reference": entity.source_reference,
        }
        if name is not None:
            clean = name.strip()
            if not clean:
                raise BadRequestDomainError("Nome não pode ser vazio.")
            entity.name = clean
            entity.name_normalized = normalize_commercial_text(clean)
            entity.name_compact = compact_commercial_text(clean)
        if name_type is not None:
            clean_type = name_type.strip()
            if clean_type not in _ALLOWED_MANUAL_NAME_TYPES:
                raise BadRequestDomainError(
                    f"Tipo de nome não permitido para curadoria: {name_type}"
                )
            eff_evidence = (
                evidence.strip() if evidence is not None else entity.source_reference
            )
            if clean_type == BusinessNameType.PREVIOUS_NAME.value and (
                not is_historical_change_confirmed or not eff_evidence
            ):
                raise BadRequestDomainError(
                    "Promover para PREVIOUS_NAME exige confirmação explícita e evidência."
                )
            entity.name_type = clean_type
        if verification_status is not None:
            entity.verification_status = _validate_curation_verification(
                verification_status
            )
        if evidence is not None:
            entity.source_reference = evidence.strip() or None

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.NAME.value,
                entity_id=entity.id,
                identity_id=entity.identity_id,
                action=CurationAction.UPDATE.value,
                previous_state=prev,
                new_state={
                    "name": entity.name,
                    "name_type": entity.name_type,
                    "verification_status": entity.verification_status,
                    "source_reference": entity.source_reference,
                },
                evidence=(evidence or "").strip() or entity.source_reference,
            )
            self._commit_and_invalidate()
            return entity
        except Exception:
            self.__session.rollback()
            raise

    def deactivate_name(self, name_id: str, *, reason: str) -> BusinessNameEntity:
        self._require_tables()
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError("Informe o motivo da desativação.")
        entity = self.__repo.get_name(name_id)
        if entity is None:
            raise NotFoundDomainError(f"Nome empresarial não encontrado: {name_id}")
        if _is_official_record(entity.source, entity.verification_status):
            raise BadRequestDomainError(
                "Nomes provenientes de fontes oficiais da ANVISA não podem ser desativados manualmente."
            )
        if not entity.is_active:
            raise BadRequestDomainError("Este nome já está desativado.")

        prev = {"name": entity.name, "is_active": entity.is_active}
        entity.is_active = False
        entity.deactivated_at = _now_utc()
        entity.deactivation_reason = clean_reason

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.NAME.value,
                entity_id=entity.id,
                identity_id=entity.identity_id,
                action=CurationAction.DEACTIVATE.value,
                previous_state=prev,
                new_state={"name": entity.name, "is_active": False},
                reason=clean_reason,
            )
            self._commit_and_invalidate()
            return entity
        except Exception:
            self.__session.rollback()
            raise

    def add_alias(
        self,
        identity_id: str,
        *,
        alias: str,
        alias_kind: str = AliasKind.ABBREVIATION.value,
        evidence: Optional[str] = None,
        source_reference: Optional[str] = None,
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
        context_conference_id: Optional[str] = None,
        context_item_id: Optional[str] = None,
        action: str = CurationAction.CREATE.value,
    ) -> dict:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if not identity.is_active:
            raise BadRequestDomainError(
                "Não é possível adicionar alias a uma identidade desativada."
            )

        clean_alias = (alias or "").strip()
        if not clean_alias:
            raise BadRequestDomainError("Alias comercial não pode ser vazio.")
        norm = normalize_commercial_text(clean_alias)
        if not norm:
            raise BadRequestDomainError(
                "Alias deve conter ao menos um caractere alfanumérico."
            )
        ver_status = _validate_curation_verification(verification_status)
        clean_evidence = (evidence or "").strip() or None
        clean_ref = (source_reference or "").strip() or clean_evidence

        existing_all = self.__repo.list_aliases_for_identity(
            identity.id, active_only=False
        )
        for item in existing_all:
            if item.is_active and item.alias_normalized == norm:
                raise BadRequestDomainError(
                    f"Esta empresa já possui o alias ativo '{item.alias}'."
                )

        shared = self.__repo.list_active_identities_for_alias_norm(
            norm, exclude_identity_id=identity.id
        )

        try:
            reactivated: Optional[BusinessAliasEntity] = None
            for item in existing_all:
                if not item.is_active and item.alias == clean_alias:
                    reactivated = item
                    break

            if reactivated is not None:
                reactivated.is_active = True
                reactivated.deactivated_at = None
                reactivated.deactivation_reason = None
                reactivated.alias_kind = alias_kind
                reactivated.source = KnowledgeSource.OPERATOR_CURATION.value
                reactivated.verification_status = ver_status
                reactivated.evidence = clean_evidence
                reactivated.source_reference = clean_ref
                entity = reactivated
                event_action = CurationAction.REACTIVATE.value
            else:
                entity, _ = self.__repo.ensure_alias(
                    identity_id=identity.id,
                    alias=clean_alias,
                    alias_kind=alias_kind,
                    source=KnowledgeSource.OPERATOR_CURATION.value,
                    verification_status=ver_status,
                    source_reference=clean_ref,
                )
                entity.evidence = clean_evidence
                event_action = action

            self.__session.flush()
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.ALIAS.value,
                entity_id=entity.id,
                identity_id=identity.id,
                action=event_action,
                new_state={
                    "alias": entity.alias,
                    "alias_kind": entity.alias_kind,
                    "verification_status": entity.verification_status,
                },
                evidence=clean_evidence or clean_ref,
                context_conference_id=context_conference_id,
                context_item_id=context_item_id,
            )
            self._commit_and_invalidate()
            return {
                "alias": entity,
                "is_shared": len(shared) > 0,
                "shared_identities": [_serialize_identity_brief(s) for s in shared],
            }
        except Exception:
            self.__session.rollback()
            raise

    def update_alias(
        self,
        alias_id: str,
        *,
        alias: Optional[str] = None,
        alias_kind: Optional[str] = None,
        verification_status: Optional[str] = None,
        evidence: Optional[str] = None,
        source_reference: Optional[str] = None,
    ) -> dict:
        self._require_tables()
        entity = self.__repo.get_alias(alias_id)
        if entity is None:
            raise NotFoundDomainError(f"Alias comercial não encontrado: {alias_id}")
        if _is_official_record(entity.source, entity.verification_status):
            raise BadRequestDomainError(
                "Registros oficiais não podem ser alterados manualmente."
            )

        prev = {
            "alias": entity.alias,
            "alias_kind": entity.alias_kind,
            "verification_status": entity.verification_status,
            "evidence": entity.evidence,
        }
        if alias is not None:
            clean = alias.strip()
            if not clean:
                raise BadRequestDomainError("Alias não pode ser vazio.")
            norm = normalize_commercial_text(clean)
            if not norm:
                raise BadRequestDomainError(
                    "Alias deve conter ao menos um caractere alfanumérico."
                )
            for other in self.__repo.list_aliases_for_identity(
                entity.identity_id, active_only=True
            ):
                if other.id != entity.id and other.alias_normalized == norm:
                    raise BadRequestDomainError(
                        f"Esta empresa já possui outro alias ativo equivalente: '{other.alias}'."
                    )
            entity.alias = clean
            entity.alias_normalized = norm
            entity.alias_compact = compact_commercial_text(clean)

        if alias_kind is not None:
            entity.alias_kind = alias_kind.strip()
        if verification_status is not None:
            entity.verification_status = _validate_curation_verification(
                verification_status
            )
        if evidence is not None:
            entity.evidence = evidence.strip() or None
        if source_reference is not None:
            entity.source_reference = source_reference.strip() or None

        shared = self.__repo.list_active_identities_for_alias_norm(
            entity.alias_normalized, exclude_identity_id=entity.identity_id
        )

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.ALIAS.value,
                entity_id=entity.id,
                identity_id=entity.identity_id,
                action=CurationAction.UPDATE.value,
                previous_state=prev,
                new_state={
                    "alias": entity.alias,
                    "alias_kind": entity.alias_kind,
                    "verification_status": entity.verification_status,
                    "evidence": entity.evidence,
                },
                evidence=entity.evidence or entity.source_reference,
            )
            self._commit_and_invalidate()
            return {
                "alias": entity,
                "is_shared": len(shared) > 0,
                "shared_identities": [_serialize_identity_brief(s) for s in shared],
            }
        except Exception:
            self.__session.rollback()
            raise

    def deactivate_alias(self, alias_id: str, *, reason: str) -> BusinessAliasEntity:
        self._require_tables()
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError("Informe o motivo da desativação.")
        entity = self.__repo.get_alias(alias_id)
        if entity is None:
            raise NotFoundDomainError(f"Alias comercial não encontrado: {alias_id}")
        if _is_official_record(entity.source, entity.verification_status):
            raise BadRequestDomainError(
                "Registros oficiais não podem ser desativados manualmente."
            )
        if not entity.is_active:
            raise BadRequestDomainError("Este alias já está desativado.")

        prev = {"alias": entity.alias, "is_active": True}
        entity.is_active = False
        entity.deactivated_at = _now_utc()
        entity.deactivation_reason = clean_reason

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.ALIAS.value,
                entity_id=entity.id,
                identity_id=entity.identity_id,
                action=CurationAction.DEACTIVATE.value,
                previous_state=prev,
                new_state={"alias": entity.alias, "is_active": False},
                reason=clean_reason,
            )
            self._commit_and_invalidate()
            return entity
        except Exception:
            self.__session.rollback()
            raise

    def add_brand_association(
        self,
        *,
        brand_name: str,
        identity_id: str,
        evidence_type: str,
        evidence_detail: Optional[str] = None,
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
        context_conference_id: Optional[str] = None,
        context_item_id: Optional[str] = None,
        action: str = CurationAction.CREATE.value,
    ) -> dict:
        self._require_tables()
        identity = self.__repo.get_identity(identity_id)
        if identity is None:
            raise NotFoundDomainError(
                f"Identidade empresarial não encontrada: {identity_id}"
            )
        if not identity.is_active:
            raise BadRequestDomainError(
                "Não é possível vincular marca a uma identidade desativada."
            )

        clean_brand = (brand_name or "").strip()
        if not clean_brand:
            raise BadRequestDomainError("Nome da marca comercial é obrigatório.")
        norm = normalize_commercial_text(clean_brand)
        if not norm:
            raise BadRequestDomainError(
                "Marca comercial deve conter caracteres alfanuméricos."
            )
        clean_ev_type = (evidence_type or "").strip()
        if not clean_ev_type:
            raise BadRequestDomainError("Natureza/tipo de evidência é obrigatório.")
        ver_status = _validate_curation_verification(verification_status)
        clean_detail = (evidence_detail or "").strip() or None

        existing_brands = self.__repo.list_brand_associations_for_identity(
            identity.id, active_only=False
        )
        for brand_ent, assoc_ent in existing_brands:
            if assoc_ent.is_active and brand_ent.brand_name_normalized == norm:
                raise BadRequestDomainError(
                    f"Esta empresa já possui associação ativa com a marca '{brand_ent.brand_name}'."
                )

        shared = self.__repo.list_active_identities_for_brand_norm(
            norm, exclude_identity_id=identity.id
        )

        try:
            brand_ent = self.__session.execute(
                select(CommercialBrandEntity).where(
                    CommercialBrandEntity.brand_name_normalized == norm
                )
            ).scalar_one_or_none()
            if brand_ent is not None and not brand_ent.is_active:
                brand_ent.is_active = True
                brand_ent.deactivated_at = None
                brand_ent.deactivation_reason = None

            reactivated_assoc: Optional[BrandBusinessAssociationEntity] = None
            for b_item, a_item in existing_brands:
                if (
                    not a_item.is_active
                    and b_item.brand_name_normalized == norm
                    and a_item.source == KnowledgeSource.OPERATOR_CURATION.value
                ):
                    reactivated_assoc = a_item
                    brand_ent = b_item
                    break

            if reactivated_assoc is not None and brand_ent is not None:
                reactivated_assoc.is_active = True
                reactivated_assoc.deactivated_at = None
                reactivated_assoc.deactivation_reason = None
                reactivated_assoc.evidence_type = clean_ev_type
                reactivated_assoc.evidence_detail = clean_detail
                reactivated_assoc.verification_status = ver_status
                assoc_ent = reactivated_assoc
                event_action = CurationAction.REACTIVATE.value
            else:
                brand_ent, assoc_ent = self.__repo.ensure_brand_with_association(
                    brand_name=clean_brand,
                    identity_id=identity.id,
                    evidence_type=clean_ev_type,
                    source=KnowledgeSource.OPERATOR_CURATION.value,
                    verification_status=ver_status,
                    evidence_detail=clean_detail,
                )
                event_action = action

            self.__session.flush()
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.BRAND_ASSOCIATION.value,
                entity_id=assoc_ent.id,
                identity_id=identity.id,
                action=event_action,
                new_state={
                    "brand_name": brand_ent.brand_name,
                    "evidence_type": assoc_ent.evidence_type,
                    "verification_status": assoc_ent.verification_status,
                },
                evidence=clean_detail or clean_ev_type,
                context_conference_id=context_conference_id,
                context_item_id=context_item_id,
            )
            self._commit_and_invalidate()
            return {
                "brand": brand_ent,
                "association": assoc_ent,
                "is_shared": len(shared) > 0,
                "shared_identities": [_serialize_identity_brief(s) for s in shared],
            }
        except Exception:
            self.__session.rollback()
            raise

    def update_brand_association(
        self,
        association_id: str,
        *,
        evidence_type: Optional[str] = None,
        evidence_detail: Optional[str] = None,
        verification_status: Optional[str] = None,
    ) -> BrandBusinessAssociationEntity:
        self._require_tables()
        assoc = self.__repo.get_brand_association(association_id)
        if assoc is None:
            raise NotFoundDomainError(
                f"Associação marca-empresa não encontrada: {association_id}"
            )
        if _is_official_record(assoc.source, assoc.verification_status):
            raise BadRequestDomainError(
                "Associações oficiais não podem ser alteradas manualmente."
            )

        prev = {
            "evidence_type": assoc.evidence_type,
            "evidence_detail": assoc.evidence_detail,
            "verification_status": assoc.verification_status,
        }
        if evidence_type is not None:
            clean_ev = evidence_type.strip()
            if not clean_ev:
                raise BadRequestDomainError("Tipo de evidência não pode ser vazio.")
            assoc.evidence_type = clean_ev
        if evidence_detail is not None:
            assoc.evidence_detail = evidence_detail.strip() or None
        if verification_status is not None:
            assoc.verification_status = _validate_curation_verification(
                verification_status
            )

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.BRAND_ASSOCIATION.value,
                entity_id=assoc.id,
                identity_id=assoc.identity_id,
                action=CurationAction.UPDATE.value,
                previous_state=prev,
                new_state={
                    "evidence_type": assoc.evidence_type,
                    "evidence_detail": assoc.evidence_detail,
                    "verification_status": assoc.verification_status,
                },
                evidence=assoc.evidence_detail or assoc.evidence_type,
            )
            self._commit_and_invalidate()
            return assoc
        except Exception:
            self.__session.rollback()
            raise

    def deactivate_brand_association(
        self, association_id: str, *, reason: str
    ) -> BrandBusinessAssociationEntity:
        self._require_tables()
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError("Informe o motivo da desativação.")
        assoc = self.__repo.get_brand_association(association_id)
        if assoc is None:
            raise NotFoundDomainError(
                f"Associação marca-empresa não encontrada: {association_id}"
            )
        if _is_official_record(assoc.source, assoc.verification_status):
            raise BadRequestDomainError(
                "Associações oficiais não podem ser desativadas manualmente."
            )
        if not assoc.is_active:
            raise BadRequestDomainError("Esta associação já está desativada.")

        prev = {"is_active": True}
        assoc.is_active = False
        assoc.deactivated_at = _now_utc()
        assoc.deactivation_reason = clean_reason

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.BRAND_ASSOCIATION.value,
                entity_id=assoc.id,
                identity_id=assoc.identity_id,
                action=CurationAction.DEACTIVATE.value,
                previous_state=prev,
                new_state={"is_active": False},
                reason=clean_reason,
            )
            self._commit_and_invalidate()
            return assoc
        except Exception:
            self.__session.rollback()
            raise

    def create_relationship(
        self,
        *,
        source_identity_id: str,
        target_identity_id: str,
        relationship_type: str,
        evidence: str,
        relationship_type_detail: Optional[str] = None,
        registration_number: Optional[str] = None,
        product_context: Optional[str] = None,
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
        validity_status: str = ValidityStatus.UNKNOWN.value,
        evidence_scope: str = EvidenceScope.UNDETERMINED.value,
        scope_detail: Optional[str] = None,
        temporal_reference: Optional[str] = None,
        is_event: bool = False,
        event_date: Optional[str] = None,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
        end_reason: Optional[str] = None,
    ) -> BusinessRelationshipEntity:
        self._require_tables()
        clean_type = (relationship_type or "").strip()
        if clean_type == RelationshipType.LEGACY_UNTYPED.value:
            raise BadRequestDomainError(
                "LEGACY_UNTYPED é reservado a vínculos importados de dicionário legado."
            )
        if clean_type not in _ALLOWED_MANUAL_RELATIONSHIP_TYPES:
            raise BadRequestDomainError(
                f"Natureza de relacionamento inválida para criação manual: {relationship_type}"
            )
        clean_type_detail = (relationship_type_detail or "").strip() or None
        if clean_type == RelationshipType.OTHER.value and not clean_type_detail:
            raise BadRequestDomainError(
                "Descreva a natureza do relacionamento ao selecionar 'Outra natureza'."
            )
        if source_identity_id == target_identity_id:
            raise BadRequestDomainError(
                "Uma empresa não pode ser relacionada consigo mesma."
            )

        src = self.__repo.get_identity(source_identity_id)
        tgt = self.__repo.get_identity(target_identity_id)
        if src is None or not src.is_active:
            raise NotFoundDomainError(
                f"Identidade de origem ativa não encontrada: {source_identity_id}"
            )
        if tgt is None or not tgt.is_active:
            raise NotFoundDomainError(
                f"Identidade de destino ativa não encontrada: {target_identity_id}"
            )

        clean_evidence = (evidence or "").strip()
        if not clean_evidence:
            raise BadRequestDomainError(
                "Fonte ou justificativa é obrigatória para cadastrar relacionamento comercial."
            )
        ver_status = _validate_curation_verification(verification_status)
        val_status = _validate_validity_status(validity_status)
        ev_scope = _validate_evidence_scope(evidence_scope)
        clean_scope_detail = (scope_detail or "").strip() or None
        clean_end_reason = (end_reason or "").strip() or None
        if val_status == ValidityStatus.ENDED.value and not clean_end_reason:
            raise BadRequestDomainError(
                "Informe o motivo/referência do encerramento quando a vigência for 'Encerrada'."
            )

        clean_reg = (registration_number or "").strip() or None
        clean_prod = (product_context or "").strip() or None
        if clean_type == RelationshipType.HOLDER_MANUFACTURER.value:
            if not clean_reg and not clean_prod and not clean_scope_detail:
                raise BadRequestDomainError(
                    "HOLDER_MANUFACTURER exige número de registro, contexto do produto ou detalhe de abrangência."
                )
            ctx_parts = []
            if clean_reg:
                ctx_parts.append(f"registro={clean_reg}")
            if clean_prod:
                ctx_parts.append(f"produto={clean_prod}")
            if clean_scope_detail and not clean_reg and not clean_prod:
                ctx_parts.append(f"escopo={clean_scope_detail}")
            ctx_parts.append("portfolio_equivalence=false")
            full_evidence = f"{clean_evidence} ({'; '.join(ctx_parts)})"
        else:
            full_evidence = clean_evidence

        clean_event_date = (event_date or "").strip() or None
        for existing in self.__repo.list_relationships_from(
            source_identity_id, active_only=True
        ):
            if (
                existing.target_identity_id == target_identity_id
                and existing.relationship_type == clean_type
                and existing.is_event == bool(is_event)
                and (existing.event_date or None) == clean_event_date
                and (existing.scope_detail or None) == clean_scope_detail
                and (existing.evidence or "").strip() == full_evidence
            ):
                raise BadRequestDomainError(
                    "Já existe registro ativo idêntico deste relacionamento/evento entre as duas empresas."
                )

        try:
            rel = self.__repo.create_manual_relationship(
                source_identity_id=source_identity_id,
                target_identity_id=target_identity_id,
                relationship_type=clean_type,
                relationship_type_detail=clean_type_detail,
                source=KnowledgeSource.OPERATOR_CURATION.value,
                evidence=full_evidence,
                verification_status=ver_status,
                validity_status=val_status,
                evidence_scope=ev_scope,
                scope_detail=clean_scope_detail,
                temporal_reference=temporal_reference,
                is_event=bool(is_event),
                event_date=clean_event_date,
                valid_from=valid_from,
                valid_until=valid_until,
            )
            if val_status == ValidityStatus.ENDED.value:
                rel.ended_at = _now_utc()
                rel.end_reason = clean_end_reason
            self.__session.flush()
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.RELATIONSHIP.value,
                entity_id=rel.id,
                identity_id=source_identity_id,
                action=CurationAction.CREATE.value,
                new_state={
                    "target_identity_id": target_identity_id,
                    "relationship_type": clean_type,
                    "verification_status": ver_status,
                    "validity_status": val_status,
                    "evidence_scope": ev_scope,
                    "is_event": bool(is_event),
                },
                evidence=full_evidence,
            )
            self._commit_and_invalidate()
            return rel
        except Exception:
            self.__session.rollback()
            raise

    def list_pending_relationships(
        self,
        *,
        review_filter: str = "all_reviewable",
        q: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        include_inactive: bool = False,
    ) -> dict:
        self._require_tables()
        rows, total = self.__repo.list_pending_relationships(
            review_filter=review_filter,
            q=q,
            page=page,
            page_size=page_size,
            include_inactive=include_inactive,
        )
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "count": len(rows),
            "items": [self.serialize_relationship(r) for r in rows],
        }

    @staticmethod
    def _merge_evidence(
        existing_evidence: Optional[str], note: Optional[str]
    ) -> Optional[str]:
        clean_note = (note or "").strip()
        if not clean_note:
            return existing_evidence
        if not existing_evidence:
            return clean_note
        parts = [p.strip() for p in existing_evidence.split(" | ") if p.strip()]
        if clean_note in parts:
            return existing_evidence
        parts.append(clean_note)
        return " | ".join(parts)

    def resolve_relationship(
        self,
        relationship_id: str,
        *,
        target_identity_id: Optional[str] = None,
        evidence: Optional[str] = None,
        reclassified_type: Optional[str] = None,
        relationship_type_detail: Optional[str] = None,
        registration_number: Optional[str] = None,
        product_context: Optional[str] = None,
        verification_status: Optional[str] = None,
        validity_status: Optional[str] = None,
        evidence_scope: Optional[str] = None,
        scope_detail: Optional[str] = None,
        temporal_reference: Optional[str] = None,
        is_event: Optional[bool] = None,
        event_date: Optional[str] = None,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
        end_reason: Optional[str] = None,
        apply_to_reciprocal_id: Optional[str] = None,
        reciprocal_relationship_type: Optional[str] = None,
        reciprocal_relationship_type_detail: Optional[str] = None,
    ) -> BusinessRelationshipEntity:
        self._require_tables()
        rel = self.__repo.get_relationship(relationship_id)
        if rel is None:
            raise NotFoundDomainError(
                f"Relacionamento não encontrado: {relationship_id}"
            )
        if _is_official_record(rel.source, rel.verification_status):
            raise BadRequestDomainError(
                "Relacionamentos oficiais da ANVISA não podem ser alterados manualmente."
            )
        if not rel.is_active:
            raise BadRequestDomainError(
                "Relacionamento desativado não pode ser revisado antes de ser reativado."
            )

        effective_target_id = (
            target_identity_id
            if target_identity_id is not None
            else rel.target_identity_id
        )
        if effective_target_id:
            if rel.source_identity_id == effective_target_id:
                raise BadRequestDomainError(
                    "A empresa de destino deve ser diferente da empresa de origem."
                )
            tgt = self.__repo.get_identity(effective_target_id)
            if tgt is None or not tgt.is_active:
                raise NotFoundDomainError(
                    f"Identidade de destino ativa não encontrada: {effective_target_id}"
                )

        clean_evidence = (evidence or "").strip() or None
        if not clean_evidence and not (rel.evidence or "").strip():
            raise BadRequestDomainError(
                "Fonte ou justificativa é obrigatória ao revisar vínculo."
            )

        ver_status = (
            _validate_curation_verification(verification_status)
            if verification_status is not None
            else rel.verification_status
        )
        if (
            effective_target_id is None
            and ver_status == VerificationStatus.MANUAL_VERIFIED.value
            and target_identity_id is not None
        ):
            raise BadRequestDomainError(
                "Identifique a empresa de destino antes de confirmar verificação."
            )

        prev = {
            "target_identity_id": rel.target_identity_id,
            "relationship_type": rel.relationship_type,
            "relationship_type_detail": rel.relationship_type_detail,
            "verification_status": rel.verification_status,
            "validity_status": rel.validity_status,
            "evidence_scope": rel.evidence_scope,
            "scope_detail": rel.scope_detail,
            "temporal_reference": rel.temporal_reference,
            "is_event": rel.is_event,
            "event_date": rel.event_date,
            "valid_from": rel.valid_from,
            "valid_until": rel.valid_until,
            "evidence": rel.evidence,
        }

        target_type = rel.relationship_type
        target_type_detail = rel.relationship_type_detail
        if reclassified_type is not None:
            clean_reclass = reclassified_type.strip()
            allowed_reclass = _ALLOWED_MANUAL_RELATIONSHIP_TYPES | {
                RelationshipType.LEGACY_UNTYPED.value
            }
            if clean_reclass not in allowed_reclass:
                raise BadRequestDomainError(
                    f"Classificação inválida: {reclassified_type}."
                )
            target_type = clean_reclass
            if clean_reclass == RelationshipType.OTHER.value:
                clean_det = (
                    relationship_type_detail or ""
                ).strip() or target_type_detail
                if not clean_det:
                    raise BadRequestDomainError(
                        "Descreva a natureza do relacionamento ao selecionar 'Outra natureza'."
                    )
                target_type_detail = clean_det
            elif relationship_type_detail is not None:
                target_type_detail = relationship_type_detail.strip() or None
            else:
                target_type_detail = None
        elif relationship_type_detail is not None:
            target_type_detail = relationship_type_detail.strip() or None

        val_status = (
            _validate_validity_status(validity_status)
            if validity_status is not None
            else rel.validity_status
        )
        ev_scope = (
            _validate_evidence_scope(evidence_scope)
            if evidence_scope is not None
            else rel.evidence_scope
        )
        clean_scope_detail = (
            scope_detail.strip() or None
            if scope_detail is not None
            else rel.scope_detail
        )
        clean_end_reason = (end_reason or "").strip() or None
        if (
            val_status == ValidityStatus.ENDED.value
            and rel.validity_status != ValidityStatus.ENDED.value
            and not clean_end_reason
            and not clean_evidence
        ):
            raise BadRequestDomainError(
                "Informe o motivo ou justificativa do encerramento histórico."
            )

        clean_reg = (registration_number or "").strip() or None
        clean_prod = (product_context or "").strip() or None
        note = clean_evidence
        if target_type == RelationshipType.HOLDER_MANUFACTURER.value:
            if not clean_reg and not clean_prod and not clean_scope_detail:
                raise BadRequestDomainError(
                    "HOLDER_MANUFACTURER exige número de registro, contexto do produto ou detalhe de abrangência."
                )
            if clean_evidence:
                ctx_parts = []
                if clean_reg:
                    ctx_parts.append(f"registro={clean_reg}")
                if clean_prod:
                    ctx_parts.append(f"produto={clean_prod}")
                if clean_scope_detail and not clean_reg and not clean_prod:
                    ctx_parts.append(f"escopo={clean_scope_detail}")
                ctx_parts.append("portfolio_equivalence=false")
                note = f"{clean_evidence} ({'; '.join(ctx_parts)})"

        rel.target_identity_id = effective_target_id
        rel.relationship_type = target_type
        rel.relationship_type_detail = target_type_detail
        rel.verification_status = ver_status
        rel.validity_status = val_status
        rel.evidence_scope = ev_scope
        rel.scope_detail = clean_scope_detail
        if temporal_reference is not None:
            rel.temporal_reference = temporal_reference.strip() or None
        if is_event is not None:
            rel.is_event = bool(is_event)
        if event_date is not None:
            rel.event_date = event_date.strip() or None
        if valid_from is not None:
            rel.valid_from = valid_from.strip() or None
        if valid_until is not None:
            rel.valid_until = valid_until.strip() or None
        if val_status == ValidityStatus.ENDED.value:
            if rel.ended_at is None:
                rel.ended_at = _now_utc()
            rel.end_reason = clean_end_reason or clean_evidence or rel.end_reason
        elif validity_status is not None and val_status != ValidityStatus.ENDED.value:
            rel.ended_at = None
            rel.end_reason = None

        rel.evidence = self._merge_evidence(rel.evidence, note)

        action_name = (
            CurationAction.END_RELATIONSHIP.value
            if val_status == ValidityStatus.ENDED.value
            and prev["validity_status"] != ValidityStatus.ENDED.value
            else (
                CurationAction.RESOLVE_RELATIONSHIP.value
                if prev["target_identity_id"] is None
                and rel.target_identity_id is not None
                else CurationAction.REVIEW_RELATIONSHIP.value
            )
        )

        rec_entity: Optional[BusinessRelationshipEntity] = None
        rec_prev: Optional[dict] = None
        if apply_to_reciprocal_id:
            if not rel.target_identity_id:
                raise BadRequestDomainError(
                    "Vínculo inverso só pode ser atualizado quando a empresa de destino estiver identificada."
                )
            rec_entity = self.__repo.get_relationship(apply_to_reciprocal_id)
            if rec_entity is None or not rec_entity.is_active:
                raise NotFoundDomainError(
                    f"Vínculo inverso ativo não encontrado: {apply_to_reciprocal_id}"
                )
            if _is_official_record(rec_entity.source, rec_entity.verification_status):
                raise BadRequestDomainError(
                    "Vínculo inverso oficial da ANVISA não pode ser alterado manualmente."
                )
            if (
                rec_entity.source_identity_id != rel.target_identity_id
                or rec_entity.target_identity_id != rel.source_identity_id
            ):
                raise BadRequestDomainError(
                    "O vínculo selecionado não corresponde ao par inverso deste relacionamento."
                )

            rec_prev = {
                "relationship_type": rec_entity.relationship_type,
                "relationship_type_detail": rec_entity.relationship_type_detail,
                "verification_status": rec_entity.verification_status,
                "validity_status": rec_entity.validity_status,
                "evidence_scope": rec_entity.evidence_scope,
            }
            if reciprocal_relationship_type is not None:
                clean_rec_type = reciprocal_relationship_type.strip()
                if clean_rec_type not in (
                    _ALLOWED_MANUAL_RELATIONSHIP_TYPES
                    | {RelationshipType.LEGACY_UNTYPED.value}
                ):
                    raise BadRequestDomainError(
                        f"Classificação inválida para o vínculo inverso: {reciprocal_relationship_type}"
                    )
                rec_entity.relationship_type = clean_rec_type
                if clean_rec_type == RelationshipType.OTHER.value:
                    rec_det = (
                        (reciprocal_relationship_type_detail or "").strip()
                        or target_type_detail
                        or rec_entity.relationship_type_detail
                    )
                    if not rec_det:
                        raise BadRequestDomainError(
                            "Descreva a natureza ao aplicar 'Outra natureza' no vínculo inverso."
                        )
                    rec_entity.relationship_type_detail = rec_det
                elif reciprocal_relationship_type_detail is not None:
                    rec_entity.relationship_type_detail = (
                        reciprocal_relationship_type_detail.strip() or None
                    )
                else:
                    rec_entity.relationship_type_detail = None
            elif target_type in _SYMMETRIC_RELATIONSHIP_TYPES:
                rec_entity.relationship_type = target_type
                rec_entity.relationship_type_detail = target_type_detail

            rec_entity.verification_status = ver_status
            rec_entity.validity_status = val_status
            rec_entity.evidence_scope = ev_scope
            rec_entity.scope_detail = clean_scope_detail
            rec_entity.temporal_reference = rel.temporal_reference
            rec_entity.is_event = rel.is_event
            rec_entity.event_date = rel.event_date
            rec_entity.valid_from = rel.valid_from
            rec_entity.valid_until = rel.valid_until
            rec_entity.ended_at = rel.ended_at
            rec_entity.end_reason = rel.end_reason
            rec_entity.evidence = self._merge_evidence(rec_entity.evidence, note)

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.RELATIONSHIP.value,
                entity_id=rel.id,
                identity_id=rel.source_identity_id,
                action=action_name,
                previous_state=prev,
                new_state={
                    "target_identity_id": rel.target_identity_id,
                    "relationship_type": rel.relationship_type,
                    "relationship_type_detail": rel.relationship_type_detail,
                    "verification_status": rel.verification_status,
                    "validity_status": rel.validity_status,
                    "evidence_scope": rel.evidence_scope,
                    "is_event": rel.is_event,
                    "event_date": rel.event_date,
                },
                evidence=note,
                reason=rel.end_reason,
            )
            if rec_entity is not None:
                self.__repo.record_curation_event(
                    entity_type=CurationEntityType.RELATIONSHIP.value,
                    entity_id=rec_entity.id,
                    identity_id=rec_entity.source_identity_id,
                    action=CurationAction.REVIEW_RELATIONSHIP.value,
                    previous_state=rec_prev,
                    new_state={
                        "target_identity_id": rec_entity.target_identity_id,
                        "relationship_type": rec_entity.relationship_type,
                        "verification_status": rec_entity.verification_status,
                        "validity_status": rec_entity.validity_status,
                        "evidence_scope": rec_entity.evidence_scope,
                    },
                    evidence=note,
                    reason=f"Revisão recíproca confirmada a partir de {rel.id}",
                )
            self._commit_and_invalidate()
            return rel
        except Exception:
            self.__session.rollback()
            raise

    def end_relationship(
        self,
        relationship_id: str,
        *,
        end_reason: str,
        valid_until: Optional[str] = None,
        temporal_reference: Optional[str] = None,
        apply_to_reciprocal_id: Optional[str] = None,
    ) -> BusinessRelationshipEntity:
        clean_reason = (end_reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError(
                "Informe a justificativa ou fonte do encerramento histórico."
            )
        return self.resolve_relationship(
            relationship_id,
            evidence=clean_reason,
            validity_status=ValidityStatus.ENDED.value,
            valid_until=valid_until,
            temporal_reference=temporal_reference,
            end_reason=clean_reason,
            apply_to_reciprocal_id=apply_to_reciprocal_id,
        )

    def update_relationship(
        self,
        relationship_id: str,
        *,
        verification_status: Optional[str] = None,
        evidence: Optional[str] = None,
    ) -> BusinessRelationshipEntity:
        self._require_tables()
        rel = self.__repo.get_relationship(relationship_id)
        if rel is None:
            raise NotFoundDomainError(
                f"Relacionamento não encontrado: {relationship_id}"
            )
        if _is_official_record(rel.source, rel.verification_status):
            raise BadRequestDomainError(
                "Relacionamentos oficiais da ANVISA não podem ser alterados manualmente."
            )

        prev = {
            "verification_status": rel.verification_status,
            "evidence": rel.evidence,
        }
        if verification_status is not None:
            ver_status = _validate_curation_verification(verification_status)
            if (
                rel.target_identity_id is None
                and ver_status == VerificationStatus.MANUAL_VERIFIED.value
            ):
                raise BadRequestDomainError(
                    "Vínculo com alvo não resolvido exige seleção de empresa destino antes de confirmar."
                )
            rel.verification_status = ver_status
        if evidence is not None:
            rel.evidence = evidence.strip() or None

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.RELATIONSHIP.value,
                entity_id=rel.id,
                identity_id=rel.source_identity_id,
                action=CurationAction.UPDATE.value,
                previous_state=prev,
                new_state={
                    "verification_status": rel.verification_status,
                    "evidence": rel.evidence,
                },
                evidence=rel.evidence,
            )
            self._commit_and_invalidate()
            return rel
        except Exception:
            self.__session.rollback()
            raise

    def deactivate_relationship(
        self, relationship_id: str, *, reason: str
    ) -> BusinessRelationshipEntity:
        self._require_tables()
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise BadRequestDomainError("Informe o motivo da desativação.")
        rel = self.__repo.get_relationship(relationship_id)
        if rel is None:
            raise NotFoundDomainError(
                f"Relacionamento não encontrado: {relationship_id}"
            )
        if _is_official_record(rel.source, rel.verification_status):
            raise BadRequestDomainError(
                "Relacionamentos oficiais da ANVISA não podem ser desativados manualmente."
            )
        if not rel.is_active:
            raise BadRequestDomainError("Este relacionamento já está desativado.")

        prev = {"is_active": True}
        rel.is_active = False
        rel.deactivated_at = _now_utc()
        rel.deactivation_reason = clean_reason

        try:
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.RELATIONSHIP.value,
                entity_id=rel.id,
                identity_id=rel.source_identity_id,
                action=CurationAction.DEACTIVATE.value,
                previous_state=prev,
                new_state={"is_active": False},
                reason=clean_reason,
            )
            self._commit_and_invalidate()
            return rel
        except Exception:
            self.__session.rollback()
            raise

    def preview_resolution(
        self,
        *,
        term: Optional[str] = None,
        cnpj: Optional[str] = None,
    ) -> dict:
        self._require_tables()
        clean_term = (term or "").strip() or None
        clean_cnpj = (cnpj or "").strip() or None
        if not clean_term and not clean_cnpj:
            return {
                "query_term": None,
                "query_cnpj": None,
                "resolved": False,
                "is_ambiguous": False,
                "ambiguity_reason": None,
                "candidates": [],
                "shared_alias_identities": [],
                "shared_brand_identities": [],
            }

        res = self.__resolver.resolve(
            brand_or_lab=clean_term,
            business_identifier=clean_cnpj,
        )
        norm = normalize_commercial_text(clean_term) if clean_term else ""
        shared_alias = (
            [
                _serialize_identity_brief(i)
                for i in self.__repo.list_active_identities_for_alias_norm(norm)
            ]
            if norm
            else []
        )
        shared_brand = (
            [
                _serialize_identity_brief(i)
                for i in self.__repo.list_active_identities_for_brand_norm(norm)
            ]
            if norm
            else []
        )
        return {
            "query_term": clean_term,
            "query_cnpj": clean_cnpj,
            "resolved": res.resolved,
            "is_ambiguous": res.is_ambiguous,
            "ambiguity_reason": res.ambiguity_reason,
            "candidates": [
                {
                    "identity_id": c.identity_id,
                    "cnpj": c.cnpj,
                    "reference_name": c.reference_name,
                    "country": c.country,
                    "status": c.status,
                    "match_type": c.match_type,
                    "matched_value": c.matched_value,
                    "evidence_source": c.evidence_source,
                    "verification_status": c.verification_status,
                    "brand_name": c.brand_name,
                    "brand_evidence": c.brand_evidence,
                }
                for c in res.candidates
            ],
            "shared_alias_identities": shared_alias,
            "shared_brand_identities": shared_brand,
        }

    def create_contextual_association(
        self,
        *,
        conference_id: str,
        item_id: str,
        association_kind: str,
        term: str,
        identity_id: Optional[str] = None,
        new_identity: Optional[dict] = None,
        alias_kind: str = AliasKind.QUOTATION_NAME.value,
        evidence_type: str = "CONFERENCE_CURATION",
        evidence: str = "",
        verification_status: str = VerificationStatus.MANUAL_VERIFIED.value,
    ) -> dict:
        self._require_tables()
        item = self.__session.execute(
            select(ConferenceItemEntity).where(
                ConferenceItemEntity.id == item_id,
                ConferenceItemEntity.conference_id == conference_id,
            )
        ).scalar_one_or_none()
        if item is None:
            raise NotFoundDomainError(f"Item de conferência não encontrado: {item_id}")
        if item.brand_divergence_status == "UNRESOLVED":
            raise BadRequestDomainError(
                "Cadastro contextual bloqueado: este item possui divergência de marca não resolvida (UNRESOLVED). Resolva a divergência comercial antes de registrar novas associações."
            )

        clean_kind = (association_kind or "").strip().upper()
        if clean_kind not in {"ALIAS", "BRAND"}:
            raise BadRequestDomainError("association_kind deve ser 'ALIAS' ou 'BRAND'.")
        clean_term = (term or "").strip()
        if not clean_term or not normalize_commercial_text(clean_term):
            raise BadRequestDomainError(
                "Informe um termo válido (com caracteres alfanuméricos) para o cadastro contextual."
            )
        clean_evidence = (evidence or "").strip()
        if not clean_evidence:
            raise BadRequestDomainError(
                "Informe a evidência ou referência para confirmar o cadastro contextual."
            )

        target_identity_id = identity_id
        created_identity: Optional[BusinessIdentityEntity] = None
        if not target_identity_id:
            if (
                not new_identity
                or not (new_identity.get("reference_name") or "").strip()
            ):
                raise BadRequestDomainError(
                    "Selecione uma empresa existente ou informe os dados para cadastrar nova identidade."
                )
            created_identity = self.create_identity(
                reference_name=new_identity["reference_name"],
                cnpj=new_identity.get("cnpj"),
                country=new_identity.get("country"),
                verification_status=verification_status,
                evidence=clean_evidence,
                context_conference_id=conference_id,
                context_item_id=item_id,
                action=CurationAction.CONTEXTUAL_CREATE.value,
            )
            target_identity_id = created_identity.id

        if clean_kind == "ALIAS":
            res = self.add_alias(
                target_identity_id,
                alias=clean_term,
                alias_kind=alias_kind,
                evidence=clean_evidence,
                source_reference=f"conference:{conference_id}/item:{item.item_number}",
                verification_status=verification_status,
                context_conference_id=conference_id,
                context_item_id=item_id,
                action=CurationAction.CONTEXTUAL_CREATE.value,
            )
            identity_ent = self.__repo.get_identity(target_identity_id)
            return {
                "association_kind": "ALIAS",
                "identity": _serialize_identity_brief(identity_ent),
                "created_identity": created_identity is not None,
                "record_id": res["alias"].id,
                "term": res["alias"].alias,
                "is_shared": res["is_shared"],
                "shared_identities": res["shared_identities"],
            }

        res = self.add_brand_association(
            brand_name=clean_term,
            identity_id=target_identity_id,
            evidence_type=evidence_type,
            evidence_detail=f"{clean_evidence} (conference:{conference_id}/item:{item.item_number})",
            verification_status=verification_status,
            context_conference_id=conference_id,
            context_item_id=item_id,
            action=CurationAction.CONTEXTUAL_CREATE.value,
        )
        identity_ent = self.__repo.get_identity(target_identity_id)
        return {
            "association_kind": "BRAND",
            "identity": _serialize_identity_brief(identity_ent),
            "created_identity": created_identity is not None,
            "record_id": res["association"].id,
            "term": res["brand"].brand_name,
            "is_shared": res["is_shared"],
            "shared_identities": res["shared_identities"],
        }

    def get_link_context(
        self,
        *,
        term: str,
        holder_cnpj: Optional[str] = None,
        holder_name: Optional[str] = None,
    ) -> dict:
        clean_term = (term or "").strip()
        if not has_commercial_knowledge_tables(self.__session):
            return {
                "tables_available": False,
                "term": clean_term,
                "holder_cnpj": holder_cnpj,
                "holder_name": holder_name,
                "matched": False,
                "match_classification": "NO_LINK",
                "term_is_ambiguous": False,
                "term_identity_count": 0,
                "term_resolved_identities": [],
                "identity": None,
                "links": [],
                "consolidated_relationships": [],
                "relationships": [],
            }

        term_resolution = (
            self.__resolver.resolve(brand_or_lab=clean_term) if clean_term else None
        )
        seen_term_ids: set[str] = set()
        term_identities: list[BusinessIdentityEntity] = []
        if term_resolution:
            for cand in term_resolution.candidates:
                if cand.identity_id in seen_term_ids:
                    continue
                cand_id_ent = self.__repo.get_identity(cand.identity_id)
                if cand_id_ent is not None and cand_id_ent.is_active:
                    seen_term_ids.add(cand_id_ent.id)
                    term_identities.append(cand_id_ent)
        term_is_ambiguous = bool(
            term_resolution
            and term_resolution.is_ambiguous
            and len(term_identities) > 1
        )

        cnpj_digits = validate_cnpj(holder_cnpj) if holder_cnpj else None
        identity: Optional[BusinessIdentityEntity] = None
        if cnpj_digits:
            identity = self.__repo.get_by_cnpj(cnpj_digits)
        if identity is None and holder_name:
            norm_holder = normalize_commercial_text(holder_name)
            if norm_holder:
                matches = [
                    m
                    for m in self.__repo.find_identities_by_reference_name_norm(
                        norm_holder
                    )
                    if m.is_active
                ]
                if len(matches) == 1:
                    identity = matches[0]

        if identity is None or not identity.is_active:
            return {
                "tables_available": True,
                "term": clean_term,
                "holder_cnpj": cnpj_digits or holder_cnpj,
                "holder_name": holder_name,
                "matched": False,
                "match_classification": (
                    "AMBIGUOUS_IDENTITY" if term_is_ambiguous else "NO_LINK"
                ),
                "term_is_ambiguous": term_is_ambiguous,
                "term_identity_count": len(term_identities),
                "term_resolved_identities": [
                    _serialize_identity_brief(ti) for ti in term_identities
                ],
                "identity": None,
                "links": [],
                "consolidated_relationships": [],
                "relationships": [],
            }

        norm_term = normalize_commercial_text(clean_term)
        comp_term = compact_commercial_text(clean_term)
        links: list[dict] = []

        if norm_term:
            for alias in self.__repo.list_aliases_for_identity(
                identity.id, active_only=True
            ):
                if alias.alias_normalized == norm_term or (
                    len(norm_term) > 3
                    and comp_term
                    and alias.alias_compact == comp_term
                ):
                    shared = self.__repo.list_active_identities_for_alias_norm(
                        alias.alias_normalized
                    )
                    links.append(
                        {
                            "link_kind": "ALIAS",
                            "label": alias.alias,
                            "detail_kind": alias.alias_kind,
                            "source": alias.source,
                            "source_reference": alias.source_reference,
                            "evidence": alias.evidence,
                            "verification_status": (
                                VerificationStatus.AMBIGUOUS.value
                                if len(shared) > 1
                                and alias.verification_status
                                == VerificationStatus.UNVERIFIED.value
                                else alias.verification_status
                            ),
                            "is_shared": len(shared) > 1,
                            "shared_count": len(shared),
                            "created_at": _format_dt(alias.created_at),
                            "updated_at": _format_dt(alias.updated_at),
                        }
                    )

            for brand, assoc in self.__repo.list_brand_associations_for_identity(
                identity.id, active_only=True
            ):
                if brand.brand_name_normalized == norm_term or (
                    len(norm_term) > 3
                    and comp_term
                    and brand.brand_name_compact == comp_term
                ):
                    shared = self.__repo.list_active_identities_for_brand_norm(
                        brand.brand_name_normalized
                    )
                    links.append(
                        {
                            "link_kind": "BRAND",
                            "label": brand.brand_name,
                            "detail_kind": assoc.evidence_type,
                            "source": assoc.source,
                            "source_reference": None,
                            "evidence": assoc.evidence_detail,
                            "verification_status": assoc.verification_status,
                            "is_shared": len(shared) > 1,
                            "shared_count": len(shared),
                            "created_at": _format_dt(assoc.created_at),
                            "updated_at": _format_dt(assoc.updated_at),
                        }
                    )

            for bname in self.__repo.list_names_for_identity(
                identity.id, active_only=True
            ):
                if bname.name_normalized == norm_term or (
                    len(norm_term) > 3 and norm_term in (bname.name_normalized or "")
                ):
                    links.append(
                        {
                            "link_kind": "BUSINESS_NAME",
                            "label": bname.name,
                            "detail_kind": bname.name_type,
                            "source": bname.source,
                            "source_reference": bname.source_reference,
                            "evidence": None,
                            "verification_status": bname.verification_status,
                            "is_shared": False,
                            "shared_count": 1,
                            "created_at": _format_dt(bname.created_at),
                            "updated_at": None,
                        }
                    )

        term_id_set = {ti.id for ti in term_identities if ti.id != identity.id}
        rels_from = self.__repo.list_relationships_from(identity.id, active_only=True)
        rels_to = self.__repo.list_relationships_to(identity.id, active_only=True)
        seen_rel_ids: set[str] = set()
        direct_relevant: list[dict] = []
        for rel in [*rels_from, *rels_to]:
            if rel.id in seen_rel_ids:
                continue
            seen_rel_ids.add(rel.id)
            other_id = (
                rel.target_identity_id
                if rel.source_identity_id == identity.id
                else rel.source_identity_id
            )
            if other_id and other_id in term_id_set:
                direct_relevant.append(self.serialize_relationship(rel))

        # Consolidate reciprocal pairs (A->B and B->A of same type/validity/scope)
        grouped_rels: dict[tuple, dict] = {}
        for rel_d in direct_relevant:
            pair_key = tuple(
                sorted(
                    [
                        rel_d["source_identity_id"],
                        rel_d.get("target_identity_id") or "",
                    ]
                )
            )
            group_key = (
                pair_key,
                rel_d["relationship_type"],
                rel_d.get("relationship_type_detail") or "",
                rel_d["validity_status"],
                rel_d["evidence_scope"],
                rel_d["verification_status"],
            )
            ev_text = (rel_d.get("evidence") or "").strip()
            if group_key not in grouped_rels:
                grouped_rels[group_key] = {
                    "relationship_type": rel_d["relationship_type"],
                    "relationship_type_detail": rel_d.get("relationship_type_detail"),
                    "verification_status": rel_d["verification_status"],
                    "validity_status": rel_d["validity_status"],
                    "evidence_scope": rel_d["evidence_scope"],
                    "scope_detail": rel_d.get("scope_detail"),
                    "temporal_reference": rel_d.get("temporal_reference"),
                    "event_date": rel_d.get("event_date"),
                    "valid_from": rel_d.get("valid_from"),
                    "valid_until": rel_d.get("valid_until"),
                    "source": rel_d["source"],
                    "source_label": rel_d["source"],
                    "source_identity_name": rel_d.get("source_identity_name") or "",
                    "source_identity_cnpj": rel_d.get("source_identity_cnpj"),
                    "target_identity_name": rel_d.get("target_identity_name")
                    or rel_d.get("unresolved_target_name")
                    or "",
                    "target_identity_cnpj": rel_d.get("target_identity_cnpj"),
                    "is_bidirectional": False,
                    "direction_count": 1,
                    "evidences": [ev_text] if ev_text else [],
                    "created_at": rel_d.get("created_at"),
                    "updated_at": rel_d.get("updated_at"),
                    "_seen_dirs": {
                        (
                            rel_d["source_identity_id"],
                            rel_d.get("target_identity_id") or "",
                        )
                    },
                }
            else:
                entry = grouped_rels[group_key]
                dir_key = (
                    rel_d["source_identity_id"],
                    rel_d.get("target_identity_id") or "",
                )
                if dir_key not in entry["_seen_dirs"]:
                    entry["_seen_dirs"].add(dir_key)
                    entry["direction_count"] += 1
                    entry["is_bidirectional"] = True
                if ev_text and ev_text not in entry["evidences"]:
                    entry["evidences"].append(ev_text)

        consolidated: list[dict] = []
        for entry in grouped_rels.values():
            entry.pop("_seen_dirs", None)
            consolidated.append(entry)

        has_confirmed = any(
            l["verification_status"]
            in (
                VerificationStatus.OFFICIAL_MATCH.value,
                VerificationStatus.MANUAL_VERIFIED.value,
            )
            for l in links
        ) or any(
            r["verification_status"]
            in (
                VerificationStatus.OFFICIAL_MATCH.value,
                VerificationStatus.MANUAL_VERIFIED.value,
            )
            for r in consolidated
        )
        if term_is_ambiguous:
            match_classification = "AMBIGUOUS_IDENTITY"
        elif has_confirmed:
            match_classification = "CONFIRMED_LINK"
        elif links or consolidated:
            match_classification = "UNVERIFIED_LINK"
        else:
            match_classification = "TEXT_HYPOTHESIS_ONLY"

        return {
            "tables_available": True,
            "term": clean_term,
            "holder_cnpj": identity.cnpj,
            "holder_name": identity.reference_name,
            "matched": bool(links or consolidated),
            "match_classification": match_classification,
            "term_is_ambiguous": term_is_ambiguous,
            "term_identity_count": len(term_identities),
            "term_resolved_identities": [
                _serialize_identity_brief(ti) for ti in term_identities
            ],
            "identity": _serialize_identity_brief(identity),
            "links": links,
            "consolidated_relationships": consolidated,
            "relationships": direct_relevant,
        }
