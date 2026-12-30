import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    ConferenceNotFoundError,
    InvalidExcelProposalError,
)
from src.core.models.conferences import (
    BrandDivergenceStatus,
    ConferenceStatus,
    DecisionEventAction,
    DecisionOrigin,
    DecisionSource,
    ItemReviewStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceExternalImportEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.operational_memory_entity import (
    has_operational_memory_tables,
)
from src.repositories.conferences_repository import ConferencesRepository
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.services.conference_service import ConferenceService
from src.services.excel_proposal_service import (
    ExternalResultRow,
    parse_external_results_excel,
)
from src.services.operational_memory_service import OperationalMemoryService
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)

logger = logging.getLogger(__name__)


@dataclass
class ExternalImportResolutions:
    brand_divergence_policy: str = "skip"
    description_divergence_policy: str = "skip"
    conflict_policy: str = "skip"
    item_actions: dict[str, str] = field(default_factory=dict)


@dataclass
class _EvaluatedRow:
    row: ExternalResultRow
    item: Optional[ConferenceItemEntity]
    match_status: str
    brand_divergent: bool
    description_divergent: bool
    has_conflict: bool
    already_applied: bool
    external_kind: str
    base_match: Optional[str]
    target_decision_type: Optional[str]
    target_registration_number: Optional[str]
    target_normative_act: Optional[str]
    target_justification: Optional[str]
    target_custom_export_text: Optional[str]
    target_manual_unverified: bool
    base_metadata: Optional[dict]


