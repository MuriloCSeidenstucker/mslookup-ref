import csv
import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.pharmaceutical import (
    ActiveIngredientMatch,
    ConcentrationComponent,
    ConcentrationDimension,
    ExtractedEvidence,
    IngredientMatchKind,
    PharmaceuticalProfile,
    ProfileCompleteness,
    ReleaseType,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import (
    ensure_drug_presentation_tables,
)
from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)

PHARMACEUTICAL_INTERPRETER_VERSION = "pharm_interp_v1"

CMED_REQUIRED_COLUMNS: tuple[str, ...] = (
    "SUBSTÂNCIA",
    "CNPJ",
    "LABORATÓRIO",
    "CÓDIGO GGREM",
    "REGISTRO",
    "PRODUTO",
    "APRESENTAÇÃO",
)


def serialize_pharmaceutical_profile(profile: PharmaceuticalProfile) -> str:
    payload = {
        "original_description": profile.original_description,
        "normalized_description": profile.normalized_description,
        "source_kind": profile.source_kind,
        "is_medication_likely": profile.is_medication_likely,
        "completeness": profile.completeness.value,
        "non_medication_indicators": profile.non_medication_indicators,
        "active_ingredients": [
            {
                **asdict(item),
                "match_kind": item.match_kind.value,
            }
            for item in profile.active_ingredients
        ],
        "ingredient_hypotheses": [
            {
                **asdict(item),
                "match_kind": item.match_kind.value,
            }
            for item in profile.ingredient_hypotheses
        ],
        "commercial_name_informed": profile.commercial_name_informed,
        "concentrations": [
            {
                "raw_text": c.raw_text,
                "numerator_value": str(c.numerator_value),
                "numerator_unit": c.numerator_unit,
                "denominator_value": (
                    str(c.denominator_value)
                    if c.denominator_value is not None
                    else None
                ),
                "denominator_unit": c.denominator_unit,
                "dimension": c.dimension.value,
                "percentage_base": c.percentage_base,
                "is_supported": c.is_supported,
                "ambiguity_note": c.ambiguity_note,
            }
            for c in profile.concentrations
        ],
        "unit_quantities": [
            {
                "raw_text": c.raw_text,
                "numerator_value": str(c.numerator_value),
                "numerator_unit": c.numerator_unit,
                "denominator_value": (
                    str(c.denominator_value)
                    if c.denominator_value is not None
                    else None
                ),
                "denominator_unit": c.denominator_unit,
                "dimension": c.dimension.value,
                "percentage_base": c.percentage_base,
                "is_supported": c.is_supported,
                "ambiguity_note": c.ambiguity_note,
            }
            for c in profile.unit_quantities
        ],
        "unsupported_expressions": profile.unsupported_expressions,
        "pharmaceutical_form": profile.pharmaceutical_form,
        "pharmaceutical_form_raw": profile.pharmaceutical_form_raw,
        "administration_route": profile.administration_route,
        "administration_route_raw": profile.administration_route_raw,
        "container_type": profile.container_type,
        "container_type_raw": profile.container_type_raw,
        "volume_per_container": (
            str(profile.volume_per_container)
            if profile.volume_per_container is not None
            else None
        ),
        "volume_unit": profile.volume_unit,
        "net_weight_per_container": (
            str(profile.net_weight_per_container)
            if profile.net_weight_per_container is not None
            else None
        ),
        "net_weight_unit": profile.net_weight_unit,
        "units_per_package": profile.units_per_package,
        "package_hierarchy": profile.package_hierarchy,
        "release_type": profile.release_type.value if profile.release_type else None,
        "additional_characteristics": profile.additional_characteristics,
        "accessories": profile.accessories,
        "regulatory_status_suffix": profile.regulatory_status_suffix,
        "unknown_attributes": profile.unknown_attributes,
        "ambiguities": profile.ambiguities,
        "has_ambiguities": profile.has_ambiguities,
        "concentration_substance_mapping_status": profile.concentration_substance_mapping_status,
    }
    return json.dumps(payload, ensure_ascii=False)


