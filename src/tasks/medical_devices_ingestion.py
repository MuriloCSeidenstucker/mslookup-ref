import argparse
from pathlib import Path

from src.infra.db.settings.create_tables import create_tables
from src.tasks.downloader import download_anvisa_csv
from src.tasks.medical_devices_loader import (
    ANVISA_SITE_CSV_URL,
    load_medical_devices_csv,
)
from src.tasks.medical_devices_validator import validate_medical_devices_csv
from src.utils.logging import setup_logging

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = PROJECT_ROOT / "raw_data" / "TA_PRODUTO_SAUDE_SITE.csv"


def main(skip_download: bool = False, csv_path: Path = DEFAULT_CSV_PATH) -> None:
    setup_logging()
    create_tables()

    if not skip_download:
        csv_path = download_anvisa_csv(
            url=ANVISA_SITE_CSV_URL,
            destination_path=csv_path,
            timeout=120,
        )

    encoding = validate_medical_devices_csv(csv_path)
    load_medical_devices_csv(
        csv_path=csv_path,
        encoding=encoding,
        source_url=ANVISA_SITE_CSV_URL,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--csv-path", type=Path, default=DEFAULT_CSV_PATH)
    args = parser.parse_args()
    main(skip_download=args.skip_download, csv_path=args.csv_path)
