import json
import threading
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import (
    ConferenceItemNotFoundError,
    ConferenceNotFoundError,
    InvalidFilterError,
)
from src.core.models.conferences import ConferenceStatus, ItemSearchStatus
from src.core.models.medical_devices import MedicalDeviceGroup
from src.infra.db.entities.conference_entity import (
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
)
from src.infra.db.settings.connection import get_engine
from src.repositories.conferences_repository import ConferencesRepository
from src.repositories.medical_devices_repository import (
    DeviceSearchCriteria,
    MedicalDevicesRepository,
)
from src.services.conference_service import ConferenceService
from src.utils.device_search_tokens import extract_brand_tokens, extract_product_tokens
from src.utils.normalizer import normalize_text

DEFAULT_STORED_CANDIDATES_LIMIT = 50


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
            targets = [i for i in all_items if i.id in id_set]
        elif only_selected:
            targets = [i for i in all_items if i.selected_for_search]
        else:
            targets = all_items

        if not targets:
            raise InvalidFilterError("Nenhum item selecionado para pesquisa.")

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

        has_custom = any(
            [
                query_text,
                commercial_name,
                technical_name,
                registration_number,
                holder,
                holder_cnpj,
                manufacturer,
                brand,
                model,
            ]
        )

        if has_custom:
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
            page_result = self.__dev_repo.search(criteria)
            total_found = page_result.total_registrations
            groups = page_result.items
            if total_found == 0:
                status = ItemSearchStatus.NOT_FOUND.value
            else:
                status = ItemSearchStatus.CANDIDATES_AVAILABLE.value
            terms_used = self._format_custom_terms(criteria)
        else:
            status, terms_used, total_found, groups = self._search_for_item_auto(
                self.__dev_repo, item, candidate_limit
            )

        self._persist_item_search_result(
            conf_repo=self.__conf_repo,
            item=item,
            search_status=status,
            terms_used=terms_used,
            total_found=total_found,
            groups=groups,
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

        cache: dict[tuple, tuple[str, str, int, list[MedicalDeviceGroup]]] = {}
        try:
            for idx, item_id in enumerate(target_ids, start=1):
                item = conf_repo.get_item(conference_id, item_id)
                if not item:
                    continue
                item.search_status = ItemSearchStatus.SEARCHING.value
                sig = (
                    normalize_text(item.description) or "",
                    normalize_text(item.offered_brand) or "",
                    normalize_text(item.extra_manufacturer) or "",
                    normalize_text(item.extra_model or item.extra_commercial_code)
                    or "",
                )
                try:
                    if sig in cache:
                        status, terms_used, total_found, groups = cache[sig]
                    else:
                        status, terms_used, total_found, groups = (
                            cls._search_for_item_auto(dev_repo, item, candidate_limit)
                        )
                        cache[sig] = (status, terms_used, total_found, groups)

                    cls._persist_item_search_result(
                        conf_repo=conf_repo,
                        item=item,
                        search_status=status,
                        terms_used=terms_used,
                        total_found=total_found,
                        groups=groups,
                    )
                except Exception as exc:
                    item.search_status = ItemSearchStatus.SEARCH_ERROR.value
                    item.search_error = str(exc)
                    item.last_searched_at = datetime.now(timezone.utc)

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

    @staticmethod
    def _search_for_item_auto(
        dev_repo: MedicalDevicesRepository,
        item: ConferenceItemEntity,
        candidate_limit: int,
    ) -> tuple[str, str, int, list[MedicalDeviceGroup]]:
        desc_tokens = extract_product_tokens(item.description)
        brand_tokens = extract_brand_tokens(item.offered_brand)
        model_val = item.extra_model or item.extra_commercial_code

        if not desc_tokens and not brand_tokens and not model_val:
            return (
                ItemSearchStatus.INSUFFICIENT_MATCH.value,
                "sem_termos_validos",
                0,
                [],
            )

        mode = "completo"
        used_tokens = desc_tokens[:4]
        used_brand = item.offered_brand

        page_res = dev_repo.search(
            DeviceSearchCriteria(
                query_tokens_override=used_tokens,
                brand=used_brand,
                manufacturer=item.extra_manufacturer,
                model=model_val,
                page=1,
                page_size=candidate_limit,
            )
        )

        if page_res.total_registrations == 0 and model_val:
            mode = "sem_modelo"
            page_res = dev_repo.search(
                DeviceSearchCriteria(
                    query_tokens_override=used_tokens,
                    brand=used_brand,
                    manufacturer=item.extra_manufacturer,
                    page=1,
                    page_size=candidate_limit,
                )
            )

        if page_res.total_registrations == 0 and len(used_tokens) > 2:
            mode = "reduzido_2_tokens"
            used_tokens = desc_tokens[:2]
            page_res = dev_repo.search(
                DeviceSearchCriteria(
                    query_tokens_override=used_tokens,
                    brand=used_brand,
                    manufacturer=item.extra_manufacturer,
                    page=1,
                    page_size=candidate_limit,
                )
            )

        if page_res.total_registrations == 0 and desc_tokens and brand_tokens:
            mode = "nucleo_com_marca"
            used_tokens = [desc_tokens[0]]
            page_res = dev_repo.search(
                DeviceSearchCriteria(
                    query_tokens_override=used_tokens,
                    brand=used_brand,
                    manufacturer=item.extra_manufacturer,
                    page=1,
                    page_size=candidate_limit,
                )
            )

        if page_res.total_registrations == 0 and brand_tokens and desc_tokens:
            mode = "sem_marca_produto"
            used_tokens = desc_tokens[:4]
            used_brand = None
            page_res = dev_repo.search(
                DeviceSearchCriteria(
                    query_tokens_override=used_tokens,
                    manufacturer=item.extra_manufacturer,
                    page=1,
                    page_size=candidate_limit,
                )
            )
            if page_res.total_registrations == 0 and len(desc_tokens) > 1:
                mode = "nucleo_sem_marca"
                used_tokens = [desc_tokens[0]]
                page_res = dev_repo.search(
                    DeviceSearchCriteria(
                        query_tokens_override=used_tokens,
                        page=1,
                        page_size=candidate_limit,
                    )
                )

        if (
            page_res.total_registrations == 0
            and len(desc_tokens) > 1
            and mode == "completo"
        ):
            mode = "nucleo_1_token"
            used_tokens = [desc_tokens[0]]
            page_res = dev_repo.search(
                DeviceSearchCriteria(
                    query_tokens_override=used_tokens,
                    brand=used_brand,
                    page=1,
                    page_size=candidate_limit,
                )
            )

        if page_res.total_registrations == 0:
            status = ItemSearchStatus.NOT_FOUND.value
        elif mode in {
            "sem_marca_produto",
            "nucleo_sem_marca",
            "nucleo_1_token",
            "reduzido_2_tokens",
        }:
            status = ItemSearchStatus.INSUFFICIENT_MATCH.value
        elif len(desc_tokens) <= 1 and not brand_tokens:
            status = ItemSearchStatus.INSUFFICIENT_MATCH.value
        else:
            status = ItemSearchStatus.CANDIDATES_AVAILABLE.value

        terms_str = f"produto=[{', '.join(used_tokens)}]"
        if used_brand:
            terms_str += f"; marca=[{used_brand}]"
        if mode != "completo":
            terms_str += f"; modo={mode}"

        return status, terms_str, page_res.total_registrations, page_res.items

    @staticmethod
    def _persist_item_search_result(
        *,
        conf_repo: ConferencesRepository,
        item: ConferenceItemEntity,
        search_status: str,
        terms_used: str,
        total_found: int,
        groups: list[MedicalDeviceGroup],
    ) -> None:
        item.search_status = search_status
        item.search_terms_used = terms_used
        item.search_error = None
        item.candidate_count = total_found
        item.last_searched_at = datetime.now(timezone.utc)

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
