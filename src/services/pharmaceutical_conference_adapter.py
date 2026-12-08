import json
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from src.core.models.conferences import ItemSearchStatus
from src.core.models.pharmaceutical import (
    ComparisonAttributeStatus,
    PharmaceuticalProfile,
)
from src.infra.db.entities.conference_entity import (
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
)
from src.repositories.drugs_repository import DrugsRepository
from src.services.pharmaceutical_search_service import (
    DrugCandidateResult,
    PharmaceuticalSearchResult,
    PharmaceuticalSearchService,
    PresentationMatchResult,
)
from src.services.pharmaceutical_vocabulary_service import (
    PharmaceuticalVocabularyService,
)
from src.utils.device_search_tokens import normalize_digits
from src.utils.normalizer import normalize_text

ANVISA_DRUGS_PORTAL_URL = "https://consultas.anvisa.gov.br/#/medicamentos/"

_CLASSIFICATION_LABELS_PT: dict[str, str] = {
    "COMPATIBLE_PRESENTATION": "Compatível nos atributos informados",
    "PARTIAL_MATCH_REQUIRES_REVIEW": "Correspondência parcial",
    "INCOMPATIBLE_CANDIDATE": "Incompatibilidade técnica identificada",
    "HYPOTHESIS_CANDIDATE": "Hipótese ortográfica / variante",
    "NO_PRESENTATION_DATA": "Sem dados de apresentação na base",
}

_COMPATIBILITY_LABELS_PT: dict[str, str] = {
    ComparisonAttributeStatus.COMPATIBLE.value: "Compatível",
    ComparisonAttributeStatus.INCOMPATIBLE.value: "Incompatível",
    ComparisonAttributeStatus.AMBIGUOUS.value: "Ambíguo",
    ComparisonAttributeStatus.UNKNOWN.value: "Desconhecido",
    ComparisonAttributeStatus.NOT_APPLICABLE.value: "Não aplicável",
}

_ATTR_LABELS_PT: dict[str, str] = {
    "active_ingredients": "Princípio ativo",
    "concentration_and_dose": "Concentração / Dose",
    "pharmaceutical_form": "Forma farmacêutica",
    "release_type": "Tipo de liberação",
    "administration_route": "Via de administração",
    "container_type": "Recipiente",
    "volume_per_container": "Volume por recipiente",
    "units_per_package": "Unidades por embalagem",
    "medication_nature": "Natureza medicamentosa",
}

_UNKNOWN_ATTR_LABELS_PT: dict[str, str] = {
    "forma_farmaceutica": "Forma farmacêutica",
    "via_administracao": "Via de administração",
    "volume_por_recipiente": "Volume por recipiente",
    "unidades_por_embalagem": "Unidades por embalagem",
    "concentracao": "Concentração",
    "principio_ativo": "Princípio ativo",
    "tipo_liberacao": "Tipo de liberação",
    "recipiente": "Recipiente",
}

_COMMERCIAL_MATCH_LABELS_PT: dict[str, str] = {
    "OFFICIAL_OR_CURATED_CNPJ": "Detentor confirmado em vínculo comercial verificado",
    "LEGACY_UNVERIFIED_ALIAS_CNPJ": "Vínculo comercial herdado (pendente de validação cadastral)",
    "AMBIGUOUS_ALIAS_CNPJ": "Marca associada a múltiplas empresas — conferir detentor",
    "HOLDER_TEXT_EXACT": "Detentor oficial corresponde à marca ou laboratório informado",
    "HOLDER_TOKEN_OVERLAP": "Termos do laboratório encontrados no detentor oficial",
    "EXACT_TEXT_HOLDER_MATCH": "Nome do detentor coincide com a marca informada",
    "NOT_PROVIDED": "Nenhuma marca ou laboratório informado na pesquisa",
    "NO_BRAND_INFORMED": "Nenhuma marca ou laboratório informado na pesquisa",
    "UNMATCHED": "Sem correspondência com a marca ou laboratório informado",
    "NO_MATCH": "Sem correspondência direta com a marca informada",
    "DISABLED": "Resolução comercial desativada",
}

