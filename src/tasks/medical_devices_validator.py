import csv
import logging
from pathlib import Path
from typing import Iterable

logger = logging.getLogger(__name__)


class MedicalDevicesCSVValidationError(Exception):
    """Raised when the medical devices CSV structure does not match the contract."""


REQUIRED_MEDICAL_DEVICE_COLUMNS: set[str] = {
    "NUMERO_REGISTRO_CADASTRO",
    "NUMERO_PROCESSO",
    "NOME_TECNICO",
    "CLASSE_RISCO",
    "NOME_COMERCIAL",
    "CNPJ_DETENTOR_REGISTRO_CADASTRO",
    "DETENTOR_REGISTRO_CADASTRO",
    "NOME_FABRICANTE",
    "NOME_PAIS_FABRIC",
    "DT_PUB_REGISTRO_CADASTRO",
    "VALIDADE_REGISTRO_CADASTRO",
    "DT_ATUALIZACAO_DADO",
}


def validate_medical_devices_csv(csv_path: Path) -> str:
    if not csv_path.exists():
        raise MedicalDevicesCSVValidationError("CSV file does not exist")

    header: Iterable[str] | None = None
    used_encoding: str | None = None

    for encoding in ("latin-1", "utf-8"):
        try:
            with csv_path.open(mode="r", encoding=encoding, newline="") as file:
                reader = csv.reader(file, delimiter=";")
                header = next(reader)
                used_encoding = encoding
                break
        except UnicodeDecodeError:
            continue
        except StopIteration as exc:
            raise MedicalDevicesCSVValidationError("CSV file is empty") from exc
        except Exception as exc:
            raise MedicalDevicesCSVValidationError("Failed to read CSV header") from exc

    if header is None or used_encoding is None:
        raise MedicalDevicesCSVValidationError("Unsupported CSV encoding")

    header_set = {column.strip() for column in header}
    missing_columns = REQUIRED_MEDICAL_DEVICE_COLUMNS - header_set
    if missing_columns:
        raise MedicalDevicesCSVValidationError(
            f"Missing required columns: {', '.join(sorted(missing_columns))}"
        )

    logger.info("Medical devices CSV validated with encoding: %s", used_encoding)
    return used_encoding
