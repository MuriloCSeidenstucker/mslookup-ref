# pylint: disable=not-callable
import math
import threading
import time
from dataclasses import dataclass, field
from weakref import WeakKeyDictionary

from sqlalchemy import Engine, func, inspect, select, text
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import CommercialKnowledgeUnavailableError
from src.core.models.commercial_knowledge import (
    CommercialResolutionResult,
    KnowledgeSource,
    VerificationStatus,
)
from src.core.models.pharmaceutical import (
    ComparisonAttributeStatus,
    PharmaceuticalComparisonResult,
    PharmaceuticalProfile,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import DrugPresentationEntity
from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)
from src.services.drug_presentation_ingestion_service import (
    deserialize_pharmaceutical_profile,
)
from src.services.pharmaceutical_comparator_service import (
    PharmaceuticalComparatorService,
)
from src.services.pharmaceutical_conversion_service import (
    PharmaceuticalConversionService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_vocabulary_service import (
    SALT_OR_ESTER_TOKENS,
    PharmaceuticalVocabularyService,
    _normalize_ingredient_part,
    _split_top_level_ingredients,
    _tokenize,
)
from src.utils.normalizer import normalize_text


@dataclass(frozen=True)
class DrugIndexEntry:
    registration_number: str
    product_name: str
    product_name_normalized: str
    active_ingredient: str | None
    active_ingredient_normalized: str | None
    ingredient_parts: tuple[str, ...]
    regulatory_category: str
    registration_holder: str
    holder_cnpj: str | None
    holder_name_normalized: str
    registration_status: str
    is_active_registration: bool
    is_registration_valid: bool
    registration_statuses_all: tuple[str, ...] = ()
    has_status_divergence: bool = False
    data_divergences: tuple[str, ...] = ()


@dataclass(frozen=True)
class _BuiltDrugIndex:
    entries_by_reg: dict[str, DrugIndexEntry]
    ingredient_to_regs: dict[str, frozenset[str]]
    ingredient_token_to_regs: dict[str, frozenset[str]]
    product_token_to_regs: dict[str, frozenset[str]]
    build_ms: float


@dataclass
class _EngineDrugCacheState:
    file_identity: str | None
    signature: tuple[object, ...]
    generation: int
    index: _BuiltDrugIndex


class _DrugSearchIndexManager:
    def __init__(self) -> None:
        self.__lock = threading.Lock()
        self.__caches: WeakKeyDictionary[Engine, _EngineDrugCacheState] = (
            WeakKeyDictionary()
        )
        self.__generations: WeakKeyDictionary[Engine, int] = WeakKeyDictionary()

    def invalidate(self, engine: Engine) -> None:
        with self.__lock:
            self.__generations[engine] = self.__generations.get(engine, 0) + 1
            self.__caches.pop(engine, None)

    def get_index(self, session: Session) -> _BuiltDrugIndex:
        engine = session.get_bind()
        if not isinstance(engine, Engine):
            engine = session.connection().engine

        file_identity = self._read_file_identity(session)
        signature = self._read_drugs_signature(session)
        generation = self.__generations.get(engine, 0)

        with self.__lock:
            cached = self.__caches.get(engine)
            if (
                cached is not None
                and cached.file_identity == file_identity
                and cached.signature == signature
                and cached.generation == generation
            ):
                return cached.index

        built = self._build_index(session)
        with self.__lock:
            self.__caches[engine] = _EngineDrugCacheState(
                file_identity=file_identity,
                signature=signature,
                generation=self.__generations.get(engine, 0),
                index=built,
            )
        return built

    @staticmethod
    def _read_file_identity(session: Session) -> str | None:
        try:
            rows = session.execute(text("PRAGMA database_list")).all()
            for row in rows:
                if len(row) >= 3 and row[1] == "main":
                    return str(row[2] or "")
        except Exception:
            return None
        return None

    @staticmethod
    def _read_drugs_signature(session: Session) -> tuple[object, ...]:
        row = session.execute(
            select(
                func.count(DrugEntity.id),
                func.min(DrugEntity.id),
                func.max(DrugEntity.id),
                func.max(DrugEntity.updated_at),
                func.sum(
                    func.length(
                        func.coalesce(DrugEntity.active_ingredient_normalized, "")
                    )
                ),
            )
        ).one()
        return (
            int(row[0] or 0),
            int(row[1] or 0),
            int(row[2] or 0),
            str(row[3] or ""),
            int(row[4] or 0),
        )

    @staticmethod
    def _build_index(session: Session) -> _BuiltDrugIndex:
        t0 = time.perf_counter()
        rows = session.execute(
            select(
                DrugEntity.registration_number,
                DrugEntity.product_name,
                DrugEntity.product_name_normalized,
                DrugEntity.active_ingredient,
                DrugEntity.active_ingredient_normalized,
                DrugEntity.regulatory_category,
                DrugEntity.registration_holder,
                DrugEntity.registration_holder_normalized,
                DrugEntity.registration_status,
                DrugEntity.is_registration_valid,
            )
        ).all()

        grouped_rows: dict[str, list[tuple]] = {}
        for row in rows:
            reg = (row[0] or "").strip()
            if reg:
                grouped_rows.setdefault(reg, []).append(row)

        selected: dict[str, DrugIndexEntry] = {}
        for reg, group in grouped_rows.items():
            statuses_seen: list[str] = []
            pnames_seen: list[str] = []
            ings_seen: list[str] = []
            holders_seen: list[str] = []
            validities_seen: list[bool] = []
            best_row = group[0]
            for r in group:
                st = (r[8] or "").strip()
                if st and st not in statuses_seen:
                    statuses_seen.append(st)
                if r[1] and r[1] not in pnames_seen:
                    pnames_seen.append(r[1])
                if r[3] and r[3] not in ings_seen:
                    ings_seen.append(r[3])
                if r[6] and r[6] not in holders_seen:
                    holders_seen.append(r[6])
                if bool(r[9]) not in validities_seen:
                    validities_seen.append(bool(r[9]))
                if (
                    st.lower() == "ativo"
                    and (best_row[8] or "").strip().lower() != "ativo"
                ):
                    best_row = r
                elif st.lower() == (best_row[8] or "").strip().lower() and len(
                    r[3] or ""
                ) > len(best_row[3] or ""):
                    best_row = r

            divergences: list[str] = []
            has_status_div = len(statuses_seen) > 1
            if has_status_div:
                divergences.append(
                    f"Base oficial possui linhas com situações múltiplas: {', '.join(statuses_seen)}."
                )
            if len(ings_seen) > 1:
                divergences.append(
                    f"Base oficial possui princípios ativos divergentes: {' | '.join(ings_seen)}."
                )
            if len(holders_seen) > 1:
                divergences.append(
                    f"Base oficial possui detentores divergentes: {' | '.join(holders_seen)}."
                )
            if len(pnames_seen) > 1:
                divergences.append(
                    f"Base oficial possui nomes comerciais divergentes: {' | '.join(pnames_seen)}."
                )
            if len(validities_seen) > 1:
                divergences.append(
                    "Base oficial possui sinalizações de validade divergentes."
                )

            holder_raw = best_row[6] or ""
            holder_norm = best_row[7] or (normalize_text(holder_raw) or "")
            holder_cnpj = None
            if " - " in holder_raw:
                prefix_digits = "".join(
                    ch for ch in holder_raw.split(" - ", 1)[0] if ch.isdigit()
                )
                if len(prefix_digits) == 14:
                    holder_cnpj = prefix_digits

            parts: list[str] = []
            for ing_variant in ings_seen:
                for piece in _split_top_level_ingredients(ing_variant):
                    norm_part = _normalize_ingredient_part(piece)
                    if norm_part and norm_part not in parts:
                        parts.append(norm_part)

            status_display = (
                " / ".join(statuses_seen)
                if has_status_div
                else ((best_row[8] or "").strip())
            )
            selected[reg] = DrugIndexEntry(
                registration_number=reg,
                product_name=best_row[1] or "",
                product_name_normalized=best_row[2] or "",
                active_ingredient=best_row[3],
                active_ingredient_normalized=best_row[4],
                ingredient_parts=tuple(parts),
                regulatory_category=best_row[5] or "",
                registration_holder=holder_raw,
                holder_cnpj=holder_cnpj,
                holder_name_normalized=holder_norm,
                registration_status=status_display,
                is_active_registration=any(s.lower() == "ativo" for s in statuses_seen),
                is_registration_valid=(
                    all(validities_seen) if validities_seen else False
                ),
                registration_statuses_all=tuple(statuses_seen),
                has_status_divergence=has_status_div,
                data_divergences=tuple(divergences),
            )

        ing_map: dict[str, set[str]] = {}
        ing_tok_map: dict[str, set[str]] = {}
        prod_tok_map: dict[str, set[str]] = {}

        for reg, entry in selected.items():
            for part in entry.ingredient_parts:
                ing_map.setdefault(part, set()).add(reg)
                for tok in _tokenize(part):
                    if len(tok) >= 3 and tok not in SALT_OR_ESTER_TOKENS:
                        ing_tok_map.setdefault(tok, set()).add(reg)
            for tok in _tokenize(entry.product_name_normalized):
                if len(tok) >= 3:
                    prod_tok_map.setdefault(tok, set()).add(reg)

        return _BuiltDrugIndex(
            entries_by_reg=selected,
            ingredient_to_regs={k: frozenset(v) for k, v in ing_map.items()},
            ingredient_token_to_regs={k: frozenset(v) for k, v in ing_tok_map.items()},
            product_token_to_regs={k: frozenset(v) for k, v in prod_tok_map.items()},
            build_ms=round((time.perf_counter() - t0) * 1000, 2),
        )


_DRUG_INDEX_MANAGER = _DrugSearchIndexManager()


def invalidate_drug_search_index(engine: Engine) -> None:
    _DRUG_INDEX_MANAGER.invalidate(engine)
    from src.services.pharmaceutical_vocabulary_service import (
        invalidate_pharmaceutical_vocabulary_cache,
    )

    invalidate_pharmaceutical_vocabulary_cache(engine)


@dataclass(frozen=True)
class PresentationMatchResult:
    presentation_id: str | None
    presentation_registration_number: str | None
    ggrem_code: str | None
    original_description: str
    source_origin: str
    is_historical: bool
    commercialization_status: str | None
    compatibility_status: ComparisonAttributeStatus
    score_adjustment: float
    comparison: PharmaceuticalComparisonResult | None
    evidences: list[str] = field(default_factory=list)
    source_version: str = ""
    absent_from_latest_source: bool = False


@dataclass(frozen=True)
class DrugCandidateResult:
    registration_number: str
    product_name: str
    active_ingredient: str | None
    regulatory_category: str
    registration_holder: str
    holder_cnpj: str | None
    registration_status: str
    ingredient_match_status: str
    commercial_match_status: str
    commercial_evidence: list[str]
    presentations_available: bool
    historical_presentations_only: bool
    matched_presentation: PresentationMatchResult | None
    presentations: list[PresentationMatchResult]
    score: float
    classification: str
    evidences: list[str]
    presentations_table_available: bool = False
    registration_statuses_all: tuple[str, ...] = ()
    has_status_divergence: bool = False
    data_divergences: list[str] = field(default_factory=list)
    requires_human_review: bool = True
    is_regulatory_equivalence: bool = False
    auto_selected: bool = False


@dataclass(frozen=True)
class PharmaceuticalSearchResult:
    query_description: str
    brand_or_lab: str | None
    query_profile: PharmaceuticalProfile
    commercial_resolution: CommercialResolutionResult | None
    candidates: list[DrugCandidateResult]
    total_candidates_evaluated: int
    index_build_ms: float
    search_elapsed_ms: float
    warnings: list[str] = field(default_factory=list)
    presentations_table_available: bool = False


class PharmaceuticalSearchService:
    def __init__(
        self,
        session: Session,
        vocabulary_service: PharmaceuticalVocabularyService | None = None,
    ):
        self.__session = session
        self.__vocab = (
            vocabulary_service or PharmaceuticalVocabularyService.from_session(session)
        )
        self.__interpreter = PharmaceuticalInterpreterService(self.__vocab)
        self.__converter = PharmaceuticalConversionService()
        self.__comparator = PharmaceuticalComparatorService(self.__converter)
        self.__pres_repo = DrugPresentationsRepository(session)

    def search(
        self,
        *,
        description: str,
        brand_or_lab: str | None = None,
        complementary_info: str | None = None,
        limit: int = 20,
        use_commercial_knowledge: bool = True,
        use_presentations: bool = True,
        include_historical_presentations: bool = False,
        include_inactive_registrations: bool = True,
    ) -> PharmaceuticalSearchResult:
        t0 = time.perf_counter()
        full_text = (
            f"{description} {complementary_info}".strip()
            if complementary_info
            else description
        )
        query_profile = self.__interpreter.interpret(full_text)
        warnings: list[str] = []

        if not query_profile.is_medication_likely:
            warnings.append(
                "Descrição possui indicadores predominantes de não medicamento."
            )
            return PharmaceuticalSearchResult(
                query_description=description,
                brand_or_lab=brand_or_lab,
                query_profile=query_profile,
                commercial_resolution=None,
                candidates=[],
                total_candidates_evaluated=0,
                index_build_ms=0.0,
                search_elapsed_ms=round((time.perf_counter() - t0) * 1000, 2),
                warnings=warnings,
            )

        commercial_resolution = self._resolve_commercial_safe(
            brand_or_lab,
            enabled=use_commercial_knowledge,
            warnings=warnings,
        )

        index = _DRUG_INDEX_MANAGER.get_index(self.__session)
        candidate_regs = self._retrieve_candidate_registrations(
            index=index,
            query_profile=query_profile,
        )

        tables_available = bool(
            use_presentations and self.__pres_repo.tables_available()
        )
        pres_by_reg: dict[str, list[DrugPresentationEntity]] = {}
        if tables_available and candidate_regs:
            pres_rows = self.__pres_repo.list_by_registration_numbers(
                candidate_regs,
                include_historical=include_historical_presentations,
            )
            for row in pres_rows:
                if row.drug_registration_number:
                    pres_by_reg.setdefault(row.drug_registration_number, []).append(row)

        scored: list[DrugCandidateResult] = []
        for reg in candidate_regs:
            entry = index.entries_by_reg[reg]
            if not include_inactive_registrations and not entry.is_active_registration:
                continue
            scored.append(
                self._score_candidate(
                    entry=entry,
                    query_profile=query_profile,
                    brand_or_lab=brand_or_lab,
                    commercial_resolution=commercial_resolution,
                    use_commercial_knowledge=use_commercial_knowledge,
                    presentations_entities=pres_by_reg.get(reg, []),
                    presentations_table_available=tables_available,
                )
            )

        scored.sort(
            key=lambda c: (
                -c.score,
                0 if c.registration_status.lower() == "ativo" else 1,
                c.product_name,
                c.registration_number,
            )
        )
        return PharmaceuticalSearchResult(
            query_description=description,
            brand_or_lab=brand_or_lab,
            query_profile=query_profile,
            commercial_resolution=commercial_resolution,
            candidates=scored[:limit],
            total_candidates_evaluated=len(scored),
            index_build_ms=index.build_ms,
            search_elapsed_ms=round((time.perf_counter() - t0) * 1000, 2),
            warnings=warnings,
            presentations_table_available=tables_available,
        )

    def _resolve_commercial_safe(
        self,
        brand_or_lab: str | None,
        *,
        enabled: bool,
        warnings: list[str],
    ) -> CommercialResolutionResult | None:
        if not enabled or not brand_or_lab or not brand_or_lab.strip():
            return None
        try:
            resolver = CommercialIdentityResolverService(self.__session)
            inspector = inspect(self.__session.connection())
            if not inspector.has_table("business_identities"):
                warnings.append(
                    "Tabelas comerciais indisponíveis; busca seguiu sem resolução de alias comercial."
                )
                return None
            res = resolver.resolve(
                brand_or_lab=brand_or_lab.strip(),
                domain_context="DRUGS",
            )
            if res.is_ambiguous:
                warnings.append(
                    f"Alias comercial '{brand_or_lab}' é ambíguo entre múltiplos detentores."
                )
            return res
        except CommercialKnowledgeUnavailableError:
            warnings.append(
                "Tabelas comerciais indisponíveis; busca seguiu sem resolução de alias comercial."
            )
            return None

    @staticmethod
    def _retrieve_candidate_registrations(
        *,
        index: _BuiltDrugIndex,
        query_profile: PharmaceuticalProfile,
    ) -> set[str]:
        candidates: set[str] = set()

        for match in [
            *query_profile.active_ingredients,
            *query_profile.ingredient_hypotheses,
        ]:
            exact_regs = index.ingredient_to_regs.get(match.canonical_name)
            if exact_regs:
                candidates.update(exact_regs)
            for tok in _tokenize(match.canonical_name):
                if len(tok) >= 4 and tok not in SALT_OR_ESTER_TOKENS:
                    candidates.update(
                        index.ingredient_token_to_regs.get(tok, frozenset())
                    )
                    candidates.update(index.product_token_to_regs.get(tok, frozenset()))

        for clinical_kw in (
            "ringer",
            "fisiologico",
            "fisiologica",
            "glicofisiologico",
            "glicofisiologica",
        ):
            if clinical_kw in query_profile.normalized_description:
                candidates.update(
                    index.product_token_to_regs.get(clinical_kw, frozenset())
                )

        if query_profile.commercial_name_informed:
            candidates.update(
                index.product_token_to_regs.get(
                    query_profile.commercial_name_informed, frozenset()
                )
            )

        if not candidates:
            for tok in _tokenize(query_profile.normalized_description):
                if len(tok) >= 5 and tok not in SALT_OR_ESTER_TOKENS:
                    candidates.update(index.product_token_to_regs.get(tok, frozenset()))
                    candidates.update(
                        index.ingredient_token_to_regs.get(tok, frozenset())
                    )

        return candidates

    def _score_candidate(
        self,
        *,
        entry: DrugIndexEntry,
        query_profile: PharmaceuticalProfile,
        brand_or_lab: str | None,
        commercial_resolution: CommercialResolutionResult | None,
        use_commercial_knowledge: bool,
        presentations_entities: list[DrugPresentationEntity],
        presentations_table_available: bool = False,
    ) -> DrugCandidateResult:
        score = 0.0
        evidences: list[str] = []

        ing_score, ing_status, ing_evidences, is_critical_ing_mismatch = (
            self._evaluate_ingredients(
                query_profile=query_profile,
                entry=entry,
            )
        )
        score += ing_score
        evidences.extend(ing_evidences)

        prod_score, prod_evidences = self._evaluate_product_name(query_profile, entry)
        score += prod_score
        evidences.extend(prod_evidences)

        comm_score, comm_status, comm_evidences = self._evaluate_commercial_match(
            entry=entry,
            brand_or_lab=brand_or_lab,
            commercial_resolution=commercial_resolution,
            use_commercial_knowledge=use_commercial_knowledge,
        )
        evidences.extend(comm_evidences)

        pres_results: list[PresentationMatchResult] = []
        for entity in presentations_entities:
            pres_results.append(
                self._evaluate_single_presentation(query_profile, entity)
            )
        pres_results.sort(
            key=lambda p: (
                0 if not p.is_historical else 1,
                -p.score_adjustment,
                p.original_description,
            )
        )

        best_pres = pres_results[0] if pres_results else None
        has_critical_pres_mismatch = False
        if best_pres is not None:
            score += best_pres.score_adjustment
            evidences.extend(best_pres.evidences)
            if best_pres.compatibility_status == ComparisonAttributeStatus.INCOMPATIBLE:
                has_critical_pres_mismatch = True

        if not is_critical_ing_mismatch and not has_critical_pres_mismatch:
            score += comm_score
        else:
            score += min(comm_score, 5.0)
            if comm_score > 0:
                evidences.append(
                    "Correspondência comercial não compensa incompatibilidade farmacêutica crítica."
                )

        if entry.is_active_registration:
            score += 12.0
            if entry.has_status_divergence:
                score -= 3.0
        else:
            score -= 10.0
            evidences.append(
                f"Situação do registro na base local: {entry.registration_status}."
            )
        evidences.extend(entry.data_divergences)

        presentations_available = len(pres_results) > 0
        historical_only = presentations_available and all(
            p.is_historical for p in pres_results
        )
        if not presentations_table_available:
            evidences.append(
                "Base complementar de apresentações indisponível neste ambiente; conferência no nível do registro ANVISA."
            )
        elif not presentations_available:
            evidences.append(
                "Base CMED disponível, mas nenhuma apresentação cadastrada para este registro; requer conferência humana."
            )
        elif historical_only:
            evidences.append(
                "Apresentações disponíveis apenas em cache histórico legado; requer conferência regulatória atual."
            )

        classification = self._classify_candidate(
            is_critical_ing_mismatch=is_critical_ing_mismatch,
            has_critical_pres_mismatch=has_critical_pres_mismatch,
            ing_status=ing_status,
            presentations_available=presentations_available,
            best_pres=best_pres,
        )

        return DrugCandidateResult(
            registration_number=entry.registration_number,
            product_name=entry.product_name,
            active_ingredient=entry.active_ingredient,
            regulatory_category=entry.regulatory_category,
            registration_holder=entry.registration_holder,
            holder_cnpj=entry.holder_cnpj,
            registration_status=entry.registration_status,
            ingredient_match_status=ing_status,
            commercial_match_status=comm_status,
            commercial_evidence=comm_evidences,
            presentations_available=presentations_available,
            historical_presentations_only=historical_only,
            matched_presentation=best_pres,
            presentations=pres_results,
            score=round(score, 2),
            classification=classification,
            evidences=evidences,
            presentations_table_available=presentations_table_available,
            registration_statuses_all=entry.registration_statuses_all,
            has_status_divergence=entry.has_status_divergence,
            data_divergences=list(entry.data_divergences),
            requires_human_review=True,
            is_regulatory_equivalence=False,
            auto_selected=False,
        )

    @staticmethod
    def _evaluate_ingredients(
        *,
        query_profile: PharmaceuticalProfile,
        entry: DrugIndexEntry,
    ) -> tuple[float, str, list[str], bool]:
        query_exact = {m.canonical_name for m in query_profile.active_ingredients}
        query_hyp = {m.canonical_name for m in query_profile.ingredient_hypotheses}
        cand_parts = set(entry.ingredient_parts)

        if not query_exact and not query_hyp:
            return (
                0.0,
                "UNKNOWN",
                ["Nenhum princípio ativo identificado na consulta."],
                False,
            )

        if not cand_parts:
            return (
                -5.0,
                "CANDIDATE_MISSING_INGREDIENT",
                ["Registro local sem princípio ativo informado na base oficial."],
                False,
            )

        if query_exact:
            if query_exact == cand_parts:
                return (
                    100.0,
                    "EXACT_SET",
                    [
                        f"Princípio ativo idêntico ao solicitado: {', '.join(sorted(cand_parts))}."
                    ],
                    False,
                )

            if query_exact.issubset(cand_parts):
                extra = sorted(cand_parts - query_exact)
                query_base_tokens = {
                    t
                    for name in query_exact
                    for t in _tokenize(name)
                    if t not in SALT_OR_ESTER_TOKENS and len(t) >= 4
                }
                extra_non_variant = [
                    p for p in extra if not (set(_tokenize(p)) & query_base_tokens)
                ]
                if not extra_non_variant:
                    return (
                        85.0,
                        "EXACT_WITH_ANVISA_VARIANTS",
                        [
                            f"Substância exata presente com variantes de sal ou hidrato agrupadas pela Anvisa ({', '.join(extra)})."
                        ],
                        False,
                    )
                extra_after_hyp = [
                    p
                    for p in extra_non_variant
                    if not (
                        set(_tokenize(p))
                        & {
                            t
                            for h in query_hyp
                            for t in _tokenize(h)
                            if t not in SALT_OR_ESTER_TOKENS and len(t) >= 4
                        }
                    )
                ]
                if query_hyp and not extra_after_hyp:
                    return (
                        65.0,
                        "HYPOTHESIS_ASSOCIATION_MATCH",
                        [
                            f"Associação compatível considerando hipótese ortográfica ({', '.join(sorted(query_hyp))}) em {', '.join(extra_non_variant)}."
                        ],
                        False,
                    )
                return (
                    -60.0,
                    "EXTRA_UNREQUESTED_SUBSTANCE",
                    [
                        f"Registro contém substância(s) adicional(is) não solicitada(s): {', '.join(extra_non_variant)}."
                    ],
                    True,
                )

            overlap = query_exact & cand_parts
            if overlap:
                missing = sorted(query_exact - cand_parts)
                return (
                    -70.0,
                    "PARTIAL_MISSING_ASSOCIATION",
                    [
                        f"Faltam substâncias da associação solicitada: {', '.join(missing)}."
                    ],
                    True,
                )

            query_bases = {
                t
                for name in query_exact
                for t in _tokenize(name)
                if t not in SALT_OR_ESTER_TOKENS and len(t) >= 4
            }
            cand_bases = {
                t
                for name in cand_parts
                for t in _tokenize(name)
                if t not in SALT_OR_ESTER_TOKENS and len(t) >= 4
            }
            if query_bases and query_bases == cand_bases:
                return (
                    -45.0,
                    "CHEMICAL_VARIANT_DIFFERENCE",
                    [
                        f"Mesma substância base com sal, éster ou hidrato distinto ({', '.join(sorted(query_exact))} vs {', '.join(sorted(cand_parts))})."
                    ],
                    True,
                )

            return (
                -150.0,
                "INCOMPATIBLE_INGREDIENT",
                [
                    f"Princípios ativos incompatíveis ({', '.join(sorted(query_exact))} vs {', '.join(sorted(cand_parts))})."
                ],
                True,
            )

        hyp_overlap = query_hyp & cand_parts
        if hyp_overlap:
            return (
                55.0,
                "HYPOTHESIS_MATCH",
                [
                    f"Correspondência por hipótese ortográfica ou variante: {', '.join(sorted(hyp_overlap))}."
                ],
                False,
            )

        return (
            -120.0,
            "HYPOTHESIS_MISMATCH",
            [
                "Substância do registro não corresponde às hipóteses ortográficas identificadas."
            ],
            True,
        )

    @staticmethod
    def _evaluate_product_name(
        query_profile: PharmaceuticalProfile,
        entry: DrugIndexEntry,
    ) -> tuple[float, list[str]]:
        score = 0.0
        evidences: list[str] = []
        pname = entry.product_name_normalized

        if query_profile.commercial_name_informed:
            if query_profile.commercial_name_informed == pname:
                score += 35.0
                evidences.append(
                    f"Nome comercial exato correspondente: '{entry.product_name}'."
                )
            elif query_profile.commercial_name_informed in _tokenize(pname):
                score += 20.0
                evidences.append(f"Nome comercial presente em '{entry.product_name}'.")

        for fluid_term, conflict_terms in (
            ("glicofisiologic", ()),
            ("fisiologic", ("glicofisiologic",)),
            ("lactato", ()),
            ("ringer", ("lactato",)),
        ):
            if fluid_term in query_profile.normalized_description:
                has_conflict = (
                    any(c in pname for c in conflict_terms)
                    if not any(
                        c in query_profile.normalized_description
                        for c in conflict_terms
                    )
                    else False
                )
                if fluid_term in pname and not has_conflict:
                    score += 25.0
                    evidences.append(
                        f"Descritor clínico '{fluid_term}' compatível com produto '{entry.product_name}'."
                    )
                elif has_conflict:
                    score -= 90.0
                    evidences.append(
                        f"Conflito clínico no nome do produto ('{entry.product_name}')."
                    )

        return score, evidences

    @staticmethod
    def _evaluate_commercial_match(
        *,
        entry: DrugIndexEntry,
        brand_or_lab: str | None,
        commercial_resolution: CommercialResolutionResult | None,
        use_commercial_knowledge: bool,
    ) -> tuple[float, str, list[str]]:
        if not brand_or_lab or not brand_or_lab.strip():
            return 0.0, "NOT_PROVIDED", []

        evidences: list[str] = []
        norm_brand = normalize_text(brand_or_lab) or ""

        if (
            use_commercial_knowledge
            and commercial_resolution is not None
            and commercial_resolution.candidates
        ):
            matched_cnpjs = {
                c.cnpj: c for c in commercial_resolution.candidates if c.cnpj
            }
            if entry.holder_cnpj and entry.holder_cnpj in matched_cnpjs:
                cand = matched_cnpjs[entry.holder_cnpj]
                has_official_or_curated = cand.evidence_source in {
                    KnowledgeSource.ANVISA_DRUGS,
                    KnowledgeSource.ANVISA_MEDICAL_DEVICES,
                    KnowledgeSource.OPERATOR_CURATION,
                } or cand.verification_status in {
                    VerificationStatus.OFFICIAL_MATCH,
                    VerificationStatus.MANUAL_VERIFIED,
                }
                if commercial_resolution.is_ambiguous:
                    evidences.append(
                        f"CNPJ {entry.holder_cnpj} associado por apelido comercial ambíguo '{brand_or_lab}' ({cand.reference_name})."
                    )
                    return 12.0, "AMBIGUOUS_ALIAS_CNPJ", evidences
                if has_official_or_curated:
                    evidences.append(
                        f"CNPJ {entry.holder_cnpj} confirmado em cadastro comercial oficial ou curado ('{cand.reference_name}')."
                    )
                    return 25.0, "OFFICIAL_OR_CURATED_CNPJ", evidences
                evidences.append(
                    f"CNPJ {entry.holder_cnpj} associado via dicionário legado pendente de verificação ('{cand.reference_name}')."
                )
                return 16.0, "LEGACY_UNVERIFIED_ALIAS_CNPJ", evidences

        if norm_brand and entry.holder_name_normalized:
            brand_tokens = {t for t in _tokenize(norm_brand) if len(t) >= 4}
            holder_tokens = {
                t for t in _tokenize(entry.holder_name_normalized) if len(t) >= 4
            }
            if norm_brand in entry.holder_name_normalized and len(norm_brand) >= 4:
                evidences.append(
                    f"Correspondência textual no detentor oficial: '{entry.registration_holder}'."
                )
                return 15.0, "HOLDER_TEXT_EXACT", evidences
            if brand_tokens and brand_tokens.issubset(holder_tokens):
                evidences.append(
                    f"Tokens do laboratório presentes em '{entry.registration_holder}'."
                )
                return 10.0, "HOLDER_TOKEN_OVERLAP", evidences

        return 0.0, "UNMATCHED", []

    def _evaluate_single_presentation(
        self,
        query_profile: PharmaceuticalProfile,
        entity: DrugPresentationEntity,
    ) -> PresentationMatchResult:
        pres_profile = deserialize_pharmaceutical_profile(entity.profile_json)
        if (
            not pres_profile.is_medication_likely
            and entity.source_origin == "CMED_ANVISA_CSV"
            and "+" in (entity.original_description or "")
        ):
            pres_profile = self.__interpreter.interpret(
                entity.original_description,
                source_kind_hint="ANVISA_PRESENTATION",
            )
        pres_profile.active_ingredients = list(query_profile.active_ingredients)
        cmp_res = self.__comparator.compare(query_profile, pres_profile)

        delta = 0.0
        evidences: list[str] = []

        med_nature_attr = cmp_res.attributes.get("medication_nature")
        conc_attr = cmp_res.attributes.get("concentration_and_dose")
        if conc_attr is None:
            if med_nature_attr is not None:
                evidences.append(
                    f"Apresentação {entity.original_description}: {med_nature_attr.reason}"
                )
            return PresentationMatchResult(
                presentation_id=entity.id,
                presentation_registration_number=entity.presentation_registration_number,
                ggrem_code=entity.ggrem_code,
                original_description=entity.original_description,
                source_origin=entity.source_origin,
                is_historical=entity.is_historical,
                commercialization_status=entity.commercialization_status,
                compatibility_status=cmp_res.overall_status,
                score_adjustment=round(delta, 2),
                comparison=cmp_res,
                evidences=evidences,
                source_version=entity.source_version,
                absent_from_latest_source=entity.absent_from_latest_source,
            )

        conc_status = conc_attr.status
        if conc_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 45.0
            evidences.append(
                f"Apresentação {entity.original_description}: concentração compatível."
            )
        elif conc_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 90.0
            evidences.append(
                f"Apresentação {entity.original_description}: concentração incompatível."
            )
        elif conc_status == ComparisonAttributeStatus.AMBIGUOUS:
            delta -= 10.0
            evidences.append(
                f"Apresentação {entity.original_description}: concentração ambígua para comparação."
            )

        form_attr = cmp_res.attributes.get("pharmaceutical_form")
        form_status = form_attr.status if form_attr else None
        if form_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 30.0
            evidences.append(
                f"Forma farmacêutica compatível ({pres_profile.pharmaceutical_form})."
            )
        elif form_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 75.0
            evidences.append(
                f"Forma farmacêutica incompatível ({query_profile.pharmaceutical_form} vs {pres_profile.pharmaceutical_form})."
            )

        release_attr = cmp_res.attributes.get("release_type")
        release_status = release_attr.status if release_attr else None
        if release_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 15.0
        elif release_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 50.0
            evidences.append("Tipo de liberação incompatível.")

        route_attr = cmp_res.attributes.get("administration_route")
        route_status = route_attr.status if route_attr else None
        if route_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 10.0
        elif route_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 35.0
            evidences.append("Via de administração incompatível.")

        vol_attr = cmp_res.attributes.get("volume_per_container")
        vol_status = vol_attr.status if vol_attr else None
        if vol_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 10.0
        elif vol_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 20.0
            evidences.append("Volume por recipiente divergente.")

        pkg_attr = cmp_res.attributes.get("units_per_package")
        pkg_status = pkg_attr.status if pkg_attr else None
        if pkg_status == ComparisonAttributeStatus.COMPATIBLE:
            delta += 5.0
        elif pkg_status == ComparisonAttributeStatus.INCOMPATIBLE:
            delta -= 5.0

        return PresentationMatchResult(
            presentation_id=entity.id,
            presentation_registration_number=entity.presentation_registration_number,
            ggrem_code=entity.ggrem_code,
            original_description=entity.original_description,
            source_origin=entity.source_origin,
            is_historical=entity.is_historical,
            commercialization_status=entity.commercialization_status,
            compatibility_status=cmp_res.overall_status,
            score_adjustment=round(delta, 2),
            comparison=cmp_res,
            evidences=evidences,
            source_version=entity.source_version,
            absent_from_latest_source=entity.absent_from_latest_source,
        )

    @staticmethod
    def _classify_candidate(
        *,
        is_critical_ing_mismatch: bool,
        has_critical_pres_mismatch: bool,
        ing_status: str,
        presentations_available: bool,
        best_pres: PresentationMatchResult | None,
    ) -> str:
        if is_critical_ing_mismatch or has_critical_pres_mismatch:
            return "INCOMPATIBLE_CANDIDATE"
        if ing_status == "HYPOTHESIS_MATCH":
            return "HYPOTHESIS_CANDIDATE"
        if not presentations_available:
            return "NO_PRESENTATION_DATA"
        if (
            best_pres
            and best_pres.compatibility_status == ComparisonAttributeStatus.COMPATIBLE
        ):
            return "COMPATIBLE_PRESENTATION"
        return "PARTIAL_MATCH_REQUIRES_REVIEW"


def compute_retrieval_metrics(
    queries_with_expected_regs: list[tuple[PharmaceuticalSearchResult, set[str]]],
) -> dict[str, object]:
    total = len(queries_with_expected_regs)
    if total == 0:
        return {"total": 0}
    hits = {1: 0, 5: 0, 10: 0, 50: 0}
    rr_sum = 0.0
    for result, expected_regs in queries_with_expected_regs:
        regs = [c.registration_number for c in result.candidates]
        first_rank = next(
            (i + 1 for i, reg in enumerate(regs) if reg in expected_regs), None
        )
        if first_rank is not None:
            if first_rank <= 50:
                rr_sum += 1.0 / first_rank
            for k in (1, 5, 10, 50):
                if first_rank <= k:
                    hits[k] += 1
    return {
        "total": total,
        "Hit@1": round(hits[1] / total, 4),
        "Hit@5": round(hits[5] / total, 4),
        "Hit@10": round(hits[10] / total, 4),
        "Hit@50": round(hits[50] / total, 4),
        "MRR@50": round(rr_sum / total, 4),
        "mean_candidates": round(
            sum(r.total_candidates_evaluated for r, _ in queries_with_expected_regs)
            / total,
            2,
        ),
        "mean_latency_ms": round(
            sum(r.search_elapsed_ms for r, _ in queries_with_expected_regs) / total, 2
        ),
    }
