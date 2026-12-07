from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.drug_schemas import (
    DrugGroupedResponseSchema,
    DrugQuerySchema,
    DrugResponseSchema,
    PharmaceuticalSpecializedQuerySchema,
    PharmaceuticalSpecializedResponseSchema,
)
from src.infra.db.settings.connection import get_session
from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.repositories.drugs_repository import DrugsRepository
from src.services.drug_finder_service import DrugFinderService
from src.services.pharmaceutical_conference_adapter import (
    ANVISA_DRUGS_PORTAL_URL,
    select_candidates_with_commercial_priority,
    serialize_drug_candidate_details,
    serialize_query_profile,
)
from src.services.pharmaceutical_search_service import PharmaceuticalSearchService


def get_drug_finder_service(session: Annotated[Session, Depends(get_session)]):
    repository = DrugsRepository(session)
    return DrugFinderService(repository)


router = APIRouter(prefix="/drugs", tags=["drugs"])
DrugService = Annotated[DrugFinderService, Depends(get_drug_finder_service)]


@router.get("/", response_model=DrugResponseSchema)
def search_drugs(
    service: DrugService,
    query: DrugQuerySchema = Depends(),
):
    return service.find(
        product_name=query.product_name,
        active_ingredient=query.active_ingredient,
        registration_holder=query.registration_holder,
        regulatory_category=query.regulatory_category,
    )


@router.get("/grouped", response_model=DrugGroupedResponseSchema)
def search_drugs_grouped(
    service: DrugService,
    query: DrugQuerySchema = Depends(),
    limit: int = 20,
):
    return service.find_grouped(
        product_name=query.product_name,
        active_ingredient=query.active_ingredient,
        registration_holder=query.registration_holder,
        regulatory_category=query.regulatory_category,
        limit=max(1, min(limit, 50)),
    )


@router.get(
    "/specialized-search",
    response_model=PharmaceuticalSpecializedResponseSchema,
)
def search_drugs_specialized(
    session: Annotated[Session, Depends(get_session)],
    query: PharmaceuticalSpecializedQuerySchema = Depends(),
):
    pres_repo = DrugPresentationsRepository(session)
    search_svc = PharmaceuticalSearchService(session)
    pool_limit = max(query.limit, 250) if (query.brand or "").strip() else query.limit
    result = search_svc.search(
        description=query.description,
        brand_or_lab=query.brand,
        complementary_info=query.complementary_info,
        limit=pool_limit,
        use_commercial_knowledge=True,
        use_presentations=True,
        include_historical_presentations=False,
        include_inactive_registrations=True,
    )
    selected_candidates = select_candidates_with_commercial_priority(
        list(result.candidates),
        result,
        other_limit=query.limit,
    )
    candidates_payload = []
    for cand in selected_candidates:
        details = serialize_drug_candidate_details(cand, result)
        reg = cand.registration_number
        candidates_payload.append(
            {
                "registration_number": reg,
                "product_name": cand.product_name,
                "active_ingredient": cand.active_ingredient,
                "regulatory_category": cand.regulatory_category,
                "registration_holder": cand.registration_holder,
                "holder_cnpj": cand.holder_cnpj,
                "registration_status": cand.registration_status,
                "match_evidences": cand.evidences,
                "official_portal_url": ANVISA_DRUGS_PORTAL_URL,
                "official_detail_url": (
                    f"{ANVISA_DRUGS_PORTAL_URL}q/?numeroRegistro={reg}" if reg else None
                ),
                "official_url_verified": False,
                "extra_details": details,
            }
        )
    qp = result.query_profile
    return {
        "query_description": result.query_description,
        "brand_or_lab": result.brand_or_lab,
        "total_candidates_evaluated": result.total_candidates_evaluated,
        "count": len(candidates_payload),
        "presentations_table_available": pres_repo.tables_available(),
        "warnings": result.warnings,
        "query_extracted": serialize_query_profile(qp),
        "candidates": candidates_payload,
    }
