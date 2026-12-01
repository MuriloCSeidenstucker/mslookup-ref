from dataclasses import dataclass
from typing import Optional

from sqlalchemy import and_, column, func, or_, select, text
from sqlalchemy.orm import Session

from src.core.models.medical_devices import (
    DeviceManufacturer,
    IngestionSummary,
    MedicalDeviceGroup,
)
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
    MedicalDeviceModelEntity,
)
from src.utils.device_search_tokens import (
    build_official_urls,
    extract_brand_tokens,
    extract_general_tokens,
    normalize_digits,
    stem_pt_token,
)
from src.utils.normalizer import normalize_text


@dataclass
class DeviceSearchCriteria:
    query_text: Optional[str] = None
    commercial_name: Optional[str] = None
    technical_name: Optional[str] = None
    registration_number: Optional[str] = None
    holder: Optional[str] = None
    holder_cnpj: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    query_tokens_override: Optional[list[str]] = None
    page: int = 1
    page_size: int = 20

    def has_any_filter(self) -> bool:
        return any(
            [
                self.query_text,
                self.commercial_name,
                self.technical_name,
                self.registration_number,
                self.holder,
                self.holder_cnpj,
                self.manufacturer,
                self.brand,
                self.model,
            ]
        )


@dataclass
class DeviceSearchPage:
    total_registrations: int
    total_rows: int
    page: int
    page_size: int
    items: list[MedicalDeviceGroup]


