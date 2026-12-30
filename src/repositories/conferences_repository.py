import json
from typing import Optional

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.orm import Session

from src.core.models.conferences import (
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceExternalImportEntity,
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.utils.normalizer import normalize_text


class ConferencesRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_conference(
        self,
        conference: ConferenceEntity,
        items: list[ConferenceItemEntity],
    ) -> ConferenceEntity:
        self.session.add(conference)
        self.session.add_all(items)
        self.session.commit()
        return conference

    def list_conferences(self) -> list[ConferenceEntity]:
        return list(
            self.session.execute(
                select(ConferenceEntity).order_by(ConferenceEntity.imported_at.desc())
            )
            .scalars()
            .all()
        )

    def get_conference(self, conference_id: str) -> Optional[ConferenceEntity]:
        return self.session.get(ConferenceEntity, conference_id)

    def delete_conference(self, conference_id: str) -> None:
        item_ids_subq = select(ConferenceItemEntity.id).where(
            ConferenceItemEntity.conference_id == conference_id
        )
        self.session.execute(
            delete(ConferenceExternalImportEntity).where(
                ConferenceExternalImportEntity.conference_id == conference_id
            )
        )
        self.session.execute(
            delete(ConferenceDecisionEventEntity).where(
                ConferenceDecisionEventEntity.conference_id == conference_id
            )
        )
        self.session.execute(
            delete(ConferenceSearchEventEntity).where(
                ConferenceSearchEventEntity.conference_id == conference_id
            )
        )
        self.session.execute(
            delete(ConferenceItemCandidateEntity).where(
                ConferenceItemCandidateEntity.item_id.in_(item_ids_subq)
            )
        )
        self.session.execute(
            delete(ConferenceItemEntity).where(
                ConferenceItemEntity.conference_id == conference_id
            )
        )
        self.session.execute(
            delete(ConferenceEntity).where(ConferenceEntity.id == conference_id)
        )

    def get_item(
        self, conference_id: str, item_id: str
    ) -> Optional[ConferenceItemEntity]:
        return (
            self.session.execute(
                select(ConferenceItemEntity).where(
                    ConferenceItemEntity.conference_id == conference_id,
                    ConferenceItemEntity.id == item_id,
                )
            )
            .scalars()
            .first()
        )

    def get_all_items(self, conference_id: str) -> list[ConferenceItemEntity]:
        return list(
            self.session.execute(
                select(ConferenceItemEntity)
                .where(ConferenceItemEntity.conference_id == conference_id)
                .order_by(ConferenceItemEntity.row_order)
            )
            .scalars()
            .all()
        )

    @staticmethod
    def _build_item_filters(
        conference_id: str,
        *,
        search_status: Optional[str] = None,
        review_status: Optional[str] = None,
        decision_type: Optional[str] = None,
        only_quoted: Optional[bool] = None,
        only_selected_for_search: Optional[bool] = None,
        pending_only: Optional[bool] = None,
        selected_only: Optional[bool] = None,
        no_candidates_only: Optional[bool] = None,
        incomplete_only: Optional[bool] = None,
        item_number: Optional[str] = None,
        query_text: Optional[str] = None,
    ) -> list:
        filters: list = [ConferenceItemEntity.conference_id == conference_id]
        exact_pairs = (
            (ConferenceItemEntity.search_status, search_status),
            (ConferenceItemEntity.review_status, review_status),
            (ConferenceItemEntity.decision_type, decision_type),
        )
        for col, val in exact_pairs:
            if val:
                filters.append(col == val)
        if only_quoted is not None:
            filters.append(ConferenceItemEntity.is_quoted.is_(only_quoted))
        if only_selected_for_search is not None:
            filters.append(
                ConferenceItemEntity.selected_for_search.is_(only_selected_for_search)
            )
        if pending_only:
            filters.append(
                or_(
                    ConferenceItemEntity.decision_type
                    == SanitaryDecisionType.PENDING.value,
                    ConferenceItemEntity.review_status
                    == ItemReviewStatus.PENDING_REVISION.value,
                )
            )
        if selected_only:
            filters.append(
                ConferenceItemEntity.decision_type != SanitaryDecisionType.PENDING.value
            )
        if no_candidates_only:
            filters.append(
                ConferenceItemEntity.search_status == ItemSearchStatus.NOT_FOUND.value
            )
        if incomplete_only:
            filters.append(ConferenceItemEntity.has_incomplete_data.is_(True))
        if item_number is not None and item_number.strip():
            filters.append(ConferenceItemEntity.item_number == item_number.strip())
        if query_text:
            norm = normalize_text(query_text)
            if norm:
                filters.append(
                    or_(
                        func.lower(ConferenceItemEntity.description).like(f"%{norm}%"),
                        func.lower(
                            func.coalesce(ConferenceItemEntity.offered_brand, "")
                        ).like(f"%{norm}%"),
                        ConferenceItemEntity.item_number.like(f"%{norm}%"),
                        func.coalesce(
                            ConferenceItemEntity.selected_registration_number, ""
                        ).like(f"%{norm}%"),
                    )
                )
        return filters

    def list_items(
        self,
        conference_id: str,
        *,
        search_status: Optional[str] = None,
        review_status: Optional[str] = None,
        decision_type: Optional[str] = None,
        only_quoted: Optional[bool] = None,
        only_selected_for_search: Optional[bool] = None,
        pending_only: Optional[bool] = None,
        selected_only: Optional[bool] = None,
        no_candidates_only: Optional[bool] = None,
        incomplete_only: Optional[bool] = None,
        item_number: Optional[str] = None,
        query_text: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[int, list[ConferenceItemEntity]]:
        filters = self._build_item_filters(
            conference_id,
            search_status=search_status,
            review_status=review_status,
            decision_type=decision_type,
            only_quoted=only_quoted,
            only_selected_for_search=only_selected_for_search,
            pending_only=pending_only,
            selected_only=selected_only,
            no_candidates_only=no_candidates_only,
            incomplete_only=incomplete_only,
            item_number=item_number,
            query_text=query_text,
        )
        total = (
            self.session.execute(
                select(
                    func.count(ConferenceItemEntity.id)  # pylint: disable=not-callable
                ).where(*filters)
            ).scalar()
            or 0
        )
        order_clauses = []
        clean_query = (query_text or "").strip()
        if clean_query:
            order_clauses.append(
                case(
                    (ConferenceItemEntity.item_number == clean_query, 0),
                    else_=1,
                )
            )
        order_clauses.append(ConferenceItemEntity.row_order)
        items = list(
            self.session.execute(
                select(ConferenceItemEntity)
                .where(*filters)
                .order_by(*order_clauses)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return total, items

    def get_candidate(
        self, item_id: str, candidate_id: str
    ) -> Optional[ConferenceItemCandidateEntity]:
        return (
            self.session.execute(
                select(ConferenceItemCandidateEntity).where(
                    ConferenceItemCandidateEntity.item_id == item_id,
                    ConferenceItemCandidateEntity.id == candidate_id,
                )
            )
            .scalars()
            .first()
        )

    def list_candidates(
        self, item_id: str, page: int = 1, page_size: int = 20
    ) -> tuple[int, list[ConferenceItemCandidateEntity]]:
        total = (
            self.session.execute(
                select(
                    func.count(  # pylint: disable=not-callable
                        ConferenceItemCandidateEntity.id
                    )
                ).where(ConferenceItemCandidateEntity.item_id == item_id)
            ).scalar()
            or 0
        )
        offset = (page - 1) * page_size
        rows = list(
            self.session.execute(
                select(ConferenceItemCandidateEntity)
                .where(ConferenceItemCandidateEntity.item_id == item_id)
                .order_by(ConferenceItemCandidateEntity.rank_order)
                .offset(offset)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return total, rows

    def replace_item_candidates(
        self,
        item_id: str,
        candidates: list[ConferenceItemCandidateEntity],
    ) -> None:
        self.session.execute(
            delete(ConferenceItemCandidateEntity).where(
                ConferenceItemCandidateEntity.item_id == item_id
            )
        )
        if candidates:
            self.session.add_all(candidates)

    def get_all_item_candidates(
        self, item_id: str
    ) -> list[ConferenceItemCandidateEntity]:
        return list(
            self.session.execute(
                select(ConferenceItemCandidateEntity)
                .where(ConferenceItemCandidateEntity.item_id == item_id)
                .order_by(ConferenceItemCandidateEntity.rank_order)
            )
            .scalars()
            .all()
        )

    def add_search_event(self, event: ConferenceSearchEventEntity) -> None:
        self.session.add(event)

    def get_search_event(
        self, event_id: Optional[str]
    ) -> Optional[ConferenceSearchEventEntity]:
        if not event_id:
            return None
        return self.session.get(ConferenceSearchEventEntity, event_id)

    def list_search_events(self, item_id: str) -> list[ConferenceSearchEventEntity]:
        return list(
            self.session.execute(
                select(ConferenceSearchEventEntity)
                .where(ConferenceSearchEventEntity.item_id == item_id)
                .order_by(ConferenceSearchEventEntity.searched_at.asc())
            )
            .scalars()
            .all()
        )

    def add_decision_event(self, event: ConferenceDecisionEventEntity) -> None:
        self.session.add(event)

    def get_latest_decision_event(
        self, item_id: str
    ) -> Optional[ConferenceDecisionEventEntity]:
        return (
            self.session.execute(
                select(ConferenceDecisionEventEntity)
                .where(ConferenceDecisionEventEntity.item_id == item_id)
                .order_by(ConferenceDecisionEventEntity.event_sequence.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )

    def list_decision_events(self, item_id: str) -> list[ConferenceDecisionEventEntity]:
        return list(
            self.session.execute(
                select(ConferenceDecisionEventEntity)
                .where(ConferenceDecisionEventEntity.item_id == item_id)
                .order_by(ConferenceDecisionEventEntity.event_sequence.asc())
            )
            .scalars()
            .all()
        )

    def add_external_import(self, entity: ConferenceExternalImportEntity) -> None:
        self.session.add(entity)

    def list_external_imports(
        self, conference_id: str
    ) -> list[ConferenceExternalImportEntity]:
        return list(
            self.session.execute(
                select(ConferenceExternalImportEntity)
                .where(ConferenceExternalImportEntity.conference_id == conference_id)
                .order_by(ConferenceExternalImportEntity.imported_at.desc())
            )
            .scalars()
            .all()
        )

    def get_summary_counts(self, conference_id: str) -> dict:
        items = self.get_all_items(conference_id)
        by_search: dict[str, int] = {}
        by_review: dict[str, int] = {}
        by_decision: dict[str, int] = {}
        by_decision_quoted: dict[str, int] = {}
        by_decision_in_scope: dict[str, int] = {}
        quoted_pending = 0
        quoted_decided = 0
        unquoted_items = 0
        in_scope_pending = 0
        in_scope_decided = 0
        out_of_scope_decided = 0
        in_scope_pending_revision = 0
        in_scope_no_candidates = 0
        official_verified = 0
        base_alerts = 0
        selected_awaiting_search = 0
        selected_search_error = 0
        selected_for_search_count = 0

        for item in items:
            by_search[item.search_status] = by_search.get(item.search_status, 0) + 1
            if item.selected_for_search:
                selected_for_search_count += 1
                by_decision_in_scope[item.decision_type] = (
                    by_decision_in_scope.get(item.decision_type, 0) + 1
                )
                if item.decision_type == SanitaryDecisionType.PENDING.value:
                    in_scope_pending += 1
                else:
                    in_scope_decided += 1
                if item.review_status == ItemReviewStatus.PENDING_REVISION.value:
                    in_scope_pending_revision += 1
                if item.search_status in (
                    ItemSearchStatus.NOT_FOUND.value,
                    ItemSearchStatus.SEARCH_ERROR.value,
                ):
                    in_scope_no_candidates += 1
                if item.search_status == ItemSearchStatus.AWAITING_SEARCH.value:
                    selected_awaiting_search += 1
                elif item.search_status == ItemSearchStatus.SEARCH_ERROR.value:
                    selected_search_error += 1
            elif item.decision_type != SanitaryDecisionType.PENDING.value:
                out_of_scope_decided += 1
            by_review[item.review_status] = by_review.get(item.review_status, 0) + 1
            by_decision[item.decision_type] = by_decision.get(item.decision_type, 0) + 1
            if item.is_quoted:
                by_decision_quoted[item.decision_type] = (
                    by_decision_quoted.get(item.decision_type, 0) + 1
                )
                if item.decision_type == SanitaryDecisionType.PENDING.value:
                    quoted_pending += 1
                else:
                    quoted_decided += 1
            else:
                unquoted_items += 1
            if item.official_verified:
                official_verified += 1
            if item.base_change_alert:
                base_alerts += 1

        return {
            "total_items": len(items),
            "quoted_items": quoted_pending + quoted_decided,
            "quoted_decided": quoted_decided,
            "quoted_pending": quoted_pending,
            "unquoted_items": unquoted_items,
            "official_verified": official_verified,
            "base_change_alerts": base_alerts,
            "selected_for_search_count": selected_for_search_count,
            "selected_awaiting_search": selected_awaiting_search,
            "selected_search_error": selected_search_error,
            "in_scope_items": selected_for_search_count,
            "out_of_scope_items": len(items) - selected_for_search_count,
            "in_scope_decided": in_scope_decided,
            "in_scope_pending": in_scope_pending,
            "out_of_scope_decided": out_of_scope_decided,
            "in_scope_pending_revision": in_scope_pending_revision,
            "in_scope_no_candidates": in_scope_no_candidates,
            "by_search_status": by_search,
            "by_review_status": by_review,
            "by_decision_type": by_decision,
            "by_decision_type_quoted": by_decision_quoted,
            "by_decision_type_in_scope": by_decision_in_scope,
        }

    def find_next_pending_item_id(
        self, conference_id: str, after_row_order: int
    ) -> Optional[str]:
        next_after = self.session.execute(
            select(ConferenceItemEntity.id)
            .where(
                ConferenceItemEntity.conference_id == conference_id,
                ConferenceItemEntity.selected_for_search.is_(True),
                ConferenceItemEntity.decision_type
                == SanitaryDecisionType.PENDING.value,
                ConferenceItemEntity.row_order > after_row_order,
            )
            .order_by(ConferenceItemEntity.row_order)
            .limit(1)
        ).scalar()
        if next_after:
            return next_after
        return self.session.execute(
            select(ConferenceItemEntity.id)
            .where(
                ConferenceItemEntity.conference_id == conference_id,
                ConferenceItemEntity.selected_for_search.is_(True),
                ConferenceItemEntity.decision_type
                == SanitaryDecisionType.PENDING.value,
            )
            .order_by(ConferenceItemEntity.row_order)
            .limit(1)
        ).scalar()

    @staticmethod
    def serialize_candidate(candidate: ConferenceItemCandidateEntity) -> dict:
        extra_details = None
        if candidate.extra_details_json:
            try:
                extra_details = json.loads(candidate.extra_details_json)
            except ValueError:
                extra_details = None
        return {
            "id": candidate.id,
            "item_id": candidate.item_id,
            "rank_order": candidate.rank_order,
            "candidate_domain": candidate.candidate_domain,
            "extra_details": extra_details,
            "registration_number": candidate.registration_number,
            "process_number": candidate.process_number,
            "commercial_name": candidate.commercial_name,
            "technical_name": candidate.technical_name,
            "risk_class": candidate.risk_class,
            "holder_cnpj": candidate.holder_cnpj,
            "holder_name": candidate.holder_name,
            "manufacturers": json.loads(candidate.manufacturers_json),
            "models": json.loads(candidate.models_json),
            "publication_date": candidate.publication_date,
            "validity_raw": candidate.validity_raw,
            "validity_date": candidate.validity_date,
            "is_indeterminate_validity": candidate.is_indeterminate_validity,
            "source_updated_at": candidate.source_updated_at,
            "match_evidences": json.loads(candidate.match_evidences_json),
            "official_portal_url": candidate.official_portal_url,
            "official_detail_url": candidate.official_detail_url,
            "official_url_verified": candidate.official_url_verified,
        }
