from sqlalchemy.orm import Session

from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
    ConferenceSearchEventEntity,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.repositories.device_brand_index import get_brand_vocab_index
from src.repositories.medical_devices_repository import (
    DeviceSearchCriteria,
    MedicalDevicesRepository,
)
from src.services.conference_search_service import (
    AUTO_SEARCH_ALGORITHM_VERSION,
    ConferenceSearchService,
)


def _add_device(
    db: Session,
    *,
    reg: str,
    comm: str,
    tech: str,
    holder: str,
    mfg: str = "",
) -> None:
    from src.utils.normalizer import normalize_text

    db.add(
        MedicalDeviceEntity(
            registration_number=reg,
            process_number=f"25351{reg[:10]}",
            technical_name=tech,
            technical_name_normalized=normalize_text(tech) or "",
            risk_class="I",
            commercial_name=comm,
            commercial_name_normalized=normalize_text(comm) or "",
            holder_cnpj="12345678000199",
            holder_name=holder,
            holder_name_normalized=normalize_text(holder) or "",
            manufacturer_name=mfg or holder,
            manufacturer_name_normalized=normalize_text(mfg or holder) or "",
            manufacturer_country="BRASIL",
            publication_date=None,
            validity_raw="VIGENTE",
            validity_date=None,
            is_indeterminate_validity=True,
            source_updated_at="12/01/2026 19:00:00",
        )
    )


def test_brand_normalization_variants_and_short_brand_shield(db: Session):
    _add_device(
        db,
        reg="81229600029",
        comm="LUVA PARA PROCEDIMENTO NAO CIRURGICO - SOFT+AID",
        tech="Luvas Descartaveis",
        holder="EMBRAST LTDA",
    )
    _add_device(
        db,
        reg="80275310062",
        comm="OXIMETRO DE PULSO G-TECH",
        tech="Oximetro de Pulso",
        holder="ACCUMED LTDA",
    )
    _add_device(
        db,
        reg="80795950032",
        comm="CADEIRA DE RODAS DELLAMED",
        tech="Cadeiras de Rodas",
        holder="DELLAMED LTDA",
    )
    _add_device(
        db,
        reg="80026180009",
        comm="AGULHA HIPODERMICA SR",
        tech="Agulhas",
        holder="SALDANHA RODRIGUES LTDA",
    )
    _add_device(
        db,
        reg="99999999901",
        comm="AGULHA HIPODERMICA ESTERIL BRASIL LTDA",
        tech="Agulhas",
        holder="BRASIL MEDICA LTDA",
    )
    _add_device(
        db,
        reg="80495510001",
        comm="CADEIRA DE BANHO MEDLEVENSOHN",
        tech="Cadeira",
        holder="MEDLEVENSOHN LTDA",
    )
    _add_device(
        db,
        reg="80111110001",
        comm="FIO DE SUTURA TECHNOFIO",
        tech="Fios",
        holder="ACELITY",
    )
    _add_device(
        db,
        reg="80111110002",
        comm="SONDA FOLEY MIKATOS",
        tech="Sondas",
        holder="MIKATOS LTDA",
    )
    db.commit()

    idx = get_brand_vocab_index(db)

    ex_sa, cp_sa, _ = idx.resolve_brand("SOFTAID")
    assert "81229600029" in (ex_sa | cp_sa)

    ex_gt, cp_gt, _ = idx.resolve_brand("GTECH")
    assert "80275310062" in (ex_gt | cp_gt)

    ex_dl, cp_dl, ap_dl = idx.resolve_brand("DELAMED")
    assert "80795950032" in (ex_dl | cp_dl | ap_dl)

    ex_ml, cp_ml, ap_ml = idx.resolve_brand("MEDLEWENSON")
    assert "80495510001" in (ex_ml | cp_ml | ap_ml)

    ex_tf, cp_tf, ap_tf = idx.resolve_brand("TERCHNOFIO")
    assert "80111110001" in (ex_tf | cp_tf | ap_tf)

    ex_mk, cp_mk, ap_mk = idx.resolve_brand("MYKATOS")
    assert "80111110002" in (ex_mk | cp_mk | ap_mk)

    ex_sr, cp_sr, ap_sr = idx.resolve_brand("SR")
    assert "80026180009" in ex_sr
    assert "99999999901" not in (ex_sr | cp_sr | ap_sr)


