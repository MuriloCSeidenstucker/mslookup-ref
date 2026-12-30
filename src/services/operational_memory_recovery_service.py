from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import NotFoundDomainError
from src.core.models.conferences import DecisionSource, SanitaryDecisionType
from src.core.models.operational_memory import (
    AssociationOrigin,
    OfficialPresenceStatus,
    OperationalCatalogSource,
    SanitaryCategory,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.commercial_search_bridge_service import (
    has_commercial_knowledge_tables,
)
from src.services.operational_memory_service import OperationalMemoryService
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)
from src.utils.device_search_tokens import normalize_digits
from src.utils.operational_product_identifier import identify_product

NUMBERED_DECISION_TYPES = {
    SanitaryDecisionType.NUMBER_PROVIDED,
    SanitaryDecisionType.REGISTERED,
    SanitaryDecisionType.NOTIFIED,
}

NON_REUSABLE_EXEMPT_TYPES = {
    SanitaryDecisionType.EXEMPT,
    SanitaryDecisionType.NOT_APPLICABLE,
    SanitaryDecisionType.OTHER,
}


def _map_decision_source_to_origin(decision_source: Optional[str]) -> str:
    if decision_source == DecisionSource.EXTERNAL_SPREADSHEET:
        return AssociationOrigin.EXTERNAL_SPREADSHEET
    if decision_source == DecisionSource.CANDIDATE_SELECTION:
        return AssociationOrigin.CONFERENCE_SELECTION
    return AssociationOrigin.MANUAL_ENTRY


def _map_decision_type_to_category(decision_type: str) -> str:
    if decision_type == SanitaryDecisionType.REGISTERED:
        return SanitaryCategory.REGISTERED
    if decision_type == SanitaryDecisionType.NOTIFIED:
        return SanitaryCategory.NOTIFIED
    if decision_type == SanitaryDecisionType.NUMBER_PROVIDED:
        return SanitaryCategory.NUMBER_PROVIDED
    return SanitaryCategory.UNKNOWN


