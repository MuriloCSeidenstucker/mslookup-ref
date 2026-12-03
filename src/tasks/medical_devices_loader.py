import csv
import json
import logging
import re
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, insert, select, text
from sqlalchemy.orm import Session

from src.core.models.conferences import DecisionSource, ItemReviewStatus
from src.core.models.medical_devices import IngestionSummary, MedicalDeviceRow
from src.infra.db.entities.conference_entity import ConferenceItemEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.infra.db.settings.connection import get_session
from src.infra.db.settings.create_tables import ensure_fts_triggers
from src.repositories.device_brand_index import invalidate_brand_vocab_cache
from src.services.commercial_search_bridge_service import (
    invalidate_commercial_device_cache,
)
from src.utils.normalizer import normalize_text

logger = logging.getLogger(__name__)

DATE_FORMAT = "%d/%m/%Y"
ANVISA_SITE_CSV_URL = "https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv"


def _parse_br_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned or cleaned.upper() == "VIGENTE":
        return None
    try:
        return datetime.strptime(cleaned, DATE_FORMAT).date()
    except ValueError:
        return None


def _normalize_digits(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\D", "", value)


def _parse_row(row: dict[str, str]) -> Optional[MedicalDeviceRow]:
    reg_num = _normalize_digits(row.get("NUMERO_REGISTRO_CADASTRO"))
    proc_num = _normalize_digits(row.get("NUMERO_PROCESSO"))
    tech_name = (row.get("NOME_TECNICO") or "").strip()
    comm_name = (row.get("NOME_COMERCIAL") or "").strip()
    holder = (row.get("DETENTOR_REGISTRO_CADASTRO") or "").strip()
    if not reg_num or not proc_num or not tech_name or not comm_name or not holder:
        return None

    tech_norm = normalize_text(tech_name) or ""
    comm_norm = normalize_text(comm_name) or ""
    holder_norm = normalize_text(holder) or ""
    mfg = (row.get("NOME_FABRICANTE") or "").strip() or None
    country = (row.get("NOME_PAIS_FABRIC") or "").strip() or None
    val_raw = (row.get("VALIDADE_REGISTRO_CADASTRO") or "").strip() or "VIGENTE"
    is_indet = val_raw.upper() == "VIGENTE"

    return MedicalDeviceRow(
        registration_number=reg_num,
        process_number=proc_num,
        technical_name=tech_name,
        technical_name_normalized=tech_norm,
        risk_class=(row.get("CLASSE_RISCO") or "").strip(),
        commercial_name=comm_name,
        commercial_name_normalized=comm_norm,
        holder_cnpj=_normalize_digits(row.get("CNPJ_DETENTOR_REGISTRO_CADASTRO")),
        holder_name=holder,
        holder_name_normalized=holder_norm,
        manufacturer_name=mfg,
        manufacturer_name_normalized=normalize_text(mfg),
        manufacturer_country=country,
        publication_date=_parse_br_date(row.get("DT_PUB_REGISTRO_CADASTRO")),
        validity_raw=val_raw,
        validity_date=None if is_indet else _parse_br_date(val_raw),
        is_indeterminate_validity=is_indet,
        source_updated_at=(row.get("DT_ATUALIZACAO_DADO") or "").strip(),
    )


def _row_to_dict(item: MedicalDeviceRow) -> dict:
    return {
        "registration_number": item.registration_number,
        "process_number": item.process_number,
        "technical_name": item.technical_name,
        "technical_name_normalized": item.technical_name_normalized,
        "risk_class": item.risk_class,
        "commercial_name": item.commercial_name,
        "commercial_name_normalized": item.commercial_name_normalized,
        "holder_cnpj": item.holder_cnpj,
        "holder_name": item.holder_name,
        "holder_name_normalized": item.holder_name_normalized,
        "manufacturer_name": item.manufacturer_name,
        "manufacturer_name_normalized": item.manufacturer_name_normalized,
        "manufacturer_country": item.manufacturer_country,
        "publication_date": item.publication_date,
        "validity_raw": item.validity_raw,
        "validity_date": item.validity_date,
        "is_indeterminate_validity": item.is_indeterminate_validity,
        "source_updated_at": item.source_updated_at,
    }


def _detect_snapshot_changes(snap: dict, head: MedicalDeviceEntity) -> list[str]:
    changes: list[str] = []
    if snap.get("validity_raw") and snap.get("validity_raw") != head.validity_raw:
        changes.append(f"validade ({snap.get('validity_raw')} -> {head.validity_raw})")
    if (
        snap.get("commercial_name")
        and snap.get("commercial_name") != head.commercial_name
    ):
        changes.append("nome comercial alterado")
    if snap.get("holder_name") and snap.get("holder_name") != head.holder_name:
        changes.append("detentor alterado")
    return changes


def _reconcile_conference_items(session: Session) -> int:
    items = (
        session.execute(
            select(ConferenceItemEntity).where(
                ConferenceItemEntity.selected_registration_number.is_not(None)
            )
        )
        .scalars()
        .all()
    )
    if not items:
        return 0

    reg_numbers = {
        item.selected_registration_number
        for item in items
        if item.selected_registration_number
    }
    current_rows = (
        session.execute(
            select(MedicalDeviceEntity).where(
                MedicalDeviceEntity.registration_number.in_(reg_numbers)
            )
        )
        .scalars()
        .all()
    )
    by_reg: dict[str, list[MedicalDeviceEntity]] = {}
    for row in current_rows:
        by_reg.setdefault(row.registration_number, []).append(row)

    flagged_count = 0
    for item in items:
        reg = item.selected_registration_number
        if not reg:
            continue
        current = by_reg.get(reg)
        if not current:
            if (
                item.decision_source == DecisionSource.CANDIDATE_SELECTION.value
                or not item.manual_unverified
            ):
                item.base_change_alert = f"Registro {reg} deixou de constar na base oficial atualizada da ANVISA."
                item.review_status = ItemReviewStatus.PENDING_REVISION.value
                flagged_count += 1
            continue

        if item.selected_snapshot_json:
            try:
                snap = json.loads(item.selected_snapshot_json)
            except json.JSONDecodeError:
                snap = {}
            changes = _detect_snapshot_changes(snap, current[0])
            if changes:
                item.base_change_alert = f"Alterações detectadas na base ANVISA para {reg}: {', '.join(changes)}."
                item.review_status = ItemReviewStatus.PENDING_REVISION.value
                flagged_count += 1
            else:
                item.base_change_alert = None

    return flagged_count


def _drop_fts_triggers_if_sqlite(session: Session) -> bool:
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "sqlite":
        return False
    exists = session.execute(
        text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='medical_devices_fts'"
        )
    ).scalar()
    if not exists:
        return False
    for trig in ("medical_devices_ai", "medical_devices_ad", "medical_devices_au"):
        session.execute(text(f"DROP TRIGGER IF EXISTS {trig}"))
    return True


