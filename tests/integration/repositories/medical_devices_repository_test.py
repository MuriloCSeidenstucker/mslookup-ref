from datetime import date

from sqlalchemy.orm import Session

from src.infra.db.entities.medical_device_entity import (
    MedicalDeviceEntity,
    MedicalDeviceModelEntity,
)
from src.repositories.medical_devices_repository import (
    DeviceSearchCriteria,
    MedicalDevicesRepository,
)


def _seed_devices(db: Session) -> None:
    db.add_all(
        [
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
                publication_date=date(2020, 1, 1),
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="10292010055",
                process_number="250000000000001",
                technical_name="Seringas Descartaveis",
                technical_name_normalized="seringas descartaveis",
                risk_class="II",
                commercial_name="SERINGA HIPODERMICA DESCARPACK",
                commercial_name_normalized="seringa hipodermica descarpack",
                holder_cnpj="99887766000155",
                holder_name="DESCARPACK DESCARTAVEIS DO BRASIL LTDA",
                holder_name_normalized="descarpack descartaveis do brasil ltda",
                manufacturer_name="FAB CHINA",
                manufacturer_name_normalized="fab china",
                manufacturer_country="CHINA",
                publication_date=date(2021, 5, 10),
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="10292010055",
                process_number="250000000000001",
                technical_name="Seringas Descartaveis",
                technical_name_normalized="seringas descartaveis",
                risk_class="II",
                commercial_name="SERINGA HIPODERMICA DESCARPACK",
                commercial_name_normalized="seringa hipodermica descarpack",
                holder_cnpj="99887766000155",
                holder_name="DESCARPACK DESCARTAVEIS DO BRASIL LTDA",
                holder_name_normalized="descarpack descartaveis do brasil ltda",
                manufacturer_name="FAB BRASIL",
                manufacturer_name_normalized="fab brasil",
                manufacturer_country="BRASIL",
                publication_date=date(2021, 5, 10),
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
        ]
    )
    db.add(
        MedicalDeviceModelEntity(
            registration_number="10237610014",
            model_description="PINCA ANATOMICA DENTE DE RATO 14CM",
            model_description_normalized="pinca anatomica dente de rato 14cm",
            manufacturer_name="KOLPLAST CI LTDA",
            manufacturer_country="BRASIL",
        )
    )
    db.commit()


def test_search_groups_by_registration_and_preserves_manufacturers(db: Session):
    _seed_devices(db)
    repo = MedicalDevicesRepository(db)

    page = repo.search(DeviceSearchCriteria(query_text="seringa descartavel"))
    assert page.total_registrations == 1
    assert page.total_rows == 2
    assert len(page.items) == 1
    grp = page.items[0]
    assert grp.registration_number == "10292010055"
    assert len(grp.manufacturers) == 2
    assert grp.official_url_verified is False
    assert "10292010055" in (grp.official_detail_url or "")


def test_search_by_model_and_brand_and_cnpj(db: Session):
    _seed_devices(db)
    repo = MedicalDevicesRepository(db)

    by_model = repo.search(DeviceSearchCriteria(model="dente de rato 14cm"))
    assert by_model.total_registrations == 1
    assert by_model.items[0].registration_number == "10237610014"
    assert "PINCA ANATOMICA DENTE DE RATO 14CM" in by_model.items[0].models
    assert "modelo_em_base_modelos" in by_model.items[0].match_evidences

    by_cnpj = repo.search(DeviceSearchCriteria(holder_cnpj="12.345.678/0001-99"))
    assert by_cnpj.total_registrations == 1
    assert "cnpj_detentor_exato" in by_cnpj.items[0].match_evidences

    by_brand = repo.search(DeviceSearchCriteria(query_text="pinca", brand="KOLPLAST"))
    assert by_brand.total_registrations == 1
    assert any(ev.startswith("marca_em:") for ev in by_brand.items[0].match_evidences)
