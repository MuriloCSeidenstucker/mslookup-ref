# pylint: disable=W0611:unused-import

import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.infra.db.entities.commercial_knowledge_entity import (
    BrandBusinessAssociationEntity,
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    CommercialBrandEntity,
    CommercialCurationEventEntity,
    KnowledgeImportBatchEntity,
)
from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceEntity,
    ConferenceExternalImportEntity,
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
    MedicalDeviceModelEntity,
)
from src.infra.db.entities.operational_memory_entity import (
    OperationalMemoryEventEntity,
    OperationalProductEntity,
    OperationalProductObservationEntity,
    OperationalSanitaryAssociationEntity,
    ensure_operational_memory_tables,
)
from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_engine

logger = logging.getLogger(__name__)


def ensure_fts_triggers(conn) -> None:
    conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS medical_devices_ai AFTER INSERT ON medical_devices BEGIN
                INSERT INTO medical_devices_fts(
                    rowid,
                    commercial_name_normalized,
                    technical_name_normalized,
                    holder_name_normalized,
                    manufacturer_name_normalized
                ) VALUES (
                    new.id,
                    new.commercial_name_normalized,
                    new.technical_name_normalized,
                    new.holder_name_normalized,
                    new.manufacturer_name_normalized
                );
            END;
            """
        )
    )
    conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS medical_devices_ad AFTER DELETE ON medical_devices BEGIN
                INSERT INTO medical_devices_fts(
                    medical_devices_fts,
                    rowid,
                    commercial_name_normalized,
                    technical_name_normalized,
                    holder_name_normalized,
                    manufacturer_name_normalized
                ) VALUES (
                    'delete',
                    old.id,
                    old.commercial_name_normalized,
                    old.technical_name_normalized,
                    old.holder_name_normalized,
                    old.manufacturer_name_normalized
                );
            END;
            """
        )
    )
    conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS medical_devices_au AFTER UPDATE ON medical_devices BEGIN
                INSERT INTO medical_devices_fts(
                    medical_devices_fts,
                    rowid,
                    commercial_name_normalized,
                    technical_name_normalized,
                    holder_name_normalized,
                    manufacturer_name_normalized
                ) VALUES (
                    'delete',
                    old.id,
                    old.commercial_name_normalized,
                    old.technical_name_normalized,
                    old.holder_name_normalized,
                    old.manufacturer_name_normalized
                );
                INSERT INTO medical_devices_fts(
                    rowid,
                    commercial_name_normalized,
                    technical_name_normalized,
                    holder_name_normalized,
                    manufacturer_name_normalized
                ) VALUES (
                    new.id,
                    new.commercial_name_normalized,
                    new.technical_name_normalized,
                    new.holder_name_normalized,
                    new.manufacturer_name_normalized
                );
            END;
            """
        )
    )


def ensure_fts_index(engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS medical_devices_fts USING fts5(
                    commercial_name_normalized,
                    technical_name_normalized,
                    holder_name_normalized,
                    manufacturer_name_normalized,
                    content='medical_devices',
                    content_rowid='id',
                    tokenize='unicode61 remove_diacritics 0'
                )
                """
            )
        )
        ensure_fts_triggers(conn)


def ensure_dataset_generation_tracking(engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS dataset_generations (
                    dataset_key TEXT PRIMARY KEY,
                    generation INTEGER NOT NULL DEFAULT 0
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO dataset_generations(dataset_key, generation)
                VALUES ('medical_devices', 0)
                """
            )
        )
        for trig, event_op in (
            ("medical_devices_gen_ai", "INSERT"),
            ("medical_devices_gen_ad", "DELETE"),
            ("medical_devices_gen_au", "UPDATE"),
        ):
            conn.execute(
                text(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS {trig}
                    AFTER {event_op} ON medical_devices
                    BEGIN
                        INSERT INTO dataset_generations(dataset_key, generation)
                        VALUES ('medical_devices', 1)
                        ON CONFLICT(dataset_key)
                        DO UPDATE SET generation = generation + 1;
                    END;
                    """
                )
            )


