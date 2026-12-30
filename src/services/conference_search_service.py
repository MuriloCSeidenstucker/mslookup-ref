import json
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    ConferenceItemNotFoundError,
    ConferenceNotFoundError,
    InvalidFilterError,
)
from src.core.models.conferences import (
    ConferenceDomain,
    ConferenceStatus,
    ItemDomain,
    ItemSearchStatus,
    SearchOrigin,
)
from src.core.models.medical_devices import IngestionSummary, MedicalDeviceGroup
from src.infra.db.entities.conference_entity import (
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.settings.connection import get_engine
from src.repositories.conferences_repository import ConferencesRepository
from src.repositories.medical_devices_repository import (
    DeviceSearchCriteria,
    MedicalDevicesRepository,
)
from src.services.conference_domain_service import effective_item_domain
from src.services.conference_service import ConferenceService
from src.services.pharmaceutical_conference_adapter import (
    search_drugs_specialized_for_item,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)
from src.utils.device_search_tokens import DESC_NORM_VERSION, extract_brand_tokens
from src.utils.normalizer import normalize_text

DEFAULT_STORED_CANDIDATES_LIMIT = 50
AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"
COMPLEMENTARY_SEARCH_ALGORITHM_VERSION = "medical_devices_criteria_v1"
AUTO_DRUGS_ALGORITHM_VERSION = "drugs_specialized_v1"
COMPLEMENTARY_DRUGS_ALGORITHM_VERSION = "drugs_complementary_v1"
INDETERMINATE_DOMAIN_ALGORITHM_VERSION = "domain_indeterminate_v1"


class ConferenceSearchService:
    def __init__(self, session: Session):
        self.__session = session
        self.__conf_repo = ConferencesRepository(session)
        self.__dev_repo = MedicalDevicesRepository(session)

    def start_batch_search(
        self,
        conference_id: str,
        *,
        item_ids: Optional[list[str]] = None,
        only_selected: bool = True,
        only_unsearched: bool = False,
        run_async: bool = True,
        candidate_limit: int = DEFAULT_STORED_CANDIDATES_LIMIT,
    ) -> dict:
        conference = self.__conf_repo.get_conference(conference_id)
        if not conference:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )
        if conference.search_running:
            raise InvalidFilterError(
                "Pesquisa em lote já está em andamento para esta conferência."
            )

        all_items = self.__conf_repo.get_all_items(conference_id)
        if item_ids is not None:
            id_set = set(item_ids)
            targets = [
                i
                for i in all_items
                if i.id in id_set and (not only_selected or i.selected_for_search)
            ]
        elif only_selected:
            targets = [i for i in all_items if i.selected_for_search]
        else:
            targets = all_items

        if only_unsearched and item_ids is None:
            targets = [
                i
                for i in targets
                if i.search_status
                in (
                    ItemSearchStatus.AWAITING_SEARCH.value,
                    ItemSearchStatus.SEARCH_ERROR.value,
                )
            ]

        if not targets:
            raise InvalidFilterError(
                "Nenhum item pendente de pesquisa encontrado."
                if only_unsearched
                else "Nenhum item selecionado para pesquisa."
            )

        target_ids = [i.id for i in targets]
        for item in targets:
            item.search_status = ItemSearchStatus.AWAITING_SEARCH.value
            item.search_error = None

        conference.search_running = True
        conference.search_total = len(targets)
        conference.search_processed = 0
        conference.status = ConferenceStatus.SEARCHING.value
        self.__session.commit()

        if run_async:
            thread = threading.Thread(
                target=self._run_background_batch,
                args=(conference_id, target_ids, candidate_limit),
                daemon=True,
            )
            thread.start()
        else:
            self._execute_batch(
                session=self.__session,
                conference_id=conference_id,
                target_ids=target_ids,
                candidate_limit=candidate_limit,
            )

        return {
            "conference_id": conference_id,
            "search_total": len(target_ids),
            "search_running": run_async,
        }

    def research_item(
        self,
        conference_id: str,
        item_id: str,
        *,
        query_text: Optional[str] = None,
        commercial_name: Optional[str] = None,
        technical_name: Optional[str] = None,
        registration_number: Optional[str] = None,
        holder: Optional[str] = None,
        holder_cnpj: Optional[str] = None,
        manufacturer: Optional[str] = None,
        brand: Optional[str] = None,
        model: Optional[str] = None,
        search_domain: Optional[str] = None,
        candidate_limit: int = DEFAULT_STORED_CANDIDATES_LIMIT,
    ) -> dict:
        conference = self.__conf_repo.get_conference(conference_id)
        if not conference:
            raise ConferenceNotFoundError(
                f"Conferência {conference_id} não encontrada."
            )
        item = self.__conf_repo.get_item(conference_id, item_id)
        if not item:
            raise ConferenceItemNotFoundError(
                f"Item {item_id} não encontrado na conferência {conference_id}."
            )
        if not item.selected_for_search:
            raise InvalidFilterError(
                f"O item {item.item_number} está fora do escopo de análise desta conferência. "
                "Inclua-o explicitamente no escopo antes de pesquisar."
            )

        target_domain = (
            search_domain.strip().upper()
            if search_domain and search_domain.strip()
            else effective_item_domain(
                item_domain=item.item_domain,
                conference_domain=conference.conference_domain,
            )
        )

        if target_domain == ItemDomain.INDETERMINATE.value:
            self._persist_custom_search_result(
                conf_repo=self.__conf_repo,
                item=item,
                search_status=ItemSearchStatus.INSUFFICIENT_MATCH.value,
                terms_used="dominio=INDETERMINATE (aguardando definição manual)",
                total_found=0,
                candidates=[],
                search_origin=SearchOrigin.ITEM_AUTO_RESEARCH.value,
                algorithm_version=INDETERMINATE_DOMAIN_ALGORITHM_VERSION,
                original_criteria={"domain": "INDETERMINATE"},
                complementary_criteria=None,
                base_dataset_key=None,
                base_source_updated_at=None,
                base_last_ingested_at=None,
                conference_base_updated_at=conference.last_base_updated_at,
                search_error="Defina manualmente o domínio do item (Medicamento ou Dispositivo Médico) antes de pesquisar.",
            )
            self.__session.commit()
            return ConferenceService.serialize_item(item)

        if target_domain == ItemDomain.MEDICATION.value:
            has_custom_filter = any(
                bool((val or "").strip())
                for val in (
                    query_text,
                    commercial_name,
                    technical_name,
                    registration_number,
                    holder,
                    brand,
                )
            )
            (
                search_status,
                terms_used,
                total_found,
                cand_entities,
                criteria_meta,
                _,
            ) = search_drugs_specialized_for_item(
                session=self.__session,
                item=item,
                vocab=None,
                candidate_limit=candidate_limit,
                query_text=query_text,
                commercial_name=commercial_name,
                technical_name=technical_name,
                registration_number=registration_number,
                holder=holder,
                brand=brand,
            )
            self._persist_custom_search_result(
                conf_repo=self.__conf_repo,
                item=item,
                search_status=search_status,
                terms_used=terms_used,
                total_found=total_found,
                candidates=cand_entities,
                search_origin=(
                    SearchOrigin.COMPLEMENTARY_SEARCH.value
                    if has_custom_filter
                    else SearchOrigin.ITEM_AUTO_RESEARCH.value
                ),
                algorithm_version=(
                    COMPLEMENTARY_DRUGS_ALGORITHM_VERSION
                    if has_custom_filter
                    else AUTO_DRUGS_ALGORITHM_VERSION
                ),
                original_criteria=criteria_meta,
                complementary_criteria=(
                    {
                        "q": query_text,
                        "commercial_name": commercial_name,
                        "technical_name": technical_name,
                        "registration_number": registration_number,
                        "holder": holder,
                        "brand": brand,
                    }
                    if has_custom_filter
                    else None
                ),
                base_dataset_key="drugs",
                base_source_updated_at=None,
                base_last_ingested_at=None,
                conference_base_updated_at=conference.last_base_updated_at,
            )
            self.__session.commit()
            return ConferenceService.serialize_item(item)

        criteria = DeviceSearchCriteria(
            query_text=query_text,
            commercial_name=commercial_name,
            technical_name=technical_name,
            registration_number=registration_number,
            holder=holder,
            holder_cnpj=holder_cnpj,
            manufacturer=manufacturer,
            brand=brand,
            model=model,
            page=1,
            page_size=candidate_limit,
        )

        if criteria.has_any_filter():
            page_result = self.__dev_repo.search(criteria)
            search_origin = SearchOrigin.COMPLEMENTARY_SEARCH.value
            algorithm_version = COMPLEMENTARY_SEARCH_ALGORITHM_VERSION
            original_criteria = {
                "description": item.description,
                "offered_brand": item.offered_brand,
                "extra_manufacturer": item.extra_manufacturer,
                "extra_model": item.extra_model,
                "extra_commercial_code": item.extra_commercial_code,
            }
            complementary_criteria: Optional[dict] = {
                "query_text": query_text,
                "commercial_name": commercial_name,
                "technical_name": technical_name,
                "registration_number": registration_number,
                "holder": holder,
                "holder_cnpj": holder_cnpj,
                "manufacturer": manufacturer,
                "brand": brand,
                "model": model,
                "candidate_limit": candidate_limit,
            }
            search_status = (
                ItemSearchStatus.NOT_FOUND.value
                if page_result.total_registrations == 0
                else ItemSearchStatus.CANDIDATES_AVAILABLE.value
            )
            terms_used = self._format_custom_terms(criteria)
            total_found = page_result.total_registrations
            groups = page_result.items
        else:
            search_origin = SearchOrigin.ITEM_AUTO_RESEARCH.value
            algorithm_version = AUTO_SEARCH_ALGORITHM_VERSION
            (
                search_status,
                terms_used,
                total_found,
                groups,
                original_criteria,
            ) = self._search_for_item_auto(self.__dev_repo, item, candidate_limit)
            complementary_criteria = None

        base_meta = self.__dev_repo.get_metadata("medical_devices")
        self._persist_item_search_result(
            conf_repo=self.__conf_repo,
            item=item,
            search_status=search_status,
            terms_used=terms_used,
            total_found=total_found,
            groups=groups,
            search_origin=search_origin,
            algorithm_version=algorithm_version,
            original_criteria=original_criteria,
            complementary_criteria=complementary_criteria,
            base_meta=base_meta,
            conference_base_updated_at=conference.last_base_updated_at,
        )
        self.__session.commit()
        return ConferenceService.serialize_item(item)

    @classmethod
    def _run_background_batch(
        cls,
        conference_id: str,
        target_ids: list[str],
        candidate_limit: int,
    ) -> None:
        engine = get_engine()
        with Session(engine, expire_on_commit=False) as session:
            cls._execute_batch(
                session=session,
                conference_id=conference_id,
                target_ids=target_ids,
                candidate_limit=candidate_limit,
            )

    @classmethod
    def _process_batch_item(
        cls,
        *,
        session: Session,
        conf_repo: ConferencesRepository,
        dev_repo: MedicalDevicesRepository,
        conference_domain: Optional[str],
        pharma_vocab: Optional[PharmaceuticalVocabularyService],
        item: ConferenceItemEntity,
        cache: dict[tuple, tuple[str, str, int, list[MedicalDeviceGroup], dict]],
        candidate_limit: int,
        base_meta: Optional[IngestionSummary],
        conference_base_updated_at: Optional[str],
    ) -> None:
        item.search_status = ItemSearchStatus.SEARCHING.value
        dom = effective_item_domain(
            item_domain=item.item_domain,
            conference_domain=conference_domain,
        )
        if dom == ItemDomain.INDETERMINATE.value:
            cls._persist_custom_search_result(
                conf_repo=conf_repo,
                item=item,
                search_status=ItemSearchStatus.INSUFFICIENT_MATCH.value,
                terms_used="dominio=INDETERMINATE (aguardando definição manual)",
                total_found=0,
                candidates=[],
                search_origin=SearchOrigin.BATCH_AUTO.value,
                algorithm_version=INDETERMINATE_DOMAIN_ALGORITHM_VERSION,
                original_criteria={"domain": "INDETERMINATE"},
                complementary_criteria=None,
                base_dataset_key=None,
                base_source_updated_at=None,
                base_last_ingested_at=None,
                conference_base_updated_at=conference_base_updated_at,
                search_error="Defina manualmente o domínio do item (Medicamento ou Dispositivo Médico).",
            )
            return

        if dom == ItemDomain.MEDICATION.value:
            try:
                (
                    status,
                    terms_used,
                    total_found,
                    cand_entities,
                    criteria_meta,
                    _,
                ) = search_drugs_specialized_for_item(
                    session=session,
                    item=item,
                    vocab=pharma_vocab,
                    candidate_limit=candidate_limit,
                )
                cls._persist_custom_search_result(
                    conf_repo=conf_repo,
                    item=item,
                    search_status=status,
                    terms_used=terms_used,
                    total_found=total_found,
                    candidates=cand_entities,
                    search_origin=SearchOrigin.BATCH_AUTO.value,
                    algorithm_version=AUTO_DRUGS_ALGORITHM_VERSION,
                    original_criteria=criteria_meta,
                    complementary_criteria=None,
                    base_dataset_key="drugs",
                    base_source_updated_at=None,
                    base_last_ingested_at=None,
                    conference_base_updated_at=conference_base_updated_at,
                )
                return
            except Exception as exc:
                cls._record_batch_search_error(
                    conf_repo=conf_repo,
                    item=item,
                    exc=exc,
                    algorithm_version=AUTO_DRUGS_ALGORITHM_VERSION,
                    base_meta=None,
                    conference_base_updated_at=conference_base_updated_at,
                )
                return

        sig = (
            dom,
            normalize_text(item.description) or "",
            normalize_text(item.offered_brand) or "",
            normalize_text(item.extra_manufacturer) or "",
            normalize_text(item.extra_model or item.extra_commercial_code) or "",
        )
        try:
            if sig in cache:
                status, terms_used, total_found, groups, original_criteria = cache[sig]
            else:
                (
                    status,
                    terms_used,
                    total_found,
                    groups,
                    original_criteria,
                ) = cls._search_for_item_auto(dev_repo, item, candidate_limit)
                cache[sig] = (
                    status,
                    terms_used,
                    total_found,
                    groups,
                    original_criteria,
                )

            cls._persist_item_search_result(
                conf_repo=conf_repo,
                item=item,
                search_status=status,
                terms_used=terms_used,
                total_found=total_found,
                groups=groups,
                search_origin=SearchOrigin.BATCH_AUTO.value,
                algorithm_version=AUTO_SEARCH_ALGORITHM_VERSION,
                original_criteria=original_criteria,
                complementary_criteria=None,
                base_meta=base_meta,
                conference_base_updated_at=conference_base_updated_at,
            )
        except Exception as exc:
            cls._record_batch_search_error(
                conf_repo=conf_repo,
                item=item,
                exc=exc,
                algorithm_version=AUTO_SEARCH_ALGORITHM_VERSION,
                base_meta=base_meta,
                conference_base_updated_at=conference_base_updated_at,
            )

    @staticmethod
    def _record_batch_search_error(
        *,
        conf_repo: ConferencesRepository,
        item: ConferenceItemEntity,
        exc: Exception,
        algorithm_version: str,
        base_meta: Optional[IngestionSummary],
        conference_base_updated_at: Optional[str],
    ) -> None:
        now = datetime.now(timezone.utc)
        item.search_status = ItemSearchStatus.SEARCH_ERROR.value
        item.search_error = str(exc)
        item.last_searched_at = now
        err_event = ConferenceSearchEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            search_origin=SearchOrigin.BATCH_AUTO.value,
            algorithm_version=algorithm_version,
            search_status=ItemSearchStatus.SEARCH_ERROR.value,
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_manufacturer_snapshot=item.extra_manufacturer,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            original_criteria_json=json.dumps(
                {
                    "description": item.description,
                    "offered_brand": item.offered_brand,
                    "extra_manufacturer": item.extra_manufacturer,
                    "extra_model": item.extra_model,
                    "extra_commercial_code": item.extra_commercial_code,
                },
                ensure_ascii=False,
            ),
            complementary_criteria_json=None,
            search_terms_used=item.search_terms_used,
            base_dataset_key="medical_devices" if base_meta else None,
            base_source_updated_at=(
                base_meta.source_updated_at if base_meta else conference_base_updated_at
            ),
            base_last_ingested_at=(
                base_meta.last_ingested_at.isoformat() if base_meta else None
            ),
            total_found=0,
            stored_candidates_count=0,
            results_json="[]",
            search_error=str(exc),
            searched_at=now,
        )
        conf_repo.add_search_event(err_event)
        item.last_search_event_id = err_event.id

    @classmethod
    def _execute_batch(
        cls,
        *,
        session: Session,
        conference_id: str,
        target_ids: list[str],
        candidate_limit: int,
    ) -> None:
        conf_repo = ConferencesRepository(session)
        dev_repo = MedicalDevicesRepository(session)
        conference = conf_repo.get_conference(conference_id)
        if not conference:
            return

        base_meta = dev_repo.get_metadata("medical_devices")
        pharma_vocab: Optional[PharmaceuticalVocabularyService] = None
        if conference.conference_domain in {
            ConferenceDomain.MEDICATIONS.value,
            ConferenceDomain.MIXED.value,
        }:
            pharma_vocab = PharmaceuticalVocabularyService.from_session(session)
        cache: dict[tuple, tuple[str, str, int, list[MedicalDeviceGroup], dict]] = {}
        try:
            for idx, item_id in enumerate(target_ids, start=1):
                item = conf_repo.get_item(conference_id, item_id)
                if not item:
                    continue
                if (
                    pharma_vocab is None
                    and item.item_domain == ItemDomain.MEDICATION.value
                ):
                    pharma_vocab = PharmaceuticalVocabularyService.from_session(session)
                cls._process_batch_item(
                    session=session,
                    conf_repo=conf_repo,
                    dev_repo=dev_repo,
                    conference_domain=conference.conference_domain,
                    pharma_vocab=pharma_vocab,
                    item=item,
                    cache=cache,
                    candidate_limit=candidate_limit,
                    base_meta=base_meta,
                    conference_base_updated_at=conference.last_base_updated_at,
                )
                conference.search_processed = idx
                if idx % 10 == 0 or idx == len(target_ids):
                    session.commit()

            conference.search_running = False
            if conference.status != ConferenceStatus.COMPLETED.value:
                conference.status = ConferenceStatus.IN_REVIEW.value
            session.commit()
        except Exception:
            session.rollback()
            conf = conf_repo.get_conference(conference_id)
            if conf:
                conf.search_running = False
                session.commit()
            raise

    @classmethod
    def _search_for_item_auto(
        cls,
        dev_repo: MedicalDevicesRepository,
        item: ConferenceItemEntity,
        candidate_limit: int,
    ) -> tuple[str, str, int, list[MedicalDeviceGroup], dict]:
        model_val = item.extra_model or item.extra_commercial_code
        brand_tokens = extract_brand_tokens(item.offered_brand)
        res = dev_repo.search_conference_auto(
            description=item.description,
            offered_brand=item.offered_brand,
            extra_manufacturer=item.extra_manufacturer,
            extra_model=model_val,
            candidate_limit=candidate_limit,
        )

        total_found = res["total_found"]
        head_tokens = res["head_tokens"]
        attempt_mode = res["attempt_mode"]
        is_generic_fallback = res["is_generic_fallback"]
        has_product_match = res["has_product_match"]

        if attempt_mode == "sem_termos_validos":
            status = ItemSearchStatus.INSUFFICIENT_MATCH.value
        elif total_found == 0:
            status = ItemSearchStatus.NOT_FOUND.value
        elif (
            is_generic_fallback
            or not has_product_match
            or (len(head_tokens) <= 1 and not brand_tokens and not model_val)
        ):
            status = ItemSearchStatus.INSUFFICIENT_MATCH.value
        else:
            status = ItemSearchStatus.CANDIDATES_AVAILABLE.value

        original_criteria = {
            "algorithm_version": AUTO_SEARCH_ALGORITHM_VERSION,
            "norm_version": DESC_NORM_VERSION,
            "head_tokens": head_tokens,
            "desc_tokens_all": res["all_tokens"],
            "primary_synonyms": res["primary_synonyms"],
            "brand_tokens": brand_tokens,
            "used_brand": (item.offered_brand or "").strip() or None,
            "extra_manufacturer": item.extra_manufacturer,
            "extra_model": item.extra_model,
            "extra_commercial_code": item.extra_commercial_code,
            "attempt_mode": attempt_mode,
            "strategies_used": res["strategies_used"],
            "traits": asdict(res["traits"]),
            "candidate_limit": candidate_limit,
        }
        comm_meta = res.get("commercial_resolution")
        if comm_meta and comm_meta.get("enabled"):
            original_criteria["commercial_resolution"] = comm_meta
        return (
            status,
            res["terms_used"],
            total_found,
            res["groups"],
            original_criteria,
        )

    @staticmethod
    def _candidate_snapshot_from_entity(c: ConferenceItemCandidateEntity) -> dict:
        return {
            "candidate_id": c.id,
            "rank_order": c.rank_order,
            "registration_number": c.registration_number,
            "process_number": c.process_number,
            "commercial_name": c.commercial_name,
            "technical_name": c.technical_name,
            "risk_class": c.risk_class,
            "holder_cnpj": c.holder_cnpj,
            "holder_name": c.holder_name,
            "validity_raw": c.validity_raw,
            "source_updated_at": c.source_updated_at,
            "match_evidences": json.loads(c.match_evidences_json),
        }

    @classmethod
    def _snapshot_legacy_search_if_needed(
        cls,
        *,
        conf_repo: ConferencesRepository,
        item: ConferenceItemEntity,
        conference_base_updated_at: Optional[str],
    ) -> None:
        if item.last_searched_at is None or item.last_search_event_id is not None:
            return
        existing = conf_repo.get_all_item_candidates(item.id)
        results_payload = [cls._candidate_snapshot_from_entity(c) for c in existing]
        legacy_event = ConferenceSearchEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            search_origin=SearchOrigin.PRE_HISTORY_SNAPSHOT.value,
            algorithm_version="legacy_snapshot_v0",
            search_status=item.search_status,
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_manufacturer_snapshot=item.extra_manufacturer,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            original_criteria_json=json.dumps(
                {"search_terms_used": item.search_terms_used},
                ensure_ascii=False,
            ),
            complementary_criteria_json=None,
            search_terms_used=item.search_terms_used,
            base_dataset_key="medical_devices" if conference_base_updated_at else None,
            base_source_updated_at=conference_base_updated_at,
            base_last_ingested_at=None,
            total_found=item.candidate_count,
            stored_candidates_count=len(existing),
            results_json=json.dumps(results_payload, ensure_ascii=False),
            search_error=item.search_error,
            searched_at=item.last_searched_at,
        )
        conf_repo.add_search_event(legacy_event)

    @classmethod
    def _persist_custom_search_result(
        cls,
        *,
        conf_repo: ConferencesRepository,
        item: ConferenceItemEntity,
        search_status: str,
        terms_used: str,
        total_found: int,
        candidates: list[ConferenceItemCandidateEntity],
        search_origin: str,
        algorithm_version: str,
        original_criteria: dict,
        complementary_criteria: Optional[dict],
        base_dataset_key: Optional[str],
        base_source_updated_at: Optional[str],
        base_last_ingested_at: Optional[str],
        conference_base_updated_at: Optional[str],
        search_error: Optional[str] = None,
    ) -> None:
        cls._snapshot_legacy_search_if_needed(
            conf_repo=conf_repo,
            item=item,
            conference_base_updated_at=conference_base_updated_at,
        )

        now = datetime.now(timezone.utc)
        item.search_status = search_status
        item.search_terms_used = terms_used
        item.search_error = search_error
        item.candidate_count = total_found
        item.candidates_brand_warning = None
        item.last_searched_at = now

        results_payload = [cls._candidate_snapshot_from_entity(c) for c in candidates]
        search_event = ConferenceSearchEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            search_origin=search_origin,
            algorithm_version=algorithm_version,
            search_status=search_status,
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_manufacturer_snapshot=item.extra_manufacturer,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            original_criteria_json=json.dumps(original_criteria, ensure_ascii=False),
            complementary_criteria_json=(
                json.dumps(complementary_criteria, ensure_ascii=False)
                if complementary_criteria is not None
                else None
            ),
            search_terms_used=terms_used,
            base_dataset_key=base_dataset_key,
            base_source_updated_at=base_source_updated_at,
            base_last_ingested_at=base_last_ingested_at,
            total_found=total_found,
            stored_candidates_count=len(candidates),
            results_json=json.dumps(results_payload, ensure_ascii=False),
            search_error=search_error,
            searched_at=now,
        )
        conf_repo.add_search_event(search_event)
        item.last_search_event_id = search_event.id
        conf_repo.replace_item_candidates(item.id, candidates)

    @classmethod
    def _persist_item_search_result(
        cls,
        *,
        conf_repo: ConferencesRepository,
        item: ConferenceItemEntity,
        search_status: str,
        terms_used: str,
        total_found: int,
        groups: list[MedicalDeviceGroup],
        search_origin: str,
        algorithm_version: str,
        original_criteria: dict,
        complementary_criteria: Optional[dict],
        base_meta: Optional[IngestionSummary],
        conference_base_updated_at: Optional[str],
    ) -> None:
        cls._snapshot_legacy_search_if_needed(
            conf_repo=conf_repo,
            item=item,
            conference_base_updated_at=conference_base_updated_at,
        )

        now = datetime.now(timezone.utc)
        item.search_status = search_status
        item.search_terms_used = terms_used
        item.search_error = None
        item.candidate_count = total_found
        item.candidates_brand_warning = None
        item.last_searched_at = now

        candidates: list[ConferenceItemCandidateEntity] = []
        for idx, grp in enumerate(groups, start=1):
            candidates.append(
                ConferenceItemCandidateEntity(
                    id=str(uuid4()),
                    item_id=item.id,
                    rank_order=idx,
                    registration_number=grp.registration_number,
                    process_number=grp.process_number,
                    commercial_name=grp.commercial_name,
                    technical_name=grp.technical_name,
                    risk_class=grp.risk_class,
                    holder_cnpj=grp.holder_cnpj,
                    holder_name=grp.holder_name,
                    manufacturers_json=json.dumps(
                        [
                            {
                                "manufacturer_name": m.manufacturer_name,
                                "manufacturer_country": m.manufacturer_country,
                            }
                            for m in grp.manufacturers
                        ],
                        ensure_ascii=False,
                    ),
                    models_json=json.dumps(grp.models, ensure_ascii=False),
                    publication_date=grp.publication_date,
                    validity_raw=grp.validity_raw,
                    validity_date=grp.validity_date,
                    is_indeterminate_validity=grp.is_indeterminate_validity,
                    source_updated_at=grp.source_updated_at,
                    match_evidences_json=json.dumps(
                        grp.match_evidences, ensure_ascii=False
                    ),
                    official_portal_url=grp.official_portal_url,
                    official_detail_url=grp.official_detail_url,
                    official_url_verified=grp.official_url_verified,
                )
            )

        results_payload = [cls._candidate_snapshot_from_entity(c) for c in candidates]
        search_event = ConferenceSearchEventEntity(
            id=str(uuid4()),
            conference_id=item.conference_id,
            item_id=item.id,
            search_origin=search_origin,
            algorithm_version=algorithm_version,
            search_status=search_status,
            item_description_snapshot=item.description,
            item_brand_snapshot=item.offered_brand,
            item_manufacturer_snapshot=item.extra_manufacturer,
            item_model_snapshot=item.extra_model or item.extra_commercial_code,
            original_criteria_json=json.dumps(original_criteria, ensure_ascii=False),
            complementary_criteria_json=(
                json.dumps(complementary_criteria, ensure_ascii=False)
                if complementary_criteria is not None
                else None
            ),
            search_terms_used=terms_used,
            base_dataset_key="medical_devices" if base_meta else None,
            base_source_updated_at=(
                base_meta.source_updated_at if base_meta else conference_base_updated_at
            ),
            base_last_ingested_at=(
                base_meta.last_ingested_at.isoformat() if base_meta else None
            ),
            total_found=total_found,
            stored_candidates_count=len(candidates),
            results_json=json.dumps(results_payload, ensure_ascii=False),
            search_error=None,
            searched_at=now,
        )
        conf_repo.add_search_event(search_event)
        item.last_search_event_id = search_event.id
        conf_repo.replace_item_candidates(item.id, candidates)

    @staticmethod
    def _format_custom_terms(criteria: DeviceSearchCriteria) -> str:
        parts = []
        for field_name, val in (
            ("q", criteria.query_text),
            ("nome_comercial", criteria.commercial_name),
            ("nome_tecnico", criteria.technical_name),
            ("registro", criteria.registration_number),
            ("detentor", criteria.holder),
            ("cnpj", criteria.holder_cnpj),
            ("fabricante", criteria.manufacturer),
            ("marca", criteria.brand),
            ("modelo", criteria.model),
        ):
            if val:
                parts.append(f"{field_name}=[{val}]")
        return "; ".join(parts)
