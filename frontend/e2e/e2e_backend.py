import os
import shutil
import sys
from pathlib import Path

from openpyxl import Workbook

REPO_ROOT = Path(__file__).resolve().parents[2]
TMP_DIR = Path(__file__).resolve().parent / ".tmp"
E2E_DB_PATH = TMP_DIR / "e2e_test.db"


def _prepare_env_and_app():
    if TMP_DIR.exists():
        shutil.rmtree(TMP_DIR, ignore_errors=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    os.environ["DATABASE_URL"] = f"sqlite:///{E2E_DB_PATH.as_posix()}"
    os.environ["CORS_ALLOWED_ORIGINS"] = "http://127.0.0.1:5174,http://localhost:5174"

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    import uvicorn
    from sqlalchemy.orm import Session

    from src.core.models.commercial_knowledge import (
        AliasKind,
        IdentityStatus,
        KnowledgeSource,
        RelationshipType,
        VerificationStatus,
    )
    from src.infra.db.entities.conference_entity import (
        ConferenceEntity,
        ConferenceItemEntity,
    )
    from src.infra.db.entities.drug_entity import DrugEntity
    from src.infra.db.entities.medical_device_entity import (
        IngestionMetadataEntity,
        MedicalDeviceEntity,
    )
    from src.infra.db.settings.connection import get_engine
    from src.infra.db.settings.create_tables import create_tables
    from src.main import app
    from src.repositories.commercial_knowledge_repository import (
        CommercialKnowledgeRepository,
    )
    from src.services.commercial_official_sync_service import (
        CommercialOfficialSyncService,
    )

    return (
        uvicorn,
        Session,
        AliasKind,
        IdentityStatus,
        KnowledgeSource,
        RelationshipType,
        VerificationStatus,
        DrugEntity,
        IngestionMetadataEntity,
        MedicalDeviceEntity,
        ConferenceEntity,
        ConferenceItemEntity,
        get_engine,
        create_tables,
        app,
        CommercialKnowledgeRepository,
        CommercialOfficialSyncService,
    )


def _make_cnpj(base12: str) -> str:
    digits = "".join(ch for ch in base12 if ch.isdigit()).zfill(12)[:12]

    def calc(val: str, weights: tuple[int, ...]) -> int:
        rem = sum(int(d) * w for d, w in zip(val, weights)) % 11
        return 0 if rem < 2 else 11 - rem

    d1 = calc(digits, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    d2 = calc(digits + str(d1), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return f"{digits}{d1}{d2}"


def _seed_database(
    Session,
    AliasKind,
    IdentityStatus,
    KnowledgeSource,
    RelationshipType,
    VerificationStatus,
    DrugEntity,
    IngestionMetadataEntity,
    MedicalDeviceEntity,
    ConferenceEntity,
    ConferenceItemEntity,
    get_engine,
    create_tables,
    CommercialKnowledgeRepository,
    CommercialOfficialSyncService,
) -> None:
    create_tables()
    engine = get_engine()
    from src.core.models.operational_memory import AssociationOrigin
    from src.infra.db.entities.operational_memory_entity import (
        ensure_operational_memory_tables,
    )
    from src.services.operational_memory_service import OperationalMemoryService

    ensure_operational_memory_tables(engine)
    with Session(engine) as db:
        devices = [
            MedicalDeviceEntity(
                registration_number="80000000001",
                process_number="25351000001202601",
                technical_name="Seringas Hipodermicas",
                technical_name_normalized="seringas hipodermicas",
                risk_class="II",
                commercial_name="SERINGA DESCARTAVEL 10ML DESCARPACK",
                commercial_name_normalized="seringa descartavel 10ml descarpack",
                holder_cnpj="01057428000133",
                holder_name="DESCARPACK ARTIGOS HOSPITALARES LTDA",
                holder_name_normalized="descarpack artigos hospitalares ltda",
                manufacturer_name="DESCARPACK INDUSTRIA E COMERCIO",
                manufacturer_name_normalized="descarpack industria e comercio",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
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
            MedicalDeviceEntity(
                registration_number="80698130001",
                process_number="25351692440201196",
                technical_name="Ataduras",
                technical_name_normalized="ataduras",
                risk_class="I",
                commercial_name="ERIMAX",
                commercial_name_normalized="erimax",
                holder_cnpj="08365410000120",
                holder_name="ERIMAX INDUSTRIA TEXTIL LTDA",
                holder_name_normalized="erimax industria textil ltda",
                manufacturer_name="ERIMAX INDUSTRIA TEXTIL LTDA",
                manufacturer_name_normalized="erimax industria textil ltda",
                manufacturer_country="BRASIL",
                publication_date=None,
                validity_raw="VIGENTE",
                validity_date=None,
                is_indeterminate_validity=True,
                source_updated_at="11/30/2026 19:00:00",
            ),
        ]

        for idx in range(1, 26):
            reg = f"900000000{idx:02d}"
            devices.append(
                MedicalDeviceEntity(
                    registration_number=reg,
                    process_number=f"253510000{idx:02d}202699",
                    technical_name="Cateteres Intravenosos Perifericos",
                    technical_name_normalized="cateteres intravenosos perifericos",
                    risk_class="II",
                    commercial_name=f"CATETER PERIFERICO MEDPLUS MODELO {idx:02d}",
                    commercial_name_normalized=f"cateter periferico medplus modelo {idx:02d}",
                    holder_cnpj="22333444000155",
                    holder_name="MEDPLUS HOSPITALAR LTDA",
                    holder_name_normalized="medplus hospitalar ltda",
                    manufacturer_name="MEDPLUS FABRICANTE",
                    manufacturer_name_normalized="medplus fabricante",
                    manufacturer_country="ALEMANHA",
                    publication_date=None,
                    validity_raw="VIGENTE",
                    validity_date=None,
                    is_indeterminate_validity=True,
                    source_updated_at="11/30/2026 19:00:00",
                )
            )

        db.add_all(devices)
        db.add(
            IngestionMetadataEntity(
                dataset_key="medical_devices",
                source_url="https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
                source_updated_at="11/30/2026 19:00:00",
                row_count=len(devices),
                distinct_registrations=len(devices),
            )
        )
        db.add_all(
            [
                DrugEntity(
                    registration_number="104070015",
                    product_name="DIPIRONA SODICA",
                    product_name_normalized="dipirona sodica",
                    active_ingredient="",
                    active_ingredient_normalized=None,
                    regulatory_category="Similar",
                    regulatory_category_normalized="similar",
                    registration_holder="INSTITUTO EXEMPLO",
                    registration_holder_normalized="instituto exemplo",
                    registration_status="ATIVO",
                    registration_expiration_date=None,
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="126750312",
                    product_name="PARACETAMOL COMPRIMIDO",
                    product_name_normalized="paracetamol comprimido",
                    active_ingredient="paracetamol",
                    active_ingredient_normalized="paracetamol",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="NOVA QUIMICA",
                    registration_holder_normalized="nova quimica",
                    registration_status="ATIVO",
                    registration_expiration_date=None,
                    is_registration_valid=True,
                ),
            ]
        )
        db.commit()

        cmed_e2e_csv = TMP_DIR / "cmed_e2e.csv"
        cmed_e2e_csv.write_text(
            "\n".join(
                [
                    "SUBSTÂNCIA;CNPJ;LABORATÓRIO;CÓDIGO GGREM;REGISTRO;EAN 1;EAN 2;EAN 3;PRODUTO;APRESENTAÇÃO;CLASSE TERAPÊUTICA;TIPO DE PRODUTO (STATUS DO PRODUTO);REGIME DE PREÇO;PF Sem Impostos;COMERCIALIZAÇÃO 2024",
                    "PARACETAMOL;44333222000111;NOVA QUIMICA;333333333333331;1267503120015;7890000000099;;;PARACETAMOL COMPRIMIDO;500 MG COM CT BL AL PLAS OPC X 20;N02BE01;Genérico;Regulado;10,00;Sim",
                ]
            ),
            encoding="utf-8-sig",
        )
        from src.services.drug_presentation_ingestion_service import (
            DrugPresentationIngestionService,
        )
        from src.services.pharmaceutical_interpreter_service import (
            PharmaceuticalInterpreterService,
        )
        from src.services.pharmaceutical_vocabulary_service import (
            PharmaceuticalVocabularyService,
        )

        vocab_e2e = PharmaceuticalVocabularyService.from_session(db)
        DrugPresentationIngestionService(
            db, PharmaceuticalInterpreterService(vocab_e2e)
        ).ingest_cmed_csv(
            cmed_e2e_csv,
            source_version="CMED_E2E_01",
            ensure_tables=True,
        )

        CommercialOfficialSyncService(db).sync_from_official_bases()

        repo = CommercialKnowledgeRepository(db)
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        jp1 = repo.create_identity(
            cnpj=_make_cnpj("111111110001"),
            reference_name="JP INDUSTRIA FARMACEUTICA S.A.",
            country="BRASIL",
            source=KnowledgeSource.LEGACY_DICTIONARY.value,
            status=IdentityStatus.UNVERIFIED.value,
            verification_status=VerificationStatus.UNVERIFIED.value,
            now=now,
        )
        jp2 = repo.create_identity(
            cnpj=_make_cnpj("222222220001"),
            reference_name="JP DISTRIBUIDORA HOSPITALAR LTDA",
            country="BRASIL",
            source=KnowledgeSource.OPERATOR_CURATION.value,
            status=IdentityStatus.ACTIVE.value,
            verification_status=VerificationStatus.MANUAL_VERIFIED.value,
            now=now,
        )
        repo.ensure_alias(
            identity_id=jp1.id,
            alias="JP",
            alias_kind=AliasKind.ABBREVIATION.value,
            source=KnowledgeSource.LEGACY_DICTIONARY.value,
            verification_status=VerificationStatus.UNVERIFIED.value,
            source_reference="Dicionario legado de cotacao",
        )
        repo.ensure_alias(
            identity_id=jp2.id,
            alias="JP",
            alias_kind=AliasKind.ABBREVIATION.value,
            source=KnowledgeSource.OPERATOR_CURATION.value,
            verification_status=VerificationStatus.MANUAL_VERIFIED.value,
            source_reference="Proposta comercial",
        )
        repo.ensure_relationship(
            source_identity_id=jp1.id,
            target_identity_id=None,
            unresolved_target_name="JP DISTRIBUIDORA HOSPITALAR LTDA",
            relationship_type=RelationshipType.LEGACY_UNTYPED.value,
            source=KnowledgeSource.LEGACY_DICTIONARY.value,
            evidence="Vinculo legado pendente de resolucao",
            verification_status=VerificationStatus.UNVERIFIED.value,
        )
        db.add(
            ConferenceEntity(
                id="conf-e2e-4c",
                name="Conferência Isolada 4C E2E",
                source_filename="e2e_4c.xlsx",
                source_system="digitagrp",
                status="IN_REVIEW",
                total_items=2,
                quoted_items=2,
                incomplete_items=0,
                search_total=2,
                search_processed=2,
                search_running=False,
            )
        )
        db.add_all(
            [
                ConferenceItemEntity(
                    id="item-e2e-4c-1",
                    conference_id="conf-e2e-4c",
                    row_order=1,
                    item_number="1",
                    description="Seringa descartável 10ml sem agulha",
                    offered_brand="Descarpack",
                    is_quoted=True,
                    has_incomplete_data=False,
                    selected_for_search=True,
                    search_status="CANDIDATES_AVAILABLE",
                    candidate_count=1,
                    review_status="DECISION_RECORDED",
                    decision_type="NUMBER_PROVIDED",
                    decision_source="CANDIDATE_SELECTION",
                    selected_registration_number="80000000001",
                ),
                ConferenceItemEntity(
                    id="item-e2e-4c-2",
                    conference_id="conf-e2e-4c",
                    row_order=2,
                    item_number="2",
                    description="Atadura de crepe",
                    offered_brand="NATHY",
                    original_offered_brand="NATHY",
                    brand_divergence_status="UNRESOLVED",
                    is_quoted=True,
                    has_incomplete_data=False,
                    selected_for_search=True,
                    search_status="CANDIDATES_AVAILABLE",
                    candidate_count=1,
                    review_status="AWAITING_REVIEW",
                    decision_type="PENDING",
                ),
            ]
        )
        db.commit()

        mem_svc = OperationalMemoryService(db)
        prod_e2e, obs_e2e, _ = mem_svc.record_observation(
            description="Atadura de crepe 15cm x 1,8m",
            brand="ERIMAX",
            conference_id="conf-hist-e2e",
            conference_item_id="item-hist-e2e-1",
            item_number="15",
            conference_name="Conferência Histórica E2E",
        )
        mem_svc.register_association(
            product_id=prod_e2e.id,
            registration_number="80698130001",
            origin=AssociationOrigin.CONFERENCE_SELECTION.value,
            conference_id="conf-hist-e2e",
            conference_item_id="item-hist-e2e-1",
            source_observation_id=obs_e2e.id,
            confirm=True,
            confirmed_by="auditor_e2e",
            evidence="Referência histórica E2E",
        )

        db.add(
            ConferenceEntity(
                id="conf-e2e-5b",
                name="Conferência Assistida 5B E2E",
                source_filename="e2e_5b.xlsx",
                source_system="digitagrp",
                status="IN_REVIEW",
                total_items=2,
                quoted_items=2,
                incomplete_items=0,
                search_total=2,
                search_processed=2,
                search_running=False,
            )
        )
        db.add_all(
            [
                ConferenceItemEntity(
                    id="item-e2e-5b-1",
                    conference_id="conf-e2e-5b",
                    row_order=1,
                    item_number="1",
                    description="Atadura de crepe 15cm x 1,8m",
                    offered_brand="ERIMAX",
                    is_quoted=True,
                    has_incomplete_data=False,
                    selected_for_search=True,
                    search_status="NOT_FOUND",
                    candidate_count=0,
                    review_status="AWAITING_REVIEW",
                    decision_type="PENDING",
                ),
                ConferenceItemEntity(
                    id="item-e2e-5b-2",
                    conference_id="conf-e2e-5b",
                    row_order=2,
                    item_number="2",
                    description="Seringa descartável 10ml sem agulha",
                    offered_brand="Descarpack",
                    is_quoted=True,
                    has_incomplete_data=False,
                    selected_for_search=True,
                    search_status="CANDIDATES_AVAILABLE",
                    candidate_count=1,
                    review_status="AWAITING_REVIEW",
                    decision_type="PENDING",
                ),
            ]
        )
        db.commit()


def _create_fixture_workbooks() -> None:
    headers = [
        "Item",
        "Descrição do Objeto",
        "Unidade",
        "Quantidade",
        "Marca (cp1252, máx 50)",
        "Valor Unitário (R$ - 2 decimais)",
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Proposta_DigitaGRP"
    ws.append(headers)
    long_desc = (
        "Cateter periférico estéril de uso único calibre 20G com dispositivo de segurança "
        "retrátil para punção venosa periférica em terapia intravenosa contínua — "
        + "especificação complementar detalhada para validação de rolagem natural em tela. "
        * 3
    )
    rows = [
        [1, "Seringa descartável 10ml sem agulha", "UN", "100", "Descarpack", "1.50"],
        [
            2,
            "Fita microporosa hipoalergênica 25mm x 10m",
            "RL",
            "50",
            "Nexcare",
            "8.20",
        ],
        [3, long_desc, "UN", "200", "MedPlus", "4.75"],
        [
            4,
            "Termômetro clínico digital infravermelho",
            "UN",
            "10",
            "MarcaLocal",
            "95.00",
        ],
        [5, "Compressa de gaze estéril", "PCT", "300", "", "12.00"],
        [6, "Item reserva sem cotação comercial", "UN", "5", "", ""],
    ]
    for r in rows:
        ws.append(r)
    wb.save(TMP_DIR / "proposta_e2e.xlsx")

    wb_many = Workbook()
    ws_many = wb_many.active
    ws_many.title = "Proposta_SICP"
    ws_many.append(headers)
    for idx in range(1, 221):
        ws_many.append(
            [
                idx,
                (
                    f"Seringa descartável item {idx:03d}"
                    if idx <= 5
                    else f"Insumo hospitalar lote {idx:03d}"
                ),
                "UN",
                "10",
                "Descarpack" if idx % 2 == 0 else "",
                "2.00" if idx <= 210 else "",
            ]
        )
    wb_many.save(TMP_DIR / "proposta_220_itens.xlsx")

    # Discontinuous numbering proposal (items 1, 2, 5, 10, 54) + external results workbook
    wb_disc = Workbook()
    ws_disc = wb_disc.active
    ws_disc.title = "Proposta_DigitaGRP"
    ws_disc.append(headers)
    disc_rows = [
        [1, "Seringa descartável 10ml sem agulha", "UN", "10", "Descarpack", "1.50"],
        [2, "Fita microporosa hipoalergênica", "RL", "5", "Nexcare", "4.00"],
        [5, "Atadura de crepe", "PC", "10", "NATHY", "2.00"],
        [10, "Cateter periférico 20G", "UN", "20", "MedPlus", "3.00"],
        [54, "Pinça anatômica estéril", "UN", "5", "Kolplast", "15.00"],
    ]
    for r in disc_rows:
        ws_disc.append(r)
    wb_disc.save(TMP_DIR / "proposta_descontinua_e2e.xlsx")

    wb_ext = Workbook()
    ws_ext = wb_ext.active
    ws_ext.title = "Proposta_DigitaGRP"
    ws_ext.append(
        [
            "Item",
            "Descrição do Objeto",
            "Unidade",
            "Quantidade",
            "Marca",
            "Registro Anvisa",
        ]
    )
    ext_rows = [
        [
            1,
            "Seringa descartável 10ml sem agulha",
            "UN",
            "10",
            "Descarpack",
            "\xa080000000001",
        ],
        [2, "Fita microporosa hipoalergênica", "RL", "5", "Nexcare", "ISENTO"],
        [5, "Atadura de crepe", "PC", "10", "ERIMAX", "80698130001"],
        [10, "Cateter periférico 20G", "UN", "20", "MedPlus", "90000000001"],
        [53, "Item ausente da conferência", "UN", "1", "", "80000000001"],
        [54, "Pinça anatômica estéril", "UN", "5", "Kolplast", "10237610014"],
    ]
    for r_idx, r in enumerate(ext_rows, start=2):
        ws_ext.append(r)
        ws_ext.cell(row=r_idx, column=6).data_type = "s"
    wb_ext.save(TMP_DIR / "resultados_externos_e2e.xlsx")

    wb_mixed = Workbook()
    ws_mixed = wb_mixed.active
    ws_mixed.title = "Proposta_DigitaGRP"
    ws_mixed.append(headers)
    mixed_rows = [
        [1, "PARACETAMOL 500 MG COMPRIMIDO", "CP", "100", "NOVA QUIMICA", "0.50"],
        [2, "PINCA ANATOMICA KOLPLAST ESTERIL", "UN", "10", "KOLPLAST", "12.00"],
        [3, "KIT OPERACIONAL ADMINISTRATIVO DIVERSO", "UN", "5", "GEN", "3.00"],
    ]
    for r in mixed_rows:
        ws_mixed.append(r)
    wb_mixed.save(TMP_DIR / "proposta_mista_e2e.xlsx")

    wb_gen = Workbook()
    ws_capa = wb_gen.active
    ws_capa.title = "Capa"
    ws_capa.append(["Pregão Genérico E2E"])
    ws_gen = wb_gen.create_sheet("Itens_Cotacao")
    ws_gen.append(["PREFEITURA E2E - TERMO DE REFERÊNCIA"])
    ws_gen.merge_cells("A1:B1")
    ws_gen.append([])
    ws_gen.append([])
    ws_gen.append(["Especificação Técnica", "Qtd."])
    ws_gen.append(["LOTE 01 - DISPOSITIVOS", ""])
    ws_gen.append(["PINCA ANATOMICA KOLPLAST ESTERIL", "15"])
    ws_gen.append(["SERINGA DESCARTAVEL 10ML DESCARPACK", "100"])
    wb_gen.save(TMP_DIR / "proposta_generica_e2e.xlsx")


def main() -> None:
    (
        uvicorn,
        Session,
        AliasKind,
        IdentityStatus,
        KnowledgeSource,
        RelationshipType,
        VerificationStatus,
        DrugEntity,
        IngestionMetadataEntity,
        MedicalDeviceEntity,
        ConferenceEntity,
        ConferenceItemEntity,
        get_engine,
        create_tables,
        app,
        CommercialKnowledgeRepository,
        CommercialOfficialSyncService,
    ) = _prepare_env_and_app()
    _seed_database(
        Session,
        AliasKind,
        IdentityStatus,
        KnowledgeSource,
        RelationshipType,
        VerificationStatus,
        DrugEntity,
        IngestionMetadataEntity,
        MedicalDeviceEntity,
        ConferenceEntity,
        ConferenceItemEntity,
        get_engine,
        create_tables,
        CommercialKnowledgeRepository,
        CommercialOfficialSyncService,
    )
    _create_fixture_workbooks()
    uvicorn.run(app, host="127.0.0.1", port=5011, log_level="warning")


if __name__ == "__main__":
    main()
