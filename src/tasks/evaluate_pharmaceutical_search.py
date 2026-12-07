import json
import sqlite3
import time
import tracemalloc
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.drug_presentation_entity import (
    DrugPresentationEntity,
    ensure_drug_presentation_tables,
)
from src.services.drug_presentation_ingestion_service import (
    DrugPresentationIngestionService,
)
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_search_service import (
    PharmaceuticalSearchService,
    compute_retrieval_metrics,
    invalidate_drug_search_index,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OPERATIONAL_DB_PATH = PROJECT_ROOT / "mslookup.db"
CMED_CSV_PATH = PROJECT_ROOT / "raw_data" / "fase6b_fontes" / "TA_PRECO_MEDICAMENTO.csv"
LEGACY_PDF_JSON_PATH = Path("D:/projects/mslookup_legacy_knowledge/sources/pdf_db.json")
LEGACY_DESC30_PATH = Path(
    "D:/projects/mslookup_legacy_knowledge/samples/descriptions_sample_30.json"
)
ISOLATED_DIR = PROJECT_ROOT / "raw_data" / "fase6b_experimentos"
ISOLATED_DB_PATH = ISOLATED_DIR / "mslookup_fase6b_experimento.db"
REPORT_PATH = ISOLATED_DIR / "pharmaceutical_search_experiments_report.json"

BENCHMARK_QUERIES: tuple[dict[str, object], ...] = (
    {
        "id": "DEV-01",
        "split": "dev",
        "description": "CARVEDILOL 12,5 MG COMPRIMIDO",
        "brand": "biolab",
        "substr_norm": "carvedilol",
        "pres_must": ("12,5", "com"),
        "holder_kw": "biolab",
    },
    {
        "id": "DEV-02",
        "split": "dev",
        "description": "LEVOTIROXINA SODICA 25 MCG COMPRIMIDO",
        "brand": "merck",
        "substr_norm": "levotiroxina sodica",
        "pres_must": ("25 mcg", "com"),
        "holder_kw": "merck",
    },
    {
        "id": "DEV-03",
        "split": "dev",
        "description": "ALBENDAZOL 40 MG/ML SUSPENSAO ORAL FRASCO 10 ML",
        "brand": "geolab",
        "substr_norm": "albendazol",
        "pres_must": ("40 mg/ml", "sus or", "10 ml"),
        "holder_kw": "geolab",
    },
    {
        "id": "DEV-04",
        "split": "dev",
        "description": "DIPIRONA 500 MG/ML SOLUCAO INJETAVEL AMPOLA 2 ML",
        "brand": "santisa",
        "substr_norm": "dipirona",
        "pres_must": ("500 mg/ml", "sol inj", "2 ml"),
        "holder_kw": "santisa",
    },
    {
        "id": "DEV-05",
        "split": "dev",
        "description": "AMOXICILINA 250MG/5ML SUSPENSAO ORAL 150ML",
        "brand": "eurofarma",
        "substr_norm": "amoxicilina",
        "pres_must": ("50 mg/ml", "sus or", "150 ml"),
        "holder_kw": "eurofarma",
    },
    {
        "id": "DEV-06",
        "split": "dev",
        "description": "HALOPERIDOL 2MG/ML SOLUCAO ORAL",
        "brand": "cristalia",
        "substr_norm": "haloperidol",
        "pres_must": ("2 mg/ml", "sol or"),
        "holder_kw": "cristalia",
    },
    {
        "id": "DEV-07",
        "split": "dev",
        "description": "CEFALEXINA 500 MG COMPRIMIDO",
        "brand": "teuto",
        "substr_norm": "cefalexina",
        "pres_must": ("500 mg", "com"),
        "holder_kw": "teuto",
    },
    {
        "id": "DEV-08",
        "split": "dev",
        "description": "PROPOFOL 10 MG/ML EMULSAO INJETAVEL FRASCO 20 ML",
        "brand": "cristalia",
        "substr_norm": "propofol",
        "pres_must": ("10 mg/ml", "emu inj", "20 ml"),
        "holder_kw": "cristalia",
    },
    {
        "id": "DEV-09",
        "split": "dev",
        "description": "DIPROPIONATO DE BECLOMETASONA 250 MCG/DOSE AEROSSOL ORAL",
        "brand": "chiesi",
        "substr_norm": "dipropionato de beclometasona",
        "pres_must": ("250 mcg", "aer"),
        "holder_kw": "chiesi",
    },
    {
        "id": "DEV-10",
        "split": "dev",
        "description": "ACETATO DE DEXAMETASONA 1 MG/G CREME DERMATOLOGICO 10 G",
        "brand": "ems",
        "substr_norm": "acetato de dexametasona",
        "pres_must": ("1 mg/g", "crem", "10 g"),
        "holder_kw": "ems",
    },
    {
        "id": "EVAL-01",
        "split": "eval",
        "description": "CARVEDILOL 3,125 MG COMPRIMIDO",
        "brand": "ems",
        "substr_norm": "carvedilol",
        "pres_must": ("3,125", "com"),
        "holder_kw": "ems",
    },
    {
        "id": "EVAL-02",
        "split": "eval",
        "description": "LEVOTIROXINA SODICA 100 MCG COMPRIMIDO",
        "brand": "merck",
        "substr_norm": "levotiroxina sodica",
        "pres_must": ("100 mcg", "com"),
        "holder_kw": "merck",
    },
    {
        "id": "EVAL-03",
        "split": "eval",
        "description": "DIPIRONA 500 MG COMPRIMIDO",
        "brand": "medley",
        "substr_norm": "dipirona",
        "pres_must": ("500 mg", "com"),
        "holder_kw": "medley",
    },
    {
        "id": "EVAL-04",
        "split": "eval",
        "description": "AMOXICILINA 500 MG CAPSULA",
        "brand": "teuto",
        "substr_norm": "amoxicilina",
        "pres_must": ("500 mg", "cap"),
        "holder_kw": "teuto",
    },
    {
        "id": "EVAL-05",
        "split": "eval",
        "description": "HIDROCLOROTIAZIDA 25 MG COMPRIMIDO",
        "brand": "ems",
        "substr_norm": "hidroclorotiazida",
        "pres_must": ("25 mg", "com"),
        "holder_kw": "ems",
    },
    {
        "id": "EVAL-06",
        "split": "eval",
        "description": "LOSARTANA POTASSICA 50 MG COMPRIMIDO",
        "brand": "ache",
        "substr_norm": "losartana potassica",
        "pres_must": ("50 mg", "com"),
        "holder_kw": "ache",
    },
    {
        "id": "EVAL-07",
        "split": "eval",
        "description": "METFORMINA 850 MG COMPRIMIDO",
        "brand": "prati",
        "substr_norm": "cloridrato de metformina",
        "pres_must": ("850 mg", "com"),
        "holder_kw": "prati",
    },
    {
        "id": "EVAL-08",
        "split": "eval",
        "description": "OMEPRAZOL 20 MG CAPSULA",
        "brand": "teuto",
        "substr_norm": "omeprazol",
        "pres_must": ("20 mg", "cap"),
        "holder_kw": "teuto",
    },
    {
        "id": "EVAL-09",
        "split": "eval",
        "description": "PARACETAMOL 750 MG COMPRIMIDO",
        "brand": "medley",
        "substr_norm": "paracetamol",
        "pres_must": ("750 mg", "com"),
        "holder_kw": "medley",
    },
    {
        "id": "EVAL-10",
        "split": "eval",
        "description": "SINVASTATINA 20 MG COMPRIMIDO",
        "brand": "ems",
        "substr_norm": "sinvastatina",
        "pres_must": ("20 mg", "com"),
        "holder_kw": "ems",
    },
)


def prepare_isolated_experiment_db() -> dict[str, object]:
    ISOLATED_DIR.mkdir(parents=True, exist_ok=True)
    if ISOLATED_DB_PATH.exists():
        ISOLATED_DB_PATH.unlink()

    src_conn = sqlite3.connect(
        f"file:{OPERATIONAL_DB_PATH.as_posix()}?mode=ro", uri=True
    )
    dst_conn = sqlite3.connect(ISOLATED_DB_PATH.as_posix())
    try:
        src_conn.backup(dst_conn)
        integrity = dst_conn.execute("PRAGMA integrity_check").fetchall()
    finally:
        src_conn.close()
        dst_conn.close()

    engine = create_engine(f"sqlite:///{ISOLATED_DB_PATH.as_posix()}")
    ensure_drug_presentation_tables(engine)

    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
        interpreter = PharmaceuticalInterpreterService(vocab)
        ingestion = DrugPresentationIngestionService(session, interpreter)

        t0 = time.perf_counter()
        cmed_run1 = ingestion.ingest_cmed_csv(
            CMED_CSV_PATH,
            source_version="cmed_ta_preco_2026-10-09",
            ensure_tables=False,
        )
        cmed_elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        cmed_run2 = ingestion.ingest_cmed_csv(
            CMED_CSV_PATH,
            source_version="cmed_ta_preco_2026-10-09",
            ensure_tables=False,
        )
        legacy_run = ingestion.ingest_legacy_pdf_json(
            LEGACY_PDF_JSON_PATH,
            source_version="legacy_pdf_db_2025",
            ensure_tables=False,
        )

    return {
        "isolated_db_path": str(ISOLATED_DB_PATH),
        "integrity_check": integrity,
        "cmed_ingestion_run1": cmed_run1,
        "cmed_ingestion_elapsed_ms": cmed_elapsed_ms,
        "cmed_ingestion_idempotency_run2": cmed_run2,
        "legacy_pdf_ingestion": legacy_run,
    }


def _resolve_independent_expected_regs(
    session: Session,
) -> list[tuple[dict[str, object], set[str]]]:
    pairs: list[tuple[dict[str, object], set[str]]] = []
    for item in BENCHMARK_QUERIES:
        substr_norm = str(item["substr_norm"])
        holder_kw = str(item["holder_kw"]).lower()
        pres_must = tuple(str(x).lower() for x in item["pres_must"])

        rows = session.execute(
            select(
                DrugPresentationEntity.drug_registration_number,
                DrugPresentationEntity.original_description,
                DrugPresentationEntity.holder_name,
                DrugPresentationEntity.active_ingredient_raw,
            ).where(
                DrugPresentationEntity.is_historical.is_(False),
                DrugPresentationEntity.drug_registration_number.is_not(None),
            )
        ).all()

        matched_regs: set[str] = set()
        for reg9, pres_desc, holder_name, ing_raw in rows:
            ing_low = (ing_raw or "").lower()
            holder_low = (holder_name or "").lower()
            pres_low = (pres_desc or "").lower()
            if substr_norm not in ing_low:
                continue
            if holder_kw not in holder_low:
                continue
            if all(token in pres_low for token in pres_must):
                matched_regs.add(str(reg9))

        pairs.append((item, matched_regs))
    return pairs


def run_experiments() -> dict[str, object]:
    ingestion_summary = prepare_isolated_experiment_db()
    engine = create_engine(f"sqlite:///{ISOLATED_DB_PATH.as_posix()}")

    with Session(engine) as session:
        benchmark_pairs = _resolve_independent_expected_regs(session)
        active_benchmark = [(spec, regs) for spec, regs in benchmark_pairs if regs]

        vocab = PharmaceuticalVocabularyService.from_session(session)
        search_service = PharmaceuticalSearchService(session, vocab)

        tracemalloc.start()
        invalidate_drug_search_index(engine)
        warmup = search_service.search(description="DIPIRONA 500MG COMPRIMIDO")
        cur_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        experiments_cfg = {
            "A_substance_and_product": {
                "use_commercial_knowledge": False,
                "use_presentations": False,
            },
            "B_with_commercial": {
                "use_commercial_knowledge": True,
                "use_presentations": False,
            },
            "C_with_presentations": {
                "use_commercial_knowledge": False,
                "use_presentations": True,
            },
            "D_combined": {"use_commercial_knowledge": True, "use_presentations": True},
        }

        experiment_results: dict[str, object] = {}
        for exp_name, flags in experiments_cfg.items():
            all_pairs = []
            dev_pairs = []
            eval_pairs = []
            for spec, expected_regs in active_benchmark:
                res = search_service.search(
                    description=str(spec["description"]),
                    brand_or_lab=str(spec["brand"]),
                    limit=50,
                    use_commercial_knowledge=bool(flags["use_commercial_knowledge"]),
                    use_presentations=bool(flags["use_presentations"]),
                    include_historical_presentations=False,
                )
                all_pairs.append((res, expected_regs))
                if spec["split"] == "dev":
                    dev_pairs.append((res, expected_regs))
                else:
                    eval_pairs.append((res, expected_regs))

            experiment_results[exp_name] = {
                "overall": compute_retrieval_metrics(all_pairs),
                "dev_split": compute_retrieval_metrics(dev_pairs),
                "eval_split": compute_retrieval_metrics(eval_pairs),
            }

        with LEGACY_DESC30_PATH.open("r", encoding="utf-8") as handle:
            desc30 = json.load(handle)["samples"]

        exploratory_desc30 = []
        for item in desc30:
            res = search_service.search(
                description=item["description"],
                brand_or_lab=item.get("brand"),
                limit=5,
                use_commercial_knowledge=True,
                use_presentations=True,
                include_historical_presentations=False,
            )
            top = res.candidates[0] if res.candidates else None
            exploratory_desc30.append(
                {
                    "description": item["description"],
                    "brand": item.get("brand"),
                    "is_medication_likely": res.query_profile.is_medication_likely,
                    "candidates_evaluated": res.total_candidates_evaluated,
                    "top_candidate": (
                        {
                            "registration_number": top.registration_number,
                            "product_name": top.product_name,
                            "registration_status": top.registration_status,
                            "classification": top.classification,
                            "commercial_match_status": top.commercial_match_status,
                            "score": top.score,
                            "matched_presentation": (
                                top.matched_presentation.original_description
                                if top.matched_presentation
                                else None
                            ),
                        }
                        if top
                        else None
                    ),
                }
            )

    report = {
        "isolated_environment": ingestion_summary,
        "index_cost": {
            "index_build_ms": warmup.index_build_ms,
            "tracemalloc_current_mb": round(cur_mem / (1024 * 1024), 2),
            "tracemalloc_peak_mb": round(peak_mem / (1024 * 1024), 2),
        },
        "benchmark_summary": {
            "configured_queries": len(BENCHMARK_QUERIES),
            "queries_with_ground_truth": len(active_benchmark),
            "empty_ground_truth_ids": [
                spec["id"] for spec, regs in benchmark_pairs if not regs
            ],
        },
        "experiments": experiment_results,
        "exploratory_desc30_note": "As 30 descricoes legadas nao possuem gabarito sanitario; resultados apenas exploratorios.",
        "exploratory_desc30": exploratory_desc30,
    }

    with REPORT_PATH.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    return report


def main() -> None:
    report = run_experiments()
    print(
        json.dumps(
            {
                "isolated_environment": report["isolated_environment"],
                "index_cost": report["index_cost"],
                "benchmark_summary": report["benchmark_summary"],
                "experiments": report["experiments"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
