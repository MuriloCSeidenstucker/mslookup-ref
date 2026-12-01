from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
)
from src.main import app


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def test_medical_devices_routes(client: TestClient, db: Session):
    db.add(
        MedicalDeviceEntity(
            registration_number="10237610014",
            process_number="250000179809554",
            technical_name="Pincas",
            technical_name_normalized="pincas",
            risk_class="I",
            commercial_name="PINCA ANATOMICA KOLPLAST",
            commercial_name_normalized="pinca anatomica kolplast",
            holder_cnpj="12345678000199",
            holder_name="KOLPLAST CI LTDA",
            holder_name_normalized="kolplast ci ltda",
            manufacturer_name="KOLPLAST CI LTDA",
            manufacturer_name_normalized="kolplast ci ltda",
            manufacturer_country="BRASIL",
            publication_date=None,
            validity_raw="VIGENTE",
            validity_date=None,
            is_indeterminate_validity=True,
            source_updated_at="11/30/2026 19:00:00",
        )
    )
    db.add(
        IngestionMetadataEntity(
            dataset_key="medical_devices",
            source_url="https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
            source_updated_at="11/30/2026 19:00:00",
            row_count=1,
            distinct_registrations=1,
            last_ingested_at=datetime.now(timezone.utc),
        )
    )
    db.commit()

    res_search = client.get("/medical-devices/search?q=pinca%20anatomica")
    assert res_search.status_code == 200
    body = res_search.json()
    assert body["total_registrations"] == 1
    assert body["data"][0]["registration_number"] == "10237610014"

    res_meta = client.get("/medical-devices/metadata")
    assert res_meta.status_code == 200
    assert res_meta.json()["medical_devices"]["distinct_registrations"] == 1

    res_detail = client.get("/medical-devices/10237610014")
    assert res_detail.status_code == 200
    assert res_detail.json()["commercial_name"] == "PINCA ANATOMICA KOLPLAST"

    res_bad = client.get("/medical-devices/search")
    assert res_bad.status_code == 400

    res_not_found = client.get("/medical-devices/99999999999")
    assert res_not_found.status_code == 404
