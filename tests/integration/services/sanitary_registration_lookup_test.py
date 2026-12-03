import io
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from src.core.errors.domain_errors import InvalidDecisionError
from src.core.models.conferences import SanitaryDecisionType
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.main import app
from src.services.conference_service import ConferenceService, DecisionPayload
from src.services.external_import_service import ExternalImportService
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _create_conference_with_item(
    session: Session, item_number: str = "1"
) -> tuple[str, str]:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_SICP"
    ws.append(["Item", "Descrição", "Unidade", "Quantidade", "Marca", "Valor Unitário"])
    ws.append(
        [item_number, "PRODUTO SINTETICO TESTE", "UN", "1", "MARCA TESTE", "10,00"]
    )
    buf = io.BytesIO()
    wb.save(buf)

    conf = ConferenceService(session).import_proposal(
        file_bytes=buf.getvalue(),
        filename="proposta_teste.xlsx",
        name="Conferencia A3 Teste",
    )
    items = ConferenceService(session).list_items(conf["id"])["items"]
    return conf["id"], items[0]["id"]


def test_shared_lookup_matches_drugs_with_leading_zero_for_manual_and_external(
    db: Session,
):
    db.add(
        DrugEntity(
            registration_number="01234567890",
            product_name="DIPIRONA SINTETICA 500MG",
            product_name_normalized="dipirona sintetico 500mg",
            active_ingredient="DIPIRONA",
            active_ingredient_normalized="dipirona",
            regulatory_category="Genérico",
            regulatory_category_normalized="generico",
            registration_holder="11222333000181 - FARMACEUTICA SINTETICA LTDA",
            registration_holder_normalized="farmaceutica sintetico ltda",
            registration_status="VALIDO",
            is_registration_valid=True,
        )
    )
    db.commit()

    lookup = SanitaryRegistrationLookupService(db).lookup("01234567890")
    assert lookup.found is True
    assert lookup.is_ambiguous is False
    assert lookup.manual_unverified is False
    assert lookup.base_match == "DRUGS"
    assert lookup.registration_number == "01234567890"
    assert lookup.metadata["regulatory_category"] == "Genérico"

    conf_id, item_id = _create_conference_with_item(db, "10")
    service = ConferenceService(db)
    decided = service.set_item_decision(
        conf_id,
        item_id,
        DecisionPayload(
            decision_type=SanitaryDecisionType.REGISTERED.value,
            registration_number="01234567890",
            official_verified=False,
        ),
    )

    assert decided["selected_registration_number"] == "01234567890"
    assert decided["manual_unverified"] is False
    assert decided["official_verified"] is False
    assert decided["selected_commercial_name"] == "DIPIRONA SINTETICA 500MG"
    assert decided["selected_holder_name"] == (
        "11222333000181 - FARMACEUTICA SINTETICA LTDA"
    )
    assert decided["selected_validity"] == "VALIDO"

    item_entity = service._ConferenceService__repo.get_item(conf_id, item_id)
    snap = json.loads(item_entity.selected_snapshot_json)
    assert snap["base"] == "drugs"
    assert snap["regulatory_category"] == "Genérico"

    ext_base, ext_meta, ext_unverified = ExternalImportService(
        db
    )._lookup_base_metadata("01234567890")
    assert ext_base == "DRUGS"
    assert ext_unverified is False
    assert ext_meta["regulatory_category"] == "Genérico"


def test_shared_lookup_handles_ambiguous_registration_without_arbitrary_pick(
    db: Session,
):
    db.add(
        MedicalDeviceEntity(
            registration_number="08887776661",
            process_number="25351.000010/2026-01",
            commercial_name="DISPOSITIVO AMBIGUO",
            commercial_name_normalized="dispositivo ambiguo",
            technical_name="Equipo",
            technical_name_normalized="equipo",
            risk_class="II",
            holder_cnpj="11222333000181",
            holder_name="DETENTOR DISPOSITIVO LTDA",
            holder_name_normalized="detentor dispositivo ltda",
            validity_raw="VIGENTE",
            is_indeterminate_validity=True,
            source_updated_at="03/12/2026 10:00:00",
        )
    )
    db.add(
        DrugEntity(
            registration_number="08887776661",
            product_name="MEDICAMENTO AMBIGUO",
            product_name_normalized="medicamento ambiguo",
            regulatory_category="Similar",
            regulatory_category_normalized="similar",
            registration_holder="11222333000181 - DETENTOR MEDICAMENTO LTDA",
            registration_holder_normalized="detentor medicamento ltda",
            registration_status="VALIDO",
            is_registration_valid=True,
        )
    )
    db.commit()

    lookup = SanitaryRegistrationLookupService(db).lookup("08887776661")
    assert lookup.found is True
    assert lookup.is_ambiguous is True
    assert lookup.manual_unverified is False
    assert lookup.base_match == "AMBIGUOUS"
    assert lookup.metadata["regulatory_category"] is None
    assert len(lookup.candidates) == 2

    conf_id, item_id = _create_conference_with_item(db, "20")
    service = ConferenceService(db)
    decided = service.set_item_decision(
        conf_id,
        item_id,
        DecisionPayload(
            decision_type=SanitaryDecisionType.NUMBER_PROVIDED.value,
            registration_number="08887776661",
        ),
    )

    assert decided["selected_registration_number"] == "08887776661"
    assert decided["manual_unverified"] is False
    assert decided["official_verified"] is False
    assert decided["selected_commercial_name"] is None
    assert decided["selected_holder_name"] is None

    item_entity = service._ConferenceService__repo.get_item(conf_id, item_id)
    snap = json.loads(item_entity.selected_snapshot_json)
    assert snap["ambiguous"] is True
    assert snap["regulatory_category"] is None
    assert len(snap["matches"]) == 2


def test_manual_absent_number_and_export_and_justification_rules(
    client: TestClient, db: Session
):
    conf_id, item_id = _create_conference_with_item(db, "0030")
    service = ConferenceService(db)

    decided_absent = service.set_item_decision(
        conf_id,
        item_id,
        DecisionPayload(
            decision_type=SanitaryDecisionType.REGISTERED.value,
            registration_number="00998877665",
        ),
    )
    assert decided_absent["selected_registration_number"] == "00998877665"
    assert decided_absent["manual_unverified"] is True
    assert decided_absent["official_verified"] is False

    decided_exempt = service.set_item_decision(
        conf_id,
        item_id,
        DecisionPayload(decision_type=SanitaryDecisionType.EXEMPT.value),
    )
    assert decided_exempt["decision_type"] == SanitaryDecisionType.EXEMPT.value

    decided_na = service.set_item_decision(
        conf_id,
        item_id,
        DecisionPayload(decision_type=SanitaryDecisionType.NOT_APPLICABLE.value),
    )
    assert decided_na["decision_type"] == SanitaryDecisionType.NOT_APPLICABLE.value

    try:
        service.set_item_decision(
            conf_id,
            item_id,
            DecisionPayload(decision_type=SanitaryDecisionType.OTHER.value),
        )
        raise AssertionError("Expected InvalidDecisionError for OTHER without text")
    except InvalidDecisionError:
        pass

    service.remove_item_decision(conf_id, item_id)
    export_res = client.get(f"/conferences/{conf_id}/export?require_complete=true")
    assert export_res.status_code == 200
    assert 'filename="Conferencia_' in export_res.headers.get("content-disposition", "")
