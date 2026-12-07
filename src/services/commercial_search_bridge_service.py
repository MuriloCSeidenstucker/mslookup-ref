import os
import re
import threading
import weakref
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import func, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    IdentityCandidate,
    KnowledgeSource,
    ResolutionMatchType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessNameEntity,
    BusinessRelationshipEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    normalize_commercial_text,
)
from src.repositories.device_brand_index import (
    _compute_dataset_signature,
    _compute_db_identity,
    _resolve_engine,
)
from src.services.commercial_identity_resolver_service import (
    CommercialIdentityResolverService,
)

_TRUE_FLAG_VALUES = {"1", "true", "yes", "on"}


def is_commercial_integration_enabled(explicit_flag: Optional[bool] = None) -> bool:
    if explicit_flag is not None:
        return bool(explicit_flag)
    raw = os.getenv("MSLOOKUP_COMMERCIAL_INTEGRATION", "").strip().lower()
    return raw in _TRUE_FLAG_VALUES


def has_commercial_knowledge_tables(session: Session) -> bool:
    bind = session.get_bind()
    if bind is None:
        return False
    inspector = inspect(bind)
    required = {
        "business_identities",
        "business_names",
        "business_aliases",
        "commercial_brands",
        "brand_business_associations",
        "business_relationships",
        "commercial_curation_events",
    }
    existing = set(inspector.get_table_names())
    return required.issubset(existing)


class _CommercialDeviceMap:
    def __init__(
        self, rows: list[tuple[str, Optional[str], Optional[str], Optional[str]]]
    ):
        self.holder_cnpj_to_regs: dict[str, set[str]] = defaultdict(set)
        self.holder_name_to_regs: dict[str, set[str]] = defaultdict(set)
        self.mfg_name_to_regs: dict[str, set[str]] = defaultdict(set)

        for reg, holder_cnpj, holder_name, mfg_name in rows:
            if holder_cnpj:
                digits = re.sub(r"\D", "", str(holder_cnpj))
                if digits:
                    self.holder_cnpj_to_regs[digits].add(reg)
            if holder_name:
                h_norm = normalize_commercial_text(holder_name)
                if h_norm:
                    self.holder_name_to_regs[h_norm].add(reg)
            if mfg_name:
                m_norm = normalize_commercial_text(mfg_name)
                if m_norm:
                    self.mfg_name_to_regs[m_norm].add(reg)


@dataclass
class _EngineCommercialCacheState:
    build_lock: threading.Lock = field(default_factory=threading.Lock)
    signature: Optional[tuple] = None
    device_map: Optional[_CommercialDeviceMap] = None


_COMMERCIAL_CACHE_BY_ENGINE: weakref.WeakKeyDictionary[
    Engine, _EngineCommercialCacheState
] = weakref.WeakKeyDictionary()
_COMMERCIAL_REGISTRY_LOCK = threading.Lock()


def _get_commercial_device_map(session: Session) -> _CommercialDeviceMap:
    engine = _resolve_engine(session)
    if engine is None:
        return _CommercialDeviceMap([])

    with _COMMERCIAL_REGISTRY_LOCK:
        state = _COMMERCIAL_CACHE_BY_ENGINE.get(engine)
        if state is None:
            state = _EngineCommercialCacheState()
            _COMMERCIAL_CACHE_BY_ENGINE[engine] = state

    sig = (
        _compute_db_identity(session, engine),
        _compute_dataset_signature(session),
    )
    if state.device_map is not None and state.signature == sig:
        return state.device_map

    with state.build_lock:
        sig_recheck = (
            _compute_db_identity(session, engine),
            _compute_dataset_signature(session),
        )
        if state.device_map is not None and state.signature == sig_recheck:
            return state.device_map
        rows = session.execute(
            select(
                MedicalDeviceEntity.registration_number,
                MedicalDeviceEntity.holder_cnpj,
                MedicalDeviceEntity.holder_name,
                MedicalDeviceEntity.manufacturer_name,
            )
        ).all()
        built = _CommercialDeviceMap(rows)
        state.device_map = built
        state.signature = sig_recheck
        return built


