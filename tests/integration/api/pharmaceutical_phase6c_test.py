import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from src.infra.db.entities.conference_entity import (
    ConferenceDecisionEventEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import (
    DrugPresentationEntity,
    DrugPresentationHistoryEventEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.entities.operational_memory_entity import (
    OperationalProductEntity,
    OperationalSanitaryAssociationEntity,
)
from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_session
from src.infra.db.settings.create_tables import (
    ensure_conference_history_schema,
    ensure_fts_index,
)
from src.main import app
from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.services.pharmaceutical_search_service import invalidate_drug_search_index
from src.services.sanitary_registration_lookup_service import (
    SanitaryRegistrationLookupService,
)
from src.tasks.cmed_ingestion import run_cmed_ingestion


@pytest.fixture(name="client")
def fixture_client():
    yield TestClient(app)


def _excel_bytes(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_DigitaGRP"
    ws.append(
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca (cp1252, máx 50)",
            "Valor Unitário (R$ - 2 decimais)",
        ]
    )
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _seed_sample_catalog(session: Session) -> None:
    session.add_all(
        [
            DrugEntity(
                registration_number="100290005",
                product_name="SINGULAIR",
                product_name_normalized="singulair",
                active_ingredient="MONTELUCASTE DE SODIO",
                active_ingredient_normalized="montelucaste de sodio",
                regulatory_category="Novo",
                regulatory_category_normalized="novo",
                registration_holder="ORGANON FARMACEUTICA LTDA",
                registration_holder_normalized="organon farmaceutica ltda",
                registration_status="Ativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="100290005",
                product_name="SINGULAIR",
                product_name_normalized="singulair",
                active_ingredient="MONTELUCASTE DE SODIO",
                active_ingredient_normalized="montelucaste de sodio",
                regulatory_category="Novo",
                regulatory_category_normalized="novo",
                registration_holder="ORGANON FARMACEUTICA LTDA",
                registration_holder_normalized="organon farmaceutica ltda",
                registration_status="Inativo",
                registration_expiration_date=None,
                is_registration_valid=False,
            ),
            DrugEntity(
                registration_number="102350891",
                product_name="AMOXICILINA",
                product_name_normalized="amoxicilina",
                active_ingredient="AMOXICILINA",
                active_ingredient_normalized="amoxicilina",
                regulatory_category="Generico",
                regulatory_category_normalized="generico",
                registration_holder="EMS S/A",
                registration_holder_normalized="ems s/a",
                registration_status="Ativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="102351001",
                product_name="DIPIRONA",
                product_name_normalized="dipirona",
                active_ingredient="DIPIRONA SODICA",
                active_ingredient_normalized="dipirona sodica",
                regulatory_category="Generico",
                regulatory_category_normalized="generico",
                registration_holder="EMS S/A",
                registration_holder_normalized="ems s/a",
                registration_status="Ativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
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
            ),
        ]
    )
    session.commit()
    invalidate_drug_search_index(session.get_bind())


def test_import_legacy_and_mixed_domain_routing_without_presentations(
    client: TestClient, db: Session
):
    _seed_sample_catalog(db)

    legacy_xlsx = _excel_bytes(
        [["1", "PINCA ANATOMICA KOLPLAST ESTERIL", "UN", "10", "KOLPLAST", "12,50"]]
    )
    legacy_resp = client.post(
        "/conferences/import",
        data={"name": "Legada DM"},
        files={"file": ("legada.xlsx", legacy_xlsx, "application/octet-stream")},
    )
    assert legacy_resp.status_code == 201
    legacy_conf = legacy_resp.json()
    assert legacy_conf["conference_domain"] == "MEDICAL_DEVICES"
    legacy_items = client.get(f"/conferences/{legacy_conf['id']}/items").json()["items"]
    assert legacy_items[0]["item_domain"] == "MEDICAL_DEVICE"

    mixed_xlsx = _excel_bytes(
        [
            [
                "1",
                "MONTELUCASTE 10 MG COMPRIMIDO REVESTIDO",
                "CP",
                "100",
                "ORGANON",
                "1,50",
            ],
            ["2", "PINCA ANATOMICA KOLPLAST ESTERIL", "UN", "10", "KOLPLAST", "12,50"],
            ["3", "PRODUTO GENERICO ADMINISTRATIVO DIVERSO", "UN", "5", "GEN", "3,00"],
        ]
    )
    mixed_resp = client.post(
        "/conferences/import",
        data={"name": "Conferencia Mista", "conference_domain": "MIXED"},
        files={"file": ("mista.xlsx", mixed_xlsx, "application/octet-stream")},
    )
    assert mixed_resp.status_code == 201
    mixed_conf = mixed_resp.json()
    assert mixed_conf["conference_domain"] == "MIXED"

    items = client.get(f"/conferences/{mixed_conf['id']}/items").json()["items"]
    assert [it["item_domain"] for it in items] == [
        "MEDICATION",
        "MEDICAL_DEVICE",
        "INDETERMINATE",
    ]

    search_resp = client.post(
        f"/conferences/{mixed_conf['id']}/search",
        json={"only_selected": False, "run_async": False},
    )
    assert search_resp.status_code == 200

    refreshed_items = client.get(f"/conferences/{mixed_conf['id']}/items").json()[
        "items"
    ]
    med_item, dm_item, indet_item = refreshed_items

    assert med_item["search_status"] in {"CANDIDATES_AVAILABLE", "INSUFFICIENT_MATCH"}
    assert med_item["candidate_count"] >= 1
    med_cands = client.get(
        f"/conferences/{mixed_conf['id']}/items/{med_item['id']}/candidates"
    ).json()["candidates"]
    assert med_cands[0]["candidate_domain"] == "MEDICATION"
    assert med_cands[0]["extra_details"]["presentations_available"] is False
    assert med_cands[0]["registration_number"] == "100290005"
    assert med_cands[0]["extra_details"]["has_status_divergence"] is True
    assert set(med_cands[0]["extra_details"]["registration_statuses_all"]) == {
        "Ativo",
        "Inativo",
    }

    assert dm_item["candidate_count"] >= 1
    dm_cands = client.get(
        f"/conferences/{mixed_conf['id']}/items/{dm_item['id']}/candidates"
    ).json()["candidates"]
    assert dm_cands[0]["candidate_domain"] is None
    assert dm_cands[0]["registration_number"] == "10237610014"

    assert indet_item["search_status"] == "INSUFFICIENT_MATCH"
    assert indet_item["candidate_count"] == 0
    assert "domínio" in (indet_item["search_error"] or "").lower()

    patch_resp = client.patch(
        f"/conferences/{mixed_conf['id']}/items/{indet_item['id']}/domain",
        json={
            "item_domain": "MEDICATION",
            "notes": "Item farmacêutico definido manualmente",
        },
    )
    assert patch_resp.status_code == 200
    patched_item = patch_resp.json()
    assert patched_item["item_domain"] == "MEDICATION"
    assert patched_item["domain_manually_set"] is True

    events = (
        db.execute(
            select(ConferenceDecisionEventEntity).where(
                ConferenceDecisionEventEntity.item_id == indet_item["id"]
            )
        )
        .scalars()
        .all()
    )
    assert any(ev.action_type == "CHANGE_ITEM_DOMAIN" for ev in events)


def test_standalone_specialized_search_does_not_create_conference_or_memory(
    client: TestClient, db: Session
):
    _seed_sample_catalog(db)

    classic = client.get("/drugs/?product_name=SINGULAIR")
    assert classic.status_code == 200
    assert classic.json()["count"] == 1

    spec = client.get(
        "/drugs/specialized-search",
        params={"description": "AMOXILINA 500 MG CAPSULA", "brand": "EMS", "limit": 5},
    )
    assert spec.status_code == 200
    payload = spec.json()
    assert payload["presentations_table_available"] is False
    assert payload["count"] >= 1
    assert payload["candidates"][0]["registration_number"] == "102350891"
    assert (
        payload["candidates"][0]["extra_details"]["presentations_status"]
        == "TABLE_UNAVAILABLE"
    )
    assert payload["candidates"][0]["extra_details"]["ingredient_match_status"]
    joined_ev = " ".join(payload["candidates"][0]["match_evidences"])
    assert "UNVERIFIED" not in joined_ev
    assert "['" not in joined_ev
    assert all("_" not in u for u in payload["query_extracted"]["unknown_attributes"])

    spec_ungrouped = client.get(
        "/drugs/specialized-search",
        params={"description": "AMOXILINA 500 MG CAPSULA", "limit": 5},
    ).json()
    assert (
        spec_ungrouped["candidates"][0]["extra_details"]["commercial_group"]
        == "UNGROUPED"
    )

    assert db.execute(select(ConferenceItemEntity)).scalars().all() == []
    assert db.execute(select(OperationalProductEntity)).scalars().all() == []


def test_isolated_db_cmed_ingestion_presentation_selection_memory_and_export(
    tmp_path: Path,
):
    db_file = tmp_path / "isolated_phase6c.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    ensure_fts_index(engine)
    ensure_conference_history_schema(engine)

    with Session(engine) as session:
        _seed_sample_catalog(session)

    csv_v1 = tmp_path / "cmed_v1.csv"
    csv_v1.write_text(
        "\n".join(
            [
                "SUBSTÂNCIA;CNPJ;LABORATÓRIO;CÓDIGO GGREM;REGISTRO;EAN 1;EAN 2;EAN 3;PRODUTO;APRESENTAÇÃO;CLASSE TERAPÊUTICA;TIPO DE PRODUTO (STATUS DO PRODUTO);REGIME DE PREÇO;PF Sem Impostos;COMERCIALIZAÇÃO 2024",
                "AMOXICILINA TRIHIDRATADA;57507378000365;EMS S/A;111111111111111;1023508910013;7890000000011;;;AMOXICILINA;500 MG CAP DURA CT BL AL PLAS TRANS X 21;J01CA04;Genérico;Regulado;20,00;Sim",
                "AMOXICILINA TRIHIDRATADA;57507378000365;EMS S/A;111111111111112;1023508910021;7890000000028;;;AMOXICILINA;250 MG/5 ML PO SUS OR CT FR VD AMB X 60 ML;J01CA04;Genérico;Regulado;25,00;Não",
                "DIPIRONA SODICA;57507378000365;EMS S/A;222222222222221;1023510010015;7890000000035;;;DIPIRONA;500 MG/ML SOL INJ CT 50 AMP VD AMB X 2 ML;N02BB02;Genérico;Regulado;40,00;Sim",
            ]
        ),
        encoding="utf-8-sig",
    )

    stats_v1 = run_cmed_ingestion(
        database_url=db_url,
        csv_path=csv_v1,
        source_version="CMED_2026_01",
    )
    assert stats_v1["rows_inserted"] == 3
    assert stats_v1["holder_divergences"] == 0

    csv_v2 = tmp_path / "cmed_v2.csv"
    csv_v2.write_text(
        "\n".join(
            [
                "SUBSTÂNCIA;CNPJ;LABORATÓRIO;CÓDIGO GGREM;REGISTRO;EAN 1;EAN 2;EAN 3;PRODUTO;APRESENTAÇÃO;CLASSE TERAPÊUTICA;TIPO DE PRODUTO (STATUS DO PRODUTO);REGIME DE PREÇO;PF Sem Impostos;COMERCIALIZAÇÃO 2024",
                "AMOXICILINA TRIHIDRATADA;57507378000365;EMS S/A;111111111111111;1023508910013;7890000000011;;;AMOXICILINA;500 MG CAP DURA CT BL AL PLAS TRANS X 21;J01CA04;Genérico;Regulado;21,00;Sim",
                "DIPIRONA SODICA;57507378000365;EMS S/A;222222222222221;1023510010015;7890000000035;;;DIPIRONA;500 MG/ML SOL INJ CT 50 AMP VD AMB X 2 ML;N02BB02;Genérico;Regulado;40,00;Sim",
            ]
        ),
        encoding="utf-8-sig",
    )
    stats_v2 = run_cmed_ingestion(
        database_url=db_url,
        csv_path=csv_v2,
        source_version="CMED_2026_02",
    )
    assert stats_v2["rows_absent_from_source"] == 1

    with Session(engine) as session:
        repo = DrugPresentationsRepository(session)
        assert repo.tables_available() is True
        absent_row = (
            session.execute(
                select(DrugPresentationEntity).where(
                    DrugPresentationEntity.presentation_registration_number
                    == "1023508910021"
                )
            )
            .scalars()
            .one()
        )
        assert absent_row.absent_from_latest_source is True
        assert absent_row.absent_since_version == "CMED_2026_02"
        hist_events = (
            session.execute(select(DrugPresentationHistoryEventEntity)).scalars().all()
        )
        assert any(
            ev.action == "MARKED_ABSENT_FROM_NEW_EXTRACTION" for ev in hist_events
        )
        lookup_13 = SanitaryRegistrationLookupService(session).lookup("1023508910013")
        assert lookup_13.found is True
        assert lookup_13.presentation_matched is True
        assert lookup_13.resolution_scope == "EXACT_PRESENTATION_13_DIGITS"
        assert lookup_13.candidates[0].registration_number == "102350891"

        lookup_13_base_only = SanitaryRegistrationLookupService(session).lookup(
            "1023508910099"
        )
        assert lookup_13_base_only.found is True
        assert lookup_13_base_only.presentation_matched is False
        assert (
            lookup_13_base_only.resolution_scope == "BASE_REGISTRATION_ONLY_13_DIGITS"
        )
        assert lookup_13_base_only.candidates[0].registration_number == "102350891"

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        client = TestClient(app)
        xlsx = _excel_bytes(
            [
                ["1", "AMOXILINA 500 MG CAPSULA", "CAP", "100", "EMS", "0,55"],
                ["2", "AMOXICILINA 250 MG CAPSULA", "CAP", "50", "EMS", "0,40"],
                [
                    "3",
                    "DIPIRONA 500 MG/ML SOL INJ AMPOLA 2 ML",
                    "AMP",
                    "50",
                    "EMS",
                    "1,20",
                ],
            ]
        )
        conf_resp = client.post(
            "/conferences/import",
            data={"name": "Medicamentos CMED", "conference_domain": "MEDICATIONS"},
            files={"file": ("meds.xlsx", xlsx, "application/octet-stream")},
        )
        assert conf_resp.status_code == 201
        conf_id = conf_resp.json()["id"]

        items = client.get(f"/conferences/{conf_id}/items").json()["items"]
        item1, item2, item3 = items
        assert item1["item_domain"] == "MEDICATION"

        res1 = client.post(
            f"/conferences/{conf_id}/items/{item1['id']}/research",
            json={"search_domain": "MEDICATION", "brand": "EMS"},
        )
        assert res1.status_code == 200
        cands1 = client.get(
            f"/conferences/{conf_id}/items/{item1['id']}/candidates"
        ).json()["candidates"]
        assert cands1[0]["extra_details"]["presentations_available"] is True
        matched_pres = cands1[0]["extra_details"]["matched_presentation"]
        assert matched_pres is not None
        assert matched_pres["presentation_registration_number"] == "1023508910013"

        dec1 = client.put(
            f"/conferences/{conf_id}/items/{item1['id']}/decision",
            json={
                "decision_type": "REGISTERED",
                "candidate_id": cands1[0]["id"],
                "registration_number": "1023508910013",
                "presentation_registration_number": "1023508910013",
                "presentation_id": matched_pres["presentation_id"],
                "presentation_description": matched_pres["original_description"],
                "official_verified": True,
            },
        )
        assert dec1.status_code == 200
        dec1_json = dec1.json()
        assert dec1_json["selected_registration_number"] == "102350891"
        assert dec1_json["selected_presentation_registration_number"] == "1023508910013"
        assert dec1_json["selected_presentation_id"] == matched_pres["presentation_id"]
        assert (
            cands1[0]["extra_details"]["presentations_status"]
            == "INSUFFICIENT_COMPARISON"
        )

        wrong_owner = client.put(
            f"/conferences/{conf_id}/items/{item1['id']}/decision",
            json={
                "decision_type": "REGISTERED",
                "candidate_id": cands1[0]["id"],
                "presentation_registration_number": "1023510010015",
                "official_verified": False,
            },
        )
        assert wrong_owner.status_code == 400

        singulair_spec = client.get(
            "/drugs/specialized-search",
            params={"description": "MONTELUCASTE 10 MG", "limit": 5},
        ).json()
        assert singulair_spec["presentations_table_available"] is True
        assert (
            singulair_spec["candidates"][0]["extra_details"]["presentations_status"]
            == "NO_PRESENTATIONS_FOR_REGISTRATION"
        )
        assert (
            singulair_spec["candidates"][0]["extra_details"]["has_status_divergence"]
            is True
        )

        refs_incompat = client.get(
            f"/operational-memory/conferences/{conf_id}/items/{item2['id']}/references"
        )
        assert refs_incompat.status_code == 200
        assert refs_incompat.json()["recommended_references"] == []

        incomp_spec = client.get(
            "/drugs/specialized-search",
            params={"description": "AMOXICILINA 250 MG CAPSULA", "limit": 5},
        ).json()
        assert (
            incomp_spec["candidates"][0]["extra_details"]["presentations_status"]
            == "INCOMPATIBLE"
        )

        res3 = client.post(
            f"/conferences/{conf_id}/items/{item3['id']}/research",
            json={
                "q": "DIPIRONA 500 MG/ML SOL INJ AMPOLA 2 ML CAIXA C/ 50",
                "search_domain": "MEDICATION",
            },
        )
        assert res3.status_code == 200
        cands3 = client.get(
            f"/conferences/{conf_id}/items/{item3['id']}/candidates"
        ).json()["candidates"]
        assert cands3[0]["extra_details"]["presentations_status"] in {
            "COMPATIBLE",
            "INSUFFICIENT_COMPARISON",
        }
        dec3 = client.put(
            f"/conferences/{conf_id}/items/{item3['id']}/decision",
            json={
                "decision_type": "REGISTERED",
                "candidate_id": cands3[0]["id"],
                "registration_number": "102351001",
                "official_verified": False,
            },
        )
        assert dec3.status_code == 200
        assert dec3.json()["selected_registration_number"] == "102351001"
        assert dec3.json()["selected_presentation_registration_number"] is None

        exp_resp = client.get(f"/conferences/{conf_id}/export")
        assert exp_resp.status_code == 200
        wb = load_workbook(io.BytesIO(exp_resp.content), data_only=False)
        ws = wb.active
        exported_regs = {
            str(ws.cell(row=r, column=1).value): str(ws.cell(row=r, column=9).value)
            for r in range(2, ws.max_row + 1)
        }
        assert exported_regs[str(item1["item_number"])] == "1023508910013"
        assert exported_regs[str(item3["item_number"])] == "102351001"

        with Session(engine) as session:
            assocs = (
                session.execute(select(OperationalSanitaryAssociationEntity))
                .scalars()
                .all()
            )
            assert any(
                a.registration_number == "102350891"
                and a.related_presentation_registration == "1023508910013"
                and a.sanitary_domain == "MEDICATION"
                for a in assocs
            )

        export_resp = client.get(f"/conferences/{conf_id}/export")
        assert export_resp.status_code == 200
        wb = load_workbook(io.BytesIO(export_resp.content))
        ws = wb.active
        exported_regs = [
            ws.cell(row=r, column=9).value for r in range(2, ws.max_row + 1)
        ]
        assert any("102350891" in str(v or "") for v in exported_regs)
        assert any("102351001" in str(v or "") for v in exported_regs)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_drugs_grouped_deduplicates_without_hiding_divergences(
    client: TestClient, db: Session
):
    for _ in range(3):
        db.add(
            DrugEntity(
                registration_number="143810181",
                product_name="ACICLOVIR",
                product_name_normalized="aciclovir",
                active_ingredient="aciclovir",
                active_ingredient_normalized="aciclovir",
                regulatory_category="Genérico",
                regulatory_category_normalized="generico",
                registration_holder="02814497000107 - CIMED INDUSTRIA S.A",
                registration_holder_normalized="02814497000107 cimed industria s a",
                registration_status="Ativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            )
        )
    db.add_all(
        [
            DrugEntity(
                registration_number="143810093",
                product_name="ACICLOVIR",
                product_name_normalized="aciclovir",
                active_ingredient="aciclovir",
                active_ingredient_normalized="aciclovir",
                regulatory_category="Genérico",
                regulatory_category_normalized="generico",
                registration_holder="02814497000107 - CIMED INDUSTRIA S.A",
                registration_holder_normalized="02814497000107 cimed industria s a",
                registration_status="Inativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="143810555",
                product_name="ACICLOVIR",
                product_name_normalized="aciclovir",
                active_ingredient="aciclovir",
                active_ingredient_normalized="aciclovir",
                regulatory_category="Genérico",
                regulatory_category_normalized="generico",
                registration_holder="02814497000107 - CIMED INDUSTRIA S.A",
                registration_holder_normalized="02814497000107 cimed industria s a",
                registration_status="Ativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
            DrugEntity(
                registration_number="143810555",
                product_name="ACICLOVIR",
                product_name_normalized="aciclovir",
                active_ingredient="aciclovir",
                active_ingredient_normalized="aciclovir",
                regulatory_category="Genérico",
                regulatory_category_normalized="generico",
                registration_holder="02814497000107 - CIMED INDUSTRIA S.A",
                registration_holder_normalized="02814497000107 cimed industria s a",
                registration_status="Inativo",
                registration_expiration_date=None,
                is_registration_valid=True,
            ),
        ]
    )
    db.commit()

    classic = client.get(
        "/drugs/",
        params={"product_name": "ACICLOVIR", "registration_holder": "CIMED"},
    )
    assert classic.status_code == 200
    assert classic.json()["count"] == 6

    grouped = client.get(
        "/drugs/grouped",
        params={"product_name": "ACICLOVIR", "registration_holder": "CIMED"},
    )
    assert grouped.status_code == 200
    g_json = grouped.json()
    assert g_json["distinct_registrations_count"] == 3
    assert g_json["raw_rows_count"] == 6
    by_reg = {item["registration_number"]: item for item in g_json["data"]}
    assert by_reg["143810181"]["occurrence_count"] == 3
    assert by_reg["143810093"]["registration_status_label"] == "Inativo"
    assert by_reg["143810555"]["has_status_divergence"] is True
    assert "Divergente" in by_reg["143810555"]["registration_status_label"]


def test_commercial_grouping_presentation_summaries_and_attribute_categories(
    tmp_path: Path,
):
    db_file = tmp_path / "grouping_summaries.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    ensure_fts_index(engine)
    ensure_conference_history_schema(engine)

    with Session(engine) as session:
        session.add_all(
            [
                DrugEntity(
                    registration_number="143810181",
                    product_name="ACICLOVIR",
                    product_name_normalized="aciclovir",
                    active_ingredient="aciclovir",
                    active_ingredient_normalized="aciclovir",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="02814497000107 - CIMED INDUSTRIA S.A",
                    registration_holder_normalized="02814497000107 cimed industria s a",
                    registration_status="Ativo",
                    registration_expiration_date=None,
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="102350001",
                    product_name="ACICLOVIR",
                    product_name_normalized="aciclovir",
                    active_ingredient="aciclovir",
                    active_ingredient_normalized="aciclovir",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="57507378000365 - EMS S/A",
                    registration_holder_normalized="57507378000365 ems s a",
                    registration_status="Ativo",
                    registration_expiration_date=None,
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="102350002",
                    product_name="ACICLOVIR",
                    product_name_normalized="aciclovir",
                    active_ingredient="aciclovir",
                    active_ingredient_normalized="aciclovir",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="33258401000103 - INSTITUTO BIOCHIMICO",
                    registration_holder_normalized="33258401000103 instituto biochimico",
                    registration_status="Ativo",
                    registration_expiration_date=None,
                    is_registration_valid=True,
                ),
            ]
        )
        session.commit()
        invalidate_drug_search_index(session.get_bind())

    csv_path = tmp_path / "cmed_aciclovir.csv"
    csv_path.write_text(
        "\n".join(
            [
                "SUBSTÂNCIA;CNPJ;LABORATÓRIO;CÓDIGO GGREM;REGISTRO;EAN 1;EAN 2;EAN 3;PRODUTO;APRESENTAÇÃO;CLASSE TERAPÊUTICA;TIPO DE PRODUTO (STATUS DO PRODUTO);REGIME DE PREÇO;PF Sem Impostos;COMERCIALIZAÇÃO 2024",
                "ACICLOVIR;02814497000107;CIMED INDUSTRIA S.A;100000000000001;1438101810019;7890000000111;;;ACICLOVIR;50 MG/G CREM DERM CT BG X 10 G;D06BB03;Genérico;Regulado;10,00;Sim",
                "ACICLOVIR;02814497000107;CIMED INDUSTRIA S.A;100000000000002;1438101810027;7890000000112;;;ACICLOVIR;50 MG/G CREM DERM CT BG X 10 G (EMB HOSP);D06BB03;Genérico;Regulado;10,00;Sim",
                "ACICLOVIR;57507378000365;EMS S/A;100000000000003;1023500010011;7890000000113;;;ACICLOVIR;50 MG/G CREM DERM CT BG X 10 G;D06BB03;Genérico;Regulado;12,00;Sim",
            ]
        ),
        encoding="utf-8-sig",
    )
    run_cmed_ingestion(
        database_url=db_url,
        csv_path=csv_path,
        source_version="CMED_ACICLOVIR_TEST",
    )

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        client = TestClient(app)
        resp = client.get(
            "/drugs/specialized-search",
            params={
                "description": "aciclovir 50 MG/G creme bisnaga com 10 gramas",
                "brand": "CIMED",
                "limit": 1,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        by_reg = {c["registration_number"]: c for c in body["candidates"]}
        assert "143810181" in by_reg
        cimed_extra = by_reg["143810181"]["extra_details"]
        assert cimed_extra["commercial_group"] == "MATCHED_LAB_OR_BRAND"
        assert cimed_extra["concentration_summary"]
        assert cimed_extra["pharmaceutical_form_summary"]
        assert "50 MG/G" in cimed_extra["summary_presentation_description"]
        assert cimed_extra["has_multiple_equally_relevant_presentations"] is True
        assert cimed_extra["equally_relevant_presentations_count"] == 2

        matched_p = cimed_extra["matched_presentation"]
        assert "requested_unverified_attributes" in matched_p
        assert "unrequested_candidate_attributes" in matched_p
        assert "not_applicable_attributes" in matched_p

        other_regs = [
            c for c in body["candidates"] if c["registration_number"] != "143810181"
        ]
        assert len(other_regs) == 1
        assert other_regs[0]["extra_details"]["commercial_group"] == "OTHER_LABS"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
