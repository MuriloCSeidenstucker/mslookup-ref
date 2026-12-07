# pylint: disable=not-callable

import re
import threading
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable, Sequence
from weakref import WeakKeyDictionary

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from src.core.models.pharmaceutical import (
    ActiveIngredientMatch,
    IngredientMatchKind,
    VocabularyEntry,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.utils.normalizer import normalize_text

PHARMACEUTICAL_VOCABULARY_VERSION = "drugs_vocab_v1"

_CONNECTOR_TOKENS = frozenset({"de", "do", "da", "dos", "das", "e", "em", "com"})

_TRAILING_ASSOCIATION_RE = re.compile(r"\+\s*associac(?:ao|oes)$", re.IGNORECASE)
_TRAILING_PERCENT_RE = re.compile(r"\s+\d+(?:[.,]\d+)?%$")
_WORD_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

SALT_OR_ESTER_TOKENS = frozenset(
    {
        "cloridrato",
        "cloreto",
        "sulfato",
        "acetato",
        "citrato",
        "lactato",
        "fosfato",
        "maleato",
        "tartarato",
        "fumarato",
        "succinato",
        "benzoato",
        "nitrato",
        "brometo",
        "iodeto",
        "dipropionato",
        "valerato",
        "propionato",
        "decanoato",
        "besilato",
        "mesilato",
        "sodio",
        "sodica",
        "sodico",
        "potassio",
        "calcio",
        "magnesio",
        "tri-hidratada",
        "trihidratada",
        "monoidratada",
        "monoidratado",
        "di-hidratado",
        "diidratado",
        "hemi-hidratado",
        "anidra",
        "anidro",
        "sesqui-hidratado",
    }
)

CLINICAL_SOLUTION_ALIASES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "soro glicofisiologico",
        "soro glicofisiologico (cloreto de sodio + glicose)",
        ("cloreto de sodio", "glicose"),
    ),
    (
        "solucao glicofisiologica",
        "solucao glicofisiologica (cloreto de sodio + glicose)",
        ("cloreto de sodio", "glicose"),
    ),
    (
        "glicofisiologico",
        "glicofisiologico (cloreto de sodio + glicose)",
        ("cloreto de sodio", "glicose"),
    ),
    (
        "glicofisiologica",
        "glicofisiologica (cloreto de sodio + glicose)",
        ("cloreto de sodio", "glicose"),
    ),
    ("solucao de ringer com lactato", "ringer com lactato", ("ringer com lactato",)),
    ("solucao ringer com lactato", "ringer com lactato", ("ringer com lactato",)),
    ("ringer com lactato", "ringer com lactato", ("ringer com lactato",)),
    ("ringer lactato", "ringer com lactato", ("ringer com lactato",)),
    ("solucao de ringer simples", "ringer simples", ("ringer simples",)),
    ("solucao ringer simples", "ringer simples", ("ringer simples",)),
    ("ringer simples", "ringer simples", ("ringer simples",)),
    ("solucao de ringer", "ringer simples", ("ringer simples",)),
    ("soro fisiologico", "cloreto de sodio", ("cloreto de sodio",)),
    ("solucao fisiologica", "cloreto de sodio", ("cloreto de sodio",)),
)

_APPROXIMATE_STOP_WORDS = frozenset(
    {
        "comprimido",
        "comprimidos",
        "capsula",
        "capsulas",
        "solucao",
        "suspensao",
        "injetavel",
        "pomada",
        "creme",
        "gotas",
        "frasco",
        "ampola",
        "seringa",
        "preenchida",
        "dosagem",
        "concentracao",
        "indicacao",
        "apresentacao",
        "medicamento",
        "associado",
        "sistema",
        "fechado",
        "oral",
        "topico",
        "subcutaneo",
        "subcutanea",
        "intravenoso",
        "intravenosa",
        "intramuscular",
        "oftalmico",
        "oftalmica",
        "aerossol",
        "dispositivo",
        "tubo",
        "bisnaga",
        "envelope",
        "glicemia",
        "aparelho",
        "compativel",
        "testes",
        "teste",
        "glicosimetro",
        "glicosimetros",
        "medidor",
        "sensor",
        "sonda",
        "cateter",
        "vaso",
        "constrito",
        "constritor",
        "emulsao",
        "doses",
    }
    | SALT_OR_ESTER_TOKENS
)


