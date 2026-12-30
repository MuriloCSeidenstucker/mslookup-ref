import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    BadRequestDomainError,
    ConferenceCandidateNotFoundError,
    ConferenceFinalizationError,
    ConferenceItemNotFoundError,
    ConferenceNotFoundError,
    InvalidDecisionError,
)
from src.core.models.conferences import (
    BrandDivergenceStatus,
    ConferenceDomain,
    ConferenceStatus,
    DecisionEventAction,
    DecisionOrigin,
    DecisionSource,
    ItemDomain,
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
    SearchOrigin,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.repositories.conferences_repository import ConferencesRepository
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.excel_import_analyzer import analyze_proposal_excel
from src.services.excel_proposal_service import (
    build_anvisa_export_text,
    export_conference_excel,
    parse_proposal_excel,
)
from src.services.operational_memory_service import OperationalMemoryService
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)
from src.utils.device_search_tokens import normalize_digits

logger = logging.getLogger(__name__)


@dataclass
class DecisionPayload:
    decision_type: str
    candidate_id: Optional[str] = None
    registration_number: Optional[str] = None
    model: Optional[str] = None
    manufacturer_name: Optional[str] = None
    holder_name: Optional[str] = None
    normative_act: Optional[str] = None
    normative_article: Optional[str] = None
    justification: Optional[str] = None
    supporting_link: Optional[str] = None
    notes: Optional[str] = None
    custom_export_text: Optional[str] = None
    official_verified: bool = False
    confirm_in_operational_memory: bool = False
    operational_memory_evidence: Optional[str] = None
    presentation_registration_number: Optional[str] = None
    presentation_id: Optional[str] = None
    presentation_description: Optional[str] = None
    capture_operational_memory: bool = True
    decision_source_override: Optional[str] = None
    decision_origin_override: Optional[str] = None
    event_metadata: Optional[dict] = None


