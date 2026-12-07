import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.core.models.pharmaceutical import ProfileCompleteness
from src.services.pharmaceutical_interpreter_service import (
    PharmaceuticalInterpreterService,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "mslookup.db"
DEFAULT_LEGACY_ROOT = Path("D:/projects/mslookup_legacy_knowledge")
DEFAULT_REPORT_PATH = (
    PROJECT_ROOT
    / "raw_data"
    / "fase6a_experimentos"
    / "pharmaceutical_evaluation_report.json"
)

REVIEWED_DESCRIPTIONS_EXPECTATIONS: dict[str, dict[str, object]] = {
    "test_intermediate_14.xlsm#17": {
        "is_medication_likely": True,
        "min_exact_ingredients": 2,
        "expected_form": None,
    },
    "test_intermediate_14.xlsm#18": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "POMADA",
    },
    "test_full_126.xlsm#13": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "PO_PARA_SUSPENSAO_ORAL",
    },
    "test_intermediate_14.xlsm#14": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "SOLUCAO_ORAL_GOTAS",
    },
    "test_intermediate_14.xlsm#16": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_intermediate_14.xlsm#14_edital": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_126.xlsm#28": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "COMPRIMIDO",
    },
    "test_full_126.xlsm#30": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "COMPRIMIDO",
    },
    "test_full_126.xlsm#31": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "COMPRIMIDO",
    },
    "test_full_256.xlsm#7": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_256.xlsm#31": {
        "is_medication_likely": True,
        "min_exact_ingredients": 0,
        "expected_form": "INJETAVEL",
    },
    "test_full_256.xlsm#202": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_126.xlsm#40": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "AEROSSOL_ORAL",
    },
    "test_full_126.xlsm#96": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_126.xlsm#97": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "COMPRIMIDO",
    },
    "test_full_126.xlsm#7": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "SUSPENSAO_ORAL",
    },
    "test_full_126.xlsm#62": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_256.xlsm#3": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "EMULSAO_INJETAVEL",
    },
    "test_intermediate_14.xlsm#1": {
        "is_medication_likely": True,
        "min_exact_ingredients": 0,
        "expected_form": None,
    },
    "test_intermediate_14.xlsm#6": {
        "is_medication_likely": True,
        "min_exact_ingredients": 0,
        "expected_form": "SOLUCAO_ORAL",
    },
    "test_intermediate_14.xlsm#7": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "SOLUCAO_ORAL",
    },
    "test_full_126.xlsm#1": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "CREME",
    },
    "test_full_126.xlsm#12": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "SUSPENSAO_ORAL",
    },
    "test_full_126.xlsm#33": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "SUSPENSAO_ORAL",
    },
    "test_intermediate_14.xlsm#4": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": None,
    },
    "test_full_256.xlsm#1": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "INJETAVEL",
    },
    "test_full_256.xlsm#2": {
        "is_medication_likely": True,
        "min_exact_ingredients": 1,
        "expected_form": "AEROSSOL_ORAL",
    },
    "test_full_126.xlsm#81": {
        "is_medication_likely": False,
        "min_exact_ingredients": 0,
        "expected_form": None,
    },
    "test_full_126.xlsm#137": {
        "is_medication_likely": False,
        "min_exact_ingredients": 0,
        "expected_form": None,
    },
    "test_full_256.xlsm#26": {
        "is_medication_likely": True,
        "min_exact_ingredients": 4,
        "expected_form": "SOLUCAO_INJETAVEL",
    },
}


def _compute_attribute_coverage(
    profiles: list[dict[str, object]]
) -> dict[str, dict[str, object]]:
    total = len(profiles)
    if total == 0:
        return {}
    metrics = {
        "active_ingredients_exact": sum(
            1 for p in profiles if p["exact_ingredients_count"] > 0
        ),
        "ingredient_hypotheses": sum(1 for p in profiles if p["hypotheses_count"] > 0),
        "concentrations_or_quantities": sum(
            1 for p in profiles if p["concentrations_or_quantities_count"] > 0
        ),
        "pharmaceutical_form": sum(
            1 for p in profiles if p["pharmaceutical_form"] is not None
        ),
        "administration_route": sum(
            1 for p in profiles if p["administration_route"] is not None
        ),
        "container_type": sum(1 for p in profiles if p["container_type"] is not None),
        "volume_per_container": sum(
            1 for p in profiles if p["volume_per_container"] is not None
        ),
        "net_weight_per_container": sum(
            1 for p in profiles if p["net_weight_per_container"] is not None
        ),
        "units_per_package": sum(
            1 for p in profiles if p["units_per_package"] is not None
        ),
        "release_type": sum(1 for p in profiles if p["release_type"] is not None),
        "unsupported_expressions": sum(
            1 for p in profiles if p["unsupported_count"] > 0
        ),
        "ambiguous_cases": sum(1 for p in profiles if p["ambiguities_count"] > 0),
    }
    return {
        name: {"count": count, "rate": round(count / total, 4)}
        for name, count in metrics.items()
    }