def deserialize_pharmaceutical_profile(profile_json: str) -> PharmaceuticalProfile:
    raw = json.loads(profile_json)
    return PharmaceuticalProfile(
        original_description=raw["original_description"],
        normalized_description=raw["normalized_description"],
        source_kind=raw["source_kind"],
        is_medication_likely=bool(raw["is_medication_likely"]),
        completeness=ProfileCompleteness(raw["completeness"]),
        non_medication_indicators=list(raw.get("non_medication_indicators", [])),
        active_ingredients=[
            ActiveIngredientMatch(
                canonical_name=item["canonical_name"],
                normalized_name=item["normalized_name"],
                original_source_name=item["original_source_name"],
                matched_text=item["matched_text"],
                match_kind=IngredientMatchKind(item["match_kind"]),
                confidence=item["confidence"],
                similarity=item.get("similarity"),
                is_hypothesis=bool(item["is_hypothesis"]),
                chemical_variant_preserved=bool(item["chemical_variant_preserved"]),
                evidence=item["evidence"],
            )
            for item in raw.get("active_ingredients", [])
        ],
        ingredient_hypotheses=[
            ActiveIngredientMatch(
                canonical_name=item["canonical_name"],
                normalized_name=item["normalized_name"],
                original_source_name=item["original_source_name"],
                matched_text=item["matched_text"],
                match_kind=IngredientMatchKind(item["match_kind"]),
                confidence=item["confidence"],
                similarity=item.get("similarity"),
                is_hypothesis=bool(item["is_hypothesis"]),
                chemical_variant_preserved=bool(item["chemical_variant_preserved"]),
                evidence=item["evidence"],
            )
            for item in raw.get("ingredient_hypotheses", [])
        ],
        commercial_name_informed=raw.get("commercial_name_informed"),
        concentrations=[
            ConcentrationComponent(
                raw_text=c["raw_text"],
                numerator_value=Decimal(c["numerator_value"]),
                numerator_unit=c["numerator_unit"],
                denominator_value=(
                    Decimal(c["denominator_value"])
                    if c.get("denominator_value") is not None
                    else None
                ),
                denominator_unit=c.get("denominator_unit"),
                dimension=ConcentrationDimension(c["dimension"]),
                percentage_base=c.get("percentage_base"),
                is_supported=bool(c.get("is_supported", True)),
                ambiguity_note=c.get("ambiguity_note"),
            )
            for c in raw.get("concentrations", [])
        ],
        unit_quantities=[
            ConcentrationComponent(
                raw_text=c["raw_text"],
                numerator_value=Decimal(c["numerator_value"]),
                numerator_unit=c["numerator_unit"],
                denominator_value=(
                    Decimal(c["denominator_value"])
                    if c.get("denominator_value") is not None
                    else None
                ),
                denominator_unit=c.get("denominator_unit"),
                dimension=ConcentrationDimension(c["dimension"]),
                percentage_base=c.get("percentage_base"),
                is_supported=bool(c.get("is_supported", True)),
                ambiguity_note=c.get("ambiguity_note"),
            )
            for c in raw.get("unit_quantities", [])
        ],
        unsupported_expressions=list(raw.get("unsupported_expressions", [])),
        pharmaceutical_form=raw.get("pharmaceutical_form"),
        pharmaceutical_form_raw=raw.get("pharmaceutical_form_raw"),
        administration_route=raw.get("administration_route"),
        administration_route_raw=raw.get("administration_route_raw"),
        container_type=raw.get("container_type"),
        container_type_raw=raw.get("container_type_raw"),
        volume_per_container=(
            Decimal(raw["volume_per_container"])
            if raw.get("volume_per_container") is not None
            else None
        ),
        volume_unit=raw.get("volume_unit"),
        net_weight_per_container=(
            Decimal(raw["net_weight_per_container"])
            if raw.get("net_weight_per_container") is not None
            else None
        ),
        net_weight_unit=raw.get("net_weight_unit"),
        units_per_package=raw.get("units_per_package"),
        package_hierarchy=list(raw.get("package_hierarchy", [])),
        release_type=(
            ReleaseType(raw["release_type"]) if raw.get("release_type") else None
        ),
        additional_characteristics=list(raw.get("additional_characteristics", [])),
        accessories=list(raw.get("accessories", [])),
        regulatory_status_suffix=raw.get("regulatory_status_suffix"),
        evidences=[],
        unknown_attributes=list(raw.get("unknown_attributes", [])),
        ambiguities=list(raw.get("ambiguities", [])),
        has_ambiguities=bool(raw.get("has_ambiguities", False)),
        concentration_substance_mapping_status=str(
            raw.get("concentration_substance_mapping_status", "NOT_APPLICABLE")
        ),
    )