def test_ranking_avoids_alphabetical_truncation_and_orders_traits(db: Session):
    for i in range(1, 28):
        _add_device(
            db,
            reg=f"10000000{i:03d}",
            comm=f"AAA ITEM GENERICO SERINGA INSULINA ESPECIAL MODELO {i:02d} ALPHA",
            tech="Seringas Descartaveis",
            holder="ALPHA DISTRIBUIDORA LTDA",
        )
    _add_device(
        db,
        reg="10000000999",
        comm="ZZZ SERINGA DESCARTAVEL ALPHA",
        tech="Seringas Descartaveis",
        holder="ALPHA DISTRIBUIDORA LTDA",
    )
    db.commit()

    repo = MedicalDevicesRepository(db)
    page = repo.search(
        DeviceSearchCriteria(
            query_text="seringa descartavel alpha", page=1, page_size=5
        )
    )
    assert page.total_registrations == 28
    assert page.items[0].registration_number == "10000000999"


def test_conference_auto_search_traits_neutral_missing_and_contradiction_order(
    db: Session,
):
    _add_device(
        db,
        reg="81229600010",
        comm="LUVA PARA PROCEDIMENTO NAO CIRURGICO EM LATEX COM PO - SOFT+AID",
        tech="Luvas Descartaveis",
        holder="EMBRAST LTDA",
    )
    _add_device(
        db,
        reg="81229600011",
        comm="LUVA PARA PROCEDIMENTO NAO CIRURGICO EM LATEX SEM PO - SOFT+AID",
        tech="Luvas Descartaveis",
        holder="EMBRAST LTDA",
    )
    _add_device(
        db,
        reg="81229600012",
        comm="LUVA PARA PROCEDIMENTO - SOFT+AID",
        tech="Luvas Descartaveis",
        holder="EMBRAST LTDA",
    )
    _add_device(
        db,
        reg="81229600013",
        comm="ESPARADRAPO IMPERMEAVEL - SOFT+AID",
        tech="Fita Hospitalar",
        holder="EMBRAST LTDA",
    )
    db.commit()

    repo = MedicalDevicesRepository(db)
    res = repo.search_conference_auto(
        description="(Exclusivo ME) - LUVA PARA PROCEDIMENTO NAO CIRURGICO EM LATEX SEM PO",
        offered_brand="SOFT AID",
    )
    regs = [g.registration_number for g in res["groups"]]
    assert regs.index("81229600011") < regs.index("81229600012")
    assert regs.index("81229600012") < regs.index("81229600010")
    assert regs.index("81229600010") < regs.index("81229600013")


def test_conference_search_preserves_decisions_and_logs_v2_event(db: Session):
    _add_device(
        db,
        reg="10237610072",
        comm="ESPÉCULO DESCARTÁVEL KOLPLAST",
        tech="Especulo Descartavel",
        holder="KOLPLAST CI LTDA",
    )
    conf = ConferenceEntity(
        id="conf-v2-test",
        name="Conferencia Teste V2",
        source_filename="teste.xlsx",
        source_system="digitagrp",
        status="IN_REVIEW",
        total_items=1,
        quoted_items=1,
    )
    item = ConferenceItemEntity(
        id="item-v2-1",
        conference_id=conf.id,
        row_order=1,
        item_number="1",
        description="(Exclusivo ME) - ESPECULO VAGINAL PEQUENO",
        offered_brand="KOLPLAST",
        is_quoted=True,
        selected_for_search=True,
        search_status="AWAITING_SEARCH",
        decision_type="NUMBER_PROVIDED",
        decision_source="EXTERNAL_SPREADSHEET",
        selected_registration_number="10237610072",
        review_status="DECIDED",
    )
    db.add(conf)
    db.add(item)
    db.commit()

    svc = ConferenceSearchService(db)
    svc.research_item(conf.id, item.id)

    db.refresh(item)
    assert item.decision_type == "NUMBER_PROVIDED"
    assert item.decision_source == "EXTERNAL_SPREADSHEET"
    assert item.selected_registration_number == "10237610072"
    assert item.candidate_count >= 1

    ev = db.get(ConferenceSearchEventEntity, item.last_search_event_id)
    assert ev is not None
    assert ev.algorithm_version == AUTO_SEARCH_ALGORITHM_VERSION
    assert AUTO_SEARCH_ALGORITHM_VERSION == "medical_devices_search_v2"
