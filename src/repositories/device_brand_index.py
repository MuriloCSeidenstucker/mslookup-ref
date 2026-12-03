import difflib
import re
import threading
import weakref
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.utils.device_search_tokens import (
    COMPANY_NOISE_WORDS,
    NOISE_WORDS_V2,
    TOKEN_RE,
    TechnicalTraits,
    extract_brand_tokens,
    extract_technical_traits,
    phonetic_key,
    stem_pt_token,
    tokens_match_stem,
)
from src.utils.normalizer import normalize_text


class BrandVocabIndex:
    def __init__(
        self,
        rows: list[
            tuple[str, Optional[str], Optional[str], Optional[str], Optional[str]]
        ],
    ):
        self.reg_data: dict[str, dict] = {}
        self.token_to_regs: dict[str, set[str]] = defaultdict(set)
        self.brand_compact_to_regs: dict[str, set[str]] = defaultdict(set)
        self.phonetic_to_compacts: dict[str, set[str]] = defaultdict(set)

        for reg, comm, tech, holder, mfg in rows:
            entry = self.reg_data.get(reg)
            if entry is None:
                c_str = comm or ""
                t_str = tech or ""
                c_toks = tuple(TOKEN_RE.findall(c_str))
                t_toks = tuple(TOKEN_RE.findall(t_str))
                entry = {
                    "reg": reg,
                    "comm": c_str,
                    "tech": t_str,
                    "holder": holder or "",
                    "mfgs": set(),
                    "comm_toks": c_toks,
                    "all_toks": c_toks + t_toks,
                    "comm_word_count": sum(
                        1
                        for tok in c_toks
                        if len(tok) >= 2 and tok not in NOISE_WORDS_V2
                    ),
                    "traits": None,
                }
                self.reg_data[reg] = entry
            if mfg:
                entry["mfgs"].add(mfg)

        for reg, entry in self.reg_data.items():
            for field_text in (entry["comm"], entry["holder"], *entry["mfgs"]):
                all_raw = TOKEN_RE.findall(field_text)
                for i, tok in enumerate(all_raw):
                    if len(tok) >= 2:
                        self.token_to_regs[tok].add(reg)
                        if len(tok) >= 4:
                            self.brand_compact_to_regs[tok].add(reg)
                            self.phonetic_to_compacts[phonetic_key(tok)].add(tok)
                    if i + 1 < len(all_raw):
                        c2 = tok + all_raw[i + 1]
                        if len(c2) >= 4:
                            self.brand_compact_to_regs[c2].add(reg)
                            self.phonetic_to_compacts[phonetic_key(c2)].add(c2)
                filtered_toks = [
                    tok
                    for tok in all_raw
                    if len(tok) >= 1 and tok not in COMPANY_NOISE_WORDS
                ]
                if len(filtered_toks) >= 2:
                    c12 = filtered_toks[0] + filtered_toks[1]
                    if len(c12) >= 4:
                        self.brand_compact_to_regs[c12].add(reg)

        self.all_long_compacts = [c for c in self.brand_compact_to_regs if len(c) >= 5]

    def get_traits(self, reg: str) -> TechnicalTraits:
        entry = self.reg_data[reg]
        cached = entry["traits"]
        if cached is None:
            cached = extract_technical_traits(f"{entry['comm']} {entry['tech']}")
            entry["traits"] = cached
        return cached

    def resolve_brand(
        self, brand: Optional[str]
    ) -> tuple[set[str], set[str], set[str]]:
        if not brand or not brand.strip():
            return set(), set(), set()
        norm_b = normalize_text(brand) or ""
        raw_b = TOKEN_RE.findall(norm_b)
        b_tokens = extract_brand_tokens(brand)
        b_compact = "".join(raw_b) if raw_b else "".join(b_tokens)
        if not b_tokens and len(b_compact) >= 4:
            b_tokens = [b_compact]
        if not b_tokens:
            return set(), set(), set()

        exact_sets = [self.token_to_regs.get(t, set()) for t in b_tokens]
        exact_regs = (
            set.intersection(*exact_sets) if exact_sets and all(exact_sets) else set()
        )
        if exact_regs and len(b_tokens) > 1:
            pats = [re.compile(rf"\b{re.escape(t)}\b") for t in b_tokens]
            verified = set()
            for reg in exact_regs:
                entry = self.reg_data[reg]
                fields = [entry["comm"], entry["holder"], *entry["mfgs"]]
                if any(all(p.search(f) for p in pats) for f in fields):
                    verified.add(reg)
            exact_regs = verified

        compact_regs: set[str] = set()
        if len(b_compact) >= 4:
            compact_regs = (
                set(self.brand_compact_to_regs.get(b_compact, set())) - exact_regs
            )

        approx_regs: set[str] = set()
        if len(b_compact) >= 5 and len(exact_regs) + len(compact_regs) == 0:
            pk = phonetic_key(b_compact)
            cand_compacts = set(self.phonetic_to_compacts.get(pk, set()))
            if not cand_compacts:
                for cand in self.all_long_compacts:
                    if cand[0] != b_compact[0] or abs(len(cand) - len(b_compact)) > 2:
                        continue
                    if difflib.SequenceMatcher(None, b_compact, cand).ratio() >= 0.84:
                        cand_compacts.add(cand)
            for cand in cand_compacts:
                if (
                    cand != b_compact
                    and difflib.SequenceMatcher(None, b_compact, cand).ratio() >= 0.78
                ):
                    approx_regs.update(self.brand_compact_to_regs.get(cand, set()))
            approx_regs -= exact_regs | compact_regs

        return exact_regs, compact_regs, approx_regs

    def match_in_memory(
        self, regs: set[str], tokens: list[str], *, operator: str = "AND"
    ) -> list[tuple[str, float]]:
        stems = [stem_pt_token(t) for t in tokens if t and t.isalnum()]
        if not stems or not regs:
            return []
        hits: list[tuple[str, float]] = []
        for reg in regs:
            entry = self.reg_data.get(reg)
            if entry is None:
                continue
            a_toks = entry["all_toks"]
            c_toks = entry["comm_toks"]
            matched = [st for st in stems if tokens_match_stem(a_toks, st)]
            if operator == "AND" and len(matched) == len(stems):
                c_cnt = sum(1 for st in stems if tokens_match_stem(c_toks, st))
                hits.append((reg, -float(c_cnt * 2 + len(matched))))
            elif operator == "OR" and matched:
                c_cnt = sum(1 for st in matched if tokens_match_stem(c_toks, st))
                hits.append((reg, -float(c_cnt * 2 + len(matched))))
        return hits

    def brand_field_places(self, reg: str, brand: Optional[str]) -> list[str]:
        entry = self.reg_data.get(reg)
        if not entry or not brand:
            return []
        b_tokens = extract_brand_tokens(brand)
        norm_b = normalize_text(brand) or ""
        b_compact = "".join(TOKEN_RE.findall(norm_b))
        places: list[str] = []

        def field_matches(field_text: str) -> bool:
            if not field_text:
                return False
            if b_tokens and all(
                re.search(rf"\b{re.escape(bt)}\b", field_text) for bt in b_tokens
            ):
                return True
            if len(b_compact) >= 4:
                f_compact = "".join(TOKEN_RE.findall(field_text))
                if b_compact in f_compact:
                    return True
            return False

        if field_matches(entry["comm"]):
            places.append("nome_comercial")
        if field_matches(entry["holder"]):
            places.append("detentor")
        if any(field_matches(mfg) for mfg in entry["mfgs"]):
            places.append("fabricante")
        return places