@dataclass(frozen=True)
class VocabularyBuildResult:
    entries: dict[str, VocabularyEntry]
    ordered_entries: tuple[VocabularyEntry, ...]
    single_word_entries: tuple[VocabularyEntry, ...]
    first_token_index: dict[str, tuple[VocabularyEntry, ...]]
    token_index: dict[str, tuple[VocabularyEntry, ...]]
    commercial_names: frozenset[str]
    source_rows_scanned: int
    version: str = PHARMACEUTICAL_VOCABULARY_VERSION


def _split_top_level_ingredients(raw_value: str) -> list[str]:
    cleaned = _TRAILING_ASSOCIATION_RE.sub("", raw_value).strip()
    if not cleaned:
        return []
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    length = len(cleaned)
    idx = 0
    while idx < length:
        ch = cleaned[idx]
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            current.append(ch)
        elif depth == 0 and ch in {";", "+"}:
            part = "".join(current).strip()
            if part:
                parts.append(part)
            current = []
        elif (
            depth == 0
            and ch == ","
            and idx + 1 < length
            and cleaned[idx + 1].isspace()
            and not (
                idx > 0
                and cleaned[idx - 1].isdigit()
                and idx + 2 < length
                and cleaned[idx + 2].isdigit()
            )
        ):
            part = "".join(current).strip()
            if part:
                parts.append(part)
            current = []
        else:
            current.append(ch)
        idx += 1
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return parts


def _normalize_ingredient_part(raw_part: str) -> str | None:
    norm = normalize_text(raw_part)
    if not norm:
        return None
    norm = _TRAILING_PERCENT_RE.sub("", norm).strip()
    norm = norm.strip(" ,;.")
    if (
        not norm
        or norm in {"associacoes", "associacao", "ass"}
        or norm in SALT_OR_ESTER_TOKENS
        or len(norm) < 3
    ):
        return None
    if re.fullmatch(r"[\d\s.,/-]+", norm):
        return None
    return norm


def _tokenize(text: str) -> tuple[str, ...]:
    return tuple(_WORD_RE.findall(text))


_VOCAB_CACHE_LOCK = threading.Lock()
_VOCAB_CACHE: WeakKeyDictionary[
    Engine, tuple[tuple[int, int, int, int], "VocabularyBuildResult"]
] = WeakKeyDictionary()


def invalidate_pharmaceutical_vocabulary_cache(engine: Engine | None = None) -> None:
    with _VOCAB_CACHE_LOCK:
        if engine is None:
            _VOCAB_CACHE.clear()
        else:
            _VOCAB_CACHE.pop(engine, None)