class ConferenceService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = ConferencesRepository(session)
        self.__devices_repo = MedicalDevicesRepository(session)
        self.__sanitary_lookup = SanitaryRegistrationLookupService(session)

    @staticmethod
    def _serialize_preview_item(item) -> dict:
        return {
            "row_order": item.row_order,
            "excel_row": item.excel_row,
            "source_sheet_name": item.source_sheet_name,
            "item_number": item.item_number,
            "item_number_generated": item.item_number_generated,
            "is_duplicate_item_number": item.is_duplicate_item_number,
            "description": item.description,
            "unit": item.unit,
            "quantity": item.quantity,
            "offered_brand": item.offered_brand,
            "unit_price": item.unit_price,
            "extra_manufacturer": item.extra_manufacturer,
            "extra_model": item.extra_model,
            "extra_commercial_code": item.extra_commercial_code,
            "is_quoted": item.is_quoted,
            "selected_for_search": item.selected_for_search,
            "has_incomplete_data": item.has_incomplete_data,
            "warnings": item.warnings,
        }

    def preview_proposal_import(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        conference_domain: Optional[str] = None,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
        column_mapping: Optional[dict[str, Optional[int]]] = None,
        search_selection_mode: Optional[str] = None,
        selected_rows: Optional[list[int]] = None,
        generate_missing_item_numbers: Optional[bool] = None,
        included_doubtful_rows: Optional[list[int]] = None,
        number_convention: str = "AUTO",
    ) -> dict:
        raw_domain = (
            (conference_domain or ConferenceDomain.MEDICAL_DEVICES.value)
            .strip()
            .upper()
        )
        try:
            resolved_domain = ConferenceDomain(raw_domain).value
        except ValueError as exc:
            raise BadRequestDomainError(
                f"Domínio de conferência inválido: {conference_domain}."
            ) from exc

        analyzed = analyze_proposal_excel(
            file_bytes,
            filename=filename,
            conference_domain=resolved_domain,
            sheet_name=sheet_name,
            header_row=header_row,
            column_mapping=column_mapping,
            search_selection_mode=search_selection_mode,
            selected_rows=selected_rows,
            generate_missing_item_numbers=generate_missing_item_numbers,
            included_doubtful_rows=included_doubtful_rows,
            number_convention=number_convention,
        )
        serialized_items = [self._serialize_preview_item(i) for i in analyzed.items]
        return {
            "file_sha256": analyzed.file_sha256,
            "preview_token": analyzed.preview_token,
            "filename": analyzed.filename,
            "source_system": analyzed.source_system,
            "can_confirm": analyzed.can_confirm,
            "requires_manual_intervention": analyzed.requires_manual_intervention,
            "effective_config": analyzed.effective_config,
            "sheets": [
                {
                    "name": s.name,
                    "index": s.index,
                    "is_active": s.is_active,
                    "row_count": s.row_count,
                    "col_count": s.col_count,
                    "detected_header_row": s.detected_header_row,
                    "score": s.score,
                    "is_recommended": s.is_recommended,
                    "source_system_hint": s.source_system_hint,
                    "reason": s.reason,
                }
                for s in analyzed.sheets
            ],
            "header_candidates": analyzed.header_candidates,
            "columns": [
                {
                    "col_index": c.col_index,
                    "column_letter": c.column_letter,
                    "raw_header": c.raw_header,
                    "normalized_header": c.normalized_header,
                    "mapped_field": c.mapped_field,
                    "confidence": c.confidence,
                    "ambiguous_candidates": c.ambiguous_candidates,
                }
                for c in analyzed.columns
            ],
            "summary": {
                "total_items": analyzed.total_items,
                "selected_for_search_items": analyzed.selected_for_search_items,
                "quoted_items": analyzed.quoted_items,
                "unquoted_items": analyzed.unquoted_items,
                "incomplete_items": analyzed.incomplete_items,
                "ignored_rows_count": len(analyzed.ignored_rows),
                "doubtful_rows_count": len(analyzed.doubtful_rows),
                "generated_item_numbers_count": analyzed.generated_item_numbers_count,
                "missing_item_numbers_count": analyzed.missing_item_numbers_count,
                "duplicate_item_numbers_count": len(analyzed.duplicate_item_numbers),
                "ambiguous_numbers_count": analyzed.ambiguous_numbers_count,
            },
            "sample_items": serialized_items[:15],
            "items": serialized_items,
            "ignored_rows": [
                {
                    "excel_row": r.excel_row,
                    "reason_code": r.reason_code,
                    "reason": r.reason,
                    "raw_preview": r.raw_preview,
                }
                for r in analyzed.ignored_rows[:200]
            ],
            "doubtful_rows": [
                {
                    "excel_row": d.excel_row,
                    "reason": d.reason,
                    "raw_preview": d.raw_preview,
                    "description_candidate": d.description_candidate,
                    "included": d.included,
                }
                for d in analyzed.doubtful_rows
            ],
            "ambiguities": [
                {
                    "code": a.code,
                    "severity": a.severity,
                    "message": a.message,
                    "excel_row": a.excel_row,
                    "field": a.field,
                    "details": a.details,
                }
                for a in analyzed.ambiguities
            ],
            "duplicate_item_numbers": [
                {
                    "item_number": d.item_number,
                    "excel_rows": d.excel_rows,
                    "count": d.count,
                }
                for d in analyzed.duplicate_item_numbers
            ],
        }

    def import_proposal(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        name: Optional[str] = None,
        conference_domain: Optional[str] = None,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
        column_mapping: Optional[dict[str, Optional[int]]] = None,
        search_selection_mode: Optional[str] = None,
        selected_rows: Optional[list[int]] = None,
        generate_missing_item_numbers: Optional[bool] = None,
        included_doubtful_rows: Optional[list[int]] = None,
        number_convention: str = "AUTO",
        expected_file_sha256: Optional[str] = None,
        expected_preview_token: Optional[str] = None,
    ) -> dict:
        raw_domain = (
            (conference_domain or ConferenceDomain.MEDICAL_DEVICES.value)
            .strip()
            .upper()
        )
        try:
            resolved_domain = ConferenceDomain(raw_domain).value
        except ValueError as exc:
            raise BadRequestDomainError(
                f"Domínio de conferência inválido: {conference_domain}."
            ) from exc

        parsed = parse_proposal_excel(
            file_bytes,
            filename=filename,
            conference_domain=resolved_domain,
            sheet_name=sheet_name,
            header_row=header_row,
            column_mapping=column_mapping,
            search_selection_mode=search_selection_mode,
            selected_rows=selected_rows,
            generate_missing_item_numbers=generate_missing_item_numbers,
            included_doubtful_rows=included_doubtful_rows,
            number_convention=number_convention,
            expected_file_sha256=expected_file_sha256,
            expected_preview_token=expected_preview_token,
        )
        devices_meta = self.__devices_repo.get_metadata("medical_devices")
        conference_id = str(uuid4())
        clean_name = (name or "").strip() or filename.rsplit(".", maxsplit=1)[0]

        interpreter = None
        if resolved_domain != ConferenceDomain.MEDICAL_DEVICES.value:
            from src.services.conference_domain_service import suggest_item_domain
            from src.services.pharmaceutical_interpreter_service import (
                PharmaceuticalInterpreterService,
            )
            from src.services.pharmaceutical_vocabulary_service import (
                PharmaceuticalVocabularyService,
            )

            vocab = PharmaceuticalVocabularyService.from_session(self.__session)
            interpreter = PharmaceuticalInterpreterService(vocab)

        conference = ConferenceEntity(
            id=conference_id,
            name=clean_name,
            source_filename=filename,
            source_system=parsed.source_system,
            source_sheet_name=parsed.source_sheet_name,
            header_row_number=parsed.header_row,
            import_warnings_json=(
                json.dumps(parsed.warnings, ensure_ascii=False)
                if parsed.warnings
                else None
            ),
            conference_domain=resolved_domain,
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
            if interpreter is not None:
                from src.services.conference_domain_service import suggest_item_domain

                sug_domain = suggest_item_domain(
                    description=item.description,
                    conference_domain=resolved_domain,
                    interpreter=interpreter,
                )
            else:
                sug_domain = ItemDomain.MEDICAL_DEVICE.value
            item_entities.append(
                ConferenceItemEntity(
                    id=str(uuid4()),
                    conference_id=conference_id,
                    row_order=item.row_order,
                    source_sheet_name=item.source_sheet_name
                    or parsed.source_sheet_name,
                    source_row_number=item.excel_row,
                    item_number=item.item_number,
                    item_number_generated=item.item_number_generated,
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
                    selected_for_search=item.selected_for_search,
                    item_domain=sug_domain,
                    suggested_domain=sug_domain,
                    domain_manually_set=False,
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

    def update_item_domain(
        self,
        conference_id: str,
        item_id: str,
        *,
        item_domain: str,
        notes: Optional[str] = None,
    ) -> dict:
        try:
            target = ItemDomain(item_domain.strip().upper())
        except ValueError as exc:
            raise BadRequestDomainError(
                f"Domínio de item inválido: {item_domain}."
            ) from exc

        conference = self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        now = datetime.now(timezone.utc)
        self._snapshot_existing_decision_if_needed(
            item=item,
            conference_base_updated_at=conference.last_base_updated_at,
            fallback_now=now,
        )
        previous_domain = item.item_domain or conference.conference_domain
        item.item_domain = target.value
        item.domain_manually_set = True
        item.updated_at = now
        chosen_candidate = (
            self.__repo.get_candidate(item.id, item.selected_candidate_id)
            if item.selected_candidate_id
            else None
        )
        self._record_decision_event(
            item=item,
            action_type=DecisionEventAction.CHANGE_ITEM_DOMAIN.value,
            chosen_candidate=chosen_candidate,
            conference_base_updated_at=conference.last_base_updated_at,
            now=now,
            external_metadata={
                "previous_domain": previous_domain,
                "new_domain": target.value,
                "reason": (notes or "").strip() or None,
            },
        )
        self.__session.commit()
        return self.serialize_item(item)

    def list_conferences(self) -> list[dict]:
        conferences = self.__repo.list_conferences()
        result: list[dict] = []
        for c in conferences:
            data = self.serialize_conference(c)
            data["summary"] = self.__repo.get_summary_counts(c.id)
            result.append(data)
        return result

    def get_conference(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        summary = self.__repo.get_summary_counts(conference_id)
        data = self.serialize_conference(conference)
        data["summary"] = summary
        return data

    def rename_conference(self, conference_id: str, name: str) -> dict:
        conference = self.__require_conference(conference_id)
        clean_name = (name or "").strip()
        if not clean_name:
            raise BadRequestDomainError("Informe um nome válido para a conferência.")
        conference.name = clean_name
        conference.updated_at = datetime.now(timezone.utc)
        self.__session.commit()
        return self.get_conference(conference_id)

    def delete_conference(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        if conference.search_running:
            raise BadRequestDomainError(
                "Não é possível excluir uma conferência enquanto a pesquisa em lote está em andamento."
            )
        try:
            self.__repo.delete_conference(conference_id)
            self.__session.commit()
        except Exception:
            self.__session.rollback()
            raise
        return {"deleted": True, "id": conference_id}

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
        incomplete_only: Optional[bool] = None,
        item_number: Optional[str] = None,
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
            incomplete_only=incomplete_only,
            item_number=item_number,
            query_text=query_text,
            page=page,
            page_size=page_size,
        )
        all_items = self.__repo.get_all_items(conference_id)
        num_counts: dict[str, int] = {}
        for row in all_items:
            key = str(row.item_number).strip()
            num_counts[key] = num_counts.get(key, 0) + 1
        dup_numbers = {k for k, cnt in num_counts.items() if cnt > 1}
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "count": len(items),
            "items": [
                self.serialize_item(item, duplicate_numbers=dup_numbers)
                for item in items
            ],
        }

    def update_search_selection(
        self,
        conference_id: str,
        *,
        item_ids: list[str],
        selected_for_search: bool,
    ) -> dict:
        conference = self.__require_conference(conference_id)
        now = datetime.now(timezone.utc)
        updated = 0
        for item_id in item_ids:
            item = self.__repo.get_item(conference_id, item_id)
            if not item:
                continue
            previous_value = bool(item.selected_for_search)
            item.selected_for_search = selected_for_search
            item.updated_at = now
            if previous_value != selected_for_search:
                self._snapshot_existing_decision_if_needed(
                    item=item,
                    conference_base_updated_at=conference.last_base_updated_at,
                    fallback_now=now,
                )
                chosen_candidate = (
                    self.__repo.get_candidate(item.id, item.selected_candidate_id)
                    if item.selected_candidate_id
                    else None
                )
                self._record_decision_event(
                    item=item,
                    action_type=DecisionEventAction.UPDATE_SEARCH_SELECTION.value,
                    chosen_candidate=chosen_candidate,
                    conference_base_updated_at=conference.last_base_updated_at,
                    now=now,
                    external_metadata={
                        "previous_selected_for_search": previous_value,
                        "new_selected_for_search": selected_for_search,
                    },
                )
            updated += 1
        self.__session.commit()
        return {"updated": updated, "selected_for_search": selected_for_search}

    def get_item(self, conference_id: str, item_id: str) -> dict:
        self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        all_items = self.__repo.get_all_items(conference_id)
        key = str(item.item_number).strip()
        dup_numbers = (
            {key}
            if sum(1 for r in all_items if str(r.item_number).strip() == key) > 1
            else set()
        )
        return self.serialize_item(item, duplicate_numbers=dup_numbers)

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
        evaluated_count = item.candidate_count
        retrieved_count: Optional[int] = None
        if item.last_search_event_id:
            event = self.__session.get(
                ConferenceSearchEventEntity, item.last_search_event_id
            )
            if event and event.original_criteria_json:
                try:
                    meta = json.loads(event.original_criteria_json)
                    if isinstance(meta, dict):
                        if isinstance(meta.get("total_candidates_evaluated"), int):
                            evaluated_count = meta["total_candidates_evaluated"]
                        if isinstance(meta.get("retrieved_pool_count"), int):
                            retrieved_count = meta["retrieved_pool_count"]
                except ValueError:
                    pass
        return {
            "item_id": item.id,
            "total_found": item.candidate_count,
            "evaluated_count": evaluated_count,
            "retrieved_count": retrieved_count,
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

        if dtype != SanitaryDecisionType.PENDING and not item.selected_for_search:
            raise InvalidDecisionError(
                f"O item {item.item_number} está fora do escopo de análise desta conferência. "
                "Inclua-o explicitamente no escopo antes de registrar uma decisão sanitária."
            )

        now = datetime.now(timezone.utc)
        self._snapshot_existing_decision_if_needed(
            item=item,
            conference_base_updated_at=conference.last_base_updated_at,
            fallback_now=now,
        )

        model_val = self._clean_optional_text(payload.model)
        mfg_override = self._clean_optional_text(payload.manufacturer_name)
        holder_override = self._clean_optional_text(payload.holder_name)
        chosen_candidate: Optional[ConferenceItemCandidateEntity] = None

        if dtype in (
            SanitaryDecisionType.REGISTERED,
            SanitaryDecisionType.NOTIFIED,
            SanitaryDecisionType.NUMBER_PROVIDED,
        ):
            chosen_candidate = self._apply_registered_or_notified(
                item=item,
                payload=payload,
                model_val=model_val,
            )
            if mfg_override is not None:
                item.selected_manufacturer_name = mfg_override
            if holder_override is not None:
                item.selected_holder_name = holder_override
        elif dtype in (
            SanitaryDecisionType.EXEMPT,
            SanitaryDecisionType.NOT_APPLICABLE,
            SanitaryDecisionType.OTHER,
        ):
            if dtype == SanitaryDecisionType.OTHER and not (
                self._clean_optional_text(payload.custom_export_text)
                or self._clean_optional_text(payload.justification)
            ):
                raise InvalidDecisionError(
                    "Informe o texto destinado ao relatório para outra condição regulatória."
                )
            self._clear_selection_fields(item)
            item.selected_model = model_val
            item.selected_manufacturer_name = mfg_override
            item.selected_holder_name = holder_override
            item.decision_source = DecisionSource.MANUAL_ENTRY.value
            item.manual_unverified = False
        else:
            self._clear_selection_fields(item)
            item.decision_source = None
            item.manual_unverified = False

        if (
            dtype
            in (
                SanitaryDecisionType.REGISTERED,
                SanitaryDecisionType.NOTIFIED,
                SanitaryDecisionType.NUMBER_PROVIDED,
            )
            and payload.decision_source_override
        ):
            item.decision_source = payload.decision_source_override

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

        action_type = (
            DecisionEventAction.CLEAR_DECISION.value
            if dtype == SanitaryDecisionType.PENDING
            else DecisionEventAction.SET_DECISION.value
        )
        recorded_event = self._record_decision_event(
            item=item,
            action_type=action_type,
            chosen_candidate=chosen_candidate,
            conference_base_updated_at=conference.last_base_updated_at,
            now=now,
            external_metadata=payload.event_metadata,
            decision_origin_override=payload.decision_origin_override,
        )

        self.__session.commit()
        if payload.capture_operational_memory:
            capture_result = self._safe_capture_operational_memory(
                conference=conference,
                item=item,
                decision_event=recorded_event,
                confirm_in_catalog=payload.confirm_in_operational_memory,
                confirmation_evidence=self._clean_optional_text(
                    payload.operational_memory_evidence
                ),
            )
        else:
            capture_result = {
                "captured": False,
                "tables_available": True,
                "skipped_reason": "OPT_OUT",
            }

        result = self.serialize_item(item)
        result["next_pending_item_id"] = self.__repo.find_next_pending_item_id(
            conference_id, item.row_order
        )
        result["operational_memory_capture"] = capture_result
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
        now = datetime.now(timezone.utc)
        self._snapshot_existing_decision_if_needed(
            item=item,
            conference_base_updated_at=conference.last_base_updated_at,
            fallback_now=now,
        )
        item.review_status = ItemReviewStatus.PENDING_REVISION.value
        if notes is not None:
            item.notes = notes.strip() or None
        if conference.status == ConferenceStatus.COMPLETED.value:
            conference.status = ConferenceStatus.IN_REVIEW.value
        chosen_candidate = (
            self.__repo.get_candidate(item.id, item.selected_candidate_id)
            if item.selected_candidate_id
            else None
        )
        self._record_decision_event(
            item=item,
            action_type=DecisionEventAction.MARK_PENDING_REVISION.value,
            chosen_candidate=chosen_candidate,
            conference_base_updated_at=conference.last_base_updated_at,
            now=now,
        )
        self.__session.commit()
        result = self.serialize_item(item)
        result["next_pending_item_id"] = self.__repo.find_next_pending_item_id(
            conference_id, item.row_order
        )
        return result

    def resolve_item_brand_divergence(
        self,
        conference_id: str,
        item_id: str,
        *,
        action: str,
        target_brand: Optional[str] = None,
    ) -> dict:
        if action not in ("update_brand", "keep_brand"):
            raise BadRequestDomainError(
                "Ação inválida para divergência de marca. Use 'update_brand' ou 'keep_brand'."
            )
        conference = self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        now = datetime.now(timezone.utc)

        self._snapshot_existing_decision_if_needed(
            item=item,
            conference_base_updated_at=conference.last_base_updated_at,
            fallback_now=now,
        )

        previous_brand = item.offered_brand
        if action == "update_brand":
            cleaned_target = (target_brand or "").strip() or None
            if not cleaned_target:
                raise BadRequestDomainError(
                    "Informe a nova marca para atualizar o item."
                )
            if item.original_offered_brand is None:
                item.original_offered_brand = item.offered_brand
            item.offered_brand = cleaned_target
            item.brand_divergence_status = (
                BrandDivergenceStatus.UPDATED_TO_SPREADSHEET.value
            )
            if item.candidate_count > 0 or item.last_searched_at is not None:
                item.candidates_brand_warning = (
                    f"Marca atualizada de '{previous_brand or '—'}' para '{cleaned_target}'. "
                    "Os candidatos abaixo foram gerados para a marca anterior e permanecem "
                    "preservados no histórico; pesquise novamente o item para atualizar os candidatos."
                )
            resolution_label = BrandDivergenceStatus.UPDATED_TO_SPREADSHEET.value
        else:
            item.brand_divergence_status = (
                BrandDivergenceStatus.KEPT_ORIGINAL_CONSCIOUSLY.value
            )
            resolution_label = BrandDivergenceStatus.KEPT_ORIGINAL_CONSCIOUSLY.value

        chosen_candidate = (
            self.__repo.get_candidate(item.id, item.selected_candidate_id)
            if item.selected_candidate_id
            else None
        )
        recorded_event = self._record_decision_event(
            item=item,
            action_type=DecisionEventAction.RESOLVE_BRAND_DIVERGENCE.value,
            chosen_candidate=chosen_candidate,
            conference_base_updated_at=conference.last_base_updated_at,
            now=now,
            external_metadata={
                "resolution": resolution_label,
                "previous_brand": previous_brand,
                "current_brand": item.offered_brand,
                "original_offered_brand": item.original_offered_brand
                or item.offered_brand,
            },
        )
        self.__session.commit()
        capture_result = self._safe_capture_operational_memory(
            conference=conference,
            item=item,
            decision_event=recorded_event,
            confirm_in_catalog=False,
            confirmation_evidence=None,
        )
        result = self.serialize_item(item)
        result["next_pending_item_id"] = self.__repo.find_next_pending_item_id(
            conference_id, item.row_order
        )
        result["operational_memory_capture"] = capture_result
        return result

    def get_item_history(self, conference_id: str, item_id: str) -> dict:
        self.__require_conference(conference_id)
        item = self.__require_item(conference_id, item_id)
        searches = self.__repo.list_search_events(item.id)
        decisions = self.__repo.list_decision_events(item.id)
        return {
            "conference_id": conference_id,
            "item_id": item.id,
            "search_events": [self.serialize_search_event(e) for e in searches],
            "decision_events": [self.serialize_decision_event(e) for e in decisions],
        }

    def finalize_conference(self, conference_id: str) -> dict:
        conference = self.__require_conference(conference_id)
        items = self.__repo.get_all_items(conference_id)
        pending_numbers = self._validate_completion(items)
        if pending_numbers:
            pending_set = set(pending_numbers)
            all_quoted = all(i.is_quoted for i in items if i.item_number in pending_set)
            label = "cotados " if all_quoted else "no escopo "
            raise ConferenceFinalizationError(
                f"Existem {len(pending_numbers)} itens {label}pendentes de decisão válida."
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
        _ = require_complete
        conference = self.__require_conference(conference_id)
        items = self.__repo.get_all_items(conference_id)
        export_items = [i for i in items if i.is_quoted] if only_quoted else items
        xlsx_bytes = export_conference_excel(conference, export_items)
        ascii_name = (
            unicodedata.normalize("NFKD", conference.name)
            .encode("ascii", "ignore")
            .decode("ascii")
        )
        safe_base = (
            re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_name).strip("_")[:48] or "conferencia"
        )
        return f"Conferencia_{safe_base}.xlsx", xlsx_bytes

    @staticmethod
    def _validate_completion(items: list[ConferenceItemEntity]) -> list[str]:
        pending: list[str] = []
        for item in items:
            if not item.selected_for_search:
                continue
            if item.decision_type == SanitaryDecisionType.PENDING.value:
                pending.append(item.item_number)
            elif (
                item.decision_type
                in (
                    SanitaryDecisionType.REGISTERED.value,
                    SanitaryDecisionType.NOTIFIED.value,
                    SanitaryDecisionType.NUMBER_PROVIDED.value,
                )
                and not item.selected_registration_number
            ):
                pending.append(item.item_number)
            elif item.decision_type == SanitaryDecisionType.OTHER.value and not (
                (item.custom_export_text and item.custom_export_text.strip())
                or (item.justification and item.justification.strip())
            ):
                pending.append(item.item_number)
        return pending

    def _apply_registered_or_notified(
        self,
        *,
        item: ConferenceItemEntity,
        payload: DecisionPayload,
        model_val: Optional[str],
    ) -> Optional[ConferenceItemCandidateEntity]:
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
            pres_reg = normalize_digits(payload.presentation_registration_number)
            pres_id = self._clean_optional_text(payload.presentation_id)
            if pres_reg and candidate.registration_number:
                if (
                    len(pres_reg) == 13
                    and pres_reg[:9] != candidate.registration_number[:9]
                ):
                    raise InvalidDecisionError(
                        "A apresentação informada não pertence ao registro ANVISA selecionado."
                    )
            if pres_id:
                from src.repositories.drug_presentations_repository import (
                    DrugPresentationsRepository,
                )

                pres_repo = DrugPresentationsRepository(self.__session)
                if pres_repo.tables_available():
                    pres_entity = pres_repo.get_by_id(pres_id)
                    if not pres_entity:
                        raise InvalidDecisionError(
                            "Identificador de apresentação CMED não localizado para o registro selecionado."
                        )
                    owner_base = (
                        pres_entity.drug_registration_number
                        or (pres_entity.presentation_registration_number or "")[:9]
                    )
                    if owner_base != candidate.registration_number[:9]:
                        raise InvalidDecisionError(
                            "A apresentação informada não pertence ao registro ANVISA selecionado."
                        )
                    if (
                        pres_reg
                        and pres_entity.presentation_registration_number
                        and pres_reg != pres_entity.presentation_registration_number
                    ):
                        raise InvalidDecisionError(
                            "Número de apresentação diverge do registro CMED vinculado."
                        )
            item.selected_presentation_registration_number = pres_reg or None
            item.selected_presentation_id = pres_id
            item.selected_presentation_description = self._clean_optional_text(
                payload.presentation_description
            )
            return candidate

        reg_digits = normalize_digits(payload.registration_number)
        if not reg_digits:
            raise InvalidDecisionError(
                "Número de registro ou notificação é obrigatório para o enquadramento selecionado."
            )

        lookup_result = self.__sanitary_lookup.lookup(reg_digits)
        item.selected_candidate_id = None
        item.selected_registration_number = reg_digits
        item.decision_source = DecisionSource.MANUAL_ENTRY.value
        pres_reg = normalize_digits(payload.presentation_registration_number)
        item.selected_presentation_registration_number = pres_reg or (
            reg_digits if len(reg_digits) == 13 else None
        )
        item.selected_presentation_id = self._clean_optional_text(
            payload.presentation_id
        )
        item.selected_presentation_description = self._clean_optional_text(
            payload.presentation_description
        )

        if lookup_result.found and not lookup_result.is_ambiguous:
            meta = lookup_result.metadata or {}
            item.selected_process_number = meta.get("process_number")
            item.selected_commercial_name = meta.get("commercial_name")
            item.selected_technical_name = meta.get("technical_name")
            item.selected_holder_name = meta.get("holder_name")
            item.selected_manufacturer_name = meta.get("manufacturer_name")
            item.selected_model = model_val or meta.get("default_model")
            item.selected_validity = meta.get("validity_raw")
            item.selected_snapshot_json = json.dumps(meta, ensure_ascii=False)
            item.manual_unverified = False
        elif lookup_result.found and lookup_result.is_ambiguous:
            item.selected_process_number = None
            item.selected_commercial_name = None
            item.selected_technical_name = None
            item.selected_holder_name = None
            item.selected_manufacturer_name = None
            item.selected_model = model_val
            item.selected_validity = None
            item.selected_snapshot_json = json.dumps(
                lookup_result.metadata, ensure_ascii=False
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
        return None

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
        item.selected_presentation_registration_number = None
        item.selected_presentation_id = None
        item.selected_presentation_description = None
        item.selected_snapshot_json = None

    def _current_base_source_updated_at(
        self, conference_base_updated_at: Optional[str]
    ) -> Optional[str]:
        meta = self.__devices_repo.get_metadata("medical_devices")
        return meta.source_updated_at if meta else conference_base_updated_at

    def _snapshot_existing_decision_if_needed(
        self,
        *,
        item: ConferenceItemEntity,
        conference_base_updated_at: Optional[str],
        fallback_now: datetime,
    ) -> None:
        if self.__repo.get_latest_decision_event(item.id) is not None:
            return
        has_state = (
            item.decision_type != SanitaryDecisionType.PENDING.value
            or item.review_status == ItemReviewStatus.PENDING_REVISION.value
            or item.notes is not None
        )
        if not has_state:
            return
        candidate = (
            self.__repo.get_candidate(item.id, item.selected_candidate_id)
            if item.selected_candidate_id
            else None
        )
        candidate_chosen = (
            item.decision_source == DecisionSource.CANDIDATE_SELECTION.value
        )
        non_numbered = item.decision_type in (
            SanitaryDecisionType.EXEMPT.value,
            SanitaryDecisionType.NOT_APPLICABLE.value,
            SanitaryDecisionType.OTHER.value,
        )
        manual_reg = (
            item.decision_source == DecisionSource.MANUAL_ENTRY.value
            and item.decision_type
            in (
                SanitaryDecisionType.REGISTERED.value,
                SanitaryDecisionType.NOTIFIED.value,
                SanitaryDecisionType.NUMBER_PROVIDED.value,
            )
        )
        snap = ConferenceDecisionEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            event_sequence=1,
            action_type=DecisionEventAction.SNAPSHOT_EXISTING.value,
            supersedes_event_id=None,
            is_correction=False,
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            search_event_id=item.last_search_event_id,
            search_origin=(
                SearchOrigin.PRE_HISTORY_SNAPSHOT.value
                if item.last_searched_at
                else None
            ),
            decision_origin=DecisionOrigin.PRE_HISTORY_SNAPSHOT.value,
            candidate_found=item.candidate_count > 0,
            candidate_chosen=candidate_chosen,
            manual_registration=manual_reg,
            non_numbered_framing=non_numbered,
            decision_type=item.decision_type,
            decision_source=item.decision_source,
            review_status=item.review_status,
            selected_candidate_id=item.selected_candidate_id,
            selected_candidate_rank=candidate.rank_order if candidate else None,
            selected_registration_number=item.selected_registration_number,
            selected_process_number=item.selected_process_number,
            selected_commercial_name=item.selected_commercial_name,
            selected_technical_name=item.selected_technical_name,
            selected_holder_name=item.selected_holder_name,
            selected_manufacturer_name=item.selected_manufacturer_name,
            selected_model=item.selected_model,
            match_evidences_json=candidate.match_evidences_json if candidate else None,
            manual_unverified=item.manual_unverified,
            normative_act=item.normative_act,
            normative_article=item.normative_article,
            justification=item.justification,
            supporting_link=item.supporting_link,
            notes=item.notes,
            custom_export_text=item.custom_export_text,
            official_verified=item.official_verified,
            official_verified_at=item.official_verified_at,
            base_source_updated_at=conference_base_updated_at,
            created_at=item.decided_at or item.updated_at or fallback_now,
        )
        self.__repo.add_decision_event(snap)
        self.__session.flush()

    def _safe_capture_operational_memory(
        self,
        *,
        conference: ConferenceEntity,
        item: ConferenceItemEntity,
        decision_event: Optional[ConferenceDecisionEventEntity],
        confirm_in_catalog: bool,
        confirmation_evidence: Optional[str],
    ) -> dict:
        try:
            mem_service = OperationalMemoryService(self.__session)
            return mem_service.capture_conference_decision(
                conference=conference,
                item=item,
                decision_event=decision_event,
                confirm_in_catalog=confirm_in_catalog,
                confirmation_evidence=confirmation_evidence,
                actor="conference_operator",
            )
        except Exception as exc:
            logger.warning(
                "Falha não bloqueante na captura de memória operacional (item=%s): %s",
                item.id,
                exc,
                exc_info=True,
            )
            try:
                self.__session.rollback()
            except Exception:
                pass
            return {
                "captured": False,
                "tables_available": True,
                "error": str(exc),
            }

    def _record_decision_event(
        self,
        *,
        item: ConferenceItemEntity,
        action_type: str,
        chosen_candidate: Optional[ConferenceItemCandidateEntity],
        conference_base_updated_at: Optional[str],
        now: datetime,
        external_metadata: Optional[dict] = None,
        decision_origin_override: Optional[str] = None,
    ) -> ConferenceDecisionEventEntity:
        prev = self.__repo.get_latest_decision_event(item.id)
        search_event = self.__repo.get_search_event(item.last_search_event_id)
        search_origin = search_event.search_origin if search_event else None

        non_numbered = item.decision_type in (
            SanitaryDecisionType.EXEMPT.value,
            SanitaryDecisionType.NOT_APPLICABLE.value,
            SanitaryDecisionType.OTHER.value,
        )
        candidate_chosen = (
            item.decision_source
            in (
                DecisionSource.CANDIDATE_SELECTION.value,
                DecisionSource.AUTOMATED_HIGH_CONFIDENCE.value,
            )
            and chosen_candidate is not None
        )
        manual_reg = (
            item.decision_source == DecisionSource.MANUAL_ENTRY.value
            and item.decision_type
            in (
                SanitaryDecisionType.REGISTERED.value,
                SanitaryDecisionType.NOTIFIED.value,
                SanitaryDecisionType.NUMBER_PROVIDED.value,
            )
        )

        if decision_origin_override:
            decision_origin = decision_origin_override
        elif action_type == DecisionEventAction.CLEAR_DECISION.value:
            decision_origin = DecisionOrigin.CLEAR_TO_PENDING.value
        elif action_type == DecisionEventAction.MARK_PENDING_REVISION.value:
            decision_origin = DecisionOrigin.MARK_REVISION.value
        elif item.decision_source == DecisionSource.EXTERNAL_SPREADSHEET.value:
            decision_origin = DecisionOrigin.EXTERNAL_SPREADSHEET.value
        elif candidate_chosen:
            decision_origin = (
                DecisionOrigin.COMPLEMENTARY_CANDIDATE.value
                if search_origin == SearchOrigin.COMPLEMENTARY_SEARCH.value
                else DecisionOrigin.AUTO_CANDIDATE.value
            )
        elif non_numbered:
            decision_origin = DecisionOrigin.MANUAL_NON_NUMBERED.value
        else:
            decision_origin = DecisionOrigin.MANUAL_REGISTRATION.value

        event = ConferenceDecisionEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            event_sequence=(prev.event_sequence + 1) if prev else 1,
            action_type=action_type,
            supersedes_event_id=prev.id if prev else None,
            is_correction=bool(
                prev and prev.decision_type != SanitaryDecisionType.PENDING.value
            ),
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            search_event_id=item.last_search_event_id,
            search_origin=search_origin,
            decision_origin=decision_origin,
            candidate_found=item.candidate_count > 0,
            candidate_chosen=candidate_chosen,
            manual_registration=manual_reg,
            non_numbered_framing=non_numbered,
            decision_type=item.decision_type,
            decision_source=item.decision_source,
            review_status=item.review_status,
            selected_candidate_id=item.selected_candidate_id,
            selected_candidate_rank=(
                chosen_candidate.rank_order if chosen_candidate else None
            ),
            selected_registration_number=item.selected_registration_number,
            selected_process_number=item.selected_process_number,
            selected_commercial_name=item.selected_commercial_name,
            selected_technical_name=item.selected_technical_name,
            selected_holder_name=item.selected_holder_name,
            selected_manufacturer_name=item.selected_manufacturer_name,
            selected_model=item.selected_model,
            match_evidences_json=(
                chosen_candidate.match_evidences_json if chosen_candidate else None
            ),
            manual_unverified=item.manual_unverified,
            normative_act=item.normative_act,
            normative_article=item.normative_article,
            justification=item.justification,
            supporting_link=item.supporting_link,
            notes=item.notes,
            custom_export_text=item.custom_export_text,
            official_verified=item.official_verified,
            official_verified_at=item.official_verified_at,
            base_source_updated_at=self._current_base_source_updated_at(
                conference_base_updated_at
            ),
            external_metadata_json=(
                json.dumps(external_metadata, ensure_ascii=False)
                if external_metadata is not None
                else None
            ),
            created_at=now,
        )
        self.__repo.add_decision_event(event)
        return event

    @staticmethod
    def serialize_search_event(event: ConferenceSearchEventEntity) -> dict:
        return {
            "id": event.id,
            "conference_id": event.conference_id,
            "item_id": event.item_id,
            "search_origin": event.search_origin,
            "algorithm_version": event.algorithm_version,
            "search_status": event.search_status,
            "item_description_snapshot": event.item_description_snapshot,
            "item_brand_snapshot": event.item_brand_snapshot,
            "item_manufacturer_snapshot": event.item_manufacturer_snapshot,
            "item_model_snapshot": event.item_model_snapshot,
            "original_criteria": json.loads(event.original_criteria_json),
            "complementary_criteria": (
                json.loads(event.complementary_criteria_json)
                if event.complementary_criteria_json
                else None
            ),
            "search_terms_used": event.search_terms_used,
            "base_dataset_key": event.base_dataset_key,
            "base_source_updated_at": event.base_source_updated_at,
            "base_last_ingested_at": event.base_last_ingested_at,
            "total_found": event.total_found,
            "stored_candidates_count": event.stored_candidates_count,
            "results": json.loads(event.results_json),
            "search_error": event.search_error,
            "searched_at": event.searched_at.isoformat() if event.searched_at else None,
        }

    @staticmethod
    def serialize_decision_event(event: ConferenceDecisionEventEntity) -> dict:
        return {
            "id": event.id,
            "conference_id": event.conference_id,
            "item_id": event.item_id,
            "event_sequence": event.event_sequence,
            "action_type": event.action_type,
            "supersedes_event_id": event.supersedes_event_id,
            "is_correction": event.is_correction,
            "item_description_snapshot": event.item_description_snapshot,
            "item_brand_snapshot": event.item_brand_snapshot,
            "item_model_snapshot": event.item_model_snapshot,
            "search_event_id": event.search_event_id,
            "search_origin": event.search_origin,
            "decision_origin": event.decision_origin,
            "candidate_found": event.candidate_found,
            "candidate_chosen": event.candidate_chosen,
            "manual_registration": event.manual_registration,
            "non_numbered_framing": event.non_numbered_framing,
            "decision_type": event.decision_type,
            "decision_source": event.decision_source,
            "review_status": event.review_status,
            "selected_candidate_id": event.selected_candidate_id,
            "selected_candidate_rank": event.selected_candidate_rank,
            "selected_registration_number": event.selected_registration_number,
            "selected_process_number": event.selected_process_number,
            "selected_commercial_name": event.selected_commercial_name,
            "selected_technical_name": event.selected_technical_name,
            "selected_holder_name": event.selected_holder_name,
            "selected_manufacturer_name": event.selected_manufacturer_name,
            "selected_model": event.selected_model,
            "match_evidences": (
                json.loads(event.match_evidences_json)
                if event.match_evidences_json
                else None
            ),
            "manual_unverified": event.manual_unverified,
            "normative_act": event.normative_act,
            "normative_article": event.normative_article,
            "justification": event.justification,
            "supporting_link": event.supporting_link,
            "notes": event.notes,
            "custom_export_text": event.custom_export_text,
            "official_verified": event.official_verified,
            "official_verified_at": (
                event.official_verified_at.isoformat()
                if event.official_verified_at
                else None
            ),
            "base_source_updated_at": event.base_source_updated_at,
            "external_import_id": event.external_import_id,
            "external_raw_value": event.external_raw_value,
            "external_normalized_value": event.external_normalized_value,
            "external_metadata": (
                json.loads(event.external_metadata_json)
                if event.external_metadata_json
                else None
            ),
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }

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
        warnings: list[dict] = []
        if c.import_warnings_json:
            try:
                parsed_warnings = json.loads(c.import_warnings_json)
                if isinstance(parsed_warnings, list):
                    warnings = parsed_warnings
            except ValueError:
                warnings = []
        return {
            "id": c.id,
            "name": c.name,
            "source_filename": c.source_filename,
            "source_system": c.source_system,
            "source_sheet_name": c.source_sheet_name,
            "header_row_number": c.header_row_number,
            "import_warnings": warnings,
            "conference_domain": c.conference_domain
            or ConferenceDomain.MEDICAL_DEVICES.value,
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
    def serialize_item(
        item: ConferenceItemEntity,
        *,
        duplicate_numbers: Optional[set[str]] = None,
    ) -> dict:
        is_dup = bool(
            duplicate_numbers and str(item.item_number).strip() in duplicate_numbers
        )
        return {
            "id": item.id,
            "conference_id": item.conference_id,
            "row_order": item.row_order,
            "source_sheet_name": item.source_sheet_name,
            "source_row_number": item.source_row_number,
            "item_number": item.item_number,
            "item_number_generated": bool(item.item_number_generated),
            "has_duplicate_item_number": is_dup,
            "description": item.description,
            "unit": item.unit,
            "quantity": item.quantity,
            "offered_brand": item.offered_brand,
            "original_offered_brand": item.original_offered_brand,
            "brand_divergence_status": item.brand_divergence_status,
            "candidates_brand_warning": item.candidates_brand_warning,
            "unit_price": item.unit_price,
            "extra_manufacturer": item.extra_manufacturer,
            "extra_model": item.extra_model,
            "extra_commercial_code": item.extra_commercial_code,
            "is_quoted": item.is_quoted,
            "has_incomplete_data": item.has_incomplete_data,
            "selected_for_search": item.selected_for_search,
            "item_domain": item.item_domain,
            "suggested_domain": item.suggested_domain,
            "domain_manually_set": item.domain_manually_set,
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
            "selected_presentation_registration_number": item.selected_presentation_registration_number,
            "selected_presentation_id": item.selected_presentation_id,
            "selected_presentation_description": item.selected_presentation_description,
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