@dataclass
class _EngineCacheState:
    build_lock: threading.Lock = field(default_factory=threading.Lock)
    db_identity: tuple = ()
    signature: tuple = ()
    index: Optional[BrandVocabIndex] = None


_CACHE_REGISTRY_LOCK = threading.Lock()
_ENGINE_CACHES: weakref.WeakKeyDictionary[Engine, _EngineCacheState] = (
    weakref.WeakKeyDictionary()
)


def _resolve_engine(session: Session) -> Optional[Engine]:
    bind = session.get_bind()
    if bind is None:
        return None
    if isinstance(bind, Engine):
        return bind
    return getattr(bind, "engine", None)


def _get_engine_state(engine: Optional[Engine]) -> Optional[_EngineCacheState]:
    if engine is None:
        return None
    with _CACHE_REGISTRY_LOCK:
        state = _ENGINE_CACHES.get(engine)
        if state is None:
            state = _EngineCacheState()
            _ENGINE_CACHES[engine] = state
        return state


def _compute_db_identity(session: Session, engine: Optional[Engine]) -> tuple:
    if engine is None:
        return ("no_engine",)
    dialect = engine.dialect.name
    url_str = str(engine.url)
    sqlite_file = ""
    if dialect == "sqlite":
        try:
            db_rows = session.execute(text("PRAGMA database_list")).fetchall()
            for row in db_rows:
                if len(row) >= 3 and row[1] == "main":
                    sqlite_file = str(row[2] or "")
                    break
        except Exception:
            sqlite_file = ""
    return (dialect, url_str, sqlite_file)