class MedicalDevicesRepository:
    def __init__(self, session: Session):
        self.session = session
        self._fts_available_cache: Optional[bool] = None

    def get_metadata(
        self, dataset_key: str = "medical_devices"
    ) -> Optional[IngestionSummary]:
        row = self.session.get(IngestionMetadataEntity, dataset_key)
        if not row:
            return None
        return IngestionSummary(
            dataset_key=row.dataset_key,
            source_url=row.source_url,
            source_updated_at=row.source_updated_at,
            row_count=row.row_count,
            distinct_registrations=row.distinct_registrations,
            last_ingested_at=row.last_ingested_at,
        )

    def get_by_registration_number(
        self, registration_number: str
    ) -> Optional[MedicalDeviceGroup]:
        reg_digits = normalize_digits(registration_number)
        if not reg_digits:
            return None
        rows = (
            self.session.execute(
                select(MedicalDeviceEntity).where(
                    MedicalDeviceEntity.registration_number == reg_digits
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return None
        models_map = self._load_models_for_registrations({reg_digits})
        return self._rows_to_group(
            rows=rows,
            models=models_map.get(reg_digits, []),
            evidences=["numero_regularizacao_exato"],
        )

    def _can_use_fts(self) -> bool:
        if self._fts_available_cache is not None:
            return self._fts_available_cache
        bind = self.session.get_bind()
        if bind is None or bind.dialect.name != "sqlite":
            self._fts_available_cache = False
            return False
        has_fts = self.session.execute(
            text(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='medical_devices_fts'"
            )
        ).scalar()
        if not has_fts:
            self._fts_available_cache = False
            return False
        fts_count = (
            self.session.execute(
                text("SELECT COUNT(*) FROM medical_devices_fts_docsize")
            ).scalar()
            or 0
        )
        if fts_count == 0:
            self._fts_available_cache = False
            return False
        table_count = (
            self.session.execute(
                select(
                    func.count(MedicalDeviceEntity.id)  # pylint: disable=not-callable
                )
            ).scalar()
            or 0
        )
        self._fts_available_cache = fts_count == table_count
        return self._fts_available_cache

    @staticmethod
    def _fts_match_expr(tokens: list[str]) -> Optional[str]:
        clean_terms = [
            f'{{commercial_name_normalized technical_name_normalized}} : "{stem_pt_token(tok)}"*'
            for tok in tokens
            if tok and tok.isalnum()
        ]
        if not clean_terms:
            return None
        return " AND ".join(clean_terms)

    def _append_query_filters(
        self, filters: list, criteria: DeviceSearchCriteria
    ) -> None:
        q_tokens = (
            criteria.query_tokens_override
            if criteria.query_tokens_override is not None
            else extract_general_tokens(criteria.query_text)
        )
        if not q_tokens:
            return
        if self._can_use_fts():
            match_expr = self._fts_match_expr(q_tokens)
            if match_expr is not None:
                fts_subq = (
                    select(column("rowid"))
                    .select_from(text("medical_devices_fts"))
                    .where(
                        text("medical_devices_fts MATCH :fts_q").bindparams(
                            fts_q=match_expr
                        )
                    )
                )
                filters.append(MedicalDeviceEntity.id.in_(fts_subq))
            return
        for tok in q_tokens:
            stem = stem_pt_token(tok)
            filters.append(
                or_(
                    MedicalDeviceEntity.commercial_name_normalized.like(f"%{stem}%"),
                    MedicalDeviceEntity.technical_name_normalized.like(f"%{stem}%"),
                )
            )

    def _append_model_filters(self, filters: list, model_text: str) -> None:
        model_tokens = extract_general_tokens(model_text)
        model_regs = self._find_registrations_by_model_tokens(model_tokens)
        comm_clauses = [
            MedicalDeviceEntity.commercial_name_normalized.like(f"%{tok}%")
            for tok in model_tokens
        ]
        if model_regs and comm_clauses:
            filters.append(
                or_(
                    MedicalDeviceEntity.registration_number.in_(model_regs),
                    and_(*comm_clauses),
                )
            )
        elif model_regs:
            filters.append(MedicalDeviceEntity.registration_number.in_(model_regs))
        else:
            filters.extend(comm_clauses)

    def _build_filters(self, criteria: DeviceSearchCriteria) -> list:
        filters: list = []

        if criteria.registration_number:
            reg_digits = normalize_digits(criteria.registration_number)
            if reg_digits:
                filters.append(MedicalDeviceEntity.registration_number == reg_digits)

        if criteria.holder_cnpj:
            cnpj_digits = normalize_digits(criteria.holder_cnpj)
            if cnpj_digits:
                filters.append(MedicalDeviceEntity.holder_cnpj == cnpj_digits)

        stemmed_fields = (
            (criteria.commercial_name, MedicalDeviceEntity.commercial_name_normalized),
            (criteria.technical_name, MedicalDeviceEntity.technical_name_normalized),
        )
        for text_val, col in stemmed_fields:
            for tok in extract_general_tokens(text_val):
                filters.append(col.like(f"%{stem_pt_token(tok)}%"))

        for tok in extract_general_tokens(criteria.holder):
            filters.append(MedicalDeviceEntity.holder_name_normalized.like(f"%{tok}%"))

        for tok in extract_general_tokens(criteria.manufacturer):
            filters.append(
                func.coalesce(
                    MedicalDeviceEntity.manufacturer_name_normalized, ""
                ).like(f"%{tok}%")
            )

        self._append_query_filters(filters, criteria)

        if criteria.brand:
            for tok in extract_brand_tokens(criteria.brand):
                filters.append(
                    or_(
                        MedicalDeviceEntity.commercial_name_normalized.like(f"%{tok}%"),
                        MedicalDeviceEntity.holder_name_normalized.like(f"%{tok}%"),
                        func.coalesce(
                            MedicalDeviceEntity.manufacturer_name_normalized, ""
                        ).like(f"%{tok}%"),
                    )
                )

        if criteria.model:
            self._append_model_filters(filters, criteria.model)

        return filters

    def _find_registrations_by_model_tokens(self, tokens: list[str]) -> set[str]:
        if not tokens:
            return set()
        has_models = self.session.execute(
            select(MedicalDeviceModelEntity.id).limit(1)
        ).scalar()
        if not has_models:
            return set()
        stmt = select(MedicalDeviceModelEntity.registration_number)
        for tok in tokens:
            stmt = stmt.where(
                MedicalDeviceModelEntity.model_description_normalized.like(f"%{tok}%")
            )
        return set(self.session.execute(stmt.distinct().limit(500)).scalars().all())

    def _load_models_for_registrations(
        self, registrations: set[str], limit_per_reg: int = 25
    ) -> dict[str, list[str]]:
        if not registrations:
            return {}
        rows = self.session.execute(
            select(
                MedicalDeviceModelEntity.registration_number,
                MedicalDeviceModelEntity.model_description,
            ).where(MedicalDeviceModelEntity.registration_number.in_(registrations))
        ).all()
        grouped: dict[str, list[str]] = {}
        for reg, desc in rows:
            lst = grouped.setdefault(reg, [])
            if len(lst) < limit_per_reg and desc not in lst:
                lst.append(desc)
        return grouped

    def _fetch_page_rows(
        self, page_regs: list[str]
    ) -> dict[str, list[MedicalDeviceEntity]]:
        rows = (
            self.session.execute(
                select(MedicalDeviceEntity)
                .where(MedicalDeviceEntity.registration_number.in_(page_regs))
                .order_by(
                    MedicalDeviceEntity.registration_number, MedicalDeviceEntity.id
                )
            )
            .scalars()
            .all()
        )
        grouped_rows: dict[str, list[MedicalDeviceEntity]] = {}
        for row in rows:
            grouped_rows.setdefault(row.registration_number, []).append(row)
        return grouped_rows

    def search(self, criteria: DeviceSearchCriteria) -> DeviceSearchPage:
        filters = self._build_filters(criteria)
        if not filters:
            return DeviceSearchPage(
                total_registrations=0,
                total_rows=0,
                page=criteria.page,
                page_size=criteria.page_size,
                items=[],
            )

        total_rows = (
            self.session.execute(
                select(
                    func.count(MedicalDeviceEntity.id)  # pylint: disable=not-callable
                ).where(*filters)
            ).scalar()
            or 0
        )
        total_regs = (
            self.session.execute(
                select(
                    func.count(  # pylint: disable=not-callable
                        func.distinct(MedicalDeviceEntity.registration_number)
                    )
                ).where(*filters)
            ).scalar()
            or 0
        )
        if total_regs == 0:
            return DeviceSearchPage(
                total_registrations=0,
                total_rows=0,
                page=criteria.page,
                page_size=criteria.page_size,
                items=[],
            )

        offset = (criteria.page - 1) * criteria.page_size
        page_regs = list(
            self.session.execute(
                select(MedicalDeviceEntity.registration_number)
                .where(*filters)
                .group_by(MedicalDeviceEntity.registration_number)
                .order_by(
                    func.min(MedicalDeviceEntity.commercial_name_normalized),
                    MedicalDeviceEntity.registration_number,
                )
                .offset(offset)
                .limit(criteria.page_size)
            )
            .scalars()
            .all()
        )
        if not page_regs:
            return DeviceSearchPage(
                total_registrations=total_regs,
                total_rows=total_rows,
                page=criteria.page,
                page_size=criteria.page_size,
                items=[],
            )

        grouped_rows = self._fetch_page_rows(page_regs)
        models_map = self._load_models_for_registrations(set(page_regs))
        items = [
            self._rows_to_group(
                grouped_rows[reg],
                models_map.get(reg, []),
                self._build_evidences(
                    grouped_rows[reg], models_map.get(reg, []), criteria
                ),
            )
            for reg in page_regs
            if grouped_rows.get(reg)
        ]

        items.sort(
            key=lambda g: self._rank_group(g, criteria),
        )

        return DeviceSearchPage(
            total_registrations=total_regs,
            total_rows=total_rows,
            page=criteria.page,
            page_size=criteria.page_size,
            items=items,
        )

    @staticmethod
    def _rank_group(group: MedicalDeviceGroup, criteria: DeviceSearchCriteria) -> tuple:
        phrase = normalize_text(
            criteria.query_text
            or criteria.commercial_name
            or criteria.technical_name
            or ""
        )
        comm_norm = normalize_text(group.commercial_name) or ""
        tech_norm = normalize_text(group.technical_name) or ""
        if phrase and comm_norm == phrase:
            tier = 0
        elif phrase and phrase in comm_norm:
            tier = 1
        elif phrase and tech_norm == phrase:
            tier = 2
        elif phrase and phrase in tech_norm:
            tier = 3
        else:
            tier = 4
        return (tier, comm_norm, group.registration_number)

    @staticmethod
    def _brand_evidence(
        brand: Optional[str], rows: list[MedicalDeviceEntity]
    ) -> Optional[str]:
        b_tokens = extract_brand_tokens(brand) if brand else []
        if not b_tokens:
            return None
        head = rows[0]
        places: list[str] = []
        if all(t in head.commercial_name_normalized for t in b_tokens):
            places.append("nome_comercial")
        if all(t in head.holder_name_normalized for t in b_tokens):
            places.append("detentor")
        if any(
            r.manufacturer_name_normalized
            and all(t in r.manufacturer_name_normalized for t in b_tokens)
            for r in rows
        ):
            places.append("fabricante")
        return ("marca_em:" + "+".join(places)) if places else None

    @classmethod
    def _build_evidences(
        cls,
        rows: list[MedicalDeviceEntity],
        models: list[str],
        criteria: DeviceSearchCriteria,
    ) -> list[str]:
        head = rows[0]
        evidences: list[str] = []

        if (
            criteria.registration_number
            and normalize_digits(criteria.registration_number)
            == head.registration_number
        ):
            evidences.append("numero_regularizacao_exato")

        if (
            criteria.holder_cnpj
            and normalize_digits(criteria.holder_cnpj) == head.holder_cnpj
        ):
            evidences.append("cnpj_detentor_exato")

        phrase = normalize_text(
            criteria.query_text
            or criteria.commercial_name
            or criteria.technical_name
            or ""
        )
        if phrase and phrase in head.commercial_name_normalized:
            evidences.append("frase_exata_nome_comercial")
        if phrase and phrase in head.technical_name_normalized:
            evidences.append("frase_exata_nome_tecnico")

        q_tokens = (
            criteria.query_tokens_override
            if criteria.query_tokens_override is not None
            else extract_general_tokens(criteria.query_text)
        )
        if q_tokens and not any(e.startswith("frase_exata") for e in evidences):
            evidences.append(f"tokens_produto({','.join(q_tokens)})")

        brand_ev = cls._brand_evidence(criteria.brand, rows)
        if brand_ev:
            evidences.append(brand_ev)

        if criteria.manufacturer:
            evidences.append("fabricante_correspondente")
        if criteria.holder:
            evidences.append("detentor_correspondente")

        if criteria.model:
            model_norm = normalize_text(criteria.model) or ""
            if any(model_norm in (normalize_text(m) or "") for m in models):
                evidences.append("modelo_em_base_modelos")
            elif model_norm and model_norm in head.commercial_name_normalized:
                evidences.append("modelo_em_nome_comercial")

        return evidences or ["criterio_correspondente"]

    @staticmethod
    def _rows_to_group(
        rows: list[MedicalDeviceEntity],
        models: list[str],
        evidences: list[str],
    ) -> MedicalDeviceGroup:
        head = rows[0]
        manufacturers: list[DeviceManufacturer] = []
        seen_mfg: set[tuple[Optional[str], Optional[str]]] = set()
        for r in rows:
            pair = (r.manufacturer_name, r.manufacturer_country)
            if pair not in seen_mfg and (r.manufacturer_name or r.manufacturer_country):
                seen_mfg.add(pair)
                manufacturers.append(
                    DeviceManufacturer(
                        manufacturer_name=r.manufacturer_name,
                        manufacturer_country=r.manufacturer_country,
                    )
                )

        portal_url, detail_url, verified = build_official_urls(
            head.process_number, head.registration_number
        )
        return MedicalDeviceGroup(
            registration_number=head.registration_number,
            process_number=head.process_number,
            commercial_name=head.commercial_name,
            technical_name=head.technical_name,
            risk_class=head.risk_class,
            holder_cnpj=head.holder_cnpj,
            holder_name=head.holder_name,
            publication_date=(
                head.publication_date.isoformat() if head.publication_date else None
            ),
            validity_raw=head.validity_raw,
            validity_date=(
                head.validity_date.isoformat() if head.validity_date else None
            ),
            is_indeterminate_validity=head.is_indeterminate_validity,
            source_updated_at=head.source_updated_at,
            manufacturers=manufacturers,
            models=models,
            match_evidences=evidences,
            official_portal_url=portal_url,
            official_detail_url=detail_url,
            official_url_verified=verified,
        )
