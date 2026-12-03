import threading
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.infra.db.entities.medical_device_entity import MedicalDeviceEntity
from src.infra.db.settings.base import Base
from src.infra.db.settings.create_tables import (
    ensure_dataset_generation_tracking,
    ensure_fts_index,
)
from src.repositories.device_brand_index import (
    BrandVocabIndex,
    get_brand_vocab_index,
    invalidate_brand_vocab_cache,
)
from src.tasks.medical_devices_loader import load_medical_devices_csv


def _seed_sqlite_file(
    db_path: Path, *, comm: str, holder: str, count: int = 1
) -> object:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    ensure_fts_index(engine)
    ensure_dataset_generation_tracking(engine)
    with Session(engine) as session:
        for i in range(count):
            session.add(
                MedicalDeviceEntity(
                    registration_number=f"8000000{i:04d}",
                    process_number=f"25351{i:010d}",
                    technical_name="Pincas",
                    technical_name_normalized="pincas",
                    risk_class="I",
                    commercial_name=comm if i == 0 else f"PRODUTO {i}",
                    commercial_name_normalized=(
                        comm.lower() if i == 0 else f"produto {i}"
                    ),
                    holder_cnpj="12345678000199",
                    holder_name=holder,
                    holder_name_normalized=holder.lower(),
                    manufacturer_name=holder,
                    manufacturer_name_normalized=holder.lower(),
                    manufacturer_country="BRASIL",
                    publication_date=None,
                    validity_raw="VIGENTE",
                    validity_date=None,
                    is_indeterminate_validity=True,
                    source_updated_at="12/01/2026 19:00:00",
                )
            )
        session.commit()
    return engine


def test_brand_index_invalidates_on_inplace_update_same_count_and_ids(tmp_path):
    engine = _seed_sqlite_file(
        tmp_path / "inplace.db",
        comm="LUVA ALPHA",
        holder="ALPHA LTDA",
        count=3,
    )
    with Session(engine) as session:
        idx1 = get_brand_vocab_index(session)
        assert "80000000000" in idx1.resolve_brand("ALPHA")[0]

        session.execute(
            text(
                "UPDATE medical_devices SET commercial_name='LUVA BETA', "
                "commercial_name_normalized='luva beta', "
                "holder_name='BETA LTDA', holder_name_normalized='beta ltda', "
                "manufacturer_name_normalized='beta ltda' "
                "WHERE registration_number='80000000000'"
            )
        )
        session.commit()

        idx2 = get_brand_vocab_index(session)
        assert idx2 is not idx1
        assert "80000000000" not in idx2.resolve_brand("ALPHA")[0]
        assert "80000000000" in idx2.resolve_brand("BETA")[0]
    engine.dispose()


def test_brand_index_invalidates_on_anvisa_reingestion_same_count(tmp_path):
    engine = _seed_sqlite_file(
        tmp_path / "reingest.db",
        comm="PRODUTO INICIAL",
        holder="MARCA ANTIGA LTDA",
        count=1,
    )
    csv_path = tmp_path / "anvisa_new.csv"
    csv_path.write_text(
        "NUMERO_REGISTRO_CADASTRO;NUMERO_PROCESSO;NOME_TECNICO;CLASSE_RISCO;"
        "NOME_COMERCIAL;CNPJ_DETENTOR_REGISTRO_CADASTRO;DETENTOR_REGISTRO_CADASTRO;"
        "NOME_FABRICANTE;NOME_PAIS_FABRIC;DT_PUB_REGISTRO_CADASTRO;"
        "VALIDADE_REGISTRO_CADASTRO;DT_ATUALIZACAO_DADO\n"
        "80000000000;253510000000000;Pincas;I;PRODUTO NOVO;12345678000199;"
        "MARCA NOVA LTDA;MARCA NOVA LTDA;BRASIL;01/01/2026;VIGENTE;03/12/2026 19:00:00\n",
        encoding="latin-1",
    )

    with Session(engine) as session:
        idx_before = get_brand_vocab_index(session)
        assert "80000000000" in idx_before.resolve_brand("ANTIGA")[0]

    with Session(engine) as ingest_session:
        load_medical_devices_csv(csv_path, session=ingest_session)

    with Session(engine) as session:
        idx_after = get_brand_vocab_index(session)
        assert idx_after is not idx_before
        assert "80000000000" not in idx_after.resolve_brand("ANTIGA")[0]
        assert "80000000000" in idx_after.resolve_brand("NOVA")[0]
    engine.dispose()


def test_distinct_databases_same_counts_and_ids_do_not_share_cache(tmp_path):
    e1 = _seed_sqlite_file(
        tmp_path / "db_one.db",
        comm="SERINGA DELTA",
        holder="DELTA INDUSTRIA LTDA",
        count=2,
    )
    e2 = _seed_sqlite_file(
        tmp_path / "db_two.db",
        comm="SERINGA OMEGA",
        holder="OMEGA INDUSTRIA LTDA",
        count=2,
    )
    with Session(e1) as s1, Session(e2) as s2:
        idx1 = get_brand_vocab_index(s1)
        idx2 = get_brand_vocab_index(s2)
        assert idx1 is not idx2
        assert "80000000000" in idx1.resolve_brand("DELTA")[0]
        assert "80000000000" not in idx1.resolve_brand("OMEGA")[0]
        assert "80000000000" in idx2.resolve_brand("OMEGA")[0]
        assert "80000000000" not in idx2.resolve_brand("DELTA")[0]
    e1.dispose()
    e2.dispose()


def test_concurrent_cold_initialization_builds_index_once(tmp_path):
    engine = _seed_sqlite_file(
        tmp_path / "concurrent.db",
        comm="EQUIPO CONCORRENTE",
        holder="CONCORRENTE LTDA",
        count=5,
    )
    invalidate_brand_vocab_cache(engine)

    init_calls = 0
    original_init = BrandVocabIndex.__init__

    def counted_init(self, rows):
        nonlocal init_calls
        init_calls += 1
        original_init(self, rows)

    results: list[BrandVocabIndex] = []
    barrier = threading.Barrier(4)

    def worker():
        barrier.wait()
        with Session(engine) as s:
            results.append(get_brand_vocab_index(s))

    with patch.object(BrandVocabIndex, "__init__", counted_init):
        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    assert init_calls == 1
    assert len(results) == 4
    assert all(r is results[0] for r in results)
    engine.dispose()
