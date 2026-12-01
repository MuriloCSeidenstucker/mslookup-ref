import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    ConferenceCandidateNotFoundError,
    ConferenceFinalizationError,
    ConferenceItemNotFoundError,
    ConferenceNotFoundError,
    InvalidDecisionError,
)
from src.core.models.conferences import (
    ConferenceStatus,
    DecisionSource,
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.repositories.conferences_repository import ConferencesRepository
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.excel_proposal_service import (
    build_anvisa_export_text,
    export_conference_excel,
    parse_proposal_excel,
)
from src.utils.device_search_tokens import normalize_digits


@dataclass
class DecisionPayload:
    decision_type: str
    candidate_id: Optional[str] = None
    registration_number: Optional[str] = None
    model: Optional[str] = None
    normative_act: Optional[str] = None
    normative_article: Optional[str] = None
    justification: Optional[str] = None
    supporting_link: Optional[str] = None
    notes: Optional[str] = None
    custom_export_text: Optional[str] = None
    official_verified: bool = False


class ConferenceService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = ConferencesRepository(session)
        self.__devices_repo = MedicalDevicesRepository(session)

    def import_proposal(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        name: Optional[str] = None,
    ) -> dict:
        parsed = parse_proposal_excel(file_bytes)
        devices_meta = self.__devices_repo.get_metadata("medical_devices")
        conference_id = str(uuid4())
        clean_name = (name or "").strip() or filename.rsplit(".", maxsplit=1)[0]

        conference = ConferenceEntity(
            id=conference_id,
            name=clean_name,
            source_filename=filename,
            source_system=parsed.source_system,
            status=ConferenceStatus.IMPORTED.value,
            total_items=parsed.total_items,
            quoted_items=parsed.quoted_items,
            incomplete_items=parsed.incomplete_items,
            search_total=0,
            search_processed=0,
            search_running=False,
            last_base_updated_at=(
                devices_meta.source_updated_at if devices_meta else None
            ),
        )

        item_entities: list[ConferenceItemEntity] = []
        for item in parsed.items:
            item_entities.append(
                ConferenceItemEntity(
                    id=str(uuid4()),
                    conference_id=conference_id,
                    row_order=item.row_order,
                    item_number=item.item_number,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    offered_brand=item.offered_brand,
                    unit_price=item.unit_price,
                    extra_manufacturer=item.extra_manufacturer,
                    extra_model=item.extra_model,
                    extra_commercial_code=item.extra_commercial_code,
                    is_quoted=item.is_quoted,
                    has_incomplete_data=item.has_incomplete_data,
                    selected_for_search=item.is_quoted,
                    search_status=ItemSearchStatus.AWAITING_SEARCH.value,
                    candidate_count=0,
                    review_status=ItemReviewStatus.AWAITING_REVIEW.value,
                    decision_type=SanitaryDecisionType.PENDING.value,
                    manual_unverified=False,
                    official_verified=False,
                )
            )

        self.__repo.create_conference(conference, item_entities)
        return self.get_conference(conference_id)

    def list_conferences(self) -> list[dict]:
        conferences = self.__repo.list_conferences()
        return [self.serialize_conference(c) for c in conferences]

    def get_conference(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        summary = self.__repo.get_summary_counts(conference_id)
        data = self.serialize_conference(conference)
        data["summary"] = summary
        return data

    def get_progress(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        summary = self.__repo.get_summary_counts(conference_id)
        return {
            "conference_id": conference.id,
            "status": conference.status,
            "search_running": conference.search_running,
            "search_total": conference.search_total,
            "search_processed": conference.search_processed,
            "search_pending": max(
                0, conference.search_total - conference.search_processed
            ),
            "summary": summary,
        }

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
        query_text: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        self.__require_conference(conference_id)
        total, items = self.__repo.list_items(
            conference_id,
            search_status=search_status,
            review_status=review_status,
            decision_type=decision_type,
            only_quoted=only_quoted,
            only_selected_for_search=only_selected_for_search,
            pending_only=pending_only,
            selected_only=selected_only,
            no_candidates_only=no_candidates_only,
            query_text=query_text,
            page=page,
            page_size=page_size,
        )
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "count": len(items),
            "items": [self.serialize_item(item) for item in items],
        }

    def update_search_selection(
        self,
        conference_id: str,
        *,
        item_ids: list[str],
        selected_for_search: bool,
    ) -> dict:
        self.__require_conference(conference_id)
        updated = 0
        for item_id in item_ids:
            item = self.__repo.get_item(conference_id, item_id)
            if item:
                item.selected_for_search = selected_for_search
                updated += 1
        self.__session.commit()
        return {"updated": updated, "selected_for_search": selected_for_search}

    def get_item(self, conference_id: str, item_id: str) -> dict:
        self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        return self.serialize_item(item)

    def list_item_candidates(
        self,
        conference_id: str,
        item_id: str,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        stored_total, rows = self.__repo.list_candidates(
            item_id, page=page, page_size=page_size
        )
        return {
            "item_id": item.id,
            "total_found": item.candidate_count,
            "stored_candidates": stored_total,
            "page": page,
            "page_size": page_size,
            "count": len(rows),
            "candidates": [self.__repo.serialize_candidate(r) for r in rows],
        }

    @staticmethod
    def _clean_optional_text(value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None

    @staticmethod
    def _apply_decision_metadata(
        item: ConferenceItemEntity,
        dtype: SanitaryDecisionType,
        payload: DecisionPayload,
        now: datetime,
    ) -> None:
        notes = ConferenceService._clean_optional_text(payload.notes)
        if dtype == SanitaryDecisionType.PENDING:
            item.normative_act = None
            item.normative_article = None
            item.justification = None
            item.supporting_link = None
            item.custom_export_text = None
            item.notes = notes
            item.official_verified = False
            item.official_verified_at = None
            item.review_status = ItemReviewStatus.AWAITING_REVIEW.value
            item.decided_at = None
            return

        item.normative_act = ConferenceService._clean_optional_text(
            payload.normative_act
        )
        item.normative_article = ConferenceService._clean_optional_text(
            payload.normative_article
        )
        item.justification = ConferenceService._clean_optional_text(
            payload.justification
        )
        item.supporting_link = ConferenceService._clean_optional_text(
            payload.supporting_link
        )
        item.notes = notes
        item.custom_export_text = ConferenceService._clean_optional_text(
            payload.custom_export_text
        )
        item.official_verified = payload.official_verified
        item.official_verified_at = now if payload.official_verified else None
        item.review_status = (
            ItemReviewStatus.OFFICIAL_VERIFIED.value
            if payload.official_verified
            else ItemReviewStatus.DECISION_RECORDED.value
        )
        item.decided_at = now

    def set_item_decision(
        self,
        conference_id: str,
        item_id: str,
        payload: DecisionPayload,
    ) -> dict:
        conference = self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        try:
            dtype = SanitaryDecisionType(payload.decision_type)
        except ValueError as exc:
            raise InvalidDecisionError(
                f"Tipo de enquadramento inválido: {payload.decision_type}."
            ) from exc

        now = datetime.now(timezone.utc)
        model_val = self._clean_optional_text(payload.model)

        if dtype in (SanitaryDecisionType.REGISTERED, SanitaryDecisionType.NOTIFIED):
            self._apply_registered_or_notified(
                item=item,
                payload=payload,
                model_val=model_val,
            )
        elif dtype in (
            SanitaryDecisionType.EXEMPT,
            SanitaryDecisionType.NOT_APPLICABLE,
            SanitaryDecisionType.OTHER,
        ):
            if not self._clean_optional_text(payload.justification):
                raise InvalidDecisionError(
                    "Justificativa textual é obrigatória para isenção, não aplicabilidade ou outra condição regulatória."
                )
            self._clear_selection_fields(item)
            item.selected_model = model_val
            item.decision_source = DecisionSource.MANUAL_ENTRY.value
            item.manual_unverified = False
        else:
            self._clear_selection_fields(item)
            item.decision_source = None
            item.manual_unverified = False

        item.decision_type = dtype.value
        self._apply_decision_metadata(item, dtype, payload, now)
        item.base_change_alert = None
        item.updated_at = now

        if (
            conference.status == ConferenceStatus.COMPLETED.value
            and dtype == SanitaryDecisionType.PENDING
        ):
            conference.status = ConferenceStatus.IN_REVIEW.value
        elif (
            conference.status == ConferenceStatus.IMPORTED.value
            and dtype != SanitaryDecisionType.PENDING
        ):
            conference.status = ConferenceStatus.IN_REVIEW.value

        self.__session.commit()

        result = self.serialize_item(item)
        result["next_pending_item_id"] = self.__repo.find_next_pending_item_id(
            conference_id, item.row_order
        )
        return result

    def remove_item_decision(self, conference_id: str, item_id: str) -> dict:
        return self.set_item_decision(
            conference_id,
            item_id,
            DecisionPayload(decision_type=SanitaryDecisionType.PENDING.value),
        )

    def mark_item_pending_revision(
        self,
        conference_id: str,
        item_id: str,
        notes: Optional[str] = None,
    ) -> dict:
        conference = self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        item.review_status = ItemReviewStatus.PENDING_REVISION.value
        if notes is not None:
            item.notes = notes.strip() or None
        if conference.status == ConferenceStatus.COMPLETED.value:
            conference.status = ConferenceStatus.IN_REVIEW.value
        self.__session.commit()
        result = self.serialize_item(item)
        result["next_pending_item_id"] = self.__repo.find_next_pending_item_id(
            conference_id, item.row_order
        )
        return result

    def finalize_conference(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        items = self.__repo.get_all_items(conference_id)
        pending_numbers = self._validate_completion(items)
        if pending_numbers:
            raise ConferenceFinalizationError(
                f"Existem itens cotados pendentes de decisão válida: {', '.join(pending_numbers[:20])}"
            )
        conference.status = ConferenceStatus.COMPLETED.value
        self.__session.commit()
        return self.get_conference(conference_id)

    def export_conference(
        self,
        conference_id: str,
        *,
        only_quoted: bool = False,
        require_complete: bool = False,
    ) -> tuple[str, bytes]:
        conference = self.__require_conference(conference_id)
        items = self.__repo.get_all_items(conference_id)
        if require_complete:
            pending_numbers = self._validate_completion(items)
            if pending_numbers:
                raise ConferenceFinalizationError(
                    f"Não é possível finalizar exportação com itens cotados pendentes: {', '.join(pending_numbers[:20])}"
                )
        export_items = [i for i in items if i.is_quoted] if only_quoted else items
        xlsx_bytes = export_conference_excel(conference, export_items)
        safe_base = conference.name.replace(" ", "_")[:40] or "conferencia"
        return f"Conferencia_{safe_base}.xlsx", xlsx_bytes

    @staticmethod
    def _validate_completion(items: list[ConferenceItemEntity]) -> list[str]:
        pending: list[str] = []
        for item in items:
            if not item.is_quoted:
                continue
            if item.decision_type == SanitaryDecisionType.PENDING.value:
                pending.append(item.item_number)
            elif (
                item.decision_type
                in (
                    SanitaryDecisionType.REGISTERED.value,
                    SanitaryDecisionType.NOTIFIED.value,
                )
                and not item.selected_registration_number
            ):
                pending.append(item.item_number)
            elif item.decision_type in (
                SanitaryDecisionType.EXEMPT.value,
                SanitaryDecisionType.NOT_APPLICABLE.value,
                SanitaryDecisionType.OTHER.value,
            ) and not (item.justification and item.justification.strip()):
                pending.append(item.item_number)
        return pending

    def _apply_registered_or_notified(
        self,
        *,
        item: ConferenceItemEntity,
        payload: DecisionPayload,
        model_val: Optional[str],
    ) -> None:
        if payload.candidate_id:
            candidate = self.__repo.get_candidate(item.id, payload.candidate_id)
            if not candidate:
                raise ConferenceCandidateNotFoundError(
                    "Candidato informado não encontrado para este item."
                )
            manufacturers = json.loads(candidate.manufacturers_json)
            models = json.loads(candidate.models_json)
            first_mfg = manufacturers[0]["manufacturer_name"] if manufacturers else None
            item.selected_candidate_id = candidate.id
            item.selected_registration_number = candidate.registration_number
            item.selected_process_number = candidate.process_number
            item.selected_commercial_name = candidate.commercial_name
            item.selected_technical_name = candidate.technical_name
            item.selected_holder_name = candidate.holder_name
            item.selected_manufacturer_name = first_mfg
            item.selected_model = model_val or (models[0] if models else None)
            item.selected_validity = candidate.validity_raw
            item.selected_snapshot_json = json.dumps(
                {
                    "registration_number": candidate.registration_number,
                    "commercial_name": candidate.commercial_name,
                    "holder_name": candidate.holder_name,
                    "validity_raw": candidate.validity_raw,
                },
                ensure_ascii=False,
            )
            item.decision_source = DecisionSource.CANDIDATE_SELECTION.value
            item.manual_unverified = False
            return

        reg_digits = normalize_digits(payload.registration_number)
        if not reg_digits:
            raise InvalidDecisionError(
                "Número de registro ou notificação é obrigatório para o enquadramento selecionado."
            )

        local_group = self.__devices_repo.get_by_registration_number(reg_digits)
        item.selected_candidate_id = None
        item.selected_registration_number = reg_digits
        item.decision_source = DecisionSource.MANUAL_ENTRY.value

        if local_group:
            first_mfg = (
                local_group.manufacturers[0].manufacturer_name
                if local_group.manufacturers
                else None
            )
            item.selected_process_number = local_group.process_number
            item.selected_commercial_name = local_group.commercial_name
            item.selected_technical_name = local_group.technical_name
            item.selected_holder_name = local_group.holder_name
            item.selected_manufacturer_name = first_mfg
            item.selected_model = model_val or (
                local_group.models[0] if local_group.models else None
            )
            item.selected_validity = local_group.validity_raw
            item.selected_snapshot_json = json.dumps(
                {
                    "registration_number": local_group.registration_number,
                    "commercial_name": local_group.commercial_name,
                    "holder_name": local_group.holder_name,
                    "validity_raw": local_group.validity_raw,
                },
                ensure_ascii=False,
            )
            item.manual_unverified = False
        else:
            item.selected_process_number = None
            item.selected_commercial_name = None
            item.selected_technical_name = None
            item.selected_holder_name = None
            item.selected_manufacturer_name = None
            item.selected_model = model_val
            item.selected_validity = None
            item.selected_snapshot_json = None
            item.manual_unverified = True

    @staticmethod
    def _clear_selection_fields(item: ConferenceItemEntity) -> None:
        item.selected_candidate_id = None
        item.selected_registration_number = None
        item.selected_process_number = None
        item.selected_commercial_name = None
        item.selected_technical_name = None
        item.selected_holder_name = None
        item.selected_manufacturer_name = None
        item.selected_model = None
        item.selected_validity = None
        item.selected_snapshot_json = None

    def __require_conference(self, conference_id: str) -> ConferenceEntity:
        conference = self.__repo.get_conference(conference_id)
        if not conference:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )
        return conference

    def __require_item(self, conference_id: str, item_id: str) -> ConferenceItemEntity:
        item = self.__repo.get_item(conference_id, item_id)
        if not item:
            raise ConferenceItemNotFoundError(
                f"Item {item_id} não encontrado na conferência {conference_id}."
            )
        return item

    @staticmethod
    def serialize_conference(c: ConferenceEntity) -> dict:
        return {
            "id": c.id,
            "name": c.name,
            "source_filename": c.source_filename,
            "source_system": c.source_system,
            "status": c.status,
            "total_items": c.total_items,
            "quoted_items": c.quoted_items,
            "incomplete_items": c.incomplete_items,
            "search_total": c.search_total,
            "search_processed": c.search_processed,
            "search_running": c.search_running,
            "last_base_updated_at": c.last_base_updated_at,
            "imported_at": c.imported_at.isoformat() if c.imported_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        }

    @staticmethod
    def serialize_item(item: ConferenceItemEntity) -> dict:
        return {
            "id": item.id,
            "conference_id": item.conference_id,
            "row_order": item.row_order,
            "item_number": item.item_number,
            "description": item.description,
            "unit": item.unit,
            "quantity": item.quantity,
            "offered_brand": item.offered_brand,
            "unit_price": item.unit_price,
            "extra_manufacturer": item.extra_manufacturer,
            "extra_model": item.extra_model,
            "extra_commercial_code": item.extra_commercial_code,
            "is_quoted": item.is_quoted,
            "has_incomplete_data": item.has_incomplete_data,
            "selected_for_search": item.selected_for_search,
            "search_status": item.search_status,
            "search_terms_used": item.search_terms_used,
            "search_error": item.search_error,
            "candidate_count": item.candidate_count,
            "last_searched_at": (
                item.last_searched_at.isoformat() if item.last_searched_at else None
            ),
            "review_status": item.review_status,
            "decision_type": item.decision_type,
            "decision_source": item.decision_source,
            "selected_registration_number": item.selected_registration_number,
            "selected_process_number": item.selected_process_number,
            "selected_candidate_id": item.selected_candidate_id,
            "selected_commercial_name": item.selected_commercial_name,
            "selected_technical_name": item.selected_technical_name,
            "selected_holder_name": item.selected_holder_name,
            "selected_manufacturer_name": item.selected_manufacturer_name,
            "selected_model": item.selected_model,
            "selected_validity": item.selected_validity,
            "manual_unverified": item.manual_unverified,
            "normative_act": item.normative_act,
            "normative_article": item.normative_article,
            "justification": item.justification,
            "supporting_link": item.supporting_link,
            "notes": item.notes,
            "custom_export_text": item.custom_export_text,
            "export_preview_text": build_anvisa_export_text(item),
            "official_verified": item.official_verified,
            "official_verified_at": (
                item.official_verified_at.isoformat()
                if item.official_verified_at
                else None
            ),
            "base_change_alert": item.base_change_alert,
            "decided_at": item.decided_at.isoformat() if item.decided_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        }