class OperationalMemoryRecoveryService:
    def __init__(self, session: Session):
        self.session = session

    def _get_conference_and_items(
        self, conference_id: str
    ) -> tuple[ConferenceEntity, list[ConferenceItemEntity]]:
        conference = self.session.get(ConferenceEntity, conference_id)
        if conference is None:
            raise NotFoundDomainError(f"Conferência '{conference_id}' não encontrada.")
        items = list(
            self.session.scalars(
                select(ConferenceItemEntity)
                .where(ConferenceItemEntity.conference_id == conference_id)
                .order_by(ConferenceItemEntity.row_order.asc())
            ).all()
        )
        return conference, items

    def _latest_decision_event_map(
        self, conference_id: str
    ) -> dict[str, ConferenceDecisionEventEntity]:
        rows = list(
            self.session.scalars(
                select(ConferenceDecisionEventEntity)
                .where(ConferenceDecisionEventEntity.conference_id == conference_id)
                .order_by(
                    ConferenceDecisionEventEntity.item_id.asc(),
                    ConferenceDecisionEventEntity.event_sequence.asc(),
                )
            ).all()
        )
        latest: dict[str, ConferenceDecisionEventEntity] = {}
        for ev in rows:
            latest[ev.item_id] = ev
        return latest

    def preview_conference_recovery(self, conference_id: str) -> dict:
        conference, items = self._get_conference_and_items(conference_id)
        lookup_svc = SanitaryRegistrationLookupService(self.session)
        commercial_available = has_commercial_knowledge_tables(self.session)
        resolver = (
            CommercialIdentityResolverService(self.session)
            if commercial_available
            else None
        )

        by_decision_type: dict[str, int] = {}
        by_decision_source: dict[str, int] = {}
        by_official_presence: dict[str, int] = {
            OfficialPresenceStatus.PRESENT_SINGLE: 0,
            OfficialPresenceStatus.PRESENT_AMBIGUOUS: 0,
            OfficialPresenceStatus.ABSENT: 0,
        }
        by_official_base: dict[str, int] = {
            "medical_devices": 0,
            "drugs": 0,
            "MULTIPLE": 0,
            "ABSENT": 0,
        }
        by_domain: dict[str, int] = {}

        unresolved_brand_divergence_count = 0
        exempt_or_non_numbered_count = 0
        pending_skipped_count = 0
        numbered_items_count = 0
        external_spreadsheet_numbered_count = 0

        exact_product_groups: dict[str, list[dict]] = {}
        desc_brand_groups: dict[tuple[str, str], list[dict]] = {}
        desc_only_groups: dict[str, list[dict]] = {}
        reg_number_groups: dict[str, list[dict]] = {}
        distinct_product_reg_pairs: set[tuple[str, str]] = set()
        clean_product_reg_pairs: set[tuple[str, str]] = set()
        absent_items: list[dict] = []
        ambiguous_items: list[dict] = []
        unresolved_divergence_items: list[dict] = []
        commercial_resolved_count = 0
        commercial_ambiguous_count = 0

        for item in items:
            by_decision_type[item.decision_type] = (
                by_decision_type.get(item.decision_type, 0) + 1
            )
            src_key = item.decision_source or "NONE"
            by_decision_source[src_key] = by_decision_source.get(src_key, 0) + 1

            if item.decision_type == SanitaryDecisionType.PENDING:
                pending_skipped_count += 1
                continue

            if item.decision_type in NON_REUSABLE_EXEMPT_TYPES:
                exempt_or_non_numbered_count += 1
                continue

            if item.decision_type not in NUMBERED_DECISION_TYPES:
                continue

            numbered_items_count += 1
            if item.decision_source == DecisionSource.EXTERNAL_SPREADSHEET:
                external_spreadsheet_numbered_count += 1

            reg_raw = (item.selected_registration_number or "").strip()
            lookup_res = lookup_svc.lookup(reg_raw)
            official_base: Optional[str] = None
            if not lookup_res.found:
                presence = OfficialPresenceStatus.ABSENT
                by_official_presence[OfficialPresenceStatus.ABSENT] += 1
                by_official_base["ABSENT"] += 1
                absent_items.append(
                    {
                        "item_number": item.item_number,
                        "description": item.description,
                        "offered_brand": item.offered_brand,
                        "registration_number": reg_raw,
                        "decision_source": item.decision_source,
                    }
                )
            elif lookup_res.is_ambiguous:
                presence = OfficialPresenceStatus.PRESENT_AMBIGUOUS
                official_base = lookup_res.base_match
                by_official_presence[OfficialPresenceStatus.PRESENT_AMBIGUOUS] += 1
                base_bucket = (
                    lookup_res.base_match
                    if lookup_res.base_match in by_official_base
                    else "MULTIPLE"
                )
                by_official_base[base_bucket] += 1
                ambiguous_items.append(
                    {
                        "item_number": item.item_number,
                        "description": item.description,
                        "offered_brand": item.offered_brand,
                        "registration_number": reg_raw,
                        "candidate_count": len(lookup_res.candidates),
                        "bases": sorted({c.base for c in lookup_res.candidates}),
                    }
                )
            else:
                presence = OfficialPresenceStatus.PRESENT_SINGLE
                official_base = lookup_res.candidates[0].base
                by_official_presence[OfficialPresenceStatus.PRESENT_SINGLE] += 1
                by_official_base[official_base] = (
                    by_official_base.get(official_base, 0) + 1
                )

            comm_id: Optional[str] = None
            if resolver is not None and (item.offered_brand or item.extra_manufacturer):
                comm_res = resolver.resolve(
                    brand_or_lab=item.offered_brand,
                    manufacturer=item.extra_manufacturer,
                )
                if comm_res.resolved and not comm_res.is_ambiguous:
                    comm_id = comm_res.candidates[0].identity_id
                    commercial_resolved_count += 1
                elif comm_res.is_ambiguous:
                    commercial_ambiguous_count += 1

            ident = identify_product(
                description=item.description,
                brand=item.offered_brand,
                official_base=official_base,
                commercial_identity_id=comm_id,
            )
            by_domain[ident.domain] = by_domain.get(ident.domain, 0) + 1

            is_unresolved_div = item.brand_divergence_status == "UNRESOLVED"
            if is_unresolved_div:
                unresolved_brand_divergence_count += 1
                unresolved_divergence_items.append(
                    {
                        "item_number": item.item_number,
                        "description": item.description,
                        "offered_brand": item.offered_brand,
                        "registration_number": reg_raw,
                    }
                )

            record = {
                "item_id": item.id,
                "item_number": item.item_number,
                "description": item.description,
                "normalized_description": ident.normalized_description,
                "offered_brand": item.offered_brand,
                "normalized_brand": ident.normalized_brand,
                "domain": ident.domain,
                "identity_key": ident.identity_key,
                "technical_fingerprint": ident.technical_fingerprint,
                "registration_number": reg_raw,
                "registration_digits": normalize_digits(reg_raw),
                "official_presence": presence,
                "official_base": official_base,
                "decision_source": item.decision_source,
                "brand_divergence_status": item.brand_divergence_status,
            }
            exact_product_groups.setdefault(ident.identity_key, []).append(record)
            desc_brand_groups.setdefault(
                (ident.normalized_description, ident.normalized_brand or ""), []
            ).append(record)
            desc_only_groups.setdefault(ident.normalized_description, []).append(record)
            if reg_raw:
                reg_number_groups.setdefault(reg_raw, []).append(record)
                if not is_unresolved_div:
                    distinct_product_reg_pairs.add((ident.identity_key, reg_raw))

        exact_conflicting_products: list[dict] = []
        repeated_exact_groups = 0
        repeated_extra_occurrences = 0
        conflicting_identity_keys: set[str] = set()

        for ikey, recs in exact_product_groups.items():
            if len(recs) > 1:
                repeated_exact_groups += 1
                repeated_extra_occurrences += len(recs) - 1
            distinct_regs = sorted(
                {r["registration_number"] for r in recs if r["registration_number"]}
            )
            if len(distinct_regs) > 1:
                conflicting_identity_keys.add(ikey)
                exact_conflicting_products.append(
                    {
                        "identity_key": ikey,
                        "normalized_description": recs[0]["normalized_description"],
                        "offered_brand": recs[0]["offered_brand"],
                        "occurrence_count": len(recs),
                        "distinct_registration_numbers": distinct_regs,
                        "item_numbers": [r["item_number"] for r in recs],
                    }
                )

        for ikey, regs in distinct_product_reg_pairs:
            if ikey in conflicting_identity_keys:
                continue
            recs = [
                r
                for r in exact_product_groups[ikey]
                if r["registration_number"] == regs
            ]
            if any(
                r["official_presence"] == OfficialPresenceStatus.PRESENT_SINGLE
                for r in recs
            ):
                clean_product_reg_pairs.add((ikey, regs))

        same_desc_brand_conflicts: list[dict] = []
        for (ndesc, nbrand), recs in desc_brand_groups.items():
            if len(recs) <= 1:
                continue
            distinct_regs = sorted(
                {r["registration_number"] for r in recs if r["registration_number"]}
            )
            distinct_fps = sorted({r["technical_fingerprint"] for r in recs})
            if len(distinct_regs) > 1 or len(distinct_fps) > 1:
                same_desc_brand_conflicts.append(
                    {
                        "normalized_description": ndesc,
                        "normalized_brand": nbrand or None,
                        "occurrence_count": len(recs),
                        "distinct_registration_numbers": distinct_regs,
                        "distinct_technical_fingerprints": distinct_fps,
                        "item_numbers": [r["item_number"] for r in recs],
                    }
                )

        same_desc_diff_brands: list[dict] = []
        for ndesc, recs in desc_only_groups.items():
            brands = sorted({r["normalized_brand"] or "<SEM_MARCA>" for r in recs})
            if len(brands) > 1:
                same_desc_diff_brands.append(
                    {
                        "normalized_description": ndesc,
                        "distinct_brands": brands,
                        "occurrence_count": len(recs),
                        "distinct_registration_numbers": sorted(
                            {r["registration_number"] for r in recs}
                        ),
                    }
                )

        shared_registration_clusters: list[dict] = []
        for reg_num, recs in reg_number_groups.items():
            distinct_descs = sorted({r["normalized_description"] for r in recs})
            if len(distinct_descs) > 1:
                shared_registration_clusters.append(
                    {
                        "registration_number": reg_num,
                        "item_count": len(recs),
                        "distinct_descriptions_count": len(distinct_descs),
                        "sample_descriptions": distinct_descs[:3],
                    }
                )
        shared_registration_clusters.sort(
            key=lambda item: (-item["distinct_descriptions_count"], -item["item_count"])
        )

        return {
            "conference_id": conference.id,
            "conference_name": conference.name,
            "total_items": len(items),
            "by_decision_type": by_decision_type,
            "by_decision_source": by_decision_source,
            "numbered_items_count": numbered_items_count,
            "exempt_or_non_numbered_count": exempt_or_non_numbered_count,
            "pending_skipped_count": pending_skipped_count,
            "external_spreadsheet_numbered_count": external_spreadsheet_numbered_count,
            "unresolved_brand_divergence_count": unresolved_brand_divergence_count,
            "official_presence": by_official_presence,
            "by_official_base": by_official_base,
            "by_domain": by_domain,
            "commercial_resolution": {
                "tables_available": commercial_available,
                "single_identity_resolved_count": commercial_resolved_count,
                "ambiguous_count": commercial_ambiguous_count,
            },
            "products_summary": {
                "unique_exact_products_count": len(exact_product_groups),
                "unique_desc_brand_groups_count": len(desc_brand_groups),
                "unique_normalized_descriptions_count": len(desc_only_groups),
                "repeated_exact_groups_count": repeated_exact_groups,
                "repeated_extra_occurrences_count": repeated_extra_occurrences,
            },
            "associations_summary": {
                "potential_unreviewed_associations_count": len(
                    distinct_product_reg_pairs
                ),
                "clean_single_official_associations_count": len(
                    clean_product_reg_pairs
                ),
                "distinct_registration_numbers_count": len(reg_number_groups),
            },
            "conflicts_and_ambiguities": {
                "exact_product_conflicting_registrations_count": len(
                    exact_conflicting_products
                ),
                "same_desc_brand_variant_or_conflict_count": len(
                    same_desc_brand_conflicts
                ),
                "same_desc_different_brands_count": len(same_desc_diff_brands),
                "shared_registration_clusters_count": len(shared_registration_clusters),
                "official_absent_count": len(absent_items),
                "official_ambiguous_count": len(ambiguous_items),
                "exact_conflicting_products": exact_conflicting_products[:20],
                "same_desc_brand_conflicts": same_desc_brand_conflicts[:20],
                "same_desc_different_brands": same_desc_diff_brands[:20],
                "shared_registration_clusters": shared_registration_clusters[:15],
                "absent_items_sample": absent_items[:15],
                "ambiguous_items_sample": ambiguous_items[:15],
                "unresolved_divergence_items": unresolved_divergence_items[:15],
            },
        }

    def reconcile_conference_decisions(self, conference_id: str) -> dict:
        return self.apply_preview_to_isolated_catalog(conference_id)

    def apply_preview_to_isolated_catalog(self, conference_id: str) -> dict:
        conference, items = self._get_conference_and_items(conference_id)
        latest_events = self._latest_decision_event_map(conference_id)
        lookup_svc = SanitaryRegistrationLookupService(self.session)
        memory_svc = OperationalMemoryService(self.session, auto_commit=False)

        products_created = 0
        observations_created = 0
        observations_reused = 0
        associations_created = 0
        associations_reused = 0
        reconciled_changes = 0
        skipped_pending = 0
        skipped_exempt = 0
        blocked_unresolved_associations = 0

        try:
            for item in items:
                latest_event = latest_events.get(item.id)
                existing_item_assocs = (
                    memory_svc.repo.list_associations_by_conference_item(
                        item.id, include_inactive=False
                    )
                )

                if item.decision_type == SanitaryDecisionType.PENDING:
                    if existing_item_assocs:
                        memory_svc.capture_conference_decision(
                            conference=conference,
                            item=item,
                            decision_event=latest_event,
                            confirm_in_catalog=False,
                            actor="recovery_reconciliation",
                        )
                        reconciled_changes += 1
                    skipped_pending += 1
                    continue

                if item.decision_type in NON_REUSABLE_EXEMPT_TYPES:
                    if existing_item_assocs:
                        memory_svc.capture_conference_decision(
                            conference=conference,
                            item=item,
                            decision_event=latest_event,
                            confirm_in_catalog=False,
                            actor="recovery_reconciliation",
                        )
                        reconciled_changes += 1
                    skipped_exempt += 1
                    continue

                if item.decision_type not in NUMBERED_DECISION_TYPES:
                    continue

                if item.decision_source == DecisionSource.AUTOMATED_HIGH_CONFIDENCE:
                    continue

                reg_raw = (item.selected_registration_number or "").strip()
                lookup_res = lookup_svc.lookup(reg_raw)
                official_base: Optional[str] = None
                if lookup_res.found and not lookup_res.is_ambiguous:
                    official_base = lookup_res.candidates[0].base

                if existing_item_assocs:
                    active_regs = {a.registration_number for a in existing_item_assocs}
                    if item.brand_divergence_status == "UNRESOLVED" or (
                        reg_raw and active_regs != {reg_raw}
                    ):
                        memory_svc.capture_conference_decision(
                            conference=conference,
                            item=item,
                            decision_event=latest_event,
                            confirm_in_catalog=False,
                            actor="recovery_reconciliation",
                        )
                        reconciled_changes += 1
                        observations_reused += 1
                        if item.brand_divergence_status == "UNRESOLVED":
                            blocked_unresolved_associations += 1
                        else:
                            associations_created += 1
                        continue

                obs_key = f"conf_item:{conference.id}:{item.id}"
                online_obs_key = (
                    f"conf_obs:{item.id}:{latest_event.id}"
                    if latest_event is not None
                    else None
                )
                existing_obs = memory_svc.repo.get_observation_by_idempotency_key(
                    obs_key
                )
                if existing_obs is None and online_obs_key:
                    existing_obs = memory_svc.repo.get_observation_by_idempotency_key(
                        online_obs_key
                    )
                if existing_obs is not None:
                    observations_reused += 1
                    prod = memory_svc.repo.get_product_by_id(existing_obs.product_id)
                    obs = existing_obs
                else:
                    prod, obs, created_prod = memory_svc.record_observation(
                        description=item.description,
                        brand=item.offered_brand,
                        manufacturer=item.extra_manufacturer,
                        official_base=official_base,
                        source=(
                            OperationalCatalogSource.EXTERNAL_SPREADSHEET
                            if item.decision_source
                            == DecisionSource.EXTERNAL_SPREADSHEET
                            else OperationalCatalogSource.CONFERENCE_HISTORY
                        ),
                        source_reference=f"conference:{conference.id}:item:{item.item_number}",
                        conference_id=conference.id,
                        conference_name=conference.name,
                        conference_item_id=item.id,
                        item_number=item.item_number,
                        brand_divergence_status=item.brand_divergence_status,
                        source_decision_type=item.decision_type,
                        source_decision_source=item.decision_source,
                        observed_registration_number=reg_raw,
                        notes=item.notes,
                        idempotency_key=obs_key,
                        actor="recovery_preview_experiment",
                    )
                    observations_created += 1
                    if created_prod:
                        products_created += 1

                if item.brand_divergence_status == "UNRESOLVED":
                    blocked_unresolved_associations += 1
                    continue

                if not reg_raw or not normalize_digits(reg_raw):
                    continue

                origin = _map_decision_source_to_origin(item.decision_source)
                cat = _map_decision_type_to_category(item.decision_type)
                already_active = any(
                    a.product_id == prod.id
                    and a.registration_number == reg_raw
                    and a.sanitary_category == cat
                    and a.origin == origin
                    for a in existing_item_assocs
                )
                if already_active:
                    associations_reused += 1
                    continue

                assoc_key = f"conf_assoc:{conference.id}:{item.id}:{reg_raw}"
                _, created_assoc = memory_svc.register_association(
                    product_id=prod.id,
                    registration_number=reg_raw,
                    sanitary_category=cat,
                    origin=origin,
                    conference_id=conference.id,
                    conference_item_id=item.id,
                    decision_event_id=latest_event.id if latest_event else None,
                    source_observation_id=obs.id,
                    brand_divergence_status=item.brand_divergence_status,
                    evidence=(
                        f"Recuperado da conferência {conference.name} "
                        f"(item {item.item_number}, origem {origin})"
                    ),
                    notes="Referência histórica não revisada (requer confirmação explícita).",
                    confirm=False,
                    check_official=True,
                    idempotency_key=assoc_key,
                    actor="recovery_preview_experiment",
                )
                if created_assoc:
                    associations_created += 1
                else:
                    associations_reused += 1

            self.session.commit()
            return {
                "conference_id": conference.id,
                "products_created": products_created,
                "observations_created": observations_created,
                "observations_reused": observations_reused,
                "associations_created": associations_created,
                "associations_reused": associations_reused,
                "reconciled_changes": reconciled_changes,
                "skipped_pending": skipped_pending,
                "skipped_exempt": skipped_exempt,
                "blocked_unresolved_associations": blocked_unresolved_associations,
            }
        except Exception:
            self.session.rollback()
            raise