_SOURCE_ORIGIN_LABELS_PT: dict[str, str] = {
    "ANVISA_DRUGS": "Base aberta oficial ANVISA (Medicamentos)",
    "CMED_ANVISA_CSV": "Tabela CMED / ANVISA",
    "LEGACY_PDF_CACHE": "Cache histórico legado",
}

_PRESENTATION_STATUS_LABELS_PT: dict[str, str] = {
    "TABLE_UNAVAILABLE": "Base complementar de apresentações indisponível neste ambiente.",
    "NO_PRESENTATIONS_FOR_REGISTRATION": "Base CMED carregada no sistema, mas sem apresentação vinculada a este registro.",
    "INCOMPATIBLE": "Apresentações localizadas apresentam divergência técnica frente à descrição consultada.",
    "INSUFFICIENT_COMPARISON": "Apresentações localizadas, porém sem atributos suficientes para comparação conclusiva.",
    "COMPATIBLE": "Apresentação compatível localizada para os atributos comparáveis.",
}


def _resolve_presentations_status(cand: DrugCandidateResult) -> str:
    if not cand.presentations_table_available:
        return "TABLE_UNAVAILABLE"
    if not cand.presentations_available or not cand.presentations:
        return "NO_PRESENTATIONS_FOR_REGISTRATION"
    statuses = {p.compatibility_status for p in cand.presentations}
    if ComparisonAttributeStatus.COMPATIBLE in statuses:
        return "COMPATIBLE"
    if statuses == {ComparisonAttributeStatus.INCOMPATIBLE}:
        return "INCOMPATIBLE"
    if ComparisonAttributeStatus.INCOMPATIBLE in statuses and (
        cand.matched_presentation is None
        or cand.matched_presentation.compatibility_status
        == ComparisonAttributeStatus.INCOMPATIBLE
    ):
        return "INCOMPATIBLE"
    return "INSUFFICIENT_COMPARISON"


def resolve_commercial_group(
    cand: DrugCandidateResult,
    brand_or_lab: Optional[str],
    commercial_is_ambiguous: bool,
) -> str:
    clean_brand = (brand_or_lab or "").strip()
    if not clean_brand:
        return "UNGROUPED"
    norm_brand = normalize_text(clean_brand) or ""
    norm_holder = normalize_text(cand.registration_holder) or ""
    direct_holder_match = bool(
        len(norm_brand) >= 4 and norm_holder and norm_brand in norm_holder
    )
    if cand.commercial_match_status in {
        "OFFICIAL_OR_CURATED_CNPJ",
        "HOLDER_TEXT_EXACT",
    }:
        return "MATCHED_LAB_OR_BRAND"
    if direct_holder_match and not commercial_is_ambiguous:
        return "MATCHED_LAB_OR_BRAND"
    if cand.commercial_match_status in {
        "AMBIGUOUS_ALIAS_CNPJ",
        "LEGACY_UNVERIFIED_ALIAS_CNPJ",
        "HOLDER_TOKEN_OVERLAP",
    }:
        return "POSSIBLE_COMMERCIAL_MATCH"
    return "OTHER_LABS"


def select_candidates_with_commercial_priority(
    candidates: list[DrugCandidateResult],
    search_result: PharmaceuticalSearchResult,
    *,
    other_limit: int,
) -> list[DrugCandidateResult]:
    if not (search_result.brand_or_lab or "").strip():
        return candidates[:other_limit]
    comm_res = search_result.commercial_resolution
    is_ambig = bool(comm_res and comm_res.is_ambiguous)
    group1: list[DrugCandidateResult] = []
    group2: list[DrugCandidateResult] = []
    group3: list[DrugCandidateResult] = []
    for cand in candidates:
        grp = resolve_commercial_group(cand, search_result.brand_or_lab, is_ambig)
        if grp == "MATCHED_LAB_OR_BRAND":
            group1.append(cand)
        elif grp == "POSSIBLE_COMMERCIAL_MATCH":
            group2.append(cand)
        else:
            group3.append(cand)
    if other_limit <= 0:
        return [*group1, *group2]
    return [*group1, *group2, *group3[:other_limit]]


