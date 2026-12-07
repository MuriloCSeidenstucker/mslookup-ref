import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    CurationAction,
    CurationEntityType,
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
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    normalize_commercial_text,
)
from src.services.commercial_search_bridge_service import (
    invalidate_commercial_device_cache,
)

_SYNTHETIC_IDENTITY_NAMES = {
    "MEDTECH GMBH HOMOLOGACAO",
    "DESCARPACK CURADA HOMOLOGACAO LTDA",
}

_SYNTHETIC_EVIDENCE_MARKERS = (
    "Catalogo comercial de exemplo para homologacao",
    "Abreviacao de exemplo para homologacao",
    "Fabricante estrangeiro sem CNPJ de exemplo",
    "Cadastro sintetico de exemplo para homologacao Fase 4C",
)


@dataclass
class TransferApplyReport:
    dry_run: bool
    exported_schema_version: int
    relationships_in_payload: int
    relationships_applied: int
    relationships_already_synced: int
    relationships_skipped_missing_identity: int
    relationships_skipped_ambiguous: int
    relationships_skipped_synthetic: int
    names_applied: int
    names_already_synced: int
    details: list[dict] = field(default_factory=list)


def _is_synthetic_evidence(text_value: Optional[str]) -> bool:
    if not text_value:
        return False
    return any(marker in text_value for marker in _SYNTHETIC_EVIDENCE_MARKERS)