class PharmaceuticalVocabularyService:
    def __init__(self, build_result: VocabularyBuildResult):
        self.__vocab = build_result

    @property
    def version(self) -> str:
        return self.__vocab.version

    @property
    def entries_count(self) -> int:
        return len(self.__vocab.entries)

    @property
    def commercial_names_count(self) -> int:
        return len(self.__vocab.commercial_names)

    @property
    def ordered_entries(self) -> tuple[VocabularyEntry, ...]:
        return self.__vocab.ordered_entries

    @property
    def commercial_names(self) -> frozenset[str]:
        return self.__vocab.commercial_names

    @classmethod
    def from_session(cls, session: Session) -> "PharmaceuticalVocabularyService":
        bind = session.get_bind()
        signature: tuple[int, int, int, int] | None = None
        if isinstance(bind, Engine):
            sig_row = session.execute(
                select(
                    func.count(DrugEntity.id),
                    func.min(DrugEntity.id),
                    func.max(DrugEntity.id),
                    func.sum(
                        func.length(
                            func.coalesce(DrugEntity.active_ingredient_normalized, "")
                        )
                    ),
                )
            ).one()
            signature = (
                int(sig_row[0] or 0),
                int(sig_row[1] or 0),
                int(sig_row[2] or 0),
                int(sig_row[3] or 0),
            )
            with _VOCAB_CACHE_LOCK:
                cached = _VOCAB_CACHE.get(bind)
                if cached is not None and cached[0] == signature:
                    return cls(cached[1])
        rows = session.execute(
            select(
                DrugEntity.active_ingredient,
                DrugEntity.product_name,
            )
        ).all()
        service = cls.from_raw_records(
            active_ingredients=(row[0] for row in rows if row[0]),
            product_names=(row[1] for row in rows if row[1]),
            source="ANVISA_DRUGS_LOCAL_DB",
        )
        if isinstance(bind, Engine) and signature is not None:
            with _VOCAB_CACHE_LOCK:
                _VOCAB_CACHE[bind] = (signature, service.__vocab)
        return service

    @classmethod
    def from_raw_records(
        cls,
        *,
        active_ingredients: Iterable[str],
        product_names: Iterable[str] = (),
        source: str = "ANVISA_DRUGS_LOCAL_DB",
    ) -> "PharmaceuticalVocabularyService":
        originals_map: dict[str, list[str]] = {}
        rows_count = 0
        for raw in active_ingredients:
            rows_count += 1
            for piece in _split_top_level_ingredients(raw):
                norm = _normalize_ingredient_part(piece)
                if not norm:
                    continue
                bucket = originals_map.setdefault(norm, [])
                clean_orig = " ".join(piece.strip().split())
                if clean_orig not in bucket:
                    bucket.append(clean_orig)

        entries: dict[str, VocabularyEntry] = {}
        token_index_lists: dict[str, list[VocabularyEntry]] = {}
        first_token_lists: dict[str, list[VocabularyEntry]] = {}
        for norm, origs in originals_map.items():
            tokens = _tokenize(norm)
            if not tokens:
                continue
            entry = VocabularyEntry(
                canonical_name=norm,
                normalized_name=norm,
                original_names=tuple(origs[:10]),
                source=source,
                vocabulary_version=PHARMACEUTICAL_VOCABULARY_VERSION,
                is_compound=len(tokens) > 1,
                word_count=len(tokens),
                tokens=tokens,
            )
            entries[norm] = entry
            first_tok = tokens[0]
            first_token_lists.setdefault(first_tok, []).append(entry)
            first_hyphenless = first_tok.replace("-", "")
            if first_hyphenless != first_tok:
                first_token_lists.setdefault(first_hyphenless, []).append(entry)
            for token in set(tokens):
                if len(token) >= 3 and token not in SALT_OR_ESTER_TOKENS:
                    token_index_lists.setdefault(token, []).append(entry)

        ordered = tuple(
            sorted(
                entries.values(),
                key=lambda item: (
                    -item.word_count,
                    -len(item.normalized_name),
                    item.normalized_name,
                ),
            )
        )
        single_word_entries = tuple(e for e in ordered if e.word_count == 1)
        first_token_index = {
            tok: tuple(
                sorted(
                    set(items),
                    key=lambda item: (
                        -item.word_count,
                        -len(item.normalized_name),
                        item.normalized_name,
                    ),
                )
            )
            for tok, items in first_token_lists.items()
        }
        token_index = {
            token: tuple(
                sorted(
                    items,
                    key=lambda item: (
                        item.word_count,
                        len(item.normalized_name),
                        item.normalized_name,
                    ),
                )
            )
            for token, items in token_index_lists.items()
        }

        comm_names = frozenset(
            name
            for raw_name in product_names
            if (name := normalize_text(raw_name))
            and name not in entries
            and len(name) >= 3
        )

        return cls(
            VocabularyBuildResult(
                entries=entries,
                ordered_entries=ordered,
                single_word_entries=single_word_entries,
                first_token_index=first_token_index,
                token_index=token_index,
                commercial_names=comm_names,
                source_rows_scanned=rows_count,
            )
        )

    def get_entry(self, normalized_name: str) -> VocabularyEntry | None:
        return self.__vocab.entries.get(normalized_name)

    def match_text(
        self,
        text: str,
        *,
        is_medication_likely: bool = True,
    ) -> tuple[list[ActiveIngredientMatch], list[ActiveIngredientMatch], str | None]:
        norm = normalize_text(text) or ""
        if not norm:
            return [], [], None

        working = f" {norm} "
        matched_exact: list[ActiveIngredientMatch] = []
        matched_canonicals: set[str] = set()

        working = self._match_clinical_solution_aliases(
            working,
            matched_exact=matched_exact,
            matched_canonicals=matched_canonicals,
        )

        working = self._match_exact_vocabulary_entries(
            working,
            matched_exact=matched_exact,
            matched_canonicals=matched_canonicals,
        )

        working = self._match_inverted_salt_phrases(
            working,
            matched_exact=matched_exact,
            matched_canonicals=matched_canonicals,
        )

        hypotheses: list[ActiveIngredientMatch] = []
        if is_medication_likely:
            hypotheses = self._match_approximate_or_specialized_hypotheses(
                working,
                matched_canonicals=matched_canonicals,
            )

        hypothesis_texts = {item.matched_text for item in hypotheses}
        commercial_name = self._detect_commercial_name(
            norm, matched_canonicals, hypothesis_texts
        )
        return matched_exact, hypotheses, commercial_name

    def _match_clinical_solution_aliases(
        self,
        working: str,
        *,
        matched_exact: list[ActiveIngredientMatch],
        matched_canonicals: set[str],
    ) -> str:
        updated = working
        for (
            alias_phrase,
            evidence_label,
            canonical_targets,
        ) in CLINICAL_SOLUTION_ALIASES:
            pattern = re.compile(
                rf"(?<![a-z0-9-]){re.escape(alias_phrase)}(?![a-z0-9-])"
            )
            match = pattern.search(updated)
            if not match:
                continue
            prefix_context = updated[max(0, match.start() - 4) : match.start()]
            is_vehicle = prefix_context.endswith(" em ")
            if not is_vehicle:
                for canonical in canonical_targets:
                    if canonical in matched_canonicals:
                        continue
                    entry = self.__vocab.entries.get(canonical)
                    orig = (
                        entry.original_names[0]
                        if entry and entry.original_names
                        else canonical
                    )
                    matched_exact.append(
                        ActiveIngredientMatch(
                            canonical_name=canonical,
                            normalized_name=canonical,
                            original_source_name=orig,
                            matched_text=match.group(0),
                            match_kind=IngredientMatchKind.CLINICAL_SOLUTION_ALIAS,
                            confidence="EXACT",
                            similarity=1.0,
                            is_hypothesis=False,
                            chemical_variant_preserved=True,
                            evidence=f"Expressão clínica '{evidence_label}'",
                        )
                    )
                    matched_canonicals.add(canonical)
            updated = pattern.sub(" ", updated, count=1)
        return updated

    def _match_exact_vocabulary_entries(
        self,
        working: str,
        *,
        matched_exact: list[ActiveIngredientMatch],
        matched_canonicals: set[str],
    ) -> str:
        updated = working
        present_tokens = set(_tokenize(working))
        if not present_tokens:
            return updated
        candidate_entries_set: set[VocabularyEntry] = set()
        for tok in present_tokens:
            candidate_entries_set.update(self.__vocab.first_token_index.get(tok, ()))
            if "-" in tok:
                candidate_entries_set.update(
                    self.__vocab.first_token_index.get(tok.replace("-", ""), ())
                )
        candidate_entries = sorted(
            candidate_entries_set,
            key=lambda item: (
                -item.word_count,
                -len(item.normalized_name),
                item.normalized_name,
            ),
        )
        for entry in candidate_entries:
            if len(entry.normalized_name) < 3:
                continue
            variants = [entry.normalized_name]
            hyphenless = entry.normalized_name.replace("-", "")
            if hyphenless != entry.normalized_name:
                variants.append(hyphenless)
            for variant in variants:
                if variant not in updated:
                    continue
                pattern = re.compile(
                    rf"(?<![a-z0-9-]){re.escape(variant)}(?![a-z0-9-])"
                )
                match = pattern.search(updated)
                if not match:
                    continue
                if entry.canonical_name not in matched_canonicals:
                    matched_exact.append(
                        ActiveIngredientMatch(
                            canonical_name=entry.canonical_name,
                            normalized_name=entry.normalized_name,
                            original_source_name=entry.original_names[0],
                            matched_text=match.group(0),
                            match_kind=IngredientMatchKind.EXACT,
                            confidence="EXACT",
                            similarity=1.0,
                            is_hypothesis=False,
                            chemical_variant_preserved=True,
                            evidence=f"{entry.source} ({entry.vocabulary_version})",
                        )
                    )
                    matched_canonicals.add(entry.canonical_name)
                updated = pattern.sub(" ", updated)
                break
        return updated

    def _match_inverted_salt_phrases(
        self,
        working: str,
        *,
        matched_exact: list[ActiveIngredientMatch],
        matched_canonicals: set[str],
    ) -> str:
        remaining_tokens = _tokenize(working)
        if not remaining_tokens:
            return working
        salts_present = [t for t in remaining_tokens if t in SALT_OR_ESTER_TOKENS]
        if not salts_present:
            return working

        non_salts_present = [
            t
            for t in remaining_tokens
            if t not in SALT_OR_ESTER_TOKENS and len(t) >= 4 and not t.isdigit()
        ]
        matched_single_bases = [
            idx
            for idx, item in enumerate(matched_exact)
            if " " not in item.canonical_name
            and item.match_kind == IngredientMatchKind.EXACT
        ]

        updated = working
        for item_idx in list(matched_single_bases):
            base_token = matched_exact[item_idx].canonical_name
            candidates = self.__vocab.token_index.get(base_token, ())
            for entry in candidates:
                if not entry.is_compound:
                    continue
                entry_salts = {t for t in entry.tokens if t in SALT_OR_ESTER_TOKENS}
                entry_non_salts = {
                    t
                    for t in entry.tokens
                    if t not in SALT_OR_ESTER_TOKENS and t not in _CONNECTOR_TOKENS
                }
                if (
                    entry_non_salts == {base_token}
                    and entry_salts
                    and entry_salts.issubset(set(salts_present))
                ):
                    matched_canonicals.discard(base_token)
                    matched_exact[item_idx] = ActiveIngredientMatch(
                        canonical_name=entry.canonical_name,
                        normalized_name=entry.normalized_name,
                        original_source_name=entry.original_names[0],
                        matched_text=f"{base_token} + {' '.join(sorted(entry_salts))}",
                        match_kind=IngredientMatchKind.INVERTED_SALT,
                        confidence="EXACT",
                        similarity=1.0,
                        is_hypothesis=False,
                        chemical_variant_preserved=True,
                        evidence="Reordenação determinística de sal/base sobre vocabulário oficial",
                    )
                    matched_canonicals.add(entry.canonical_name)
                    for salt_tok in entry_salts:
                        updated = re.sub(
                            rf"(?<![a-z0-9-]){re.escape(salt_tok)}(?![a-z0-9-])",
                            " ",
                            updated,
                            count=1,
                        )
                    salts_present = [
                        t for t in _tokenize(updated) if t in SALT_OR_ESTER_TOKENS
                    ]
                    break

        if not salts_present or not non_salts_present:
            return updated

        for base_token in non_salts_present:
            candidates = self.__vocab.token_index.get(base_token, ())
            for entry in candidates:
                if not entry.is_compound:
                    continue
                entry_salts = {t for t in entry.tokens if t in SALT_OR_ESTER_TOKENS}
                entry_non_salts = {
                    t
                    for t in entry.tokens
                    if t not in SALT_OR_ESTER_TOKENS and t not in _CONNECTOR_TOKENS
                }
                if (
                    entry_non_salts == {base_token}
                    and entry_salts
                    and entry_salts.issubset(set(salts_present))
                ):
                    if entry.canonical_name not in matched_canonicals:
                        matched_exact.append(
                            ActiveIngredientMatch(
                                canonical_name=entry.canonical_name,
                                normalized_name=entry.normalized_name,
                                original_source_name=entry.original_names[0],
                                matched_text=f"{base_token} + {' '.join(sorted(entry_salts))}",
                                match_kind=IngredientMatchKind.INVERTED_SALT,
                                confidence="EXACT",
                                similarity=1.0,
                                is_hypothesis=False,
                                chemical_variant_preserved=True,
                                evidence="Reordenação determinística de sal/base sobre vocabulário oficial",
                            )
                        )
                        matched_canonicals.add(entry.canonical_name)
                    for token_to_clear in (base_token, *entry_salts):
                        updated = re.sub(
                            rf"(?<![a-z0-9-]){re.escape(token_to_clear)}(?![a-z0-9-])",
                            " ",
                            updated,
                            count=1,
                        )
                    break
        return updated

    def _match_approximate_or_specialized_hypotheses(
        self,
        working: str,
        *,
        matched_canonicals: set[str],
    ) -> list[ActiveIngredientMatch]:
        hypotheses: list[ActiveIngredientMatch] = []
        seen_hyp: set[str] = set(matched_canonicals)

        remaining_tokens = _tokenize(working)
        candidate_tokens = [
            tok
            for tok in remaining_tokens
            if len(tok) >= 6
            and tok not in _APPROXIMATE_STOP_WORDS
            and not any(ch.isdigit() for ch in tok)
        ]

        for tok in candidate_tokens:
            exact_family = self.__vocab.token_index.get(tok, ())
            best_entry: VocabularyEntry | None = None
            best_ratio = 0.0
            for entry in self.__vocab.single_word_entries:
                if entry.normalized_name[0] != tok[0]:
                    continue
                if abs(len(entry.normalized_name) - len(tok)) > 2:
                    continue
                ratio = SequenceMatcher(None, tok, entry.normalized_name).ratio()
                if ratio >= 0.84 and ratio > best_ratio:
                    best_ratio = ratio
                    best_entry = entry

            if best_entry and best_entry.canonical_name not in seen_hyp:
                seen_hyp.add(best_entry.canonical_name)
                hypotheses.append(
                    ActiveIngredientMatch(
                        canonical_name=best_entry.canonical_name,
                        normalized_name=best_entry.normalized_name,
                        original_source_name=best_entry.original_names[0],
                        matched_text=tok,
                        match_kind=IngredientMatchKind.APPROXIMATE_HYPOTHESIS,
                        confidence="HYPOTHESIS",
                        similarity=round(best_ratio, 3),
                        is_hypothesis=True,
                        chemical_variant_preserved=True,
                        evidence=f"Similaridade ortográfica ({round(best_ratio, 3)}) entre '{tok}' e '{best_entry.canonical_name}'",
                    )
                )
                continue

            if exact_family:
                for entry in exact_family[:3]:
                    if entry.canonical_name in seen_hyp:
                        continue
                    seen_hyp.add(entry.canonical_name)
                    hypotheses.append(
                        ActiveIngredientMatch(
                            canonical_name=entry.canonical_name,
                            normalized_name=entry.normalized_name,
                            original_source_name=entry.original_names[0],
                            matched_text=tok,
                            match_kind=IngredientMatchKind.APPROXIMATE_HYPOTHESIS,
                            confidence="HYPOTHESIS",
                            similarity=round(
                                len(tok) / max(len(entry.normalized_name), 1), 3
                            ),
                            is_hypothesis=True,
                            chemical_variant_preserved=True,
                            evidence=f"Token base '{tok}' presente em variante específica '{entry.canonical_name}'",
                        )
                    )

        return hypotheses

    def _detect_commercial_name(
        self,
        normalized_text: str,
        matched_canonicals: Sequence[str] | set[str],
        hypothesis_texts: set[str],
    ) -> str | None:
        tokens = _tokenize(normalized_text)
        matched_tokens = {tok for item in matched_canonicals for tok in _tokenize(item)}
        for token in tokens:
            if (
                len(token) >= 5
                and token in self.__vocab.commercial_names
                and token not in matched_canonicals
                and token not in matched_tokens
                and token not in hypothesis_texts
                and token not in _APPROXIMATE_STOP_WORDS
            ):
                return token
        return None