def serialize_query_profile(qp: PharmaceuticalProfile) -> dict:
    raw_unknowns = list(qp.unknown_attributes)
    return {
        "active_ingredients": [a.canonical_name for a in qp.active_ingredients],
        "ingredient_hypotheses": [
            {
                "matched_text": h.matched_text,
                "suggested_substance": h.canonical_name,
                "evidence": h.evidence,
            }
            for h in qp.ingredient_hypotheses
        ],
        "concentrations": [
            c.raw_text for c in [*qp.concentrations, *qp.unit_quantities]
        ],
        "pharmaceutical_form": qp.pharmaceutical_form,
        "administration_route": qp.administration_route,
        "volume_per_container": (
            f"{qp.volume_per_container} {qp.volume_unit}"
            if qp.volume_per_container is not None
            else None
        ),
        "container_type": qp.container_type,
        "release_type": qp.release_type.value if qp.release_type else None,
        "unknown_attributes": [
            _UNKNOWN_ATTR_LABELS_PT.get(attr, attr) for attr in raw_unknowns
        ],
        "raw_unknown_attributes": raw_unknowns,
        "ambiguities": list(qp.ambiguities),
        "is_medication_likely": qp.is_medication_likely,
    }


def serialize_presentation_match(pres: PresentationMatchResult) -> dict:
    compatible_attrs: list[dict[str, str]] = []
    incompatible_attrs: list[dict[str, str]] = []
    ambiguous_attrs: list[dict[str, str]] = []
    unknown_attrs: list[dict[str, str]] = []
    requested_unverified_attrs: list[dict[str, str]] = []
    unrequested_candidate_attrs: list[dict[str, str]] = []
    not_applicable_attrs: list[dict[str, str]] = []
    extracted_summary: dict[str, Optional[str]] = {}

    if pres.comparison is not None:
        for attr_key, attr_res in pres.comparison.attributes.items():
            label = _ATTR_LABELS_PT.get(attr_key, attr_key)
            item_info = {
                "attribute": label,
                "candidate_value": attr_res.right_value or "Não informado",
                "query_value": attr_res.left_value or "Não informado",
                "reason": attr_res.reason,
            }
            if attr_res.right_value:
                extracted_summary[attr_key] = attr_res.right_value
            if attr_res.status == ComparisonAttributeStatus.COMPATIBLE:
                compatible_attrs.append(item_info)
            elif attr_res.status == ComparisonAttributeStatus.INCOMPATIBLE:
                incompatible_attrs.append(item_info)
            elif attr_res.status == ComparisonAttributeStatus.AMBIGUOUS:
                ambiguous_attrs.append(item_info)
            elif attr_res.status == ComparisonAttributeStatus.NOT_APPLICABLE:
                not_applicable_attrs.append(item_info)
            elif attr_res.status == ComparisonAttributeStatus.UNKNOWN:
                unknown_attrs.append(item_info)
                if attr_res.left_value and not attr_res.right_value:
                    requested_unverified_attrs.append(item_info)
                elif attr_res.right_value and not attr_res.left_value:
                    unrequested_candidate_attrs.append(item_info)
                else:
                    not_applicable_attrs.append(item_info)

    return {
        "presentation_id": pres.presentation_id,
        "presentation_registration_number": pres.presentation_registration_number,
        "ggrem_code": pres.ggrem_code,
        "original_description": pres.original_description,
        "source_origin": pres.source_origin,
        "source_version": pres.source_version,
        "is_historical": pres.is_historical,
        "commercialization_status": pres.commercialization_status,
        "absent_from_latest_source": pres.absent_from_latest_source,
        "compatibility_status": pres.compatibility_status.value,
        "compatibility_label": _COMPATIBILITY_LABELS_PT.get(
            pres.compatibility_status.value, pres.compatibility_status.value
        ),
        "compatible_attributes": compatible_attrs,
        "incompatible_attributes": incompatible_attrs,
        "ambiguous_attributes": ambiguous_attrs,
        "unknown_attributes": unknown_attrs,
        "requested_unverified_attributes": requested_unverified_attrs,
        "unrequested_candidate_attributes": unrequested_candidate_attrs,
        "not_applicable_attributes": not_applicable_attrs,
        "extracted_summary": extracted_summary,
        "evidences": list(pres.evidences),
    }


