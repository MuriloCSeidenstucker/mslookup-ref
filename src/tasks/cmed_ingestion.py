import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.services.drug_presentation_ingestion_service import (
    DrugPresentationIngestionService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CMED_PATH = (
    PROJECT_ROOT / "raw_data" / "fase6b_fontes" / "TA_PRECO_MEDICAMENTO.csv"
)


def run_cmed_ingestion(
    *,
    database_url: str,
    csv_path: Path = DEFAULT_CMED_PATH,
    source_version: str = "cmed_ta_preco_2026-10-09",
) -> dict[str, object]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Arquivo CMED não encontrado: {csv_path}")

    engine = create_engine(database_url)
    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        interpreter = PharmaceuticalInterpreterService(vocab)
        service = DrugPresentationIngestionService(session, interpreter)
        return service.ingest_cmed_csv(
            csv_path,
            source_version=source_version,
            ensure_tables=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingestão controlada e idempotente de apresentações CMED (TA_PRECO_MEDICAMENTO.csv)."
    )
    parser.add_argument(
        "--database-url",
        required=True,
        help="URL SQLAlchemy do banco de destino (ex.: sqlite:///.../banco_isolado.db).",
    )
    parser.add_argument(
        "--csv-path",
        default=str(DEFAULT_CMED_PATH),
        help="Caminho do arquivo TA_PRECO_MEDICAMENTO.csv local.",
    )
    parser.add_argument(
        "--source-version",
        default="cmed_ta_preco_2026-10-09",
        help="Identificador de versão da extração CMED.",
    )
    args = parser.parse_args()
    report = run_cmed_ingestion(
        database_url=args.database_url,
        csv_path=Path(args.csv_path),
        source_version=args.source_version,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
