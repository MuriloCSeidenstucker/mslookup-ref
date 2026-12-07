# pylint: disable=not-callable
import json
from typing import Iterable, Sequence
from uuid import uuid4

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from src.infra.db.entities.drug_presentation_entity import (
    DrugPresentationEntity,
    DrugPresentationHistoryEventEntity,
    DrugPresentationIngestionRunEntity,
)


class DrugPresentationsRepository:
    def __init__(self, session: Session):
        self.__session = session

    def tables_available(self) -> bool:
        inspector = inspect(self.__session.connection())
        return bool(inspector.has_table(DrugPresentationEntity.__tablename__))

    def get_by_key(self, presentation_key: str) -> DrugPresentationEntity | None:
        return self.__session.execute(
            select(DrugPresentationEntity).where(
                DrugPresentationEntity.presentation_key == presentation_key
            )
        ).scalar_one_or_none()

    def get_by_id(self, presentation_id: str) -> DrugPresentationEntity | None:
        if not presentation_id or not self.tables_available():
            return None
        return self.__session.execute(
            select(DrugPresentationEntity).where(
                DrugPresentationEntity.id == presentation_id
            )
        ).scalar_one_or_none()

    def list_by_registration_numbers(
        self,
        registration_numbers: Iterable[str],
        *,
        include_historical: bool = True,
    ) -> list[DrugPresentationEntity]:
        if not self.tables_available():
            return []
        clean_regs = sorted(
            {reg.strip() for reg in registration_numbers if reg and reg.strip()}
        )
        if not clean_regs:
            return []
        stmt = select(DrugPresentationEntity).where(
            DrugPresentationEntity.drug_registration_number.in_(clean_regs)
        )
        if not include_historical:
            stmt = stmt.where(DrugPresentationEntity.is_historical.is_(False))
        stmt = stmt.order_by(
            DrugPresentationEntity.is_historical.asc(),
            DrugPresentationEntity.presentation_registration_number.asc(),
            DrugPresentationEntity.id.asc(),
        )
        return list(self.__session.execute(stmt).scalars().all())

    def list_by_presentation_registration(
        self,
        presentation_registration_number: str,
    ) -> list[DrugPresentationEntity]:
        if not self.tables_available():
            return []
        digits = "".join(
            ch for ch in (presentation_registration_number or "") if ch.isdigit()
        )
        if not digits:
            return []
        return list(
            self.__session.execute(
                select(DrugPresentationEntity).where(
                    DrugPresentationEntity.presentation_registration_number == digits
                )
            )
            .scalars()
            .all()
        )

    def upsert_batch(
        self,
        items: Sequence[dict[str, object]],
    ) -> tuple[int, int]:
        keys = [str(item["presentation_key"]) for item in items]
        existing_map: dict[str, DrugPresentationEntity] = {}
        for idx in range(0, len(keys), 500):
            chunk = keys[idx : idx + 500]
            rows = (
                self.__session.execute(
                    select(DrugPresentationEntity).where(
                        DrugPresentationEntity.presentation_key.in_(chunk)
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                existing_map[row.presentation_key] = row

        inserted = 0
        updated = 0
        to_add: list[DrugPresentationEntity] = []
        history_events: list[DrugPresentationHistoryEventEntity] = []
        tracked_snapshot_fields = (
            "drug_registration_number",
            "presentation_registration_number",
            "ggrem_code",
            "ean_1",
            "original_description",
            "product_name",
            "active_ingredient_raw",
            "holder_cnpj",
            "holder_name",
            "commercialization_status",
            "presentation_status",
            "absent_from_latest_source",
        )
        for item in items:
            key = str(item["presentation_key"])
            existing = existing_map.get(key)
            if existing is None:
                entity = DrugPresentationEntity(id=str(uuid4()), **item)
                to_add.append(entity)
                existing_map[key] = entity
                inserted += 1
            else:
                prev_snapshot = {
                    f: getattr(existing, f) for f in tracked_snapshot_fields
                }
                changed = False
                for attr, val in item.items():
                    if attr == "presentation_key":
                        continue
                    if getattr(existing, attr) != val:
                        setattr(existing, attr, val)
                        changed = True
                if changed:
                    updated += 1
                    new_snapshot = {
                        f: getattr(existing, f) for f in tracked_snapshot_fields
                    }
                    history_events.append(
                        DrugPresentationHistoryEventEntity(
                            id=str(uuid4()),
                            presentation_id=existing.id,
                            presentation_key=existing.presentation_key,
                            action="UPDATED_FROM_SOURCE",
                            source_version=str(item.get("source_version") or ""),
                            previous_state_json=json.dumps(
                                prev_snapshot, ensure_ascii=False
                            ),
                            new_state_json=json.dumps(new_snapshot, ensure_ascii=False),
                        )
                    )
        if to_add:
            self.__session.add_all(to_add)
        if history_events:
            self.__session.add_all(history_events)
        self.__session.flush()
        return inserted, updated

    def mark_absent_for_origin(
        self,
        *,
        source_origin: str,
        seen_keys: set[str],
        source_version: str,
    ) -> int:
        if not self.tables_available():
            return 0
        rows = (
            self.__session.execute(
                select(DrugPresentationEntity).where(
                    DrugPresentationEntity.source_origin == source_origin,
                    DrugPresentationEntity.absent_from_latest_source.is_(False),
                )
            )
            .scalars()
            .all()
        )
        marked = 0
        for row in rows:
            if row.presentation_key not in seen_keys:
                prev_json = json.dumps(
                    {
                        "absent_from_latest_source": False,
                        "absent_since_version": row.absent_since_version,
                        "presentation_status": row.presentation_status,
                    },
                    ensure_ascii=False,
                )
                row.absent_from_latest_source = True
                row.absent_since_version = source_version
                new_json = json.dumps(
                    {
                        "absent_from_latest_source": True,
                        "absent_since_version": source_version,
                        "presentation_status": row.presentation_status,
                    },
                    ensure_ascii=False,
                )
                self.__session.add(
                    DrugPresentationHistoryEventEntity(
                        id=str(uuid4()),
                        presentation_id=row.id,
                        presentation_key=row.presentation_key,
                        action="MARKED_ABSENT_FROM_NEW_EXTRACTION",
                        source_version=source_version,
                        previous_state_json=prev_json,
                        new_state_json=new_json,
                    )
                )
                marked += 1
        self.__session.flush()
        return marked

    def record_ingestion_run(
        self,
        *,
        source_origin: str,
        source_version: str,
        total_rows_read: int,
        rows_inserted: int,
        rows_updated: int,
        matched_registrations: int,
        invalid_or_missing_registrations: int,
        source_sha256: str | None = None,
        source_date: str | None = None,
        rows_absent_from_source: int = 0,
        holder_divergences: int = 0,
        notes: str | None = None,
    ) -> DrugPresentationIngestionRunEntity:
        run = DrugPresentationIngestionRunEntity(
            source_origin=source_origin,
            source_version=source_version,
            source_sha256=source_sha256,
            source_date=source_date,
            total_rows_read=total_rows_read,
            rows_inserted=rows_inserted,
            rows_updated=rows_updated,
            rows_absent_from_source=rows_absent_from_source,
            matched_registrations=matched_registrations,
            invalid_or_missing_registrations=invalid_or_missing_registrations,
            holder_divergences=holder_divergences,
            notes=notes,
        )
        self.__session.add(run)
        self.__session.flush()
        return run

    def count_by_origin(self) -> dict[str, int]:
        if not self.tables_available():
            return {}
        rows = self.__session.execute(
            select(
                DrugPresentationEntity.source_origin,
                func.count(DrugPresentationEntity.id),
            ).group_by(DrugPresentationEntity.source_origin)
        ).all()
        return {str(origin): int(count) for origin, count in rows}