def serialize_drug_candidate_details(
    cand: DrugCandidateResult,
    search_result: PharmaceuticalSearchResult,
) -> dict:
    qp = search_result.query_profile
    comm_res = search_result.commercial_resolution
    best_pres = (
        serialize_presentation_match(cand.matched_presentation)
        if cand.matched_presentation
        else None
    )

    comm_is_ambig = bool(comm_res and comm_res.is_ambiguous)
    comm_status = cand.commercial_match_status
    comm_group = resolve_commercial_group(
        cand, search_result.brand_or_lab, comm_is_ambig
    )
    pres_status = _resolve_presentations_status(cand)
    status_label = (
        f"Divergente na base ({cand.registration_status})"
        if cand.has_status_divergence
        else (cand.registration_status or "Não informada")
    )

    conc_summary: Optional[str] = None
    form_summary: Optional[str] = None
    pres_desc_summary: Optional[str] = None
    pres_reg_summary: Optional[str] = None
    if best_pres is not None:
        ext_sum = best_pres.get("extracted_summary") or {}
        conc_summary = ext_sum.get("concentration_and_dose")
        form_summary = ext_sum.get("pharmaceutical_form")
        pres_desc_summary = best_pres.get("original_description")
        pres_reg_summary = best_pres.get("presentation_registration_number")

    eq_relevant_count = 0
    if cand.matched_presentation is not None and cand.presentations:
        top = cand.matched_presentation
        eq_relevant_count = sum(
            1
            for p in cand.presentations
            if p.is_historical == top.is_historical
            and p.score_adjustment == top.score_adjustment
            and p.compatibility_status == top.compatibility_status
        )

    return {
        "domain": "MEDICATION",
        "classification": cand.classification,
        "classification_label": _CLASSIFICATION_LABELS_PT.get(
            cand.classification, cand.classification
        ),
        "ingredient_match_status": cand.ingredient_match_status,
        "commercial_match_status": comm_status,
        "commercial_match_label": _COMMERCIAL_MATCH_LABELS_PT.get(
            comm_status, comm_status
        ),
        "commercial_group": comm_group,
        "commercial_evidence": list(dict.fromkeys(cand.commercial_evidence)),
        "commercial_is_ambiguous": comm_is_ambig,
        "commercial_ambiguity_reason": comm_res.ambiguity_reason if comm_res else None,
        "registration_status": cand.registration_status,
        "registration_status_label": status_label,
        "registration_statuses_all": list(cand.registration_statuses_all),
        "has_status_divergence": cand.has_status_divergence,
        "data_divergences": list(cand.data_divergences),
        "presentations_table_available": cand.presentations_table_available,
        "presentations_available": cand.presentations_available,
        "presentations_status": pres_status,
        "presentations_status_label": _PRESENTATION_STATUS_LABELS_PT.get(
            pres_status, ""
        ),
        "historical_presentations_only": cand.historical_presentations_only,
        "concentration_summary": conc_summary,
        "pharmaceutical_form_summary": form_summary,
        "summary_presentation_description": pres_desc_summary,
        "summary_presentation_registration_number": pres_reg_summary,
        "has_multiple_equally_relevant_presentations": eq_relevant_count > 1,
        "equally_relevant_presentations_count": eq_relevant_count,
        "matched_presentation": best_pres,
        "presentations": [serialize_presentation_match(p) for p in cand.presentations],
        "source_origin_label": _SOURCE_ORIGIN_LABELS_PT.get(
            "ANVISA_DRUGS", "Base aberta oficial ANVISA"
        ),
        "query_extracted": serialize_query_profile(qp),
        "source_origin": "ANVISA_DRUGS",
        "requires_human_review": True,
        "is_regulatory_equivalence": False,
        "auto_selected": False,
    }