def _clean_digits(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits or None


def _clean_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = " ".join(raw.strip().split())
    if not cleaned or cleaned in {"-", "- -"}:
        return None
    return cleaned


class DrugPresentationIngestionService:
    def __init__(
        self,
        session: Session,
        interpreter: PharmaceuticalInterpreterService,
    ):
        self.__session = session
        self.__interpreter = interpreter
        self.__repo = DrugPresentationsRepository(session)

    @staticmethod
    def validate_cmed_headers(headers: Iterable[str]) -> dict[str, int]:
        header_map = {col.strip(): idx for idx, col in enumerate(headers)}
        missing = [col for col in CMED_REQUIRED_COLUMNS if col not in header_map]
        if missing:
            raise ValueError(
                f"Schema CMED inválido; colunas obrigatórias ausentes: {missing}"
            )
        return header_map

    def ingest_cmed_csv(
        self,
        csv_path: Path,
        *,
        source_version: str = "cmed_ta_preco_medicamento_v1",
        ensure_tables: bool = True,
        batch_size: int = 1000,
    ) -> dict[str, object]:
        if ensure_tables:
            ensure_drug_presentation_tables(self.__session.connection().engine)

        source_sha256 = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        source_mtime = datetime.fromtimestamp(
            csv_path.stat().st_mtime, tz=timezone.utc
        ).isoformat()

        drug_rows = self.__session.execute(
            select(
                DrugEntity.registration_number,
                DrugEntity.registration_holder,
            )
        ).all()
        known_drug_holders: dict[str, set[str]] = {}
        for reg_num, holder_str in drug_rows:
            if not reg_num:
                continue
            bucket = known_drug_holders.setdefault(reg_num, set())
            if holder_str and " - " in holder_str:
                digits = "".join(
                    ch for ch in holder_str.split(" - ", 1)[0] if ch.isdigit()
                )
                if len(digits) == 14:
                    bucket.add(digits)
        known_drug_regs = set(known_drug_holders.keys())

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=";")
            try:
                raw_headers = next(reader)
            except StopIteration as exc:
                raise ValueError("Arquivo CSV CMED vazio.") from exc
            idx = self.validate_cmed_headers(raw_headers)

            comm_col = next(
                (col for col in idx if col.startswith("COMERCIALIZAÇÃO")), None
            )
            total_read = 0
            total_inserted = 0
            total_updated = 0
            matched_regs = 0
            unmatched_valid_regs = 0
            invalid_or_missing_regs = 0
            holder_divergences = 0
            seen_keys: set[str] = set()
            buffer: list[dict[str, object]] = []

            try:
                for row in reader:
                    if not row or len(row) <= max(
                        idx[c] for c in CMED_REQUIRED_COLUMNS
                    ):
                        continue
                    total_read += 1
                    item, reg_state = self._build_cmed_record(
                        row=row,
                        idx=idx,
                        comm_col=comm_col,
                        source_version=source_version,
                        known_drug_regs=known_drug_regs,
                    )
                    seen_keys.add(str(item["presentation_key"]))
                    reg_key = item.get("drug_registration_number")
                    cmed_cnpj = item.get("holder_cnpj")
                    if (
                        isinstance(reg_key, str)
                        and isinstance(cmed_cnpj, str)
                        and reg_key in known_drug_holders
                        and known_drug_holders[reg_key]
                        and cmed_cnpj not in known_drug_holders[reg_key]
                    ):
                        holder_divergences += 1
                    if reg_state == "MATCHED":
                        matched_regs += 1
                    elif reg_state == "UNMATCHED_VALID":
                        unmatched_valid_regs += 1
                    else:
                        invalid_or_missing_regs += 1
                    buffer.append(item)
                    if len(buffer) >= batch_size:
                        ins, upd = self.__repo.upsert_batch(buffer)
                        total_inserted += ins
                        total_updated += upd
                        buffer.clear()

                if buffer:
                    ins, upd = self.__repo.upsert_batch(buffer)
                    total_inserted += ins
                    total_updated += upd

                absent_count = self.__repo.mark_absent_for_origin(
                    source_origin="CMED_ANVISA_CSV",
                    seen_keys=seen_keys,
                    source_version=source_version,
                )

                self.__repo.record_ingestion_run(
                    source_origin="CMED_ANVISA_CSV",
                    source_version=source_version,
                    source_sha256=source_sha256,
                    source_date=source_mtime,
                    total_rows_read=total_read,
                    rows_inserted=total_inserted,
                    rows_updated=total_updated,
                    rows_absent_from_source=absent_count,
                    matched_registrations=matched_regs,
                    invalid_or_missing_registrations=invalid_or_missing_regs,
                    holder_divergences=holder_divergences,
                    notes=(
                        f"unmatched_valid_registrations={unmatched_valid_regs}; "
                        "preserva identificadores de 9 e 13 dígitos sem inferência."
                    ),
                )
                self.__session.commit()
                from src.services.pharmaceutical_search_service import (
                    invalidate_drug_search_index,
                )

                invalidate_drug_search_index(self.__session.connection().engine)
            except Exception:
                self.__session.rollback()
                raise

        return {
            "source_origin": "CMED_ANVISA_CSV",
            "source_version": source_version,
            "source_sha256": source_sha256,
            "source_date": source_mtime,
            "total_rows_read": total_read,
            "rows_inserted": total_inserted,
            "rows_updated": total_updated,
            "rows_absent_from_source": absent_count,
            "matched_registrations": matched_regs,
            "unmatched_valid_registrations": unmatched_valid_regs,
            "invalid_or_missing_registrations": invalid_or_missing_regs,
            "holder_divergences": holder_divergences,
        }

    def ingest_legacy_pdf_json(
        self,
        json_path: Path,
        *,
        source_version: str = "legacy_pdf_db_2025",
        ensure_tables: bool = True,
    ) -> dict[str, object]:
        if ensure_tables:
            ensure_drug_presentation_tables(self.__session.connection().engine)

        with json_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)

        known_drug_regs = {
            reg
            for (reg,) in self.__session.execute(
                select(DrugEntity.registration_number).distinct()
            ).all()
            if reg
        }

        items: list[dict[str, object]] = []
        total_read = 0
        matched_regs = 0
        invalid_or_missing = 0

        for reg_key, entry in payload.items():
            reg_digits = _clean_digits(reg_key)
            drug_reg = reg_digits if reg_digits and len(reg_digits) == 9 else None
            exp_date = _clean_text(str(entry.get("expiration_date") or ""))
            for pres_text in entry.get("presentations", []):
                total_read += 1
                clean_pres = str(pres_text).strip()
                if drug_reg and drug_reg in known_drug_regs:
                    matched_regs += 1
                elif drug_reg is None:
                    invalid_or_missing += 1

                profile = self.__interpreter.interpret(
                    clean_pres,
                    source_kind_hint="ANVISA_PRESENTATION",
                )
                text_hash = hashlib.sha256(clean_pres.encode("utf-8")).hexdigest()[:24]
                pres_key = f"LEGACY_PDF_CACHE::{drug_reg or 'NONE'}::{text_hash}"
                items.append(
                    {
                        "presentation_key": pres_key,
                        "drug_registration_number": drug_reg,
                        "presentation_registration_number": None,
                        "ggrem_code": None,
                        "ean_1": None,
                        "ean_2": None,
                        "ean_3": None,
                        "original_description": clean_pres,
                        "product_name": None,
                        "active_ingredient_raw": None,
                        "holder_cnpj": None,
                        "holder_name": None,
                        "therapeutic_class": None,
                        "regulatory_category": None,
                        "hospital_restriction": None,
                        "commercialization_status": (
                            f"exp={exp_date}" if exp_date else None
                        ),
                        "presentation_status": profile.regulatory_status_suffix,
                        "source_origin": "LEGACY_PDF_CACHE",
                        "source_version": source_version,
                        "is_historical": True,
                        "interpreter_version": PHARMACEUTICAL_INTERPRETER_VERSION,
                        "profile_json": serialize_pharmaceutical_profile(profile),
                        "evidences_json": json.dumps(
                            [asdict(ev) for ev in profile.evidences],
                            ensure_ascii=False,
                        ),
                        "ambiguities_json": json.dumps(
                            profile.ambiguities, ensure_ascii=False
                        ),
                    }
                )

        try:
            inserted, updated = self.__repo.upsert_batch(items)
            self.__repo.record_ingestion_run(
                source_origin="LEGACY_PDF_CACHE",
                source_version=source_version,
                total_rows_read=total_read,
                rows_inserted=inserted,
                rows_updated=updated,
                matched_registrations=matched_regs,
                invalid_or_missing_registrations=invalid_or_missing,
                notes="Corpus histórico experimental legado (is_historical=True).",
            )
            self.__session.commit()
        except Exception:
            self.__session.rollback()
            raise

        return {
            "source_origin": "LEGACY_PDF_CACHE",
            "source_version": source_version,
            "total_rows_read": total_read,
            "rows_inserted": inserted,
            "rows_updated": updated,
            "matched_registrations": matched_regs,
            "invalid_or_missing_registrations": invalid_or_missing,
        }

    def _build_cmed_record(
        self,
        *,
        row: list[str],
        idx: dict[str, int],
        comm_col: str | None,
        source_version: str,
        known_drug_regs: set[str],
    ) -> tuple[dict[str, object], str]:
        raw_reg = _clean_digits(row[idx["REGISTRO"]])
        presentation_reg: str | None = None
        drug_reg: str | None = None
        extra_ambiguity: str | None = None

        raw_reg_str = raw_reg or ""
        if len(raw_reg_str) == 13:
            presentation_reg = raw_reg_str
            drug_reg = raw_reg_str[:9]
        elif len(raw_reg_str) == 9:
            drug_reg = raw_reg_str
            extra_ambiguity = "Registro informado com 9 dígitos sem identificador de 13 dígitos da apresentação."
        else:
            extra_ambiguity = f"Identificador REGISTRO ausente ou inválido na CMED ('{row[idx['REGISTRO']].strip()}')."

        if drug_reg and drug_reg in known_drug_regs:
            reg_state = "MATCHED"
        elif drug_reg:
            reg_state = "UNMATCHED_VALID"
        else:
            reg_state = "INVALID"

        ggrem = _clean_digits(row[idx["CÓDIGO GGREM"]])
        cnpj_digits = _clean_digits(row[idx["CNPJ"]])
        cnpj = cnpj_digits if cnpj_digits and len(cnpj_digits) == 14 else None
        apresentacao = row[idx["APRESENTAÇÃO"]].strip()
        substancia = _clean_text(row[idx["SUBSTÂNCIA"]])
        produto = _clean_text(row[idx["PRODUTO"]])

        profile = self.__interpreter.interpret(
            apresentacao,
            source_kind_hint="ANVISA_PRESENTATION",
        )
        ambiguities = list(profile.ambiguities)
        if extra_ambiguity:
            ambiguities.append(extra_ambiguity)

        pres_key = (
            f"CMED_ANVISA_CSV::GGREM::{ggrem}"
            if ggrem
            else f"CMED_ANVISA_CSV::REG::{presentation_reg or 'NONE'}::{hashlib.sha256(apresentacao.encode('utf-8')).hexdigest()[:16]}"
        )

        record = {
            "presentation_key": pres_key,
            "drug_registration_number": drug_reg,
            "presentation_registration_number": presentation_reg,
            "ggrem_code": ggrem,
            "ean_1": _clean_digits(row[idx["EAN 1"]]) if "EAN 1" in idx else None,
            "ean_2": _clean_digits(row[idx["EAN 2"]]) if "EAN 2" in idx else None,
            "ean_3": _clean_digits(row[idx["EAN 3"]]) if "EAN 3" in idx else None,
            "original_description": apresentacao,
            "product_name": produto,
            "active_ingredient_raw": substancia,
            "holder_cnpj": cnpj,
            "holder_name": _clean_text(row[idx["LABORATÓRIO"]]),
            "therapeutic_class": (
                _clean_text(row[idx["CLASSE TERAPÊUTICA"]])
                if "CLASSE TERAPÊUTICA" in idx
                else None
            ),
            "regulatory_category": (
                _clean_text(row[idx["TIPO DE PRODUTO (STATUS DO PRODUTO)"]])
                if "TIPO DE PRODUTO (STATUS DO PRODUTO)" in idx
                else None
            ),
            "hospital_restriction": (
                _clean_text(row[idx["RESTRIÇÃO HOSPITALAR"]])
                if "RESTRIÇÃO HOSPITALAR" in idx
                else None
            ),
            "commercialization_status": (
                _clean_text(row[idx[comm_col]]) if comm_col else None
            ),
            "presentation_status": (
                _clean_text(row[idx[comm_col]]) if comm_col else None
            ),
            "source_origin": "CMED_ANVISA_CSV",
            "source_version": source_version,
            "is_historical": False,
            "interpreter_version": PHARMACEUTICAL_INTERPRETER_VERSION,
            "profile_json": serialize_pharmaceutical_profile(profile),
            "evidences_json": json.dumps(
                [asdict(ev) for ev in profile.evidences], ensure_ascii=False
            ),
            "ambiguities_json": json.dumps(ambiguities, ensure_ascii=False),
        }
        return record, reg_state
