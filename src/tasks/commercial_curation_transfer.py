import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.infra.db.settings.connection import get_engine
from src.services.commercial_curation_transfer_service import (
    CommercialCurationTransferService,
    export_to_file,
    report_to_dict,
)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exporta e reaplica seletivamente revisoes de curadoria comercial."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export")
    p_exp.add_argument("--database-url", required=True)
    p_exp.add_argument("--output", required=True)
    p_exp.add_argument("--include-synthetic", action="store_true")

    p_app = sub.add_parser("apply")
    p_app.add_argument("--database-url", default=None)
    p_app.add_argument("--input", required=True)
    p_app.add_argument("--dry-run", action="store_true")
    p_app.add_argument("--include-synthetic", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "export":
        engine = create_engine(args.database_url)
        with Session(engine) as session:
            payload = export_to_file(
                session,
                Path(args.output),
                include_synthetic=args.include_synthetic,
            )
        print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
        return 0

    engine = create_engine(args.database_url) if args.database_url else get_engine()
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    with Session(engine) as session:
        report = CommercialCurationTransferService(session).apply_export(
            payload,
            dry_run=args.dry_run,
            include_synthetic=args.include_synthetic,
        )
    print(json.dumps(report_to_dict(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