def _compute_dataset_signature(session: Session) -> tuple[int, tuple]:
    row_stats = session.execute(
        select(
            func.count(MedicalDeviceEntity.id),  # pylint: disable=not-callable
            func.coalesce(func.max(MedicalDeviceEntity.id), 0),
            func.coalesce(func.min(MedicalDeviceEntity.id), 0),
        )
    ).one()
    row_count = int(row_stats[0] or 0)
    if row_count == 0:
        return 0, (0,)

    max_id = int(row_stats[1] or 0)
    min_id = int(row_stats[2] or 0)

    meta_row = session.execute(
        select(
            IngestionMetadataEntity.source_updated_at,
            IngestionMetadataEntity.row_count,
            IngestionMetadataEntity.distinct_registrations,
            IngestionMetadataEntity.last_ingested_at,
        ).where(IngestionMetadataEntity.dataset_key == "medical_devices")
    ).first()
    meta_sig = (
        (
            meta_row[0],
            int(meta_row[1] or 0),
            int(meta_row[2] or 0),
            meta_row[3].isoformat() if meta_row[3] else None,
        )
        if meta_row
        else None
    )

    gen_val: Optional[int] = None
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        try:
            gen_row = session.execute(
                text(
                    "SELECT generation FROM dataset_generations WHERE dataset_key = 'medical_devices'"
                )
            ).first()
            if gen_row is not None:
                gen_val = int(gen_row[0] or 0)
        except Exception:
            gen_val = None

    content_checksum: Optional[int] = None
    if gen_val is None or row_count <= 2000:
        content_checksum = int(
            session.execute(
                select(
                    func.coalesce(
                        func.sum(
                            func.length(MedicalDeviceEntity.commercial_name_normalized)
                            + func.length(MedicalDeviceEntity.holder_name_normalized)
                        ),
                        0,
                    )
                )
            ).scalar()
            or 0
        )

    return row_count, (row_count, max_id, min_id, meta_sig, gen_val, content_checksum)


def invalidate_brand_vocab_cache(bind=None) -> None:
    engine = bind if isinstance(bind, Engine) else getattr(bind, "engine", None)
    with _CACHE_REGISTRY_LOCK:
        if engine is None:
            for state in _ENGINE_CACHES.values():
                state.index = None
                state.signature = ()
        else:
            state = _ENGINE_CACHES.get(engine)
            if state is not None:
                state.index = None
                state.signature = ()


def get_brand_vocab_index(session: Session) -> BrandVocabIndex:
    engine = _resolve_engine(session)
    db_identity = _compute_db_identity(session, engine)
    row_count, sig = _compute_dataset_signature(session)
    if row_count == 0:
        return BrandVocabIndex([])

    state = _get_engine_state(engine)
    if state is None:
        rows = session.execute(
            select(
                MedicalDeviceEntity.registration_number,
                MedicalDeviceEntity.commercial_name_normalized,
                MedicalDeviceEntity.technical_name_normalized,
                MedicalDeviceEntity.holder_name_normalized,
                MedicalDeviceEntity.manufacturer_name_normalized,
            )
        ).all()
        return BrandVocabIndex(rows)

    with state.build_lock:
        if (
            state.index is not None
            and state.db_identity == db_identity
            and state.signature == sig
        ):
            return state.index

        fresh_count, fresh_sig = _compute_dataset_signature(session)
        if fresh_count == 0:
            state.index = None
            state.signature = ()
            return BrandVocabIndex([])

        rows = session.execute(
            select(
                MedicalDeviceEntity.registration_number,
                MedicalDeviceEntity.commercial_name_normalized,
                MedicalDeviceEntity.technical_name_normalized,
                MedicalDeviceEntity.holder_name_normalized,
                MedicalDeviceEntity.manufacturer_name_normalized,
            )
        ).all()
        idx = BrandVocabIndex(rows)
        state.db_identity = db_identity
        state.signature = fresh_sig
        state.index = idx
        return idx