def _rebuild_fts_if_present(session: Session, restore_triggers: bool = False) -> None:
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "sqlite":
        return
    exists = session.execute(
        text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='medical_devices_fts'"
        )
    ).scalar()
    if exists:
        session.execute(
            text(
                "INSERT INTO medical_devices_fts(medical_devices_fts) VALUES('rebuild')"
            )
        )
        if restore_triggers:
            ensure_fts_triggers(session)


def load_medical_devices_csv(
    csv_path: Path,
    encoding: str = "latin-1",
    source_url: str = ANVISA_SITE_CSV_URL,
    session: Optional[Session] = None,
) -> IngestionSummary:
    parsed_rows: list[MedicalDeviceRow] = []
    distinct_regs: set[str] = set()
    latest_source_update: Optional[str] = None

    with csv_path.open(mode="r", encoding=encoding, newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        for row_number, row in enumerate(reader, start=2):
            parsed = _parse_row(row)
            if parsed is None:
                logger.warning("Skipping incomplete row %d", row_number)
                continue
            parsed_rows.append(parsed)
            distinct_regs.add(parsed.registration_number)
            if parsed.source_updated_at:
                latest_source_update = parsed.source_updated_at

    if not parsed_rows:
        raise ValueError("No valid medical device rows found in CSV")

    def _apply_load(db_session: Session) -> IngestionSummary:
        now = datetime.now(timezone.utc)
        try:
            had_fts = _drop_fts_triggers_if_sqlite(db_session)
            db_session.execute(delete(MedicalDeviceEntity))
            chunk_size = 5000
            for idx in range(0, len(parsed_rows), chunk_size):
                chunk = [_row_to_dict(r) for r in parsed_rows[idx : idx + chunk_size]]
                db_session.execute(insert(MedicalDeviceEntity), chunk)

            _rebuild_fts_if_present(db_session, restore_triggers=had_fts)

            existing_meta = db_session.get(IngestionMetadataEntity, "medical_devices")
            if existing_meta:
                existing_meta.source_url = source_url
                existing_meta.source_updated_at = latest_source_update
                existing_meta.row_count = len(parsed_rows)
                existing_meta.distinct_registrations = len(distinct_regs)
                existing_meta.last_ingested_at = now
            else:
                db_session.add(
                    IngestionMetadataEntity(
                        dataset_key="medical_devices",
                        source_url=source_url,
                        source_updated_at=latest_source_update,
                        row_count=len(parsed_rows),
                        distinct_registrations=len(distinct_regs),
                        last_ingested_at=now,
                    )
                )

            _reconcile_conference_items(db_session)
            bind = db_session.get_bind()
            if bind is not None and bind.dialect.name == "sqlite":
                has_gen = db_session.execute(
                    text(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='dataset_generations'"
                    )
                ).scalar()
                if has_gen:
                    db_session.execute(
                        text(
                            """
                            INSERT INTO dataset_generations(dataset_key, generation)
                            VALUES ('medical_devices', 1)
                            ON CONFLICT(dataset_key)
                            DO UPDATE SET generation = generation + 1
                            """
                        )
                    )
            db_session.commit()
            invalidate_brand_vocab_cache(bind)
            invalidate_commercial_device_cache(bind)
        except Exception:
            db_session.rollback()
            raise

        return IngestionSummary(
            dataset_key="medical_devices",
            source_url=source_url,
            source_updated_at=latest_source_update,
            row_count=len(parsed_rows),
            distinct_registrations=len(distinct_regs),
            last_ingested_at=now,
        )

    if session is not None:
        return _apply_load(session)

    with contextmanager(get_session)() as owned_session:
        return _apply_load(owned_session)
