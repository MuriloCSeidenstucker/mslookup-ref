import pytest
from fastapi.testclient import TestClient

from src.infra.db.entities.drug_entity import DrugEntity
from src.main import app


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def test_get_drugs_endpoint_success(client: TestClient, db):
    db_drug = DrugEntity(
        registration_number="987654321",
        product_name="DIPIRONA",
        product_name_normalized="dipirona",
        active_ingredient="DIPIRONA SODICA",
        active_ingredient_normalized="dipirona sodica",
        regulatory_category="Novo",
        regulatory_category_normalized="novo",
        registration_holder="MEDLEY",
        registration_holder_normalized="medley",
        registration_status="ATIVO",
        registration_expiration_date=None,
        is_registration_valid=True,
    )
    db.add(db_drug)
    db.commit()

    response = client.get("/drugs/?product_name=DIPIRONA")

    assert response.status_code == 200
    json_data = response.json()
    assert json_data["count"] == 1
    assert json_data["data"][0]["registration_number"] == "987654321"
    assert json_data["data"][0]["product_name"] == "DIPIRONA"


def test_get_drugs_endpoint_not_found(client: TestClient, db):
    # pylint: disable=unused-argument
    response = client.get("/drugs/?product_name=INEXISTENTE")

    assert response.status_code == 404
    json_data = response.json()
    assert "errors" in json_data
    assert json_data["errors"][0]["title"] == "NotFound"
    assert json_data["errors"][0]["detail"] == "Nenhum registro ANVISA encontrado."


def test_get_drugs_endpoint_validation_error(client: TestClient):
    response = client.get("/drugs/")

    assert response.status_code == 422


def test_get_drugs_endpoint_filters_invalid_drugs(client: TestClient, db):
    valid_drug = DrugEntity(
        registration_number="111111111",
        product_name="DIPIRONA",
        product_name_normalized="dipirona",
        active_ingredient="DIPIRONA SODICA",
        active_ingredient_normalized="dipirona sodica",
        regulatory_category="Novo",
        regulatory_category_normalized="novo",
        registration_holder="MEDLEY",
        registration_holder_normalized="medley",
        registration_status="ATIVO",
        registration_expiration_date=None,
        is_registration_valid=True,
    )
    invalid_drug = DrugEntity(
        registration_number="222222222",
        product_name="DIPIRONA",
        product_name_normalized="dipirona",
        active_ingredient="DIPIRONA SODICA",
        active_ingredient_normalized="dipirona sodica",
        regulatory_category="Novo",
        regulatory_category_normalized="novo",
        registration_holder="MEDLEY",
        registration_holder_normalized="medley",
        registration_status="INATIVO",
        registration_expiration_date=None,
        is_registration_valid=False,
    )
    db.add(valid_drug)
    db.add(invalid_drug)
    db.commit()

    response = client.get("/drugs/?product_name=DIPIRONA")

    assert response.status_code == 200
    json_data = response.json()
    assert json_data["count"] == 1
    assert json_data["data"][0]["registration_number"] == "111111111"


def test_get_drugs_endpoint_handles_missing_active_ingredient_and_real_edge_lengths(
    client: TestClient, db
):
    long_ingredient = "A" * 260
    db.add_all(
        [
            DrugEntity(
                registration_number="104070015",
                product_name="DIPIRONA SODICA",
                product_name_normalized="dipirona sodica",
                active_ingredient="",
                active_ingredient_normalized=None,
                regulatory_category="Genérico",
                regulatory_category_normalized="generico",
                registration_holder="LABORATORIO A",
                registration_holder_normalized="laboratorio a",
                registration_status="ATIVO",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="17287",
                product_name="DIPIRONA COMPOSTA",
                product_name_normalized="dipirona composta",
                active_ingredient=None,
                active_ingredient_normalized=None,
                regulatory_category="Similar",
                regulatory_category_normalized="similar",
                registration_holder="LABORATORIO B",
                registration_holder_normalized="laboratorio b",
                registration_status="ATIVO",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="100419938",
                product_name="DIPIRONA MULTICOMPONENTE",
                product_name_normalized="dipirona multicomponente",
                active_ingredient=long_ingredient,
                active_ingredient_normalized=long_ingredient.lower(),
                regulatory_category="Novo",
                regulatory_category_normalized="novo",
                registration_holder="LABORATORIO C",
                registration_holder_normalized="laboratorio c",
                registration_status="ATIVO",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
        ]
    )
    db.commit()

    response = client.get("/drugs/?product_name=DIPIRONA")

    assert response.status_code == 200
    json_data = response.json()
    assert json_data["count"] == 3
    by_reg = {item["registration_number"]: item for item in json_data["data"]}
    assert by_reg["104070015"]["active_ingredient"] is None
    assert by_reg["17287"]["active_ingredient"] is None
    assert by_reg["100419938"]["active_ingredient"] == long_ingredient