def _dt_str(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.isoformat()


class CommercialCurationTransferService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = CommercialKnowledgeRepository(session)

    def export_reviews(self, *, include_synthetic: bool = False) -> dict:
        events = list(
            self.__session.execute(
                select(CommercialCurationEventEntity).order_by(
                    CommercialCurationEventEntity.created_at.asc()
                )
            )
            .scalars()
            .all()
        )
        events_by_entity: dict[str, list[CommercialCurationEventEntity]] = {}
        for ev in events:
            events_by_entity.setdefault(ev.entity_id, []).append(ev)

        curated_rel_ids = {
            ev.entity_id
            for ev in events
            if ev.entity_type == CurationEntityType.RELATIONSHIP.value
        }
        curated_name_ids = {
            ev.entity_id
            for ev in events
            if ev.entity_type == CurationEntityType.NAME.value
        }

        rel_rows = list(
            self.__session.execute(select(BusinessRelationshipEntity)).scalars().all()
        )
        exported_relationships = []
        skipped_synthetic_count = 0

        for rel in rel_rows:
            is_modified = (
                rel.id in curated_rel_ids
                or rel.source == KnowledgeSource.OPERATOR_CURATION.value
                or not rel.is_active
                or rel.validity_status != ValidityStatus.UNKNOWN.value
                or (
                    rel.source == KnowledgeSource.LEGACY_DICTIONARY.value
                    and (
                        rel.verification_status != VerificationStatus.UNVERIFIED.value
                        or rel.relationship_type
                        != RelationshipType.LEGACY_UNTYPED.value
                    )
                )
            )
            if not is_modified:
                continue

            src = self.__repo.get_identity(rel.source_identity_id)
            tgt = (
                self.__repo.get_identity(rel.target_identity_id)
                if rel.target_identity_id
                else None
            )
            if src is None:
                continue

            is_synth = (
                src.reference_name in _SYNTHETIC_IDENTITY_NAMES
                or (tgt is not None and tgt.reference_name in _SYNTHETIC_IDENTITY_NAMES)
                or _is_synthetic_evidence(rel.evidence)
            )
            if is_synth and not include_synthetic:
                skipped_synthetic_count += 1
                continue

            rel_events = events_by_entity.get(rel.id, [])
            exported_relationships.append(
                {
                    "category": (
                        "synthetic_test_seed" if is_synth else "real_operator_review"
                    ),
                    "source_cnpj": src.cnpj,
                    "source_reference_name": src.reference_name,
                    "source_country": src.country,
                    "target_cnpj": tgt.cnpj if tgt else None,
                    "target_reference_name": tgt.reference_name if tgt else None,
                    "target_country": tgt.country if tgt else None,
                    "unresolved_target_name": rel.unresolved_target_name,
                    "origin_source": rel.source,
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
                    "is_active": rel.is_active,
                    "deactivation_reason": rel.deactivation_reason,
                    "deactivated_at": _dt_str(rel.deactivated_at),
                    "end_reason": rel.end_reason,
                    "ended_at": _dt_str(rel.ended_at),
                    "curation_events_count": len(rel_events),
                    "last_curated_at": (
                        _dt_str(rel_events[-1].created_at) if rel_events else None
                    ),
                }
            )

        exported_names = []
        for n_id in sorted(curated_name_ids):
            name_ent = self.__repo.get_name(n_id)
            if name_ent is None:
                continue
            ident = self.__repo.get_identity(name_ent.identity_id)
            if ident is None:
                continue
            is_synth = ident.reference_name in _SYNTHETIC_IDENTITY_NAMES
            if is_synth and not include_synthetic:
                skipped_synthetic_count += 1
                continue
            exported_names.append(
                {
                    "category": (
                        "synthetic_test_seed" if is_synth else "real_operator_review"
                    ),
                    "identity_cnpj": ident.cnpj,
                    "identity_reference_name": ident.reference_name,
                    "name": name_ent.name,
                    "name_type": name_ent.name_type,
                    "origin_source": name_ent.source,
                    "verification_status": name_ent.verification_status,
                    "source_reference": name_ent.source_reference,
                    "is_active": name_ent.is_active,
                    "deactivation_reason": name_ent.deactivation_reason,
                }
            )

        exported_aliases = []
        for alias_ent in self.__session.execute(select(BusinessAliasEntity)).scalars():
            is_modified = (
                alias_ent.source == KnowledgeSource.OPERATOR_CURATION.value
                or not alias_ent.is_active
                or alias_ent.verification_status != VerificationStatus.UNVERIFIED.value
            )
            if not is_modified:
                continue
            ident = self.__repo.get_identity(alias_ent.identity_id)
            if ident is None:
                continue
            is_synth = (
                ident.reference_name in _SYNTHETIC_IDENTITY_NAMES
                or _is_synthetic_evidence(alias_ent.evidence)
                or _is_synthetic_evidence(alias_ent.source_reference)
            )
            if is_synth and not include_synthetic:
                skipped_synthetic_count += 1
                continue
            exported_aliases.append(
                {
                    "category": (
                        "synthetic_test_seed" if is_synth else "real_operator_review"
                    ),
                    "identity_cnpj": ident.cnpj,
                    "identity_reference_name": ident.reference_name,
                    "alias": alias_ent.alias,
                    "alias_kind": alias_ent.alias_kind,
                    "origin_source": alias_ent.source,
                    "verification_status": alias_ent.verification_status,
                    "evidence": alias_ent.evidence,
                    "source_reference": alias_ent.source_reference,
                    "is_active": alias_ent.is_active,
                    "deactivation_reason": alias_ent.deactivation_reason,
                }
            )

        exported_brands = []
        for assoc in (
            self.__session.execute(select(BrandBusinessAssociationEntity))
            .scalars()
            .all()
        ):
            brand = self.__session.get(CommercialBrandEntity, assoc.brand_id)
            ident = self.__repo.get_identity(assoc.identity_id)
            if brand is None or ident is None:
                continue
            is_synth = (
                ident.reference_name in _SYNTHETIC_IDENTITY_NAMES
                or _is_synthetic_evidence(assoc.evidence_detail)
            )
            if is_synth and not include_synthetic:
                skipped_synthetic_count += 1
                continue
            exported_brands.append(
                {
                    "category": (
                        "synthetic_test_seed" if is_synth else "real_operator_review"
                    ),
                    "identity_cnpj": ident.cnpj,
                    "identity_reference_name": ident.reference_name,
                    "brand_name": brand.brand_name,
                    "evidence_type": assoc.evidence_type,
                    "evidence_detail": assoc.evidence_detail,
                    "verification_status": assoc.verification_status,
                    "is_active": assoc.is_active,
                }
            )

        return {
            "schema_version": 1,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "include_synthetic": include_synthetic,
            "skipped_synthetic_count": skipped_synthetic_count,
            "summary": {
                "relationships": len(exported_relationships),
                "names": len(exported_names),
                "aliases": len(exported_aliases),
                "brand_associations": len(exported_brands),
            },
            "relationships": exported_relationships,
            "names": exported_names,
            "aliases": exported_aliases,
            "brand_associations": exported_brands,
        }

    def _resolve_identity_stable(
        self,
        *,
        cnpj: Optional[str],
        reference_name: Optional[str],
        country: Optional[str] = None,
    ) -> tuple[Optional[BusinessIdentityEntity], str]:
        if cnpj:
            found = self.__repo.get_by_cnpj(cnpj)
            if found is not None and found.is_active:
                return found, "matched_by_cnpj"
            return None, "missing_cnpj"

        if not reference_name:
            return None, "missing_name"
        norm_name = normalize_commercial_text(reference_name)
        norm_country = normalize_commercial_text(country)
        cands = [
            c
            for c in self.__repo.find_identities_by_reference_name_norm(norm_name)
            if c.is_active
            and (
                not norm_country
                or not c.country
                or normalize_commercial_text(c.country) == norm_country
            )
        ]
        if len(cands) == 1:
            return cands[0], "matched_by_name"
        if len(cands) > 1:
            return None, "ambiguous_name"
        return None, "missing_name"

    def apply_export(
        self,
        payload: dict,
        *,
        dry_run: bool = True,
        include_synthetic: bool = False,
    ) -> TransferApplyReport:
        if dry_run:
            sp = self.__session.begin_nested()
            try:
                return self._execute_apply(
                    payload, dry_run=True, include_synthetic=include_synthetic
                )
            finally:
                sp.rollback()

        try:
            report = self._execute_apply(
                payload, dry_run=False, include_synthetic=include_synthetic
            )
            self.__session.commit()
            invalidate_commercial_device_cache(self.__session.get_bind())
            return report
        except Exception:
            self.__session.rollback()
            raise

    def _execute_apply(
        self,
        payload: dict,
        *,
        dry_run: bool,
        include_synthetic: bool,
    ) -> TransferApplyReport:
        rels = payload.get("relationships") or []
        names = payload.get("names") or []

        report = TransferApplyReport(
            dry_run=dry_run,
            exported_schema_version=int(payload.get("schema_version") or 1),
            relationships_in_payload=len(rels),
            relationships_applied=0,
            relationships_already_synced=0,
            relationships_skipped_missing_identity=0,
            relationships_skipped_ambiguous=0,
            relationships_skipped_synthetic=0,
            names_applied=0,
            names_already_synced=0,
        )

        for item in rels:
            if item.get("category") == "synthetic_test_seed" and not include_synthetic:
                report.relationships_skipped_synthetic += 1
                continue

            src, src_status = self._resolve_identity_stable(
                cnpj=item.get("source_cnpj"),
                reference_name=item.get("source_reference_name"),
                country=item.get("source_country"),
            )
            if src is None:
                if src_status == "ambiguous_name":
                    report.relationships_skipped_ambiguous += 1
                else:
                    report.relationships_skipped_missing_identity += 1
                report.details.append(
                    {
                        "source": item.get("source_reference_name"),
                        "target": item.get("target_reference_name")
                        or item.get("unresolved_target_name"),
                        "status": f"skipped_source_{src_status}",
                    }
                )
                continue

            tgt: Optional[BusinessIdentityEntity] = None
            if item.get("target_cnpj") or item.get("target_reference_name"):
                tgt, tgt_status = self._resolve_identity_stable(
                    cnpj=item.get("target_cnpj"),
                    reference_name=item.get("target_reference_name"),
                    country=item.get("target_country"),
                )
                if tgt is None:
                    if tgt_status == "ambiguous_name":
                        report.relationships_skipped_ambiguous += 1
                    else:
                        report.relationships_skipped_missing_identity += 1
                    report.details.append(
                        {
                            "source": src.reference_name,
                            "target": item.get("target_reference_name"),
                            "status": f"skipped_target_{tgt_status}",
                        }
                    )
                    continue

            existing_rels = self.__repo.list_relationships_from(
                src.id, active_only=False
            )
            matched_rel: Optional[BusinessRelationshipEntity] = None
            unres_norm = normalize_commercial_text(item.get("unresolved_target_name"))
            for cand in existing_rels:
                if cand.source != item.get("origin_source"):
                    continue
                if tgt is not None and cand.target_identity_id == tgt.id:
                    matched_rel = cand
                    break
                if (
                    tgt is not None
                    and cand.target_identity_id is None
                    and unres_norm
                    and cand.unresolved_target_name_normalized == unres_norm
                ):
                    matched_rel = cand
                    break
                if (
                    tgt is None
                    and cand.target_identity_id is None
                    and unres_norm
                    and cand.unresolved_target_name_normalized == unres_norm
                ):
                    matched_rel = cand
                    break

            target_active = bool(item.get("is_active", True))
            if matched_rel is not None:
                already_same = (
                    matched_rel.target_identity_id == (tgt.id if tgt else None)
                    and matched_rel.relationship_type == item.get("relationship_type")
                    and matched_rel.verification_status
                    == item.get("verification_status")
                    and matched_rel.validity_status
                    == (item.get("validity_status") or ValidityStatus.UNKNOWN.value)
                    and matched_rel.is_active == target_active
                    and (matched_rel.evidence or "") == (item.get("evidence") or "")
                )
                if already_same:
                    report.relationships_already_synced += 1
                    continue

                prev_state = {
                    "target_identity_id": matched_rel.target_identity_id,
                    "relationship_type": matched_rel.relationship_type,
                    "verification_status": matched_rel.verification_status,
                    "validity_status": matched_rel.validity_status,
                    "is_active": matched_rel.is_active,
                }
                matched_rel.target_identity_id = tgt.id if tgt else None
                matched_rel.relationship_type = (
                    item.get("relationship_type") or matched_rel.relationship_type
                )
                matched_rel.relationship_type_detail = item.get(
                    "relationship_type_detail"
                )
                matched_rel.verification_status = (
                    item.get("verification_status") or matched_rel.verification_status
                )
                matched_rel.validity_status = (
                    item.get("validity_status") or ValidityStatus.UNKNOWN.value
                )
                matched_rel.evidence_scope = (
                    item.get("evidence_scope") or "UNDETERMINED"
                )
                matched_rel.scope_detail = item.get("scope_detail")
                matched_rel.temporal_reference = item.get("temporal_reference")
                matched_rel.is_event = bool(item.get("is_event", False))
                matched_rel.event_date = item.get("event_date")
                matched_rel.valid_from = item.get("valid_from")
                matched_rel.valid_until = item.get("valid_until")
                matched_rel.evidence = item.get("evidence")
                matched_rel.is_active = target_active
                matched_rel.deactivation_reason = item.get("deactivation_reason")
                if not target_active and matched_rel.deactivated_at is None:
                    matched_rel.deactivated_at = datetime.now(timezone.utc)
                matched_rel.end_reason = item.get("end_reason")
                if (
                    matched_rel.validity_status == ValidityStatus.ENDED.value
                    and matched_rel.ended_at is None
                ):
                    matched_rel.ended_at = datetime.now(timezone.utc)

                self.__repo.record_curation_event(
                    entity_type=CurationEntityType.RELATIONSHIP.value,
                    entity_id=matched_rel.id,
                    identity_id=src.id,
                    action=CurationAction.REVIEW_RELATIONSHIP.value,
                    previous_state=prev_state,
                    new_state={
                        "target_identity_id": matched_rel.target_identity_id,
                        "relationship_type": matched_rel.relationship_type,
                        "verification_status": matched_rel.verification_status,
                        "validity_status": matched_rel.validity_status,
                        "is_active": matched_rel.is_active,
                    },
                    evidence=matched_rel.evidence,
                    reason="Reaplicação seletiva de revisão da homologação",
                )
                report.relationships_applied += 1
                report.details.append(
                    {
                        "source": src.reference_name,
                        "target": tgt.reference_name if tgt else None,
                        "status": "updated",
                        "is_active": target_active,
                        "verification_status": matched_rel.verification_status,
                    }
                )
            else:
                new_rel = self.__repo.create_manual_relationship(
                    source_identity_id=src.id,
                    target_identity_id=tgt.id if tgt else None,
                    unresolved_target_name=item.get("unresolved_target_name"),
                    relationship_type=item.get("relationship_type")
                    or RelationshipType.LEGACY_UNTYPED.value,
                    relationship_type_detail=item.get("relationship_type_detail"),
                    source=item.get("origin_source")
                    or KnowledgeSource.OPERATOR_CURATION.value,
                    evidence=item.get("evidence"),
                    verification_status=item.get("verification_status")
                    or VerificationStatus.UNVERIFIED.value,
                    validity_status=item.get("validity_status")
                    or ValidityStatus.UNKNOWN.value,
                    evidence_scope=item.get("evidence_scope") or "UNDETERMINED",
                    scope_detail=item.get("scope_detail"),
                    temporal_reference=item.get("temporal_reference"),
                    is_event=bool(item.get("is_event", False)),
                    event_date=item.get("event_date"),
                    valid_from=item.get("valid_from"),
                    valid_until=item.get("valid_until"),
                )
                new_rel.is_active = target_active
                new_rel.deactivation_reason = item.get("deactivation_reason")
                new_rel.end_reason = item.get("end_reason")
                self.__session.flush()
                self.__repo.record_curation_event(
                    entity_type=CurationEntityType.RELATIONSHIP.value,
                    entity_id=new_rel.id,
                    identity_id=src.id,
                    action=CurationAction.CREATE.value,
                    new_state={
                        "target_identity_id": new_rel.target_identity_id,
                        "relationship_type": new_rel.relationship_type,
                        "verification_status": new_rel.verification_status,
                    },
                    evidence=new_rel.evidence,
                    reason="Reaplicação seletiva de revisão da homologação",
                )
                report.relationships_applied += 1

        for n_item in names:
            if (
                n_item.get("category") == "synthetic_test_seed"
                and not include_synthetic
            ):
                continue
            ident, _ = self._resolve_identity_stable(
                cnpj=n_item.get("identity_cnpj"),
                reference_name=n_item.get("identity_reference_name"),
            )
            if ident is None:
                continue
            existing_names = self.__repo.list_names_for_identity(
                ident.id, active_only=False
            )
            target_name = next(
                (
                    n
                    for n in existing_names
                    if n.name == n_item.get("name")
                    and n.name_type == n_item.get("name_type")
                    and n.source == n_item.get("origin_source")
                ),
                None,
            )
            if target_name is None:
                continue
            if target_name.verification_status == n_item.get(
                "verification_status"
            ) and target_name.is_active == bool(n_item.get("is_active", True)):
                report.names_already_synced += 1
                continue
            target_name.verification_status = (
                n_item.get("verification_status") or target_name.verification_status
            )
            target_name.is_active = bool(n_item.get("is_active", True))
            target_name.deactivation_reason = n_item.get("deactivation_reason")
            self.__repo.record_curation_event(
                entity_type=CurationEntityType.NAME.value,
                entity_id=target_name.id,
                identity_id=ident.id,
                action=CurationAction.UPDATE.value,
                new_state={
                    "name": target_name.name,
                    "verification_status": target_name.verification_status,
                },
                reason="Reaplicação seletiva de revisão da homologação",
            )
            report.names_applied += 1

        return report


def export_to_file(
    session: Session, output_path: Path, *, include_synthetic: bool = False
) -> dict:
    payload = CommercialCurationTransferService(session).export_reviews(
        include_synthetic=include_synthetic
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def report_to_dict(report: TransferApplyReport) -> dict:
    return asdict(report)
