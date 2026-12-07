import argparse
import json
from typing import Optional

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from src.infra.db.entities.operational_memory_entity import (
    ensure_operational_memory_tables,
)
from src.services.operational_memory_recovery_service import (
    OperationalMemoryRecoveryService,
)

DEFAULT_NOVA_PONTE_CONFERENCE_ID = "70199983-e53d-4843-a486-c4671b256b58"


def _create_isolated_engine(database_url: str):
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_pre_ping=True,
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def run_preview(
    *,
    database_url: str,
    conference_id: str = DEFAULT_NOVA_PONTE_CONFERENCE_ID,
    apply_isolated: bool = False,
    output_file: Optional[str] = None,
) -> dict:
    engine = _create_isolated_engine(database_url)
    with Session(engine, expire_on_commit=False) as session:
        service = OperationalMemoryRecoveryService(session)
        report: dict = {"preview": service.preview_conference_recovery(conference_id)}
        if apply_isolated:
            ensure_operational_memory_tables(engine)
            report["isolated_apply"] = service.apply_preview_to_isolated_catalog(
                conference_id
            )
    if output_file:
        with open(output_file, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prévia e experimento isolado de recuperação histórica para a memória operacional."
    )
    parser.add_argument("--database-url", required=True)
    parser.add_argument(
        "--conference-id",
        default=DEFAULT_NOVA_PONTE_CONFERENCE_ID,
    )
    parser.add_argument("--apply-isolated", action="store_true")
    parser.add_argument("--output-file", default=None)
    args = parser.parse_args()
    result = run_preview(
        database_url=args.database_url,
        conference_id=args.conference_id,
        apply_isolated=args.apply_isolated,
        output_file=args.output_file,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