def drug_candidate_to_conference_entity(
    *,
    item_id: str,
    rank_order: int,
    cand: DrugCandidateResult,
    search_result: PharmaceuticalSearchResult,
    source_updated_at: str,
) -> ConferenceItemCandidateEntity:
    reg_digits = cand.registration_number
    detail_url = (
        f"{ANVISA_DRUGS_PORTAL_URL}q/?numeroRegistro={reg_digits}"
        if reg_digits
        else None
    )
    details = serialize_drug_candidate_details(cand, search_result)
    return ConferenceItemCandidateEntity(
        id=str(uuid4()),
        item_id=item_id,
        rank_order=rank_order,
        registration_number=reg_digits,
        process_number=cand.holder_cnpj or "—",
        commercial_name=cand.product_name,
        technical_name=cand.active_ingredient or cand.regulatory_category or "—",
        risk_class=cand.regulatory_category or "Medicamento",
        holder_cnpj=cand.holder_cnpj or "",
        holder_name=cand.registration_holder,
        manufacturers_json="[]",
        models_json="[]",
        publication_date=None,
        validity_raw=cand.registration_status,
        validity_date=None,
        is_indeterminate_validity=False,
        source_updated_at=source_updated_at,
        match_evidences_json=json.dumps(cand.evidences, ensure_ascii=False),
        official_portal_url=ANVISA_DRUGS_PORTAL_URL,
        official_detail_url=detail_url,
        official_url_verified=False,
        candidate_domain="MEDICATION",
        extra_details_json=json.dumps(details, ensure_ascii=False),
    )


