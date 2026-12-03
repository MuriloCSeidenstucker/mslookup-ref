import hashlib
import json
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.errors.domain_errors import BadRequestDomainError
from src.core.models.commercial_knowledge import (
    AliasKind,
    BusinessNameType,
    IdentityStatus,
    KnowledgeSource,
    LegacyImportReport,
    RelationshipType,
    VerificationStatus,
)
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessIdentityEntity,
    KnowledgeImportBatchEntity,
)
from src.repositories.commercial_knowledge_repository import (
    CommercialKnowledgeRepository,
    compact_commercial_text,
    normalize_commercial_text,
    validate_cnpj,
)


class LegacyKnowledgeImportService:
    def __init__(self, session: Session):
        self.__session = session
        self.__repo = CommercialKnowledgeRepository(session)

    @staticmethod
    def _parse_and_validate_json(file_path: Path) -> tuple[str, list[dict]]:
        if not file_path.exists() or not file_path.is_file():
            raise BadRequestDomainError(
                f"Arquivo de conhecimento legado não encontrado: {file_path}"
            )
        raw_bytes = file_path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise BadRequestDomainError(
                f"JSON inválido no arquivo legado {file_path.name}."
            ) from exc

        if not isinstance(payload, dict) or not isinstance(
            payload.get("laboratories"), list
        ):
            raise BadRequestDomainError(
                "Estrutura inválida: JSON deve conter objeto raiz com lista 'laboratories'."
            )
        return sha256, payload["laboratories"]

    @staticmethod
    def _is_official_identity(identity: BusinessIdentityEntity) -> bool:
        return (
            identity.source
            in (
                KnowledgeSource.ANVISA_DRUGS.value,
                KnowledgeSource.ANVISA_MEDICAL_DEVICES.value,
            )
            or identity.last_official_sync_at is not None
        )

    @staticmethod
    def _analyze_entries(entries: list[dict]) -> dict:
        by_cnpj: dict[str, list[dict]] = defaultdict(list)
        no_cnpj_entries: list[dict] = []
        invalid_entries: list[dict] = []
        name_to_cnpjs: dict[str, set[str]] = defaultdict(set)
        exact_name_to_cnpjs: dict[str, set[str]] = defaultdict(set)
        alias_compact_to_cnpjs: dict[str, set[str]] = defaultdict(set)
        alias_norm_to_cnpjs: dict[str, set[str]] = defaultdict(set)
        alias_raw_by_norm: dict[str, set[str]] = defaultdict(set)
        redundant_compact_aliases: list[dict] = []

        for idx, raw_entry in enumerate(entries):
            if not isinstance(raw_entry, dict):
                invalid_entries.append({"index": idx, "reason": "entry_not_object"})
                continue

            full_name = str(raw_entry.get("full_name") or "").strip()
            raw_cnpj = str(raw_entry.get("cnpj") or "").strip()
            abbreviations = raw_entry.get("abbreviations")
            linked = raw_entry.get("linked") or []

            if not full_name:
                invalid_entries.append({"index": idx, "reason": "missing_full_name"})
                continue
            if not isinstance(abbreviations, list) or not all(
                isinstance(a, str) and a.strip() for a in abbreviations
            ):
                invalid_entries.append(
                    {
                        "index": idx,
                        "full_name": full_name,
                        "reason": "invalid_abbreviations",
                    }
                )
                continue
            if not isinstance(linked, list) or not all(
                isinstance(t, str) and t.strip() for t in linked
            ):
                invalid_entries.append(
                    {
                        "index": idx,
                        "full_name": full_name,
                        "reason": "invalid_linked",
                    }
                )
                continue

            clean_abbrs = [a.strip() for a in abbreviations]
            clean_linked = [t.strip() for t in linked]

            if raw_cnpj:
                valid_cnpj = validate_cnpj(raw_cnpj)
                if not valid_cnpj:
                    invalid_entries.append(
                        {
                            "index": idx,
                            "full_name": full_name,
                            "raw_cnpj": raw_cnpj,
                            "reason": "invalid_cnpj",
                        }
                    )
                    continue
                record = {
                    "index": idx,
                    "full_name": full_name,
                    "cnpj": valid_cnpj,
                    "abbreviations": clean_abbrs,
                    "linked": clean_linked,
                }
                by_cnpj[valid_cnpj].append(record)
                exact_name_to_cnpjs[full_name].add(valid_cnpj)
                name_to_cnpjs[normalize_commercial_text(full_name)].add(valid_cnpj)

                compact_seen: dict[str, list[str]] = defaultdict(list)
                for abbr in clean_abbrs:
                    a_norm = normalize_commercial_text(abbr)
                    a_comp = compact_commercial_text(abbr)
                    alias_norm_to_cnpjs[a_norm].add(valid_cnpj)
                    alias_compact_to_cnpjs[a_comp].add(valid_cnpj)
                    alias_raw_by_norm[a_norm].add(abbr)
                    compact_seen[a_comp].append(abbr)
                for a_comp, origs in compact_seen.items():
                    if len(origs) > 1:
                        redundant_compact_aliases.append(
                            {
                                "cnpj": valid_cnpj,
                                "full_name": full_name,
                                "alias_compact": a_comp,
                                "variants": origs,
                            }
                        )
            else:
                no_cnpj_entries.append(
                    {
                        "index": idx,
                        "full_name": full_name,
                        "cnpj": None,
                        "abbreviations": clean_abbrs,
                        "linked": clean_linked,
                    }
                )

        duplicate_cnpjs = [
            {
                "cnpj": cnpj,
                "names": [r["full_name"] for r in group],
                "indices": [r["index"] for r in group],
            }
            for cnpj, group in by_cnpj.items()
            if len(group) > 1
        ]

        ambiguous_aliases = [
            {
                "alias_compact": a_comp,
                "cnpjs": sorted(cnpjs),
            }
            for a_comp, cnpjs in sorted(alias_compact_to_cnpjs.items())
            if len(cnpjs) > 1
        ]

        return {
            "by_cnpj": by_cnpj,
            "no_cnpj_entries": no_cnpj_entries,
            "invalid_entries": invalid_entries,
            "exact_name_to_cnpjs": exact_name_to_cnpjs,
            "name_to_cnpjs": name_to_cnpjs,
            "duplicate_cnpjs": duplicate_cnpjs,
            "redundant_compact_aliases": redundant_compact_aliases,
            "ambiguous_aliases": ambiguous_aliases,
        }

    def _run_import_plan(
        self,
        *,
        file_path: Path,
        sha256: str,
        entries: list[dict],
        dry_run: bool,
    ) -> LegacyImportReport:
        analysis = self._analyze_entries(entries)
        now = datetime.now(timezone.utc)

        identities_created = 0
        identities_reused = 0
        identities_preserved_official = 0
        names_created = 0
        aliases_created = 0
        relationships_created = 0
        relationships_unresolved = 0
        unresolved_links: list[dict] = []
        consolidated_duplicate_aliases: list[dict] = []
        consolidated_relationships: list[dict] = []

        cnpj_to_identity: dict[str, BusinessIdentityEntity] = {}
        name_to_identity: dict[str, BusinessIdentityEntity] = {}

        for cnpj, group in analysis["by_cnpj"].items():
            primary_name = group[0]["full_name"]
            existing = self.__repo.get_by_cnpj(cnpj)
            if existing is None:
                identity = self.__repo.create_identity(
                    cnpj=cnpj,
                    reference_name=primary_name,
                    country="BRASIL",
                    source=KnowledgeSource.LEGACY_DICTIONARY.value,
                    status=IdentityStatus.UNVERIFIED.value,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    now=now,
                    source_updated_at=None,
                )
                identities_created += 1
            else:
                identity = existing
                identity.last_seen_at = now
                identities_reused += 1
                if self._is_official_identity(identity):
                    identities_preserved_official += 1

            cnpj_to_identity[cnpj] = identity
            is_official = self._is_official_identity(identity)

            for pos, rec in enumerate(group):
                fname = rec["full_name"]
                name_to_identity[fname] = identity
                name_to_identity[normalize_commercial_text(fname)] = identity
                name_type = (
                    BusinessNameType.LEGACY_INDETERMINATE.value
                    if is_official or pos > 0
                    else BusinessNameType.LEGAL_NAME.value
                )
                _, created_name = self.__repo.ensure_name(
                    identity_id=identity.id,
                    name=fname,
                    name_type=name_type,
                    source=KnowledgeSource.LEGACY_DICTIONARY.value,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    is_primary=(not is_official and pos == 0),
                    observed_at=now,
                    source_reference=file_path.name,
                )
                if created_name:
                    names_created += 1

                alias_ref = f"{file_path.name}#{rec['index']}:{fname}"
                for abbr in rec["abbreviations"]:
                    _, created_alias = self.__repo.ensure_alias(
                        identity_id=identity.id,
                        alias=abbr,
                        alias_kind=AliasKind.LEGACY_ABBREVIATION.value,
                        source=KnowledgeSource.LEGACY_DICTIONARY.value,
                        verification_status=VerificationStatus.UNVERIFIED.value,
                        source_reference=alias_ref,
                    )
                    if created_alias:
                        aliases_created += 1
                    else:
                        consolidated_duplicate_aliases.append(
                            {
                                "cnpj": cnpj,
                                "alias": abbr,
                                "full_name": fname,
                                "index": rec["index"],
                            }
                        )

        for rec in analysis["no_cnpj_entries"]:
            fname = rec["full_name"]
            f_norm = normalize_commercial_text(fname)
            existing_list = self.__repo.find_identities_by_reference_name_norm(f_norm)
            if existing_list:
                identity = existing_list[0]
                identity.last_seen_at = now
                identities_reused += 1
            else:
                identity = self.__repo.create_identity(
                    cnpj=None,
                    reference_name=fname,
                    country=None,
                    source=KnowledgeSource.LEGACY_DICTIONARY.value,
                    status=IdentityStatus.UNVERIFIED.value,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    now=now,
                )
                identities_created += 1

            name_to_identity[fname] = identity
            name_to_identity[f_norm] = identity
            _, created_name = self.__repo.ensure_name(
                identity_id=identity.id,
                name=fname,
                name_type=BusinessNameType.LEGACY_INDETERMINATE.value,
                source=KnowledgeSource.LEGACY_DICTIONARY.value,
                verification_status=VerificationStatus.UNVERIFIED.value,
                is_primary=True,
                observed_at=now,
                source_reference=file_path.name,
            )
            if created_name:
                names_created += 1
            alias_ref = f"{file_path.name}#{rec['index']}:{fname}"
            for abbr in rec["abbreviations"]:
                _, created_alias = self.__repo.ensure_alias(
                    identity_id=identity.id,
                    alias=abbr,
                    alias_kind=AliasKind.LEGACY_ABBREVIATION.value,
                    source=KnowledgeSource.LEGACY_DICTIONARY.value,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    source_reference=alias_ref,
                )
                if created_alias:
                    aliases_created += 1
                else:
                    consolidated_duplicate_aliases.append(
                        {
                            "cnpj": None,
                            "alias": abbr,
                            "full_name": fname,
                            "index": rec["index"],
                        }
                    )

        self.__session.flush()

        all_source_records = [
            rec for group in analysis["by_cnpj"].values() for rec in group
        ] + analysis["no_cnpj_entries"]

        for rec in all_source_records:
            src_identity = (
                cnpj_to_identity[rec["cnpj"]]
                if rec["cnpj"]
                else name_to_identity[rec["full_name"]]
            )
            for target_name in rec["linked"]:
                target_norm = normalize_commercial_text(target_name)
                target_identity = name_to_identity.get(
                    target_name
                ) or name_to_identity.get(target_norm)
                if target_identity is None:
                    db_matches = self.__repo.find_names_by_normalized(target_norm)
                    if len(db_matches) == 1:
                        target_identity = db_matches[0][1]

                rel_evidence = (
                    f"legacy_linked:{file_path.name}#{rec['index']}:"
                    f"{rec['full_name']}->{target_name}"
                )
                _, created_rel = self.__repo.ensure_relationship(
                    source_identity_id=src_identity.id,
                    target_identity_id=(
                        target_identity.id if target_identity is not None else None
                    ),
                    unresolved_target_name=(
                        None if target_identity is not None else target_name
                    ),
                    relationship_type=RelationshipType.LEGACY_UNTYPED.value,
                    source=KnowledgeSource.LEGACY_DICTIONARY.value,
                    evidence=rel_evidence,
                    verification_status=VerificationStatus.UNVERIFIED.value,
                )
                if created_rel:
                    relationships_created += 1
                else:
                    consolidated_relationships.append(
                        {
                            "source_cnpj": rec["cnpj"],
                            "source_full_name": rec["full_name"],
                            "target_name": target_name,
                            "index": rec["index"],
                            "evidence": rel_evidence,
                        }
                    )
                if target_identity is None:
                    relationships_unresolved += 1
                    unresolved_links.append(
                        {
                            "source_full_name": rec["full_name"],
                            "source_cnpj": rec["cnpj"],
                            "unresolved_target_name": target_name,
                        }
                    )

        batch_id: Optional[str] = None
        report = LegacyImportReport(
            batch_id=None,
            file_path=str(file_path),
            file_sha256=sha256,
            dry_run=dry_run,
            entries_read=len(entries),
            distinct_cnpjs=len(analysis["by_cnpj"]),
            identities_created=identities_created,
            identities_reused=identities_reused,
            identities_preserved_official=identities_preserved_official,
            names_created=names_created,
            aliases_created=aliases_created,
            relationships_created=relationships_created,
            relationships_unresolved_target=relationships_unresolved,
            duplicate_cnpjs=analysis["duplicate_cnpjs"],
            redundant_compact_aliases=analysis["redundant_compact_aliases"],
            ambiguous_aliases=analysis["ambiguous_aliases"],
            unresolved_links=unresolved_links,
            invalid_entries=analysis["invalid_entries"],
            consolidated_duplicate_aliases=consolidated_duplicate_aliases,
            consolidated_relationships=consolidated_relationships,
        )

        if not dry_run:
            batch_id = str(uuid4())
            report.batch_id = batch_id
            self.__repo.add_import_batch(
                KnowledgeImportBatchEntity(
                    id=batch_id,
                    source_name=KnowledgeSource.LEGACY_DICTIONARY.value,
                    file_path=str(file_path),
                    file_sha256=sha256,
                    is_dry_run=False,
                    entries_read=len(entries),
                    summary_json=json.dumps(asdict(report), ensure_ascii=False),
                    imported_at=now,
                )
            )
        return report

    def import_from_file(
        self, file_path: str | Path, *, dry_run: bool = False
    ) -> LegacyImportReport:
        resolved_path = Path(file_path)
        sha256, entries = self._parse_and_validate_json(resolved_path)

        if dry_run:
            savepoint = self.__session.begin_nested()
            try:
                report = self._run_import_plan(
                    file_path=resolved_path,
                    sha256=sha256,
                    entries=entries,
                    dry_run=True,
                )
            finally:
                savepoint.rollback()
            return report

        try:
            report = self._run_import_plan(
                file_path=resolved_path,
                sha256=sha256,
                entries=entries,
                dry_run=False,
            )
            self.__session.commit()
            return report
        except Exception:
            self.__session.rollback()
            raise