def invalidate_commercial_device_cache(bind: Optional[Engine] = None) -> None:
    if bind is None:
        with _COMMERCIAL_REGISTRY_LOCK:
            for state in list(_COMMERCIAL_CACHE_BY_ENGINE.values()):
                with state.build_lock:
                    state.device_map = None
                    state.signature = None
        return

    engine = bind.engine if hasattr(bind, "engine") else bind
    with _COMMERCIAL_REGISTRY_LOCK:
        state = _COMMERCIAL_CACHE_BY_ENGINE.get(engine)
    if state is not None:
        with state.build_lock:
            state.device_map = None
            state.signature = None


@dataclass
class CommercialSearchContext:
    enabled: bool
    tables_available: bool
    official_regs: set[str] = field(default_factory=set)
    unverified_regs: set[str] = field(default_factory=set)
    ambiguous_regs: set[str] = field(default_factory=set)
    reg_evidences: dict[str, list[str]] = field(default_factory=dict)
    is_ambiguous: bool = False
    candidates_resolved: list[dict] = field(default_factory=list)
    allowed_sources: Optional[list[str]] = None

    @property
    def all_regs(self) -> set[str]:
        return self.official_regs | self.unverified_regs

    def to_audit_metadata(self) -> dict:
        return {
            "enabled": self.enabled,
            "tables_available": self.tables_available,
            "is_ambiguous": self.is_ambiguous,
            "allowed_sources": self.allowed_sources,
            "resolved_count": len(self.candidates_resolved),
            "official_regs_count": len(self.official_regs),
            "unverified_regs_count": len(self.unverified_regs),
            "candidates": self.candidates_resolved,
        }


