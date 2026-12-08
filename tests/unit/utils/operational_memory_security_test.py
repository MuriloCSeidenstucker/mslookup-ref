from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from src.core.models.operational_memory import (
    OPERATIONAL_NORMALIZATION_VERSION,
    AssociationOrigin,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import (
    DrugPresentationEntity,
    ensure_drug_presentation_tables,
)
from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.entities.operational_memory_entity import (
    ensure_operational_memory_tables,
)
from src.infra.db.settings.base import Base
from src.services.operational_memory_service import OperationalMemoryService
from src.services.pharmaceutical_comparator_service import (
    PharmaceuticalComparatorService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_search_service import PharmaceuticalSearchService
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)
from src.utils.operational_product_identifier import (
    canonicalize_decimal_str,
    compare_technical_profiles,
    extract_comparison_technical_profile,
    extract_nominal_sizes,
    identify_product,
)


def _setup_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "op_mem_sec.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(engine)
    ensure_operational_memory_tables(engine)
    ensure_drug_presentation_tables(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    session.add_all(
        [
            MedicalDeviceEntity(
                registration_number="10330660306",
                process_number="25351",
                commercial_name="LUVA CIRURGICA TESTE",
                commercial_name_normalized="luva cirurgica teste",
                technical_name="Luvas Cirurgicas",
                technical_name_normalized="luvas cirurgicas",
                risk_class="II",
                holder_cnpj="00000000000100",
                holder_name="DESCARPACK LTDA",
                holder_name_normalized="descarpack ltda",
                manufacturer_name="DESCARPACK",
                manufacturer_name_normalized="descarpack",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="12/01/2026 19:00:00",
            ),
            MedicalDeviceEntity(
                registration_number="80026180002",
                process_number="25352",
                commercial_name="SERINGA TESTE 10ML",
                commercial_name_normalized="seringa teste 10ml",
                technical_name="Seringa",
                technical_name_normalized="seringa",
                risk_class="II",
                holder_cnpj="00000000000200",
                holder_name="SR LTDA",
                holder_name_normalized="sr ltda",
                manufacturer_name="SR",
                manufacturer_name_normalized="sr",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="12/01/2026 19:00:00",
            ),
            DrugEntity(
                product_name="DORMEC",
                registration_number="142590006",
                active_ingredient="ACIDO ACETILSALICILICO",
                regulatory_category="Similar",
                registration_holder="08055634000153 - IMEC LTDA",
                registration_status="Ativo",
                registration_expiration_date=None,
                product_name_normalized="dormec",
                active_ingredient_normalized="acido acetilsalicilico",
                registration_holder_normalized="08055634000153 - imec ltda",
                regulatory_category_normalized="similar",
                is_registration_valid=True,
            ),
            DrugEntity(
                product_name="DIPROSPAN",
                registration_number="178170801",
                active_ingredient="DIPROPIONATO DE BETAMETASONA + FOSFATO DISSODICO DE BETAMETASONA",
                regulatory_category="Novo",
                registration_holder="11111111000111 - ORGANON LTDA",
                registration_status="Ativo",
                registration_expiration_date=None,
                product_name_normalized="diprospan",
                active_ingredient_normalized="dipropionato de betametasona + fosfato dissodico de betametasona",
                registration_holder_normalized="11111111000111 - organon ltda",
                regulatory_category_normalized="novo",
                is_registration_valid=True,
            ),
        ]
    )
    session.commit()
    return session


def test_nominal_sizes_contextual_extraction_and_isolation():
    assert extract_nominal_sizes("luva cirurgica 8,5") == ["8.5"]
    assert extract_nominal_sizes("luva cirurgica 8.5") == ["8.5"]
    assert extract_nominal_sizes("luva cirurgica nº 8,5") == ["8.5"]
    assert extract_nominal_sizes("luva cirurgica tam 8,5") == ["8.5"]
    assert extract_nominal_sizes("luvas cirurgicas de latex natural (8,5") == ["8.5"]
    assert extract_nominal_sizes("luvas cirurgicas de latex natural (8,50)") == ["8.5"]

    assert (
        extract_nominal_sizes("luva cirurgica 100 unidades lote 12345 reg 800123") == []
    )
    assert extract_nominal_sizes("seringa descartavel 10 ml catmat 410025") == []

    p85 = extract_comparison_technical_profile("Luva cirurgica esteril de latex 8,5")
    p75 = extract_comparison_technical_profile("Luva cirurgica esteril de latex 7,5")
    matches, conflicts = compare_technical_profiles(p85, p75)
    assert not any("nominal_size" in m for m in matches)
    assert any("nominal_size:8.5!=7.5" in c for c in conflicts)


def test_decimal_canonicalization_and_restricted_dimensional_conversions():
    assert canonicalize_decimal_str("10,0") == "10"
    assert canonicalize_decimal_str("70,00") == "70"
    assert canonicalize_decimal_str("8,50") == "8.5"

    p_10_0 = extract_comparison_technical_profile("Seringa descartavel 10,0 ml")
    p_10 = extract_comparison_technical_profile("Seringa descartavel 10 ml")
    matches, conflicts = compare_technical_profiles(p_10_0, p_10)
    assert conflicts == []
    assert any("spec[ml]:10" in m for m in matches)

    p_mass_g = extract_comparison_technical_profile(
        "Acido acetilsalicilico 0,1 g comprimido"
    )
    p_mass_mg = extract_comparison_technical_profile(
        "Acido acetilsalicilico 100 mg comprimido"
    )
    m2, c2 = compare_technical_profiles(p_mass_g, p_mass_mg)
    assert c2 == []
    assert any("spec[mass_mg]:100" in m for m in m2)

    p_mcg = extract_comparison_technical_profile("Levotiroxina 1000 mcg comprimido")
    p_1mg = extract_comparison_technical_profile("Levotiroxina 1 mg comprimido")
    m3, c3 = compare_technical_profiles(p_mcg, p_1mg)
    assert c3 == []
    assert any("spec[mass_mg]:1" in m for m in m3)

    p_ui = extract_comparison_technical_profile("Insulina 100 UI frasco")
    p_mg_100 = extract_comparison_technical_profile("Insulina 100 mg frasco")
    _, c_ui = compare_technical_profiles(p_ui, p_mg_100)
    assert c_ui == []


def test_missing_critical_attribute_blocks_even_confirmed_reference(tmp_path: Path):
    session = _setup_session(tmp_path)
    mem = OperationalMemoryService(session)

    prod, obs, _ = mem.record_observation(
        description="Luvas cirurgicas de latex de borracha natural (8,5",
        brand="DESCARPACK",
        conference_id="conf-hist",
        conference_item_id="hist-1",
        item_number="477",
    )
    assert prod.normalization_version == OPERATIONAL_NORMALIZATION_VERSION
    old_key = prod.identity_key
    mem.register_association(
        product_id=prod.id,
        registration_number="10330660306",
        origin=AssociationOrigin.CONFERENCE_SELECTION.value,
        conference_id="conf-hist",
        conference_item_id="hist-1",
        source_observation_id=obs.id,
        confirm=True,
        confirmed_by="auditor",
        evidence="Confirmada na conferencia anterior",
    )

    conf_new = ConferenceEntity(
        id="conf-new",
        name="Novo Edital",
        source_filename="edital.xlsx",
        source_system="generic_excel",
        conference_domain="MIXED",
        status="IN_REVIEW",
        total_items=2,
        quoted_items=2,
        incomplete_items=0,
        search_total=0,
        search_processed=0,
        search_running=False,
    )
    session.add(conf_new)
    session.add_all(
        [
            ConferenceItemEntity(
                id="item-nonsterile",
                conference_id="conf-new",
                row_order=1,
                item_number="1",
                description="Luva cirurgica de latex natural 8,5 nao esteril",
                offered_brand="DESCARPACK",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICAL_DEVICE",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
            ConferenceItemEntity(
                id="item-75",
                conference_id="conf-new",
                row_order=2,
                item_number="2",
                description="Luva cirurgica de latex natural 7,5",
                offered_brand="DESCARPACK",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICAL_DEVICE",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
        ]
    )
    session.commit()

    refs_ns = mem.get_references_for_conference_item("conf-new", "item-nonsterile")
    assert refs_ns["recommended_references"] == []
    assert len(refs_ns["insufficient_or_incompatible_references"]) == 1
    ref_ns = refs_ns["insufficient_or_incompatible_references"][0]
    assert ref_ns["can_direct_reuse"] is False
    assert ref_ns["technical_compatibility_status"] == "INSUFFICIENT_INFO"
    assert "sterility" in ref_ns["missing_critical_attributes"]
    assert prod.identity_key == old_key

    refs_75 = mem.get_references_for_conference_item("conf-new", "item-75")
    assert refs_75["recommended_references"] == []
    assert len(refs_75["insufficient_or_incompatible_references"]) == 1
    ref_75 = refs_75["insufficient_or_incompatible_references"][0]
    assert ref_75["can_direct_reuse"] is False
    assert ref_75["technical_compatibility_status"] == "INCOMPATIBLE"
    assert any("nominal_size:7.5!=8.5" in c for c in ref_75["technical_conflicts"])


def test_complementary_pharma_retrieval_aas_and_abbreviations(tmp_path: Path):
    session = _setup_session(tmp_path)
    mem = OperationalMemoryService(session)

    prod, obs, _ = mem.record_observation(
        description="ACIDO ACETILSALICILICO-100 MG - COMPRIMIDO",
        brand="IMEC",
        domain="DRUG",
        conference_id="conf-teste",
        conference_item_id="teste-2",
        item_number="2",
    )
    mem.register_association(
        product_id=prod.id,
        registration_number="142590006",
        origin=AssociationOrigin.CONFERENCE_SELECTION.value,
        conference_id="conf-teste",
        conference_item_id="teste-2",
        source_observation_id=obs.id,
        confirm=True,
        confirmed_by="auditor",
        evidence="Registro validado",
    )

    conf_q = ConferenceEntity(
        id="conf-med-q",
        name="Consulta Meds",
        source_filename="meds.xlsx",
        source_system="generic_excel",
        conference_domain="MEDICATIONS",
        status="IN_REVIEW",
        total_items=2,
        quoted_items=2,
        incomplete_items=0,
        search_total=0,
        search_processed=0,
        search_running=False,
    )
    session.add(conf_q)
    session.add_all(
        [
            ConferenceItemEntity(
                id="med-aas",
                conference_id="conf-med-q",
                row_order=1,
                item_number="1",
                description="AAS 100 MG",
                offered_brand="IMEC",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICATION",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
            ConferenceItemEntity(
                id="med-abbrev",
                conference_id="conf-med-q",
                row_order=2,
                item_number="2",
                description="AC. ACETILSALICILICO 0,1 G COMP.",
                offered_brand="IMEC",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICATION",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
        ]
    )
    session.commit()

    refs_aas = mem.get_references_for_conference_item("conf-med-q", "med-aas")
    assert len(refs_aas["recommended_references"]) == 1
    assert (
        refs_aas["recommended_references"][0]["retrieval_strategy"]
        == "PHARMA_CONTROLLED_ALIAS"
    )
    assert (
        refs_aas["recommended_references"][0]["classification"] != "EXACT_FINGERPRINT"
    )

    refs_abv = mem.get_references_for_conference_item("conf-med-q", "med-abbrev")
    assert len(refs_abv["recommended_references"]) == 1
    assert refs_abv["recommended_references"][0]["can_direct_reuse"] is True


def test_cmed_presentations_with_needle_or_haste_remain_medication(tmp_path: Path):
    session = _setup_session(tmp_path)
    vocab = PharmaceuticalVocabularyService.from_session(session)
    interp = PharmaceuticalInterpreterService(vocab)
    cmp_svc = PharmaceuticalComparatorService()

    pres = interp.interpret(
        "5,0 MG/ML + 2,0 MG/ML SUS INJ CT SER X 1 ML + HASTE + AGULHA",
        source_kind_hint="ANVISA_PRESENTATION",
    )
    assert pres.is_medication_likely is True
    assert pres.pharmaceutical_form == "SUSPENSAO_INJETAVEL"
    assert len(pres.concentrations) == 2
    assert any("haste" in a for a in pres.accessories)

    pres_tetra = interp.interpret(
        "250 UI/ML SOL INJ CT SER PREENC VD TRANS X 1 ML + AGULHA",
        source_kind_hint="ANVISA_PRESENTATION",
    )
    assert pres_tetra.is_medication_likely is True
    assert pres_tetra.pharmaceutical_form == "SOLUCAO_INJETAVEL"

    query = interp.interpret("INSULINA HUMANA NPH 100 UI/ML SUS INJ")
    res = cmp_svc.compare(query, pres_tetra)
    assert "medication_nature" not in res.incompatible_attributes
    assert "concentration_and_dose" in res.incompatible_attributes


def test_gauge_never_treated_as_grams_and_non_single_official_presence_blocked(
    tmp_path: Path,
):
    p20 = extract_comparison_technical_profile("CATETER PERIFERICO 20G TEFLON")
    p22 = extract_comparison_technical_profile("CATETER PERIFERICO 22G TEFLON")
    p20gauge = extract_comparison_technical_profile(
        "CATETER PERIFERICO 20 GAUGE TEFLON"
    )
    p20grams = extract_comparison_technical_profile("ALGODAO HIDROFILO 20 g")

    assert "20gauge" in p20.specs
    assert "20gauge" in p20gauge.specs
    assert "20g" in p20grams.specs
    m_gauge, c_gauge = compare_technical_profiles(p20, p20gauge)
    assert c_gauge == []
    assert any("spec[gauge]:20" in m for m in m_gauge)

    _, c_diff = compare_technical_profiles(p20, p22)
    assert any("spec[gauge]:20!=22" in c for c in c_diff)

    m_cross, c_cross = compare_technical_profiles(p20, p20grams)
    assert m_cross == []
    assert c_cross == []

    session = _setup_session(tmp_path)
    session.add(
        MedicalDeviceEntity(
            registration_number="80026180002",
            process_number="25359",
            commercial_name="SERINGA DUPLICADA",
            commercial_name_normalized="seringa duplicada",
            technical_name="Seringa",
            technical_name_normalized="seringa",
            risk_class="II",
            holder_cnpj="00000000000300",
            holder_name="OUTRA LTDA",
            holder_name_normalized="outra ltda",
            manufacturer_name="OUTRA",
            manufacturer_name_normalized="outra",
            manufacturer_country="BRASIL",
            publication_date=None,
            validity_raw="VIGENTE",
            validity_date=None,
            is_indeterminate_validity=True,
            source_updated_at="12/01/2026 19:00:00",
        )
    )
    session.add(
        DrugEntity(
            product_name="SERINGA MEDICAMENTO CONFLITANTE",
            registration_number="80026180002",
            active_ingredient="OUTRO",
            regulatory_category="Novo",
            registration_holder="00000000000300 - OUTRA LTDA",
            registration_status="Ativo",
            registration_expiration_date=None,
            product_name_normalized="seringa medicamento conflitante",
            active_ingredient_normalized="outro",
            registration_holder_normalized="00000000000300 - outra ltda",
            regulatory_category_normalized="novo",
            is_registration_valid=True,
        )
    )
    session.commit()

    mem = OperationalMemoryService(session)
    prod, obs, _ = mem.record_observation(
        description="Seringa descartavel 10 ml",
        brand="SR",
        conference_id="c-amb-1",
        conference_item_id="i-amb-1",
        item_number="1",
    )
    mem.register_association(
        product_id=prod.id,
        registration_number="80026180002",
        origin=AssociationOrigin.CONFERENCE_SELECTION.value,
        conference_id="c-amb-1",
        conference_item_id="i-amb-1",
        source_observation_id=obs.id,
        confirm=True,
        confirmed_by="op",
        evidence="confirmada antes da duplicidade",
    )

    prod_not_checked, obs_nc, _ = mem.record_observation(
        description="Agulha hipodermica 25x7mm",
        brand="DESCARPACK",
        conference_id="c-nc-1",
        conference_item_id="i-nc-1",
        item_number="1",
    )
    mem.register_association(
        product_id=prod_not_checked.id,
        registration_number="10330660399",
        origin=AssociationOrigin.MANUAL_ENTRY.value,
        conference_id="c-nc-1",
        conference_item_id="i-nc-1",
        source_observation_id=obs_nc.id,
        confirm=True,
        confirmed_by="op",
        check_official=False,
        evidence="sem verificacao oficial",
    )

    session.add(
        ConferenceEntity(
            id="c-amb-q",
            name="Consulta Amb",
            source_filename="a.xlsx",
            source_system="generic_excel",
            conference_domain="MEDICAL_DEVICES",
            status="IN_REVIEW",
            total_items=2,
            quoted_items=2,
            incomplete_items=0,
            search_total=0,
            search_processed=0,
            search_running=False,
        )
    )
    session.add_all(
        [
            ConferenceItemEntity(
                id="item-amb-q",
                conference_id="c-amb-q",
                row_order=1,
                item_number="1",
                description="Seringa descartavel 10 ml",
                offered_brand="SR",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICAL_DEVICE",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
            ConferenceItemEntity(
                id="item-nc-q",
                conference_id="c-amb-q",
                row_order=2,
                item_number="2",
                description="Agulha hipodermica 25x7mm",
                offered_brand="DESCARPACK",
                is_quoted=True,
                selected_for_search=True,
                item_domain="MEDICAL_DEVICE",
                search_status="CANDIDATES_AVAILABLE",
                review_status="AWAITING_REVIEW",
                decision_type="PENDING",
            ),
        ]
    )
    session.commit()

    refs = mem.get_references_for_conference_item("c-amb-q", "item-amb-q")
    assert refs["recommended_references"] == []
    assert len(refs["conflicting_references"]) == 1
    assert refs["conflicting_references"][0]["can_direct_reuse"] is False
    assert (
        refs["conflicting_references"][0]["current_official_presence"]
        == "PRESENT_AMBIGUOUS"
    )

    refs_abs = mem.get_references_for_conference_item("c-amb-q", "item-nc-q")
    assert refs_abs["recommended_references"] == []
    assert len(refs_abs["absent_from_official_references"]) == 1
    assert refs_abs["absent_from_official_references"][0]["can_direct_reuse"] is False
    assert (
        refs_abs["absent_from_official_references"][0]["current_official_presence"]
        == "ABSENT"
    )

    orig_lookup = mem._lookup_official_status
    try:
        mem._lookup_official_status = lambda _reg: ("NOT_CHECKED", None, None, None)
        refs_nc = mem.get_references_for_conference_item("c-amb-q", "item-nc-q")
        assert refs_nc["recommended_references"] == []
        assert len(refs_nc["unreviewed_references"]) == 1
        assert refs_nc["unreviewed_references"][0]["can_direct_reuse"] is False
        assert (
            refs_nc["unreviewed_references"][0]["current_official_presence"]
            == "NOT_CHECKED"
        )
    finally:
        mem._lookup_official_status = orig_lookup


def test_orthographic_hypothesis_never_grants_direct_reuse(tmp_path: Path):
    session = _setup_session(tmp_path)
    session.add(
        DrugEntity(
            product_name="AMOXIL",
            registration_number="101070001",
            active_ingredient="AMOXICILINA",
            regulatory_category="Novo",
            registration_holder="22222222000122 - GSK LTDA",
            registration_status="Ativo",
            registration_expiration_date=None,
            product_name_normalized="amoxil",
            active_ingredient_normalized="amoxicilina",
            registration_holder_normalized="22222222000122 - gsk ltda",
            regulatory_category_normalized="novo",
            is_registration_valid=True,
        )
    )
    session.commit()

    mem = OperationalMemoryService(session)
    prod, obs, _ = mem.record_observation(
        description="AMOXICILINA 500 MG CAPSULA",
        brand="GSK",
        domain="DRUG",
        conference_id="c-amox-1",
        conference_item_id="i-amox-1",
        item_number="1",
    )
    mem.register_association(
        product_id=prod.id,
        registration_number="101070001",
        origin=AssociationOrigin.CONFERENCE_SELECTION.value,
        conference_id="c-amox-1",
        conference_item_id="i-amox-1",
        source_observation_id=obs.id,
        confirm=True,
        confirmed_by="op",
        evidence="confirmado",
    )

    session.add(
        ConferenceEntity(
            id="c-amox-q",
            name="Consulta Amox",
            source_filename="a.xlsx",
            source_system="generic_excel",
            conference_domain="MEDICATIONS",
            status="IN_REVIEW",
            total_items=1,
            quoted_items=1,
            incomplete_items=0,
            search_total=0,
            search_processed=0,
            search_running=False,
        )
    )
    session.add(
        ConferenceItemEntity(
            id="item-amox-q",
            conference_id="c-amox-q",
            row_order=1,
            item_number="1",
            description="AMOXILINA 500 MG CAPSULA",
            offered_brand="GSK",
            is_quoted=True,
            selected_for_search=True,
            item_domain="MEDICATION",
            search_status="CANDIDATES_AVAILABLE",
            review_status="AWAITING_REVIEW",
            decision_type="PENDING",
        )
    )
    session.commit()

    refs = mem.get_references_for_conference_item("c-amox-q", "item-amox-q")
    assert refs["recommended_references"] == []
    assert len(refs["unreviewed_references"]) == 1
    assert refs["unreviewed_references"][0]["can_direct_reuse"] is False
    assert (
        refs["unreviewed_references"][0]["retrieval_strategy"]
        == "PHARMA_ORTHOGRAPHIC_HYPOTHESIS"
    )