def ensure_conference_history_schema(engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(conference_items)")
            ).fetchall()
        }
        if cols:
            for col_name, col_type in (
                ("last_search_event_id", "VARCHAR"),
                ("original_offered_brand", "VARCHAR"),
                ("brand_divergence_status", "VARCHAR"),
                ("candidates_brand_warning", "TEXT"),
                ("item_domain", "VARCHAR"),
                ("suggested_domain", "VARCHAR"),
                ("domain_manually_set", "BOOLEAN NOT NULL DEFAULT 0"),
                ("selected_presentation_registration_number", "VARCHAR"),
                ("selected_presentation_id", "VARCHAR"),
                ("selected_presentation_description", "TEXT"),
                ("source_sheet_name", "VARCHAR"),
                ("source_row_number", "INTEGER"),
                ("item_number_generated", "BOOLEAN NOT NULL DEFAULT 0"),
            ):
                if col_name not in cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE conference_items ADD COLUMN {col_name} {col_type}"
                        )
                    )
        conf_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(conferences)")).fetchall()
        }
        if conf_cols:
            for col_name, col_type in (
                ("conference_domain", "VARCHAR"),
                ("source_sheet_name", "VARCHAR"),
                ("header_row_number", "INTEGER"),
                ("import_warnings_json", "TEXT"),
            ):
                if col_name not in conf_cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE conferences ADD COLUMN {col_name} {col_type}"
                        )
                    )
        cand_cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(conference_item_candidates)")
            ).fetchall()
        }
        if cand_cols:
            for col_name, col_type in (
                ("candidate_domain", "VARCHAR"),
                ("extra_details_json", "TEXT"),
            ):
                if col_name not in cand_cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE conference_item_candidates ADD COLUMN {col_name} {col_type}"
                        )
                    )
        op_assoc_cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(operational_sanitary_associations)")
            ).fetchall()
        }
        if op_assoc_cols:
            for col_name, col_type in (
                ("related_presentation_registration", "VARCHAR"),
                ("related_presentation_description", "TEXT"),
                ("sanitary_domain", "VARCHAR"),
            ):
                if col_name not in op_assoc_cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE operational_sanitary_associations ADD COLUMN {col_name} {col_type}"
                        )
                    )
        dec_cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(conference_decision_events)")
            ).fetchall()
        }
        if dec_cols:
            for col_name, col_type in (
                ("external_import_id", "VARCHAR"),
                ("external_raw_value", "TEXT"),
                ("external_normalized_value", "TEXT"),
                ("external_metadata_json", "TEXT"),
            ):
                if col_name not in dec_cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE conference_decision_events ADD COLUMN {col_name} {col_type}"
                        )
                    )
        alias_cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(business_aliases)")
            ).fetchall()
        }
        if alias_cols and "source_reference" not in alias_cols:
            conn.execute(
                text("ALTER TABLE business_aliases ADD COLUMN source_reference TEXT")
            )
        for table_name in (
            "business_identities",
            "business_names",
            "business_aliases",
            "commercial_brands",
            "brand_business_associations",
            "business_relationships",
        ):
            t_cols = {
                row[1]
                for row in conn.execute(
                    text(f"PRAGMA table_info({table_name})")
                ).fetchall()
            }
            if not t_cols:
                continue
            for col_name, col_def in (
                ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
                ("deactivated_at", "DATETIME"),
                ("deactivation_reason", "TEXT"),
            ):
                if col_name not in t_cols:
                    conn.execute(
                        text(
                            f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"
                        )
                    )
            if table_name == "business_aliases" and "evidence" not in t_cols:
                conn.execute(
                    text("ALTER TABLE business_aliases ADD COLUMN evidence TEXT")
                )
            if (
                table_name
                in (
                    "business_names",
                    "business_aliases",
                    "brand_business_associations",
                )
                and "updated_at" not in t_cols
            ):
                conn.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN updated_at DATETIME")
                )
            if table_name == "business_relationships":
                for col_name, col_def in (
                    ("relationship_type_detail", "TEXT"),
                    ("validity_status", "VARCHAR NOT NULL DEFAULT 'UNKNOWN'"),
                    ("evidence_scope", "VARCHAR NOT NULL DEFAULT 'UNDETERMINED'"),
                    ("scope_detail", "TEXT"),
                    ("temporal_reference", "VARCHAR"),
                    ("is_event", "BOOLEAN NOT NULL DEFAULT 0"),
                    ("event_date", "VARCHAR"),
                    ("ended_at", "DATETIME"),
                    ("end_reason", "TEXT"),
                ):
                    if col_name not in t_cols:
                        conn.execute(
                            text(
                                f"ALTER TABLE business_relationships ADD COLUMN {col_name} {col_def}"
                            )
                        )


def create_tables() -> None:
    try:
        engine = get_engine()

        Base.metadata.create_all(engine)
        ensure_fts_index(engine)
        ensure_dataset_generation_tracking(engine)
        ensure_conference_history_schema(engine)
        ensure_operational_memory_tables(engine)
        logger.debug("Database schema successfully created.")

    except SQLAlchemyError as exc:
        logger.error("Error creating database schema: %s", exc)
        raise


if __name__ == "__main__":
    create_tables()