def search_drugs_specialized_for_item(
    *,
    session: Session,
    item: ConferenceItemEntity,
    vocab: Optional[PharmaceuticalVocabularyService],
    candidate_limit: int = 50,
    query_text: Optional[str] = None,
    commercial_name: Optional[str] = None,
    technical_name: Optional[str] = None,
    registration_number: Optional[str] = None,
    holder: Optional[str] = None,
    brand: Optional[str] = None,
) -> tuple[
    str, str, int, list[ConferenceItemCandidateEntity], dict, PharmaceuticalSearchResult
]:
    vocab_svc = vocab or PharmaceuticalVocabularyService.from_session(session)
    search_svc = PharmaceuticalSearchService(session, vocab_svc)

    has_override = any(
        bool((val or "").strip())
        for val in (
            query_text,
            commercial_name,
            technical_name,
            registration_number,
            holder,
            brand,
        )
    )
    if has_override:
        parts = [
            p.strip()
            for p in (technical_name, commercial_name, query_text)
            if p and p.strip()
        ]
        effective_desc = " ".join(parts) if parts else item.description
        effective_brand = (brand or holder or "").strip() or None
        complementary_desc = None
    else:
        effective_desc = item.description
        effective_brand = (item.offered_brand or "").strip() or None
        complementary_desc = None

    reg_digits = normalize_digits(registration_number)
    effective_pool_limit = (
        max(candidate_limit, 250) if effective_brand else max(candidate_limit, 50)
    )
    res = search_svc.search(
        description=effective_desc,
        brand_or_lab=effective_brand,
        complementary_info=complementary_desc,
        limit=effective_pool_limit,
        use_commercial_knowledge=True,
        use_presentations=True,
        include_historical_presentations=False,
        include_inactive_registrations=True,
    )

    candidates = select_candidates_with_commercial_priority(
        list(res.candidates),
        res,
        other_limit=candidate_limit,
    )
    if reg_digits:
        base_reg = reg_digits[:9] if len(reg_digits) == 13 else reg_digits
        filtered = [
            c for c in candidates if c.registration_number in {reg_digits, base_reg}
        ]
        if not filtered:
            drugs_repo = DrugsRepository(session)
            direct_rows = drugs_repo.list_by_registration_number(base_reg)
            if direct_rows:
                row0 = direct_rows[0]
                direct_cand = DrugCandidateResult(
                    registration_number=row0.registration_number,
                    product_name=row0.product_name,
                    active_ingredient=row0.active_ingredient,
                    regulatory_category=row0.regulatory_category,
                    registration_holder=row0.registration_holder,
                    holder_cnpj=None,
                    registration_status=row0.registration_status,
                    ingredient_match_status="MANUAL_REGISTRATION_FILTER",
                    commercial_match_status="NOT_PROVIDED",
                    commercial_evidence=[],
                    presentations_available=False,
                    historical_presentations_only=False,
                    matched_presentation=None,
                    presentations=[],
                    score=100.0,
                    classification="NO_PRESENTATION_DATA",
                    evidences=[f"Registro localizado por filtro direto ({base_reg})."],
                    registration_statuses_all=tuple(
                        {r.registration_status for r in direct_rows}
                    ),
                    has_status_divergence=len(
                        {r.registration_status for r in direct_rows}
                    )
                    > 1,
                )
                filtered = [direct_cand]
        candidates = filtered
    elif holder and holder.strip():
        holder_low = holder.strip().lower()
        candidates = [
            c
            for c in candidates
            if holder_low in c.registration_holder.lower()
            or c.commercial_match_status
            in {
                "OFFICIAL_OR_CURATED_CNPJ",
                "LEGACY_UNVERIFIED_ALIAS_CNPJ",
                "AMBIGUOUS_ALIAS_CNPJ",
            }
        ]

    if not res.query_profile.is_medication_likely and not has_override:
        search_status = ItemSearchStatus.INSUFFICIENT_MATCH.value
    elif len(candidates) == 0:
        search_status = ItemSearchStatus.NOT_FOUND.value
    else:
        search_status = ItemSearchStatus.CANDIDATES_AVAILABLE.value

    terms_parts = [f"medicamento=[{effective_desc}]"]
    if effective_brand:
        terms_parts.append(f"marca=[{effective_brand}]")
    if reg_digits:
        terms_parts.append(f"registro=[{reg_digits}]")
    terms_used = "; ".join(terms_parts)

    stored_entities = [
        drug_candidate_to_conference_entity(
            item_id=item.id,
            rank_order=idx,
            cand=cand,
            search_result=res,
            source_updated_at="drugs_anvisa_local",
        )
        for idx, cand in enumerate(
            candidates if effective_brand else candidates[:candidate_limit],
            start=1,
        )
    ]

    criteria_meta = {
        "domain": "MEDICATION",
        "extracted_ingredients": [
            a.canonical_name for a in res.query_profile.active_ingredients
        ],
        "ingredient_hypotheses": [
            h.canonical_name for h in res.query_profile.ingredient_hypotheses
        ],
        "extracted_form": res.query_profile.pharmaceutical_form,
        "extracted_concentrations": [
            c.raw_text
            for c in [
                *res.query_profile.concentrations,
                *res.query_profile.unit_quantities,
            ]
        ],
        "total_candidates_evaluated": res.total_candidates_evaluated,
        "retrieved_pool_count": len(res.candidates),
        "warnings": res.warnings,
    }
    return (
        search_status,
        terms_used,
        len(candidates) if reg_digits or holder else res.total_candidates_evaluated,
        stored_entities,
        criteria_meta,
        res,
    )