class ExternalImportService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = ConferencesRepository(session)
        self.__devices_repo = MedicalDevicesRepository(session)
        self.__sanitary_lookup = SanitaryRegistrationLookupService(session)

    @staticmethod
    def _norm_compare(value: Optional[str]) -> str:
        if not value:
            return ""
        cleaned = value.replace("\xa0", " ").replace("\u200b", "")
        return re.sub(r"\s+", " ", cleaned).strip().upper()

    def _lookup_base_metadata(
        self, reg_number: str
    ) -> tuple[Optional[str], Optional[dict], bool]:
        result = self.__sanitary_lookup.lookup(reg_number)
        return result.base_match, result.metadata, result.manual_unverified

    @staticmethod
    def _classify_sanitary(
        normalized_sanitary: str,
        lookup_cache: dict[str, tuple[Optional[str], Optional[dict], bool]],
        lookup_fn,
    ) -> tuple[
        str,
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[str],
        bool,
        Optional[dict],
    ]:
        if not normalized_sanitary:
            return ("EMPTY", None, None, None, None, None, None, False, None)

        upper = normalized_sanitary.upper()
        if upper == "ISENTO":
            return (
                "ISENTO",
                None,
                SanitaryDecisionType.EXEMPT.value,
                None,
                None,
                None,
                None,
                False,
                None,
            )

        if normalized_sanitary.isdigit():
            if normalized_sanitary not in lookup_cache:
                lookup_cache[normalized_sanitary] = lookup_fn(normalized_sanitary)
            base_match, meta, manual_unverified = lookup_cache[normalized_sanitary]
            return (
                "NUMBER",
                base_match,
                SanitaryDecisionType.NUMBER_PROVIDED.value,
                normalized_sanitary,
                None,
                None,
                None,
                manual_unverified,
                meta,
            )

        return (
            "OTHER_TEXT",
            None,
            SanitaryDecisionType.OTHER.value,
            None,
            None,
            normalized_sanitary,
            normalized_sanitary,
            False,
            None,
        )

    @staticmethod
    def _is_already_applied(
        item: ConferenceItemEntity,
        target_decision_type: Optional[str],
        target_reg: Optional[str],
        target_act: Optional[str],
        target_just: Optional[str],
        target_custom: Optional[str],
        target_manual_unverified: bool,
    ) -> bool:
        if target_decision_type is None:
            return True
        return (
            item.decision_source == DecisionSource.EXTERNAL_SPREADSHEET.value
            and item.decision_type == target_decision_type
            and (item.selected_registration_number or None) == (target_reg or None)
            and (item.normative_act or None) == (target_act or None)
            and (item.justification or None) == (target_just or None)
            and (item.custom_export_text or None) == (target_custom or None)
            and bool(item.manual_unverified) == bool(target_manual_unverified)
        )

    def _evaluate_workbook(
        self, conference_id: str, file_bytes: bytes
    ) -> tuple[ConferenceEntity, str, list[_EvaluatedRow]]:
        conference = self.__repo.get_conference(conference_id)
        if not conference:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )

        parsed = parse_external_results_excel(file_bytes)
        items = self.__repo.get_all_items(conference_id)

        db_by_num: dict[str, list[ConferenceItemEntity]] = {}
        for item in items:
            key = str(item.item_number).strip()
            db_by_num.setdefault(key, []).append(item)

        excel_counts: dict[str, int] = {}
        for row in parsed.rows:
            excel_counts[row.item_number] = excel_counts.get(row.item_number, 0) + 1

        lookup_cache: dict[str, tuple[Optional[str], Optional[dict], bool]] = {}
        evaluated: list[_EvaluatedRow] = []

        for row in parsed.rows:
            (
                ext_kind,
                base_match,
                target_dtype,
                target_reg,
                target_act,
                target_just,
                target_custom,
                target_unverified,
                base_meta,
            ) = self._classify_sanitary(
                row.normalized_sanitary, lookup_cache, self._lookup_base_metadata
            )

            db_matches = db_by_num.get(row.item_number, [])
            is_dup_excel = excel_counts.get(row.item_number, 0) > 1
            is_dup_db = len(db_matches) > 1

            if is_dup_excel or is_dup_db:
                evaluated.append(
                    _EvaluatedRow(
                        row=row,
                        item=None,
                        match_status="DUPLICATE_ITEM_NUMBER",
                        brand_divergent=False,
                        description_divergent=False,
                        has_conflict=False,
                        already_applied=False,
                        external_kind=ext_kind,
                        base_match=base_match,
                        target_decision_type=target_dtype,
                        target_registration_number=target_reg,
                        target_normative_act=target_act,
                        target_justification=target_just,
                        target_custom_export_text=target_custom,
                        target_manual_unverified=target_unverified,
                        base_metadata=base_meta,
                    )
                )
                continue

            if not db_matches:
                evaluated.append(
                    _EvaluatedRow(
                        row=row,
                        item=None,
                        match_status="UNMATCHED_IN_CONFERENCE",
                        brand_divergent=False,
                        description_divergent=False,
                        has_conflict=False,
                        already_applied=False,
                        external_kind=ext_kind,
                        base_match=base_match,
                        target_decision_type=target_dtype,
                        target_registration_number=target_reg,
                        target_normative_act=target_act,
                        target_justification=target_just,
                        target_custom_export_text=target_custom,
                        target_manual_unverified=target_unverified,
                        base_metadata=base_meta,
                    )
                )
                continue

            item = db_matches[0]
            desc_div = bool(
                row.description
                and self._norm_compare(row.description)
                != self._norm_compare(item.description)
            )
            brand_div = self._norm_compare(row.brand) != self._norm_compare(
                item.offered_brand
            )

            already_applied = self._is_already_applied(
                item,
                target_dtype,
                target_reg,
                target_act,
                target_just,
                target_custom,
                target_unverified,
            )
            has_conflict = (
                ext_kind != "EMPTY"
                and item.decision_type != SanitaryDecisionType.PENDING.value
                and not already_applied
            )

            if desc_div and brand_div:
                match_status = "DESCRIPTION_AND_BRAND_DIVERGENCE"
            elif desc_div:
                match_status = "DESCRIPTION_DIVERGENCE"
            elif brand_div:
                match_status = "BRAND_DIVERGENCE"
            else:
                match_status = "EXACT_MATCH"

            evaluated.append(
                _EvaluatedRow(
                    row=row,
                    item=item,
                    match_status=match_status,
                    brand_divergent=brand_div,
                    description_divergent=desc_div,
                    has_conflict=has_conflict,
                    already_applied=already_applied,
                    external_kind=ext_kind,
                    base_match=base_match,
                    target_decision_type=target_dtype,
                    target_registration_number=target_reg,
                    target_normative_act=target_act,
                    target_justification=target_just,
                    target_custom_export_text=target_custom,
                    target_manual_unverified=target_unverified,
                    base_metadata=base_meta,
                )
            )

        return conference, parsed.sheet_name, evaluated

    @staticmethod
    def _serialize_preview_issue(ev: _EvaluatedRow) -> dict:
        item = ev.item
        base_comm = (ev.base_metadata or {}).get("commercial_name") or (
            item.selected_commercial_name if item else None
        )
        base_holder = (ev.base_metadata or {}).get("holder_name") or (
            item.selected_holder_name if item else None
        )
        return {
            "excel_row": ev.row.excel_row,
            "item_number": ev.row.item_number,
            "item_id": item.id if item else None,
            "match_status": ev.match_status,
            "external_kind": ev.external_kind,
            "base_match": ev.base_match,
            "raw_sanitary": ev.row.raw_sanitary,
            "normalized_sanitary": ev.row.normalized_sanitary,
            "had_invisible_chars": ev.row.had_invisible_chars,
            "stored_as_text": ev.row.stored_as_text,
            "stored_as_numeric": ev.row.stored_as_numeric,
            "numeric_warning": ev.row.numeric_warning,
            "spreadsheet_description": ev.row.description,
            "conference_description": item.description if item else None,
            "spreadsheet_brand": ev.row.brand,
            "conference_brand": item.offered_brand if item else None,
            "original_offered_brand": (item.original_offered_brand if item else None),
            "brand_divergence_status": (item.brand_divergence_status if item else None),
            "base_commercial_name": base_comm,
            "base_holder_name": base_holder,
            "existing_decision_type": item.decision_type if item else None,
            "existing_registration_number": (
                item.selected_registration_number if item else None
            ),
            "existing_decision_source": item.decision_source if item else None,
            "target_decision_type": ev.target_decision_type,
            "already_applied": ev.already_applied,
        }

    def preview_external_import(
        self,
        conference_id: str,
        *,
        file_bytes: bytes,
        filename: str,
    ) -> dict:
        conference, sheet_name, evaluated = self._evaluate_workbook(
            conference_id, file_bytes
        )

        matched = [e for e in evaluated if e.item is not None]
        exact_matches = [e for e in matched if e.match_status == "EXACT_MATCH"]
        brand_divs = [e for e in matched if e.brand_divergent]
        desc_divs = [e for e in matched if e.description_divergent]
        conflicts = [e for e in matched if e.has_conflict]
        unmatched = [
            e for e in evaluated if e.match_status == "UNMATCHED_IN_CONFERENCE"
        ]
        duplicates = [e for e in evaluated if e.match_status == "DUPLICATE_ITEM_NUMBER"]

        numbered = [e for e in matched if e.external_kind == "NUMBER"]
        med_count = sum(1 for e in numbered if e.base_match == "MEDICAL_DEVICES")
        drugs_count = sum(1 for e in numbered if e.base_match == "DRUGS")
        absent_count = sum(1 for e in numbered if e.base_match == "ABSENT")
        exempt_count = sum(1 for e in matched if e.external_kind == "ISENTO")
        other_text_count = sum(1 for e in matched if e.external_kind == "OTHER_TEXT")
        empty_count = sum(1 for e in matched if e.external_kind == "EMPTY")
        invisible_count = sum(1 for e in matched if e.row.had_invisible_chars)
        numeric_warnings = [e for e in matched if e.row.numeric_warning]
        already_applied = sum(
            1 for e in matched if e.external_kind != "EMPTY" and e.already_applied
        )
        ready_direct = sum(
            1
            for e in matched
            if e.external_kind != "EMPTY"
            and not e.brand_divergent
            and not e.description_divergent
            and not e.has_conflict
            and not e.already_applied
        )

        return {
            "conference_id": conference.id,
            "conference_name": conference.name,
            "filename": filename,
            "sheet_name": sheet_name,
            "summary": {
                "total_spreadsheet_rows": len(evaluated),
                "matched_items": len(matched),
                "exact_matches": len(exact_matches),
                "unmatched_items": len(unmatched),
                "duplicate_items": len(duplicates),
                "brand_divergences": len(brand_divs),
                "description_divergences": len(desc_divs),
                "decision_conflicts": len(conflicts),
                "numbered_items": len(numbered),
                "in_medical_devices": med_count,
                "in_drugs": drugs_count,
                "absent_from_bases": absent_count,
                "exempt_declarations": exempt_count,
                "other_text_items": other_text_count,
                "empty_sanitary_items": empty_count,
                "invisible_char_occurrences": invisible_count,
                "numeric_storage_warnings": len(numeric_warnings),
                "already_applied_items": already_applied,
                "ready_to_apply_directly": ready_direct,
            },
            "brand_divergences": [self._serialize_preview_issue(e) for e in brand_divs],
            "description_divergences": [
                self._serialize_preview_issue(e) for e in desc_divs
            ],
            "decision_conflicts": [self._serialize_preview_issue(e) for e in conflicts],
            "unmatched_items": [self._serialize_preview_issue(e) for e in unmatched],
            "duplicate_items": [self._serialize_preview_issue(e) for e in duplicates],
            "numeric_warnings": [
                self._serialize_preview_issue(e) for e in numeric_warnings[:50]
            ],
        }

    @staticmethod
    def _effective_brand_action(
        ev: _EvaluatedRow, resolutions: ExternalImportResolutions
    ) -> Optional[str]:
        if not ev.brand_divergent:
            return None
        override = resolutions.item_actions.get(ev.row.item_number)
        if override == "skip":
            return "skip"
        if override == "update_brand_and_apply":
            return "update_brand_and_apply"
        if override in ("apply_keep_brand", "apply"):
            return "apply_keep_brand"
        policy = resolutions.brand_divergence_policy
        if policy == "update_brand_and_apply":
            return "update_brand_and_apply"
        if policy in ("apply_keep_brand", "apply"):
            return "apply_keep_brand"
        return "skip"

    @classmethod
    def _should_apply_row(
        cls, ev: _EvaluatedRow, resolutions: ExternalImportResolutions
    ) -> bool:
        if ev.item is None or ev.external_kind == "EMPTY":
            return False

        override = resolutions.item_actions.get(ev.row.item_number)
        if override == "skip":
            return False

        brand_action = cls._effective_brand_action(ev, resolutions)
        if ev.brand_divergent and brand_action == "skip":
            return False

        if ev.already_applied:
            return bool(
                ev.brand_divergent
                and brand_action in ("update_brand_and_apply", "apply_keep_brand")
            )

        if override in ("apply", "apply_keep_brand", "update_brand_and_apply"):
            return True

        if (
            ev.description_divergent
            and resolutions.description_divergence_policy != "apply"
        ):
            return False
        if ev.has_conflict and resolutions.conflict_policy != "overwrite":
            return False
        return True

    def apply_external_import(
        self,
        conference_id: str,
        *,
        file_bytes: bytes,
        filename: str,
        resolutions: ExternalImportResolutions,
    ) -> dict:
        conference, _sheet_name, evaluated = self._evaluate_workbook(
            conference_id, file_bytes
        )
        if conference.search_running:
            raise InvalidExcelProposalError(
                "Aguarde a conclusão da pesquisa em lote antes de importar resultados externos."
            )

        import_id = str(uuid4())
        now = datetime.now(timezone.utc)
        base_meta = self.__devices_repo.get_metadata("medical_devices")
        base_updated_at = (
            base_meta.source_updated_at
            if base_meta
            else conference.last_base_updated_at
        )

        applied_count = 0
        updated_brands_count = 0
        skipped_unchanged = 0
        skipped_empty = 0
        skipped_conflict_or_divergence = 0
        skipped_unmatched = 0
        skipped_duplicate = 0
        skipped_out_of_scope = 0
        applied_captures: list[
            tuple[ConferenceItemEntity, ConferenceDecisionEventEntity]
        ] = []

        try:
            for ev in evaluated:
                if ev.match_status == "DUPLICATE_ITEM_NUMBER":
                    skipped_duplicate += 1
                    continue
                if ev.item is None:
                    skipped_unmatched += 1
                    continue
                if not ev.item.selected_for_search:
                    skipped_out_of_scope += 1
                    continue
                if ev.external_kind == "EMPTY":
                    skipped_empty += 1
                    continue
                if not self._should_apply_row(ev, resolutions):
                    if ev.already_applied and not (
                        ev.brand_divergent
                        and self._effective_brand_action(ev, resolutions) == "skip"
                    ):
                        skipped_unchanged += 1
                    elif ev.already_applied:
                        skipped_unchanged += 1
                    else:
                        skipped_conflict_or_divergence += 1
                    continue

                item = ev.item
                brand_action = self._effective_brand_action(ev, resolutions)
                previous_brand = item.offered_brand

                self._snapshot_existing_if_needed(
                    item=item,
                    conference_base_updated_at=conference.last_base_updated_at,
                    fallback_now=now,
                )

                brand_resolution_label = self._apply_brand_resolution(
                    item=item,
                    ev=ev,
                    brand_action=brand_action,
                )
                if (
                    brand_resolution_label
                    == BrandDivergenceStatus.UPDATED_TO_SPREADSHEET.value
                ):
                    updated_brands_count += 1

                self._apply_external_decision_to_item(
                    item=item,
                    ev=ev,
                    now=now,
                )
                recorded_event = self._record_external_decision_event(
                    item=item,
                    ev=ev,
                    import_id=import_id,
                    filename=filename,
                    base_updated_at=base_updated_at,
                    now=now,
                    previous_brand=previous_brand,
                    brand_resolution_label=brand_resolution_label,
                )
                applied_captures.append((item, recorded_event))
                applied_count += 1

            if (
                applied_count > 0
                and conference.status == ConferenceStatus.IMPORTED.value
            ):
                conference.status = ConferenceStatus.IN_REVIEW.value
            conference.updated_at = now

            skipped_total = (
                skipped_unchanged
                + skipped_empty
                + skipped_conflict_or_divergence
                + skipped_unmatched
                + skipped_duplicate
                + skipped_out_of_scope
            )
            summary_payload = {
                "applied_count": applied_count,
                "updated_brands_count": updated_brands_count,
                "skipped_unchanged": skipped_unchanged,
                "skipped_empty": skipped_empty,
                "skipped_conflict_or_divergence": skipped_conflict_or_divergence,
                "skipped_unmatched": skipped_unmatched,
                "skipped_duplicate": skipped_duplicate,
                "skipped_out_of_scope": skipped_out_of_scope,
                "resolutions": {
                    "brand_divergence_policy": resolutions.brand_divergence_policy,
                    "description_divergence_policy": resolutions.description_divergence_policy,
                    "conflict_policy": resolutions.conflict_policy,
                    "item_actions_count": len(resolutions.item_actions),
                },
            }
            import_record = ConferenceExternalImportEntity(
                id=import_id,
                conference_id=conference.id,
                filename=filename,
                applied_count=applied_count,
                skipped_count=skipped_total,
                summary_json=json.dumps(summary_payload, ensure_ascii=False),
                imported_at=now,
            )
            self.__repo.add_external_import(import_record)
            self.__session.commit()
        except Exception:
            self.__session.rollback()
            raise

        op_memory_capture = self._capture_applied_external_decisions(
            conference=conference,
            applied_captures=applied_captures,
        )

        return {
            "import_id": import_id,
            "conference_id": conference.id,
            "filename": filename,
            "imported_at": now.isoformat(),
            "applied_count": applied_count,
            "updated_brands_count": updated_brands_count,
            "skipped_unchanged": skipped_unchanged,
            "skipped_empty": skipped_empty,
            "skipped_conflict_or_divergence": skipped_conflict_or_divergence,
            "skipped_unmatched": skipped_unmatched,
            "skipped_duplicate": skipped_duplicate,
            "summary": self.__repo.get_summary_counts(conference.id),
            "operational_memory_capture": op_memory_capture,
        }

    def _capture_applied_external_decisions(
        self,
        *,
        conference: ConferenceEntity,
        applied_captures: list[
            tuple[ConferenceItemEntity, ConferenceDecisionEventEntity]
        ],
    ) -> dict:
        if not applied_captures:
            return {
                "tables_available": has_operational_memory_tables(self.__session),
                "captured_count": 0,
                "failed_count": 0,
            }
        if not has_operational_memory_tables(self.__session):
            return {
                "tables_available": False,
                "captured_count": 0,
                "failed_count": 0,
            }
        mem_svc = OperationalMemoryService(self.__session)
        captured_count = 0
        failed_count = 0
        for item, ev_ent in applied_captures:
            try:
                res = mem_svc.capture_conference_decision(
                    conference=conference,
                    item=item,
                    decision_event=ev_ent,
                    confirm_in_catalog=False,
                    actor="external_import",
                )
                if res.get("captured"):
                    captured_count += 1
            except Exception as exc:
                failed_count += 1
                logger.warning(
                    "Falha não bloqueante na captura externa para memória operacional (item=%s): %s",
                    item.id,
                    exc,
                    exc_info=True,
                )
                try:
                    self.__session.rollback()
                except Exception:
                    pass
        return {
            "tables_available": True,
            "captured_count": captured_count,
            "failed_count": failed_count,
        }

    @staticmethod
    def _apply_brand_resolution(
        *,
        item: ConferenceItemEntity,
        ev: _EvaluatedRow,
        brand_action: Optional[str],
    ) -> Optional[str]:
        if not ev.brand_divergent:
            return None
        if brand_action == "update_brand_and_apply":
            previous_brand = item.offered_brand
            if item.original_offered_brand is None:
                item.original_offered_brand = previous_brand
            new_brand = (ev.row.brand or "").strip() or None
            item.offered_brand = new_brand
            item.brand_divergence_status = (
                BrandDivergenceStatus.UPDATED_TO_SPREADSHEET.value
            )
            if item.candidate_count > 0 or item.last_searched_at is not None:
                item.candidates_brand_warning = (
                    f"Marca atualizada de '{previous_brand or '—'}' para '{new_brand or '—'}' "
                    "na importação externa. Os candidatos existentes foram gerados para a marca "
                    "anterior e permanecem no histórico."
                )
            return BrandDivergenceStatus.UPDATED_TO_SPREADSHEET.value
        if brand_action == "apply_keep_brand":
            item.brand_divergence_status = (
                BrandDivergenceStatus.KEPT_ORIGINAL_CONSCIOUSLY.value
            )
            return BrandDivergenceStatus.KEPT_ORIGINAL_CONSCIOUSLY.value
        item.brand_divergence_status = BrandDivergenceStatus.UNRESOLVED.value
        return BrandDivergenceStatus.UNRESOLVED.value

    def list_external_imports(self, conference_id: str) -> list[dict]:
        conference = self.__repo.get_conference(conference_id)
        if not conference:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )
        rows = self.__repo.list_external_imports(conference_id)
        return [
            {
                "id": r.id,
                "conference_id": r.conference_id,
                "filename": r.filename,
                "applied_count": r.applied_count,
                "skipped_count": r.skipped_count,
                "summary": json.loads(r.summary_json),
                "imported_at": r.imported_at.isoformat() if r.imported_at else None,
            }
            for r in rows
        ]

    def _snapshot_existing_if_needed(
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
        ConferenceService(
            self.__session
        )._snapshot_existing_decision_if_needed(  # pylint: disable=protected-access
            item=item,
            conference_base_updated_at=conference_base_updated_at,
            fallback_now=fallback_now,
        )

    @staticmethod
    def _apply_external_decision_to_item(
        *,
        item: ConferenceItemEntity,
        ev: _EvaluatedRow,
        now: datetime,
    ) -> None:
        assert ev.target_decision_type is not None
        item.selected_candidate_id = None
        item.decision_type = ev.target_decision_type
        item.decision_source = DecisionSource.EXTERNAL_SPREADSHEET.value
        item.selected_registration_number = ev.target_registration_number
        item.normative_act = ev.target_normative_act
        item.normative_article = None
        item.justification = ev.target_justification
        item.custom_export_text = ev.target_custom_export_text
        item.manual_unverified = ev.target_manual_unverified
        item.official_verified = False
        item.official_verified_at = None
        item.base_change_alert = None
        item.decided_at = now
        item.updated_at = now
        item.review_status = ItemReviewStatus.DECISION_RECORDED.value

        meta = ev.base_metadata
        if meta:
            item.selected_process_number = meta.get("process_number")
            item.selected_commercial_name = meta.get("commercial_name")
            item.selected_technical_name = meta.get("technical_name")
            item.selected_holder_name = meta.get("holder_name")
            item.selected_manufacturer_name = meta.get("manufacturer_name")
            item.selected_validity = meta.get("validity_raw")
            item.selected_model = None
            item.selected_snapshot_json = json.dumps(meta, ensure_ascii=False)
        else:
            item.selected_process_number = None
            item.selected_commercial_name = None
            item.selected_technical_name = None
            item.selected_holder_name = None
            item.selected_manufacturer_name = None
            item.selected_validity = None
            item.selected_model = None
            item.selected_snapshot_json = None

    def _record_external_decision_event(
        self,
        *,
        item: ConferenceItemEntity,
        ev: _EvaluatedRow,
        import_id: str,
        filename: str,
        base_updated_at: Optional[str],
        now: datetime,
        previous_brand: Optional[str] = None,
        brand_resolution_label: Optional[str] = None,
    ) -> ConferenceDecisionEventEntity:
        prev = self.__repo.get_latest_decision_event(item.id)
        search_event = self.__repo.get_search_event(item.last_search_event_id)
        search_origin = search_event.search_origin if search_event else None

        non_numbered = item.decision_type in (
            SanitaryDecisionType.EXEMPT.value,
            SanitaryDecisionType.NOT_APPLICABLE.value,
            SanitaryDecisionType.OTHER.value,
        )
        ext_meta = {
            "filename": filename,
            "excel_row": ev.row.excel_row,
            "item_number": ev.row.item_number,
            "spreadsheet_description": ev.row.description,
            "spreadsheet_brand": ev.row.brand,
            "previous_brand": previous_brand,
            "conference_brand": item.offered_brand,
            "original_offered_brand": item.original_offered_brand,
            "brand_divergence_resolution": brand_resolution_label,
            "match_status": ev.match_status,
            "base_match": ev.base_match,
            "had_invisible_chars": ev.row.had_invisible_chars,
            "stored_as_text": ev.row.stored_as_text,
            "stored_as_numeric": ev.row.stored_as_numeric,
            "numeric_warning": ev.row.numeric_warning,
            "base_metadata": ev.base_metadata,
        }
        event = ConferenceDecisionEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            event_sequence=(prev.event_sequence + 1) if prev else 1,
            action_type=DecisionEventAction.SET_DECISION.value,
            supersedes_event_id=prev.id if prev else None,
            is_correction=bool(
                prev and prev.decision_type != SanitaryDecisionType.PENDING.value
            ),
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            search_event_id=item.last_search_event_id,
            search_origin=search_origin,
            decision_origin=DecisionOrigin.EXTERNAL_SPREADSHEET.value,
            candidate_found=item.candidate_count > 0,
            candidate_chosen=False,
            manual_registration=bool(item.selected_registration_number),
            non_numbered_framing=non_numbered,
            decision_type=item.decision_type,
            decision_source=item.decision_source,
            review_status=item.review_status,
            selected_candidate_id=None,
            selected_candidate_rank=None,
            selected_registration_number=item.selected_registration_number,
            selected_process_number=item.selected_process_number,
            selected_commercial_name=item.selected_commercial_name,
            selected_technical_name=item.selected_technical_name,
            selected_holder_name=item.selected_holder_name,
            selected_manufacturer_name=item.selected_manufacturer_name,
            selected_model=item.selected_model,
            match_evidences_json=None,
            manual_unverified=item.manual_unverified,
            normative_act=item.normative_act,
            normative_article=item.normative_article,
            justification=item.justification,
            supporting_link=item.supporting_link,
            notes=item.notes,
            custom_export_text=item.custom_export_text,
            official_verified=False,
            official_verified_at=None,
            base_source_updated_at=base_updated_at,
            external_import_id=import_id,
            external_raw_value=ev.row.raw_sanitary,
            external_normalized_value=ev.row.normalized_sanitary,
            external_metadata_json=json.dumps(ext_meta, ensure_ascii=False),
            created_at=now,
        )
        self.__repo.add_decision_event(event)
        return event
