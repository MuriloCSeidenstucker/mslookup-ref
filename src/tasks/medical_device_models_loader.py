import csv
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from src.core.models.medical_devices import IngestionSummary
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceModelEntity,
)
from src.infra.db.settings.connection import get_session
from src.utils.normalizer import normalize_text

ANVISA_MODEL_CSV_URL = "https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_MODELO.csv"


def load_medical_device_models_csv(
    csv_path: Path,
    filter_registrations: Optional[set[str]] = None,
    batch_size: int = 10000,
    source_url: str = ANVISA_MODEL_CSV_URL,
    session: Optional[Session] = None,
) -> IngestionSummary:
    if not csv_path.exists():
        raise FileNotFoundError(f"Models CSV not found: {csv_path}")

    def _run(db_session: Session) -> IngestionSummary:
        now = datetime.now(timezone.utc)
        total_rows = 0
        distinct_regs: set[str] = set()
        latest_update: Optional[str] = None
        batch: list[dict] = []

        try:
            db_session.execute(delete(MedicalDeviceModelEntity))
            with csv_path.open(mode="r", encoding="latin-1", newline="") as file:
                reader = csv.DictReader(file, delimiter=";")
                for row in reader:
                    reg_num = re.sub(
                        r"\D", "", row.get("NUMERO_REGISTRO_CADASTRO") or ""
                    )
                    if not reg_num:
                        continue
                    if (
                        filter_registrations is not None
                        and reg_num not in filter_registrations
                    ):
                        continue
                    model_desc = (row.get("DS_MODELO_PRODUTO_MEDICO") or "").strip()
                    if not model_desc:
                        continue
                    model_norm = normalize_text(model_desc)
                    if not model_norm:
                        continue
                    distinct_regs.add(reg_num)
                    upd = (row.get("DT_ATUALIZACAO_DADO") or "").strip()
                    if upd:
                        latest_update = upd
                    batch.append(
                        {
                            "registration_number": reg_num,
                            "model_description": model_desc,
                            "model_description_normalized": model_norm,
                            "manufacturer_name": (
                                row.get("NOME_FABRICANTE") or ""
                            ).strip()
                            or None,
                            "manufacturer_country": (
                                row.get("NOME_PAIS_FABRIC") or ""
                            ).strip()
                            or None,
                        }
                    )
                    total_rows += 1
                    if len(batch) >= batch_size:
                        db_session.execute(insert(MedicalDeviceModelEntity), batch)
                        batch.clear()

            if batch:
                db_session.execute(insert(MedicalDeviceModelEntity), batch)

            meta = db_session.get(IngestionMetadataEntity, "medical_device_models")
            if meta:
                meta.source_url = source_url
                meta.source_updated_at = latest_update
                meta.row_count = total_rows
                meta.distinct_registrations = len(distinct_regs)
                meta.last_ingested_at = now
            else:
                db_session.add(
                    IngestionMetadataEntity(
                        dataset_key="medical_device_models",
                        source_url=source_url,
                        source_updated_at=latest_update,
                        row_count=total_rows,
                        distinct_registrations=len(distinct_regs),
                        last_ingested_at=now,
                    )
                )
            db_session.commit()
        except Exception:
            db_session.rollback()
            raise

        return IngestionSummary(
            dataset_key="medical_device_models",
            source_url=source_url,
            source_updated_at=latest_update,
            row_count=total_rows,
            distinct_registrations=len(distinct_regs),
            last_ingested_at=now,
        )

    if session is not None:
        return _run(session)

    with contextmanager(get_session)() as owned_session:
        return _run(owned_session)