def _summarize_profile(profile) -> dict[str, object]:
    return {
        "original_description": profile.original_description,
        "completeness": profile.completeness.value,
        "is_medication_likely": profile.is_medication_likely,
        "exact_ingredients": [a.canonical_name for a in profile.active_ingredients],
        "exact_ingredients_count": len(profile.active_ingredients),
        "hypotheses": [h.canonical_name for h in profile.ingredient_hypotheses],
        "hypotheses_count": len(profile.ingredient_hypotheses),
        "concentrations_or_quantities": [
            c.raw_text for c in [*profile.concentrations, *profile.unit_quantities]
        ],
        "concentrations_or_quantities_count": len(profile.concentrations)
        + len(profile.unit_quantities),
        "pharmaceutical_form": profile.pharmaceutical_form,
        "administration_route": profile.administration_route,
        "container_type": profile.container_type,
        "volume_per_container": (
            str(profile.volume_per_container)
            if profile.volume_per_container is not None
            else None
        ),
        "volume_unit": profile.volume_unit,
        "net_weight_per_container": (
            str(profile.net_weight_per_container)
            if profile.net_weight_per_container is not None
            else None
        ),
        "net_weight_unit": profile.net_weight_unit,
        "units_per_package": profile.units_per_package,
        "release_type": profile.release_type.value if profile.release_type else None,
        "accessories": profile.accessories,
        "unsupported_expressions": profile.unsupported_expressions,
        "unsupported_count": len(profile.unsupported_expressions),
        "ambiguities": profile.ambiguities,
        "ambiguities_count": len(profile.ambiguities),
        "unknown_attributes": profile.unknown_attributes,
    }


