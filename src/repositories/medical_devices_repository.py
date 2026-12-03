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
from src.repositories.device_brand_index import get_brand_vocab_index
from src.services.commercial_search_bridge_service import (
    CommercialSearchBridgeService,
    CommercialSearchContext,
    is_commercial_integration_enabled,
)
from src.utils.device_search_tokens import (
    TOKEN_RE,
    build_official_urls,
    expand_head_synonyms,
    extract_brand_tokens,
    extract_general_tokens,
    extract_product_tokens_v2,
    extract_technical_traits,
    normalize_digits,
    stem_pt_token,
    tokens_match_stem,
    trait_compatibility,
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

    def _rank_candidates_before_pagination(
        self,
        filters: list,
        criteria: DeviceSearchCriteria,
        total_regs: int,
        offset: int,
    ) -> list[str]:
        if total_regs > 2500 and offset >= 2500:
            return list(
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

        rows = self.session.execute(
            select(
                MedicalDeviceEntity.registration_number,
                func.min(MedicalDeviceEntity.commercial_name_normalized),
                func.min(MedicalDeviceEntity.technical_name_normalized),
            )
            .where(*filters)
            .group_by(MedicalDeviceEntity.registration_number)
            .limit(2500)
        ).all()

        phrase = normalize_text(
            criteria.query_text
            or criteria.commercial_name
            or criteria.technical_name
            or ""
        )
        raw_q_tokens = (
            list(criteria.query_tokens_override)
            if criteria.query_tokens_override is not None
            else extract_general_tokens(
                criteria.query_text
                or criteria.commercial_name
                or criteria.technical_name
            )
        )
        q_stems = [stem_pt_token(t) for t in raw_q_tokens if t]
        req_traits = extract_technical_traits(
            criteria.query_text or criteria.commercial_name
        )
        b_tokens = extract_brand_tokens(criteria.brand) if criteria.brand else []

        def reg_rank_key(row: tuple) -> tuple:
            reg, comm_val, tech_val = row
            comm_norm = comm_val or ""
            tech_norm = tech_val or ""
            c_toks = tuple(TOKEN_RE.findall(comm_norm))
            a_toks = c_toks + tuple(TOKEN_RE.findall(tech_norm))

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

            cov_comm = sum(1 for st in q_stems if tokens_match_stem(c_toks, st))
            cov_all = sum(1 for st in q_stems if tokens_match_stem(a_toks, st))
            cand_traits = extract_technical_traits(f"{comm_norm} {tech_norm}")
            t_match, t_contra, _ = trait_compatibility(req_traits, cand_traits)
            brand_in_comm = (
                0
                if (b_tokens and all(tokens_match_stem(c_toks, bt) for bt in b_tokens))
                else 1
            )
            extra_words = max(0, len(c_toks) - cov_comm - len(b_tokens))
            return (
                tier,
                -cov_comm,
                -cov_all,
                t_contra,
                -t_match,
                brand_in_comm,
                extra_words,
                comm_norm,
                reg,
            )

        ranked_regs = [r[0] for r in sorted(rows, key=reg_rank_key)]
        return ranked_regs[offset : offset + criteria.page_size]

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
        page_regs = self._rank_candidates_before_pagination(
            filters, criteria, total_regs, offset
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
        order_pos = {reg: idx for idx, reg in enumerate(page_regs)}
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

        items.sort(key=lambda g: order_pos.get(g.registration_number, 999999))

        return DeviceSearchPage(
            total_registrations=total_regs,
            total_rows=total_rows,
            page=criteria.page,
            page_size=criteria.page_size,
            items=items,
        )

    def _query_product_pool(
        self,
        tokens: list[str],
        *,
        operator: str = "AND",
        limit: int = 300,
    ) -> list[tuple[str, float]]:
        clean_stems = [stem_pt_token(tok) for tok in tokens if tok and tok.isalnum()]
        if not clean_stems:
            return []

        if self._can_use_fts():
            expr = f" {operator} ".join(
                f'{{commercial_name_normalized technical_name_normalized}} : "{st}"*'
                for st in clean_stems
            )
            sql = text(
                """
                SELECT md.registration_number, MIN(f.score) AS best_score
                FROM (
                    SELECT rowid, bm25(medical_devices_fts, 4.0, 2.5, 1.0, 1.0) AS score
                    FROM medical_devices_fts
                    WHERE medical_devices_fts MATCH :expr
                    ORDER BY score ASC
                    LIMIT 2500
                ) AS f
                JOIN medical_devices md ON md.id = f.rowid
                GROUP BY md.registration_number
                ORDER BY best_score ASC
                LIMIT :lim
                """
            )
            return [
                (r[0], float(r[1]))
                for r in self.session.execute(
                    sql, {"expr": expr, "lim": limit}
                ).fetchall()
            ]

        term_clauses = [
            or_(
                MedicalDeviceEntity.commercial_name_normalized.like(f"%{st}%"),
                MedicalDeviceEntity.technical_name_normalized.like(f"%{st}%"),
            )
            for st in clean_stems
        ]
        cond = and_(*term_clauses) if operator == "AND" else or_(*term_clauses)
        regs = (
            self.session.execute(
                select(MedicalDeviceEntity.registration_number)
                .where(cond)
                .group_by(MedicalDeviceEntity.registration_number)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [(r, 0.0) for r in regs]

    def search_conference_auto(
        self,
        *,
        description: str,
        offered_brand: Optional[str] = None,
        extra_manufacturer: Optional[str] = None,
        extra_model: Optional[str] = None,
        candidate_limit: int = 50,
        use_commercial_integration: Optional[bool] = None,
        commercial_allowed_sources: Optional[set[str]] = None,
        use_contextual_holder_manufacturer: bool = False,
    ) -> dict:
        head_tokens, all_tokens = extract_product_tokens_v2(description)
        req_traits = extract_technical_traits(description)
        brand_clean = (offered_brand or "").strip() or None
        b_tokens = extract_brand_tokens(brand_clean) if brand_clean else []
        primary_syns, syn_all = expand_head_synonyms(head_tokens)

        commercial_enabled = is_commercial_integration_enabled(
            use_commercial_integration
        )
        comm_ctx = CommercialSearchContext(
            enabled=commercial_enabled, tables_available=False
        )

        if not head_tokens and not all_tokens and not b_tokens and not extra_model:
            return {
                "total_found": 0,
                "groups": [],
                "attempt_mode": "sem_termos_validos",
                "terms_used": "sem_termos_validos",
                "is_generic_fallback": False,
                "has_product_match": False,
                "head_tokens": [],
                "all_tokens": [],
                "primary_synonyms": [],
                "strategies_used": [],
                "traits": req_traits,
                "commercial_resolution": comm_ctx.to_audit_metadata(),
            }

        brand_idx = get_brand_vocab_index(self.session)
        exact_b, compact_b, approx_b = brand_idx.resolve_brand(brand_clean)
        all_b_regs = exact_b | compact_b | approx_b

        if brand_clean and not all_b_regs and extra_manufacturer:
            ex_m, cp_m, ap_m = brand_idx.resolve_brand(extra_manufacturer)
            exact_b, compact_b, approx_b = ex_m, cp_m, ap_m
            all_b_regs = exact_b | compact_b | approx_b

        if commercial_enabled:
            comm_ctx = CommercialSearchBridgeService(
                self.session
            ).resolve_for_medical_device_search(
                offered_brand=brand_clean,
                extra_manufacturer=extra_manufacturer,
                allowed_sources=commercial_allowed_sources,
                use_contextual_holder_manufacturer=use_contextual_holder_manufacturer,
                explicit_flag=True,
            )

        comm_all_regs = comm_ctx.all_regs
        combined_brand_regs = all_b_regs | comm_all_regs

        pool_bm25: dict[str, float] = {}
        strategies_used: list[str] = []

        def add_hits(hits_list: list[tuple[str, float]], tag: str) -> None:
            if hits_list:
                strategies_used.append(tag)
            for reg, sc in hits_list:
                if reg not in pool_bm25 or sc < pool_bm25[reg]:
                    pool_bm25[reg] = sc

        if brand_clean and combined_brand_regs:
            if len(combined_brand_regs) <= 1500:
                if len(head_tokens) >= 2:
                    add_hits(
                        brand_idx.match_in_memory(
                            combined_brand_regs, head_tokens[:4], operator="AND"
                        ),
                        "brand_and_4",
                    )
                    if len(pool_bm25) < 10:
                        add_hits(
                            brand_idx.match_in_memory(
                                combined_brand_regs, head_tokens[:2], operator="AND"
                            ),
                            "brand_and_2",
                        )
                if primary_syns and (
                    len(pool_bm25) < 30 or len(combined_brand_regs) <= 120
                ):
                    add_hits(
                        brand_idx.match_in_memory(
                            combined_brand_regs, primary_syns[:5], operator="OR"
                        ),
                        "brand_head_or",
                    )
                if len(pool_bm25) < 10 and syn_all:
                    add_hits(
                        brand_idx.match_in_memory(
                            combined_brand_regs, syn_all[:6], operator="OR"
                        ),
                        "brand_syn_or",
                    )
            else:
                for tag, toks, op in (
                    ("brand_and_4", head_tokens[:4], "AND"),
                    ("brand_and_2", head_tokens[:2], "AND"),
                ):
                    if len(toks) >= 2 and (tag == "brand_and_4" or len(pool_bm25) < 10):
                        raw_fts = self._query_product_pool(
                            toks, operator=op, limit=1000
                        )
                        add_hits(
                            [(r, sc) for r, sc in raw_fts if r in combined_brand_regs],
                            tag,
                        )
                if len(pool_bm25) < 30 and primary_syns:
                    raw_fts = self._query_product_pool(
                        primary_syns[:5], operator="OR", limit=1500
                    )
                    add_hits(
                        [(r, sc) for r, sc in raw_fts if r in combined_brand_regs],
                        "brand_head_or",
                    )

            if all_b_regs and len(all_b_regs) <= 120 and len(pool_bm25) < 25:
                for reg in all_b_regs:
                    pool_bm25.setdefault(reg, 0.0)
                strategies_used.append("brand_portfolio")

        is_generic_fb = False
        if len(pool_bm25) < 3:
            is_generic_fb = bool(brand_clean) and not bool(combined_brand_regs)
            if len(head_tokens) >= 2:
                add_hits(
                    self._query_product_pool(
                        head_tokens[:4], operator="AND", limit=300
                    ),
                    "prod_and_4",
                )
            if len(pool_bm25) < 5 and len(head_tokens) >= 2:
                add_hits(
                    self._query_product_pool(
                        head_tokens[:2], operator="AND", limit=300
                    ),
                    "prod_and_2",
                )
            if len(pool_bm25) < 5 and primary_syns:
                add_hits(
                    self._query_product_pool(
                        primary_syns[:3], operator="OR", limit=250
                    ),
                    "prod_syn_or",
                )
            if len(pool_bm25) == 0 and extra_model:
                model_regs = self._find_registrations_by_model_tokens(
                    extract_general_tokens(extra_model)
                )
                if model_regs:
                    add_hits([(r, 0.0) for r in model_regs], "model_fallback")

        if not pool_bm25:
            return {
                "total_found": 0,
                "groups": [],
                "attempt_mode": "not_found",
                "terms_used": self._format_auto_terms(
                    head_tokens, brand_clean, "not_found"
                ),
                "is_generic_fallback": is_generic_fb,
                "has_product_match": False,
                "head_tokens": head_tokens,
                "all_tokens": all_tokens,
                "primary_synonyms": primary_syns,
                "strategies_used": strategies_used,
                "traits": req_traits,
                "commercial_resolution": comm_ctx.to_audit_metadata(),
            }

        stem_primary = [stem_pt_token(t) for t in primary_syns[:4]]
        stem_head = [stem_pt_token(t) for t in head_tokens[:6]]
        stem_all = [stem_pt_token(t) for t in all_tokens[:10]]
        stem_syn = [stem_pt_token(t) for t in syn_all[:6] if t not in head_tokens]

        reg_scores: dict[str, tuple[tuple, list[str], bool]] = {}

        def score_reg(reg: str) -> tuple:
            cached_score = reg_scores.get(reg)
            if cached_score is not None:
                return cached_score[0]

            entry = brand_idx.reg_data.get(reg)
            if entry is None:
                return (3, 1, 1, 0, 0, 0, 0, 0, 0, 1, 0.0, "", reg)

            b_tier_base = (
                0
                if reg in exact_b
                else (1 if reg in compact_b else (2 if reg in approx_b else 3))
            )
            c_toks = entry["comm_toks"]
            a_toks = entry["all_toks"]

            matched_head_comm = [
                tok
                for tok, st in zip(head_tokens[:6], stem_head)
                if tokens_match_stem(c_toks, st)
            ]
            head_cov_comm = len(matched_head_comm)
            head_cov_all = sum(1 for st in stem_head if tokens_match_stem(a_toks, st))
            syn_cov_comm = sum(1 for st in stem_syn if tokens_match_stem(c_toks, st))
            syn_cov_all = sum(1 for st in stem_syn if tokens_match_stem(a_toks, st))
            prim_hit = (
                1 if any(tokens_match_stem(a_toks, st) for st in stem_primary) else 0
            )
            any_prod_match = head_cov_all > 0 or syn_cov_all > 0 or prim_hit > 0

            weighted_comm = head_cov_comm * 2 + syn_cov_comm
            weighted_all = head_cov_all * 2 + syn_cov_all

            cand_traits = brand_idx.get_traits(reg)
            t_match, t_contra, t_evs = trait_compatibility(req_traits, cand_traits)

            b_tier: float = float(b_tier_base)
            if (
                commercial_enabled
                and b_tier_base == 3
                and any_prod_match
                and t_contra == 0
            ):
                if reg in comm_ctx.official_regs:
                    b_tier = 1.5
                elif reg in comm_ctx.unverified_regs:
                    b_tier = 2.3

            cov_all = sum(1 for st in stem_all if tokens_match_stem(a_toks, st))
            extra_words = max(
                0, entry["comm_word_count"] - head_cov_comm - len(b_tokens)
            )
            brand_in_comm = (
                0
                if (b_tokens and all(tokens_match_stem(c_toks, bt) for bt in b_tokens))
                else 1
            )

            key = (
                b_tier,
                0 if any_prod_match else 1,
                0 if prim_hit else 1,
                -weighted_comm,
                -weighted_all,
                t_contra,
                -t_match,
                -cov_all,
                extra_words,
                brand_in_comm,
                round(pool_bm25.get(reg, 0.0), 3),
                entry["comm"],
                reg,
            )

            evidences: list[str] = []
            if head_tokens:
                matched_all = [
                    tok
                    for tok, st in zip(head_tokens[:6], stem_head)
                    if tokens_match_stem(a_toks, st)
                ]
                if matched_all:
                    evidences.append(f"tokens_produto({','.join(matched_all)})")
            if syn_cov_all > 0:
                matched_syn = [
                    tok
                    for tok, st in zip(
                        [t for t in syn_all[:6] if t not in head_tokens], stem_syn
                    )
                    if tokens_match_stem(a_toks, st)
                ]
                if matched_syn:
                    evidences.append(f"sinonimos_produto({','.join(matched_syn)})")

            places = brand_idx.brand_field_places(reg, brand_clean)
            if reg in exact_b:
                evidences.append(
                    "marca_em:" + "+".join(places) if places else "marca_correspondente"
                )
            elif reg in compact_b:
                evidences.append(
                    "marca_variante_normalizada:"
                    + ("+".join(places) if places else "cadastro")
                )
            elif reg in approx_b:
                evidences.append("marca_aproximada")
            elif brand_clean:
                evidences.append("fallback_produto_sem_marca")

            evidences.extend(t_evs)
            if commercial_enabled:
                for c_ev in comm_ctx.reg_evidences.get(reg, ()):
                    if c_ev not in evidences:
                        evidences.append(c_ev)
            if not any_prod_match and reg in all_b_regs:
                evidences.append("portfolio_marca")

            reg_scores[reg] = (key, evidences, any_prod_match)
            return key

        ranked_regs = sorted(pool_bm25.keys(), key=score_reg)
        top_regs = ranked_regs[:candidate_limit]
        grouped_rows = self._fetch_page_rows(top_regs)
        models_map = self._load_models_for_registrations(set(top_regs))

        groups = [
            self._rows_to_group(
                grouped_rows[reg],
                models_map.get(reg, []),
                reg_scores[reg][1] or ["criterio_correspondente"],
            )
            for reg in top_regs
            if grouped_rows.get(reg)
        ]

        any_top_prod_match = any(reg_scores[reg][2] for reg in top_regs)
        mode_str = "+".join(strategies_used) if strategies_used else "not_found"
        return {
            "total_found": len(ranked_regs),
            "groups": groups,
            "attempt_mode": mode_str,
            "terms_used": self._format_auto_terms(head_tokens, brand_clean, mode_str),
            "is_generic_fallback": is_generic_fb,
            "has_product_match": any_top_prod_match,
            "head_tokens": head_tokens,
            "all_tokens": all_tokens,
            "primary_synonyms": primary_syns,
            "strategies_used": strategies_used,
            "traits": req_traits,
            "commercial_resolution": comm_ctx.to_audit_metadata(),
        }

    @staticmethod
    def _format_auto_terms(
        head_tokens: list[str], brand: Optional[str], mode: str
    ) -> str:
        terms = f"produto=[{', '.join(head_tokens[:6])}]"
        if brand:
            terms += f"; marca=[{brand}]"
        if mode:
            terms += f"; modo={mode}"
        return terms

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