class CommercialSearchBridgeService:
    def __init__(self, session: Session):
        self.__session = session
        self.__resolver = CommercialIdentityResolverService(session)
        self.__repo = CommercialKnowledgeRepository(session)

    @staticmethod
    def _is_official_candidate(cand: IdentityCandidate) -> bool:
        return cand.verification_status in (
            VerificationStatus.OFFICIAL_MATCH.value,
            VerificationStatus.MANUAL_VERIFIED.value,
        ) and cand.evidence_source in (
            KnowledgeSource.ANVISA_DRUGS.value,
            KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
            KnowledgeSource.OPERATOR_CURATION.value,
        )

    def resolve_for_medical_device_search(
        self,
        *,
        offered_brand: Optional[str] = None,
        extra_manufacturer: Optional[str] = None,
        allowed_sources: Optional[set[str]] = None,
        use_contextual_holder_manufacturer: bool = False,
        explicit_flag: Optional[bool] = None,
    ) -> CommercialSearchContext:
        enabled = is_commercial_integration_enabled(explicit_flag)
        if not enabled:
            return CommercialSearchContext(enabled=False, tables_available=False)

        if not has_commercial_knowledge_tables(self.__session):
            return CommercialSearchContext(enabled=True, tables_available=False)

        brand_clean = (offered_brand or "").strip() or None
        mfg_clean = (extra_manufacturer or "").strip() or None
        if not brand_clean and not mfg_clean:
            return CommercialSearchContext(
                enabled=True,
                tables_available=True,
                allowed_sources=sorted(allowed_sources) if allowed_sources else None,
            )

        candidates: list[IdentityCandidate] = []
        seen_ids: set[str] = set()
        any_ambiguous = False

        if brand_clean:
            brand_res = self.__resolver.resolve(
                brand_or_lab=brand_clean,
                domain_context="MEDICAL_DEVICES",
            )
            if brand_res.is_ambiguous:
                any_ambiguous = True
            for cand in brand_res.candidates:
                if allowed_sources is not None and not self._candidate_allowed(
                    cand, allowed_sources
                ):
                    continue
                if cand.identity_id not in seen_ids:
                    seen_ids.add(cand.identity_id)
                    candidates.append(cand)

        if mfg_clean:
            mfg_res = self.__resolver.resolve(
                manufacturer=mfg_clean,
                domain_context="MEDICAL_DEVICES",
            )
            if mfg_res.is_ambiguous:
                any_ambiguous = True
            for cand in mfg_res.candidates:
                if allowed_sources is not None and not self._candidate_allowed(
                    cand, allowed_sources
                ):
                    continue
                if cand.identity_id not in seen_ids:
                    seen_ids.add(cand.identity_id)
                    candidates.append(cand)

        if allowed_sources is not None and len(candidates) <= 1:
            any_ambiguous = any(
                c.verification_status == VerificationStatus.AMBIGUOUS.value
                for c in candidates
            )

        if not candidates:
            return CommercialSearchContext(
                enabled=True,
                tables_available=True,
                allowed_sources=sorted(allowed_sources) if allowed_sources else None,
            )

        device_map = _get_commercial_device_map(self.__session)
        official_regs: set[str] = set()
        unverified_regs: set[str] = set()
        ambiguous_regs: set[str] = set()
        reg_evidences: dict[str, list[str]] = defaultdict(list)
        resolved_summary: list[dict] = []

        for cand in candidates:
            matched_regs: set[str] = set()
            if cand.cnpj:
                matched_regs |= device_map.holder_cnpj_to_regs.get(cand.cnpj, set())

            name_norm = normalize_commercial_text(cand.reference_name)
            if name_norm:
                matched_regs |= device_map.mfg_name_to_regs.get(name_norm, set())
                if not cand.cnpj:
                    matched_regs |= device_map.holder_name_to_regs.get(name_norm, set())

            for name_row in self.__repo.list_names_for_identity(cand.identity_id):
                if name_row.name_type in (
                    "LEGAL_NAME",
                    "OFFICIAL_VARIANT",
                    "TRADE_NAME",
                ):
                    matched_regs |= device_map.mfg_name_to_regs.get(
                        name_row.name_normalized, set()
                    )

            if use_contextual_holder_manufacturer and cand.cnpj:
                rels = self.__repo.list_relationships_from(cand.identity_id)
                for rel in rels:
                    if (
                        rel.relationship_type == "HOLDER_MANUFACTURER"
                        and rel.verification_status == VerificationStatus.OFFICIAL_MATCH
                        and rel.validity_status != "ENDED"
                        and rel.target_identity_id
                    ):
                        target = self.__repo.get_identity(rel.target_identity_id)
                        if target is not None and target.is_active:
                            t_norm = normalize_commercial_text(target.reference_name)
                            if t_norm and cand.cnpj:
                                holder_regs = device_map.holder_cnpj_to_regs.get(
                                    cand.cnpj, set()
                                )
                                mfr_regs = device_map.mfg_name_to_regs.get(
                                    t_norm, set()
                                )
                                matched_regs |= holder_regs & mfr_regs

            is_official = self._is_official_candidate(cand) and not any_ambiguous
            tag_prefix = (
                "comercial_oficial"
                if is_official
                else ("comercial_ambiguo" if any_ambiguous else "comercial_legado")
            )
            ev_label = (
                f"{tag_prefix}(id={cand.cnpj or 'sem_cnpj'};"
                f"match={cand.match_type};src={cand.evidence_source};"
                f"status={cand.verification_status})"
            )

            for reg in matched_regs:
                if is_official:
                    official_regs.add(reg)
                else:
                    unverified_regs.add(reg)
                if any_ambiguous:
                    ambiguous_regs.add(reg)
                if ev_label not in reg_evidences[reg]:
                    reg_evidences[reg].append(ev_label)

            resolved_summary.append(
                {
                    "identity_id": cand.identity_id,
                    "cnpj": cand.cnpj,
                    "reference_name": cand.reference_name,
                    "match_type": cand.match_type,
                    "matched_value": cand.matched_value,
                    "evidence_source": cand.evidence_source,
                    "verification_status": cand.verification_status,
                    "mapped_registrations": len(matched_regs),
                }
            )

        unverified_regs -= official_regs
        return CommercialSearchContext(
            enabled=True,
            tables_available=True,
            official_regs=official_regs,
            unverified_regs=unverified_regs,
            ambiguous_regs=ambiguous_regs,
            reg_evidences=dict(reg_evidences),
            is_ambiguous=any_ambiguous,
            candidates_resolved=resolved_summary,
            allowed_sources=sorted(allowed_sources) if allowed_sources else None,
        )

    def _candidate_allowed(
        self, cand: IdentityCandidate, allowed_sources: set[str]
    ) -> bool:
        if cand.evidence_source in allowed_sources:
            return True
        if cand.match_type in (
            ResolutionMatchType.NAME_EXACT.value,
            ResolutionMatchType.NAME_NORMALIZED.value,
        ):
            for name_ent in self.__repo.list_names_for_identity(cand.identity_id):
                if (
                    name_ent.source in allowed_sources
                    and name_ent.name.strip().casefold()
                    == cand.matched_value.strip().casefold()
                ):
                    return True
        return False