def run_evaluation(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    legacy_root: Path = DEFAULT_LEGACY_ROOT,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, object]:
    engine = create_engine(f"sqlite:///file:{db_path.as_posix()}?mode=ro&uri=true")
    vocab_start = time.perf_counter()
    with Session(engine) as session:
        vocab = PharmaceuticalVocabularyService.from_session(session)
    vocab_ms = round((time.perf_counter() - vocab_start) * 1000, 2)
    interpreter = PharmaceuticalInterpreterService(vocab)

    with (legacy_root / "sources" / "pdf_db.json").open(encoding="utf-8") as handle:
        pdf_db = json.load(handle)

    presentation_texts = [
        text for entry in pdf_db.values() for text in entry.get("presentations", [])
    ]

    pres_start = time.perf_counter()
    pres_summaries = []
    for raw_text in presentation_texts:
        profile = interpreter.interpret(
            raw_text, source_kind_hint="ANVISA_PRESENTATION"
        )
        pres_summaries.append(_summarize_profile(profile))
    pres_ms = round((time.perf_counter() - pres_start) * 1000, 2)

    pres_completeness = dict(Counter(item["completeness"] for item in pres_summaries))
    pres_missing_form = [
        item["original_description"]
        for item in pres_summaries
        if item["pharmaceutical_form"] is None
    ]
    pres_missing_dose = [
        item["original_description"]
        for item in pres_summaries
        if item["concentrations_or_quantities_count"] == 0
    ]

    with (legacy_root / "samples" / "descriptions_sample_30.json").open(
        encoding="utf-8"
    ) as handle:
        desc30_raw = json.load(handle)["samples"]

    desc_start = time.perf_counter()
    desc_summaries = []
    reviewed_checks = []
    seen_keys: set[str] = set()
    for row in desc30_raw:
        key = f"{Path(row['source_file']).name}#{row['item']}"
        if key in seen_keys:
            key = f"{key}_edital"
        seen_keys.add(key)

        profile = interpreter.interpret(
            row["description"], source_kind_hint="BID_DESCRIPTION"
        )
        summary = _summarize_profile(profile)
        summary["sample_key"] = key
        summary["category_tag"] = row["category_tag"]
        desc_summaries.append(summary)

        expected = REVIEWED_DESCRIPTIONS_EXPECTATIONS[key]
        med_ok = profile.is_medication_likely == expected["is_medication_likely"]
        form_ok = profile.pharmaceutical_form == expected["expected_form"]
        ing_ok = len(profile.active_ingredients) >= int(
            expected["min_exact_ingredients"]
        )
        reviewed_checks.append(
            {
                "sample_key": key,
                "description": row["description"],
                "expected": expected,
                "actual": {
                    "is_medication_likely": profile.is_medication_likely,
                    "exact_ingredients_count": len(profile.active_ingredients),
                    "exact_ingredients": summary["exact_ingredients"],
                    "hypotheses": summary["hypotheses"],
                    "pharmaceutical_form": profile.pharmaceutical_form,
                    "concentrations_or_quantities": summary[
                        "concentrations_or_quantities"
                    ],
                },
                "med_class_correct": med_ok,
                "form_exact_correct": form_ok,
                "min_ingredients_correct": ing_ok,
                "all_checked_correct": med_ok and form_ok and ing_ok,
            }
        )
    desc_ms = round((time.perf_counter() - desc_start) * 1000, 2)

    total_checked = len(reviewed_checks)
    med_precision = round(
        sum(1 for c in reviewed_checks if c["med_class_correct"]) / total_checked, 4
    )
    form_precision = round(
        sum(1 for c in reviewed_checks if c["form_exact_correct"]) / total_checked, 4
    )
    ing_precision = round(
        sum(1 for c in reviewed_checks if c["min_ingredients_correct"]) / total_checked,
        4,
    )
    all_precision = round(
        sum(1 for c in reviewed_checks if c["all_checked_correct"]) / total_checked, 4
    )

    report = {
        "vocabulary": {
            "version": vocab.version,
            "entries_count": vocab.entries_count,
            "commercial_names_count": vocab.commercial_names_count,
            "build_time_ms": vocab_ms,
        },
        "presentations_corpus": {
            "total_registrations": len(pdf_db),
            "total_presentations": len(pres_summaries),
            "elapsed_ms": pres_ms,
            "per_item_ms": round(pres_ms / max(len(pres_summaries), 1), 3),
            "completeness_distribution": pres_completeness,
            "attribute_coverage": _compute_attribute_coverage(pres_summaries),
            "unrecognized_examples": {
                "missing_form_count": len(pres_missing_form),
                "missing_form_samples": pres_missing_form[:10],
                "missing_dose_count": len(pres_missing_dose),
                "missing_dose_samples": pres_missing_dose[:10],
            },
            "ambiguous_examples": [
                {
                    "description": item["original_description"],
                    "ambiguities": item["ambiguities"],
                }
                for item in pres_summaries
                if item["ambiguities_count"] > 0
            ][:15],
            "representative_examples": pres_summaries[:10],
            "corpus_limitation_note": (
                "Strings isoladas de apresentacoes em pdf_db.json nao contem o nome do principio ativo; "
                "cobertura estrutural nao representa precisao regulatória nem substitui base ANVISA atual."
            ),
        },
        "descriptions_sample_30": {
            "total_descriptions": len(desc_summaries),
            "elapsed_ms": desc_ms,
            "per_item_ms": round(desc_ms / max(len(desc_summaries), 1), 3),
            "completeness_distribution": dict(
                Counter(item["completeness"] for item in desc_summaries)
            ),
            "attribute_coverage": _compute_attribute_coverage(desc_summaries),
            "reviewed_precision": {
                "ground_truth_count": total_checked,
                "medication_classification_accuracy": med_precision,
                "pharmaceutical_form_accuracy": form_precision,
                "ingredient_floor_accuracy": ing_precision,
                "combined_reviewed_accuracy": all_precision,
                "mismatches": [
                    c for c in reviewed_checks if not c["all_checked_correct"]
                ],
            },
            "samples": desc_summaries,
        },
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    return report


def main() -> None:
    report = run_evaluation()
    print(
        json.dumps(
            {
                "vocabulary": report["vocabulary"],
                "presentations_completeness": report["presentations_corpus"][
                    "completeness_distribution"
                ],
                "presentations_coverage": report["presentations_corpus"][
                    "attribute_coverage"
                ],
                "presentations_ms": report["presentations_corpus"]["elapsed_ms"],
                "presentations_missing_form": report["presentations_corpus"][
                    "unrecognized_examples"
                ]["missing_form_count"],
                "presentations_missing_dose": report["presentations_corpus"][
                    "unrecognized_examples"
                ]["missing_dose_count"],
                "descriptions_completeness": report["descriptions_sample_30"][
                    "completeness_distribution"
                ],
                "descriptions_coverage": report["descriptions_sample_30"][
                    "attribute_coverage"
                ],
                "descriptions_precision": report["descriptions_sample_30"][
                    "reviewed_precision"
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
