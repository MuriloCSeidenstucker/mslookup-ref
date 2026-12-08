import json
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.models.commercial_knowledge import (
    AliasKind,
    IdentityStatus,
    KnowledgeSource,
    VerificationStatus,
)
from src.core.models.pharmaceutical import ComparisonAttributeStatus
from src.infra.db.entities.commercial_knowledge_entity import (
    BusinessAliasEntity,
    BusinessIdentityEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import (
    ensure_drug_presentation_tables,
)
from src.infra.db.settings.base import Base
from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.services.drug_presentation_ingestion_service import (
    DrugPresentationIngestionService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_search_service import (
    PharmaceuticalSearchService,
    invalidate_drug_search_index,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)


def _seed_isolated_db(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(bind=engine, checkfirst=True)
    ensure_drug_presentation_tables(engine)

    with Session(engine) as session:
        session.add_all(
            [
                DrugEntity(
                    registration_number="012345678",
                    product_name="AMOXICILINA",
                    product_name_normalized="amoxicilina",
                    active_ingredient="amoxicilina",
                    active_ingredient_normalized="amoxicilina",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="11111111000111 - LABORATORIO ALFA LTDA",
                    registration_holder_normalized="11111111000111 - laboratorio alfa ltda",
                    registration_status="Ativo",
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="102030405",
                    product_name="BETA AMP",
                    product_name_normalized="beta amp",
                    active_ingredient="dipirona",
                    active_ingredient_normalized="dipirona",
                    regulatory_category="Similar",
                    regulatory_category_normalized="similar",
                    registration_holder="22222222000122 - LABORATORIO BETA S/A",
                    registration_holder_normalized="22222222000122 - laboratorio beta s/a",
                    registration_status="Ativo",
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="102030999",
                    product_name="GAMMA COMBO",
                    product_name_normalized="gamma combo",
                    active_ingredient="amoxicilina, clavulanato de potássio",
                    active_ingredient_normalized="amoxicilina, clavulanato de potassio",
                    regulatory_category="Similar",
                    regulatory_category_normalized="similar",
                    registration_holder="33333333000133 - LABORATORIO GAMMA LTDA",
                    registration_holder_normalized="33333333000133 - laboratorio gamma ltda",
                    registration_status="Inativo",
                    is_registration_valid=True,
                ),
                DrugEntity(
                    registration_number="998877665",
                    product_name="SEM APRESENTACAO",
                    product_name_normalized="sem apresentacao",
                    active_ingredient="carvedilol",
                    active_ingredient_normalized="carvedilol",
                    regulatory_category="Genérico",
                    regulatory_category_normalized="generico",
                    registration_holder="11111111000111 - LABORATORIO ALFA LTDA",
                    registration_holder_normalized="11111111000111 - laboratorio alfa ltda",
                    registration_status="Ativo",
                    is_registration_valid=True,
                ),
            ]
        )

        id_alfa = BusinessIdentityEntity(
            id="id-alfa",
            cnpj="11111111000111",
            reference_name="LABORATORIO ALFA LTDA",
            reference_name_normalized="laboratorio alfa ltda",
            source=KnowledgeSource.ANVISA_DRUGS,
            status=IdentityStatus.ACTIVE,
            verification_status=VerificationStatus.OFFICIAL_MATCH,
            is_active=True,
        )
        id_beta = BusinessIdentityEntity(
            id="id-beta-1",
            cnpj="22222222000122",
            reference_name="LABORATORIO BETA S/A",
            reference_name_normalized="laboratorio beta s/a",
            source=KnowledgeSource.ANVISA_DRUGS,
            status=IdentityStatus.ACTIVE,
            verification_status=VerificationStatus.OFFICIAL_MATCH,
            is_active=True,
        )
        id_beta_2 = BusinessIdentityEntity(
            id="id-beta-2",
            cnpj="44444444000144",
            reference_name="LABORATORIO BETA PHARMA LTDA",
            reference_name_normalized="laboratorio beta pharma ltda",
            source=KnowledgeSource.LEGACY_DICTIONARY,
            status=IdentityStatus.UNVERIFIED,
            verification_status=VerificationStatus.UNVERIFIED,
            is_active=True,
        )
        session.add_all([id_alfa, id_beta, id_beta_2])
        session.flush()

        session.add_all(
            [
                BusinessAliasEntity(
                    id="alias-alfa",
                    identity_id=id_alfa.id,
                    alias="ALFA",
                    alias_normalized="alfa",
                    alias_compact="alfa",
                    alias_kind=AliasKind.ABBREVIATION,
                    source=KnowledgeSource.OPERATOR_CURATION,
                    verification_status=VerificationStatus.MANUAL_VERIFIED,
                    is_active=True,
                ),
                BusinessAliasEntity(
                    id="alias-beta-1",
                    identity_id=id_beta.id,
                    alias="BETA",
                    alias_normalized="beta",
                    alias_compact="beta",
                    alias_kind=AliasKind.LEGACY_ABBREVIATION,
                    source=KnowledgeSource.LEGACY_DICTIONARY,
                    verification_status=VerificationStatus.UNVERIFIED,
                    is_active=True,
                ),
                BusinessAliasEntity(
                    id="alias-beta-2",
                    identity_id=id_beta_2.id,
                    alias="BETA",
                    alias_normalized="beta",
                    alias_compact="beta",
                    alias_kind=AliasKind.LEGACY_ABBREVIATION,
                    source=KnowledgeSource.LEGACY_DICTIONARY,
                    verification_status=VerificationStatus.UNVERIFIED,
                    is_active=True,
                ),
            ]
        )
        session.commit()
    return engine


def _write_cmed_sample_csv(csv_path: Path) -> None:
    headers = [
        "SUBSTÂNCIA",
        "CNPJ",
        "LABORATÓRIO",
        "CÓDIGO GGREM",
        "REGISTRO",
        "EAN 1",
        "EAN 2",
        "EAN 3",
        "PRODUTO",
        "APRESENTAÇÃO",
        "CLASSE TERAPÊUTICA",
        "TIPO DE PRODUTO (STATUS DO PRODUTO)",
        "RESTRIÇÃO HOSPITALAR",
        "COMERCIALIZAÇÃO 2025",
    ]
    rows = [
        [
            "AMOXICILINA",
            "11.111.111/0001-11",
            "LABORATORIO ALFA LTDA",
            "001122334455667",
            "0123456780015",
            "0789123456789",
            "-",
            "-",
            "AMOXICILINA",
            "500 MG CAP DURA CT BL AL PLAS X 21",
            "ANTIBIOTICO",
            "Genérico",
            "Não",
            "Sim",
        ],
        [
            "AMOXICILINA",
            "11.111.111/0001-11",
            "LABORATORIO ALFA LTDA",
            "001122334455668",
            "0123456780023",
            "0789123456790",
            "-",
            "-",
            "AMOXICILINA",
            "250 MG/5 ML PO SUS OR CT FR VD AMB X 150 ML",
            "ANTIBIOTICO",
            "Genérico",
            "Não",
            "Sim",
        ],
        [
            "DIPIRONA",
            "22.222.222/0001-22",
            "LABORATORIO BETA S/A",
            "500011122233344",
            "1020304050011",
            "7890000000011",
            "-",
            "-",
            "BETA AMP",
            "500 MG/ML SOL INJ CX 50 AMP VD AMB X 2 ML",
            "ANALGESICO",
            "Similar",
            "Não",
            "Sim",
        ],
        [
            "DIPIRONA",
            "22.222.222/0001-22",
            "LABORATORIO BETA S/A",
            "500011122233345",
            "1020304050029",
            "7890000000028",
            "-",
            "-",
            "BETA AMP",
            "500 MG/ML SOL INJ CX 10 AMP VD AMB X 5 ML",
            "ANALGESICO",
            "Similar",
            "Não",
            "Sim",
        ],
        [
            "SUBSTANCIA SEM REGISTRO",
            "11.111.111/0001-11",
            "LABORATORIO ALFA LTDA",
            "999000111222333",
            "-",
            "-",
            "-",
            "-",
            "SEM REG",
            "100 MG COM CT BL X 10",
            "OUTRO",
            "Novo",
            "Não",
            "Não",
        ],
    ]
    lines = [";".join(headers)] + [";".join(row) for row in rows]
    csv_path.write_text("\n".join(lines), encoding="utf-8-sig")


def test_cmed_ingestion_identifiers_leading_zeros_idempotency_and_rollback(
    tmp_path: Path,
):
    db_path = tmp_path / "isolated.db"
    csv_path = tmp_path / "cmed.csv"
    engine = _seed_isolated_db(db_path)
    _write_cmed_sample_csv(csv_path)

    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        interp = PharmaceuticalInterpreterService(vocab)
        service = DrugPresentationIngestionService(session, interp)
        res1 = service.ingest_cmed_csv(
            csv_path, source_version="test_v1", ensure_tables=False
        )
        assert res1["total_rows_read"] == 5
        assert res1["rows_inserted"] == 5
        assert res1["matched_registrations"] == 4
        assert res1["invalid_or_missing_registrations"] == 1

        res2 = service.ingest_cmed_csv(
            csv_path, source_version="test_v1", ensure_tables=False
        )
        assert res2["rows_inserted"] == 0
        assert res2["rows_updated"] == 0

        repo = DrugPresentationsRepository(session)
        alfa_pres = repo.list_by_registration_numbers(["012345678"])
        assert len(alfa_pres) == 2
        assert all(p.drug_registration_number == "012345678" for p in alfa_pres)
        assert [p.presentation_registration_number for p in alfa_pres] == [
            "0123456780015",
            "0123456780023",
        ]
        assert alfa_pres[0].ggrem_code == "001122334455667"
        assert alfa_pres[0].ean_1 == "0789123456789"

        orphan = repo.get_by_key("CMED_ANVISA_CSV::GGREM::999000111222333")
        assert orphan is not None
        assert orphan.drug_registration_number is None
        assert orphan.presentation_registration_number is None

    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("COL1;COL2\nA;B\n", encoding="utf-8-sig")
    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        service = DrugPresentationIngestionService(
            session, PharmaceuticalInterpreterService(vocab)
        )
        try:
            service.ingest_cmed_csv(bad_csv, ensure_tables=False)
            assert False, "Expected ValueError for invalid CMED schema"
        except ValueError:
            pass
        assert DrugPresentationsRepository(session).count_by_origin() == {
            "CMED_ANVISA_CSV": 5
        }


def test_specialized_drug_search_behaviors_policies_and_invalidation(tmp_path: Path):
    db_path = tmp_path / "search_isolated.db"
    csv_path = tmp_path / "cmed.csv"
    pdf_path = tmp_path / "pdf_db.json"
    engine = _seed_isolated_db(db_path)
    _write_cmed_sample_csv(csv_path)
    pdf_path.write_text(
        json.dumps(
            {
                "998877665": {
                    "expiration_date": "01/01/2030",
                    "presentations": ["25 MG COM CT BL X 30 Ativo"],
                }
            }
        ),
        encoding="utf-8",
    )

    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        ingestion = DrugPresentationIngestionService(
            session, PharmaceuticalInterpreterService(vocab)
        )
        ingestion.ingest_cmed_csv(csv_path, ensure_tables=False)
        ingestion.ingest_legacy_pdf_json(pdf_path, ensure_tables=False)

        engine_search = PharmaceuticalSearchService(session, vocab)

        res_multi = engine_search.search(
            description="AMOXICILINA 500 MG CAPSULA",
            brand_or_lab="ALFA",
        )
        assert res_multi.candidates
        top = res_multi.candidates[0]
        assert top.registration_number == "012345678"
        assert top.classification == "COMPATIBLE_PRESENTATION"
        assert top.commercial_match_status == "OFFICIAL_OR_CURATED_CNPJ"
        assert top.is_regulatory_equivalence is False
        assert top.auto_selected is False
        assert top.requires_human_review is True
        assert len(top.presentations) == 2
        assert "500 MG CAP" in top.matched_presentation.original_description

        res_incompat_form = engine_search.search(
            description="AMOXICILINA 500 MG SOLUCAO INJETAVEL",
            brand_or_lab="ALFA",
        )
        assert (
            res_incompat_form.candidates[0].classification == "INCOMPATIBLE_CANDIDATE"
        )
        assert (
            res_incompat_form.candidates[0]
            .matched_presentation.comparison.attributes["pharmaceutical_form"]
            .status
            == ComparisonAttributeStatus.INCOMPATIBLE
        )

        res_vol = engine_search.search(
            description="DIPIRONA 500 MG/ML SOLUCAO INJETAVEL AMPOLA 2 ML",
            brand_or_lab="BETA",
        )
        dip = next(
            c for c in res_vol.candidates if c.registration_number == "102030405"
        )
        assert dip.commercial_match_status == "AMBIGUOUS_ALIAS_CNPJ"
        assert res_vol.commercial_resolution is not None
        assert res_vol.commercial_resolution.is_ambiguous is True
        assert "2 ML" in dip.matched_presentation.original_description
        other_vol = next(
            p for p in dip.presentations if "5 ML" in p.original_description
        )
        assert (
            other_vol.comparison.attributes["volume_per_container"].status
            == ComparisonAttributeStatus.INCOMPATIBLE
        )

        res_assoc = engine_search.search(
            description="AMOXICILINA + CLAVULANATO DE POTASSIO 500 MG COMPRIMIDO"
        )
        gamma = next(
            c for c in res_assoc.candidates if c.registration_number == "102030999"
        )
        alfa_as_single = next(
            c for c in res_assoc.candidates if c.registration_number == "012345678"
        )
        assert gamma.ingredient_match_status == "EXACT_SET"
        assert alfa_as_single.ingredient_match_status == "PARTIAL_MISSING_ASSOCIATION"

        res_typo = engine_search.search(description="AMOXILINA 500 MG CAPSULA")
        typo_alfa = next(
            c for c in res_typo.candidates if c.registration_number == "012345678"
        )
        assert typo_alfa.ingredient_match_status == "HYPOTHESIS_MATCH"

        res_no_pres = engine_search.search(
            description="CARVEDILOL 25 MG COMPRIMIDO",
            include_historical_presentations=False,
        )
        carv = next(
            c for c in res_no_pres.candidates if c.registration_number == "998877665"
        )
        assert carv.presentations_available is False
        assert carv.classification == "NO_PRESENTATION_DATA"

        res_hist = engine_search.search(
            description="CARVEDILOL 25 MG COMPRIMIDO",
            include_historical_presentations=True,
        )
        carv_hist = next(
            c for c in res_hist.candidates if c.registration_number == "998877665"
        )
        assert carv_hist.presentations_available is True
        assert carv_hist.historical_presentations_only is True

        session.execute(
            text(
                "UPDATE drugs SET active_ingredient = 'carvedilol fosfato', "
                "active_ingredient_normalized = 'carvedilol fosfato' "
                "WHERE registration_number = '998877665'"
            )
        )
        session.commit()
        res_after_update = engine_search.search(
            description="CARVEDILOL 25 MG COMPRIMIDO"
        )
        updated_carv = next(
            c
            for c in res_after_update.candidates
            if c.registration_number == "998877665"
        )
        assert "carvedilol fosfato" in (updated_carv.active_ingredient or "")
        invalidate_drug_search_index(engine)
        res_after_inv = engine_search.search(description="CARVEDILOL 25 MG COMPRIMIDO")
        assert (
            next(
                c
                for c in res_after_inv.candidates
                if c.registration_number == "998877665"
            ).active_ingredient
            == "carvedilol fosfato"
        )


def test_commercial_match_never_overrides_critical_incompatibility_and_devices_preserved(
    tmp_path: Path,
):
    db_path = tmp_path / "safety_isolated.db"
    csv_path = tmp_path / "cmed.csv"
    engine = _seed_isolated_db(db_path)
    _write_cmed_sample_csv(csv_path)

    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        DrugPresentationIngestionService(
            session, PharmaceuticalInterpreterService(vocab)
        ).ingest_cmed_csv(
            csv_path,
            ensure_tables=False,
        )
        engine_search = PharmaceuticalSearchService(session, vocab)

        res_assoc_typo = engine_search.search(
            description="AMOXILINA + CLAVULANATO DE POTASSIO 500 MG COMPRIMIDO"
        )
        gamma = next(
            c for c in res_assoc_typo.candidates if c.registration_number == "102030999"
        )
        assert gamma.ingredient_match_status == "HYPOTHESIS_ASSOCIATION_MATCH"

        res_incompatible_dose = engine_search.search(
            description="AMOXICILINA 875 MG CAPSULA",
            brand_or_lab="ALFA",
        )
        alfa_cand = next(
            c
            for c in res_incompatible_dose.candidates
            if c.registration_number == "012345678"
        )
        assert alfa_cand.commercial_match_status == "OFFICIAL_OR_CURATED_CNPJ"
        assert alfa_cand.classification == "INCOMPATIBLE_CANDIDATE"
        assert any("não compensa incompatibilidade" in ev for ev in alfa_cand.evidences)

    from src.services.conference_search_service import AUTO_SEARCH_ALGORITHM_VERSION

    assert AUTO_SEARCH_ALGORITHM_VERSION == "medical_devices_search_v2"


def test_cmed_presentation_with_needle_accessory_does_not_crash_search(
    tmp_path: Path,
):
    db_path = tmp_path / "needle_isolated.db"
    csv_path = tmp_path / "cmed_needle.csv"
    engine = _seed_isolated_db(db_path)

    headers = [
        "SUBSTÂNCIA",
        "CNPJ",
        "LABORATÓRIO",
        "CÓDIGO GGREM",
        "REGISTRO",
        "EAN 1",
        "EAN 2",
        "EAN 3",
        "PRODUTO",
        "APRESENTAÇÃO",
        "CLASSE TERAPÊUTICA",
        "TIPO DE PRODUTO (STATUS DO PRODUTO)",
        "LISTA DE CONCESSÃO DE CRÉDITO TRIBUTÁRIO (PIS/COFINS)",
        "COMERCIALIZAÇÃO 2025",
    ]
    rows = [
        [
            "AMOXICILINA",
            "11.111.111/0001-11",
            "LABORATORIO ALFA LTDA",
            "001122334455667",
            "0123456780015",
            "0789123456789",
            "-",
            "-",
            "AMOXICILINA",
            "500 MG SUS INJ CT SER PREENC X 1 ML + HASTE + AGULHA",
            "ANTIBIOTICO",
            "Genérico",
            "Não",
            "Sim",
        ],
    ]
    lines = [";".join(headers)] + [";".join(row) for row in rows]
    csv_path.write_text("\n".join(lines), encoding="utf-8-sig")

    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        DrugPresentationIngestionService(
            session, PharmaceuticalInterpreterService(vocab)
        ).ingest_cmed_csv(csv_path, ensure_tables=False)
        engine_search = PharmaceuticalSearchService(session, vocab)
        res = engine_search.search(
            description="AMOXICILINA 500 MG COMPRIMIDO",
            brand_or_lab="ALFA",
            limit=250,
            use_presentations=True,
        )
        assert res.total_candidates_evaluated >= 1
        assert len(res.candidates) >= 1
