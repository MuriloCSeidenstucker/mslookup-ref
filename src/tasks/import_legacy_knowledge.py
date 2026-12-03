import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_engine
from src.services.legacy_knowledge_import_service import LegacyKnowledgeImportService


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Importa dicionário legado de identidades comerciais de forma transacional e idempotente."
    )
    parser.add_argument(
        "--file",
        default=os.getenv("MSLOOKUP_LEGACY_KNOWLEDGE_FILE", ""),
        help="Caminho para laboratories.json (ou variável MSLOOKUP_LEGACY_KNOWLEDGE_FILE).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa apenas simulação/prévia sem gravar alterações no banco.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="URL SQLAlchemy de banco isolado (opcional; padrão usa DATABASE_URL).",
    )
    args = parser.parse_args(argv)

    if not args.file or not args.file.strip():
        print(
            "Informe --file ou defina MSLOOKUP_LEGACY_KNOWLEDGE_FILE.",
            file=sys.stderr,
        )
        return 2

    engine = create_engine(args.database_url) if args.database_url else get_engine()
    if args.database_url:
        Base.metadata.create_all(engine)

    with Session(engine) as session:
        service = LegacyKnowledgeImportService(session)
        report = service.import_from_file(Path(args.file), dry_run=args.dry_run)

    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
