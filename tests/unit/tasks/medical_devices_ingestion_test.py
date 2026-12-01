from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.conferences import (
    ConferenceStatus,
    DecisionSource,
    ItemReviewStatus,
    ItemSearchStatus,
    SanitaryDecisionType,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.tasks.medical_device_models_loader import load_medical_device_models_csv
from src.tasks.medical_devices_loader import load_medical_devices_csv
from src.tasks.medical_devices_validator import (
    MedicalDevicesCSVValidationError,
    validate_medical_devices_csv,
)

HEADER = (
    "NUMERO_REGISTRO_CADASTRO;NUMERO_PROCESSO;NOME_TECNICO;CLASSE_RISCO;"
    "NOME_COMERCIAL;CNPJ_DETENTOR_REGISTRO_CADASTRO;DETENTOR_REGISTRO_CADASTRO;"
    "NOME_FABRICANTE;NOME_PAIS_FABRIC;DT_PUB_REGISTRO_CADASTRO;"
    "VALIDADE_REGISTRO_CADASTRO;DT_ATUALIZACAO_DADO\n"
)


def test_validate_medical_devices_csv_success(tmp_path: Path):
    csv_file = tmp_path / "devices.csv"
    csv_file.write_text(
        HEADER
        + "10237610014;250000179809554;Pincas;I;PINCA ANATOMICA KOLPLAST;"
        + "12345678000199;KOLPLAST CI LTDA;KOLPLAST CI LTDA;BRASIL;01/01/2020;VIGENTE;11/30/2026 19:00:00\n",
        encoding="latin-1",
    )

    encoding = validate_medical_devices_csv(csv_file)
    assert encoding == "latin-1"


def test_validate_medical_devices_csv_missing_columns(tmp_path: Path):
    csv_file = tmp_path / "invalid.csv"
    csv_file.write_text(
        "NUMERO_REGISTRO_CADASTRO;NOME_COMERCIAL\n123;ABC\n", encoding="latin-1"
    )

    with pytest.raises(MedicalDevicesCSVValidationError):
        validate_medical_devices_csv(csv_file)


def test_load_medical_devices_preserves_multi_manufacturer_and_vigente(
    db: Session, tmp_path: Path
):
    csv_file = tmp_path / "devices.csv"
    csv_file.write_text(
        HEADER
        + "10292010055;250000000000001;Orteses;I;ORTESES DE TRONCO;11111111000111;OTTO BOCK;FAB A;FRANCA;01/02/2018;VIGENTE;11/30/2026 19:00:00\n"
        + "10292010055;250000000000001;Orteses;I;ORTESES DE TRONCO;11111111000111;OTTO BOCK;FAB B;ALEMANHA;01/02/2018;VIGENTE;11/30/2026 19:00:00\n"
        + "80123450001;250000000000002;Cateteres;III;CATETER CENTRAL;22222222000122;EMPRESA X;FAB C;BRASIL;10/10/2024;10/10/2034;11/30/2026 19:00:00\n",
        encoding="latin-1",
    )

    summary = load_medical_devices_csv(csv_file, session=db)

    assert summary.row_count == 3
    assert summary.distinct_registrations == 2
    rows = db.execute(select(MedicalDeviceEntity)).scalars().all()
    assert len(rows) == 3
    vigente_rows = [r for r in rows if r.registration_number == "10292010055"]
    assert len(vigente_rows) == 2
    assert all(r.is_indeterminate_validity is True for r in vigente_rows)
    assert all(r.validity_date is None for r in vigente_rows)


def test_transactional_rollback_preserves_last_valid_base(db: Session, tmp_path: Path):
    valid_csv = tmp_path / "valid.csv"
    valid_csv.write_text(
        HEADER
        + "10237610014;250000179809554;Pincas;I;PINCA ANATOMICA KOLPLAST;12345678000199;KOLPLAST;KOLPLAST;BRASIL;01/01/2020;VIGENTE;11/30/2026 19:00:00\n",
        encoding="latin-1",
    )
    load_medical_devices_csv(valid_csv, session=db)

    empty_invalid_csv = tmp_path / "empty_rows.csv"
    empty_invalid_csv.write_text(HEADER + ";;;;;;;\n", encoding="latin-1")

    with pytest.raises(ValueError):
        load_medical_devices_csv(empty_invalid_csv, session=db)

    rows = db.execute(select(MedicalDeviceEntity)).scalars().all()
    assert len(rows) == 1
    assert rows[0].registration_number == "10237610014"


def test_reingestion_flags_changed_and_removed_selections_without_deleting(
    db: Session, tmp_path: Path
):
    csv_v1 = tmp_path / "v1.csv"
    csv_v1.write_text(
        HEADER
        + "10000000001;250000000000001;Pincas;I;PRODUTO A;11111111000111;DET A;FAB A;BRASIL;01/01/2020;VIGENTE;11/29/2026 19:00:00\n"
        + "10000000002;250000000000002;Sondas;III;PRODUTO B;22222222000122;DET B;FAB B;BRASIL;01/01/2020;01/01/2030;11/29/2026 19:00:00\n",
        encoding="latin-1",
    )
    load_medical_devices_csv(csv_v1, session=db)

    conf = ConferenceEntity(
        id="conf-1",
        name="Nova Ponte",
        source_filename="p.xlsx",
        source_system="digitagrp",
        status=ConferenceStatus.IN_REVIEW.value,
    )
    item1 = ConferenceItemEntity(
        id="item-1",
        conference_id="conf-1",
        row_order=1,
        item_number="1",
        description="Pinça",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status=ItemSearchStatus.CANDIDATES_AVAILABLE.value,
        candidate_count=1,
        review_status=ItemReviewStatus.DECISION_RECORDED.value,
        decision_type=SanitaryDecisionType.REGISTERED.value,
        decision_source=DecisionSource.CANDIDATE_SELECTION.value,
        selected_registration_number="10000000001",
        selected_snapshot_json='{"commercial_name":"PRODUTO A","holder_name":"DET A","validity_raw":"VIGENTE"}',
        manual_unverified=False,
        official_verified=False,
    )
    item2 = ConferenceItemEntity(
        id="item-2",
        conference_id="conf-1",
        row_order=2,
        item_number="2",
        description="Sonda",
        is_quoted=True,
        has_incomplete_data=False,
        selected_for_search=True,
        search_status=ItemSearchStatus.CANDIDATES_AVAILABLE.value,
        candidate_count=1,
        review_status=ItemReviewStatus.DECISION_RECORDED.value,
        decision_type=SanitaryDecisionType.REGISTERED.value,
        decision_source=DecisionSource.CANDIDATE_SELECTION.value,
        selected_registration_number="10000000002",
        selected_snapshot_json='{"commercial_name":"PRODUTO B","holder_name":"DET B","validity_raw":"01/01/2030"}',
        manual_unverified=False,
        official_verified=False,
    )
    db.add_all([conf, item1, item2])
    db.commit()

    csv_v2 = tmp_path / "v2.csv"
    csv_v2.write_text(
        HEADER
        + "10000000002;250000000000002;Sondas;III;PRODUTO B ATUALIZADO;22222222000122;DET B;FAB B;BRASIL;01/01/2020;01/01/2031;11/30/2026 19:00:00\n",
        encoding="latin-1",
    )
    load_medical_devices_csv(csv_v2, session=db)

    db.refresh(item1)
    db.refresh(item2)
    assert item1.selected_registration_number == "10000000001"
    assert item1.review_status == ItemReviewStatus.PENDING_REVISION.value
    assert "deixou de constar" in (item1.base_change_alert or "")
    assert item2.selected_registration_number == "10000000002"
    assert item2.review_status == ItemReviewStatus.PENDING_REVISION.value
    assert "Alterações detectadas" in (item2.base_change_alert or "")


def test_load_medical_device_models_incremental_filtered(db: Session, tmp_path: Path):
    models_csv = tmp_path / "models.csv"
    models_csv.write_text(
        "NUMERO_REGISTRO_CADASTRO;NOME_TECNICO;CLASSE_RISCO;NOME_COMERCIAL;DETENTOR_REGISTRO_CADASTRO;NOME_FABRICANTE;NOME_PAIS_FABRIC;DS_MODELO_PRODUTO_MEDICO;DT_PUB_REGISTRO_CADASTRO;VALIDADE_REGISTRO_CADASTRO;DT_ATUALIZACAO_DADO\n"
        "10237610014;Pincas;I;PINCA ANATOMICA;KOLPLAST;KOLPLAST;BRASIL;PINCA DENTE DE RATO 14CM;01/01/2020;VIGENTE;12/01/2026 04:00:01\n"
        "99999999999;Outro;I;OUTRO;DET;FAB;BRASIL;MODELO IGNORADO;01/01/2020;VIGENTE;12/01/2026 04:00:01\n",
        encoding="latin-1",
    )

    summary = load_medical_device_models_csv(
        models_csv, filter_registrations={"10237610014"}, batch_size=1, session=db
    )
    assert summary.row_count == 1
    assert summary.distinct_registrations == 1
