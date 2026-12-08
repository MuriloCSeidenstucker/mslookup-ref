import json
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from src.api.conference_schemas import (
    CandidateListResponseSchema,
    ConferenceItemFilterQuerySchema,
    ConferenceItemListResponseSchema,
    ConferenceItemSchema,
    ConferenceProgressSchema,
    ConferenceSchema,
    DeleteConferenceResponseSchema,
    ExternalImportResolutionsSchema,
    ItemDecisionRequestSchema,
    MarkPendingRevisionRequestSchema,
    ProposalImportPreviewResponseSchema,
    ResearchItemRequestSchema,
    ResolveBrandDivergenceRequestSchema,
    StartSearchRequestSchema,
    StartSearchResponseSchema,
    UpdateConferenceRequestSchema,
    UpdateItemDomainRequestSchema,
    UpdateSearchSelectionRequestSchema,
    UpdateSearchSelectionResponseSchema,
)
from src.core.errors.domain_errors import InvalidExcelProposalError
from src.infra.db.settings.connection import get_session
from src.services.conference_search_service import ConferenceSearchService
from src.services.conference_service import ConferenceService, DecisionPayload
from src.services.external_import_service import (
    ExternalImportResolutions,
    ExternalImportService,
)


def get_conference_service(
    session: Annotated[Session, Depends(get_session)],
) -> ConferenceService:
    return ConferenceService(session)


def get_conference_search_service(
    session: Annotated[Session, Depends(get_session)],
) -> ConferenceSearchService:
    return ConferenceSearchService(session)


def get_external_import_service(
    session: Annotated[Session, Depends(get_session)],
) -> ExternalImportService:
    return ExternalImportService(session)


conferences_router = APIRouter(prefix="/conferences", tags=["conferences"])
ConferenceServiceDep = Annotated[ConferenceService, Depends(get_conference_service)]
ConferenceSearchServiceDep = Annotated[
    ConferenceSearchService, Depends(get_conference_search_service)
]
ExternalImportServiceDep = Annotated[
    ExternalImportService, Depends(get_external_import_service)
]


def _parse_optional_json_dict(
    raw_json: Optional[str], field_label: str
) -> Optional[dict]:
    if not raw_json:
        return None
    try:
        parsed = json.loads(raw_json)
    except ValueError as exc:
        raise InvalidExcelProposalError(f"JSON inválido em {field_label}.") from exc
    if not isinstance(parsed, dict):
        raise InvalidExcelProposalError(f"{field_label} deve ser um objeto JSON.")
    return parsed


def _parse_optional_json_int_list(
    raw_json: Optional[str], field_label: str
) -> Optional[list[int]]:
    if not raw_json:
        return None
    try:
        parsed = json.loads(raw_json)
    except ValueError as exc:
        raise InvalidExcelProposalError(f"JSON inválido em {field_label}.") from exc
    if not isinstance(parsed, list) or not all(isinstance(v, int) for v in parsed):
        raise InvalidExcelProposalError(
            f"{field_label} deve ser uma lista de números inteiros."
        )
    return parsed


@conferences_router.post(
    "/import/preview", response_model=ProposalImportPreviewResponseSchema
)
async def preview_conference_import_excel(
    service: ConferenceServiceDep,
    file: UploadFile = File(...),
    conference_domain: Optional[str] = Form("MEDICAL_DEVICES"),
    sheet_name: Optional[str] = Form(None),
    header_row: Optional[int] = Form(None),
    column_mapping_json: Optional[str] = Form(None),
    search_selection_mode: Optional[str] = Form(None),
    selected_rows_json: Optional[str] = Form(None),
    generate_missing_item_numbers: Optional[bool] = Form(None),
    included_doubtful_rows_json: Optional[str] = Form(None),
    number_convention: str = Form("AUTO"),
):
    content = await file.read()
    return service.preview_proposal_import(
        file_bytes=content,
        filename=file.filename or "proposta.xlsx",
        conference_domain=conference_domain,
        sheet_name=sheet_name or None,
        header_row=header_row,
        column_mapping=_parse_optional_json_dict(
            column_mapping_json, "column_mapping_json"
        ),
        search_selection_mode=search_selection_mode or None,
        selected_rows=_parse_optional_json_int_list(
            selected_rows_json, "selected_rows_json"
        ),
        generate_missing_item_numbers=generate_missing_item_numbers,
        included_doubtful_rows=_parse_optional_json_int_list(
            included_doubtful_rows_json, "included_doubtful_rows_json"
        ),
        number_convention=number_convention or "AUTO",
    )


@conferences_router.post("/import", response_model=ConferenceSchema, status_code=201)
async def import_conference_excel(
    service: ConferenceServiceDep,
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    conference_domain: Optional[str] = Form("MEDICAL_DEVICES"),
    sheet_name: Optional[str] = Form(None),
    header_row: Optional[int] = Form(None),
    column_mapping_json: Optional[str] = Form(None),
    search_selection_mode: Optional[str] = Form(None),
    selected_rows_json: Optional[str] = Form(None),
    generate_missing_item_numbers: Optional[bool] = Form(None),
    included_doubtful_rows_json: Optional[str] = Form(None),
    number_convention: str = Form("AUTO"),
    expected_file_sha256: Optional[str] = Form(None),
    preview_token: Optional[str] = Form(None),
):
    content = await file.read()
    return service.import_proposal(
        file_bytes=content,
        filename=file.filename or "proposta.xlsx",
        name=name,
        conference_domain=conference_domain,
        sheet_name=sheet_name or None,
        header_row=header_row,
        column_mapping=_parse_optional_json_dict(
            column_mapping_json, "column_mapping_json"
        ),
        search_selection_mode=search_selection_mode or None,
        selected_rows=_parse_optional_json_int_list(
            selected_rows_json, "selected_rows_json"
        ),
        generate_missing_item_numbers=generate_missing_item_numbers,
        included_doubtful_rows=_parse_optional_json_int_list(
            included_doubtful_rows_json, "included_doubtful_rows_json"
        ),
        number_convention=number_convention or "AUTO",
        expected_file_sha256=expected_file_sha256 or None,
        expected_preview_token=preview_token or None,
    )


@conferences_router.get("/", response_model=list[ConferenceSchema])
def list_conferences(service: ConferenceServiceDep):
    return service.list_conferences()


@conferences_router.get("/{conference_id}", response_model=ConferenceSchema)
def get_conference(conference_id: str, service: ConferenceServiceDep):
    return service.get_conference(conference_id)


@conferences_router.patch("/{conference_id}", response_model=ConferenceSchema)
def rename_conference(
    conference_id: str,
    payload: UpdateConferenceRequestSchema,
    service: ConferenceServiceDep,
):
    return service.rename_conference(conference_id, payload.name)


@conferences_router.delete(
    "/{conference_id}", response_model=DeleteConferenceResponseSchema
)
def delete_conference(conference_id: str, service: ConferenceServiceDep):
    return service.delete_conference(conference_id)


@conferences_router.get(
    "/{conference_id}/progress", response_model=ConferenceProgressSchema
)
def get_conference_progress(conference_id: str, service: ConferenceServiceDep):
    return service.get_progress(conference_id)


@conferences_router.post(
    "/{conference_id}/search", response_model=StartSearchResponseSchema
)
def start_conference_search(
    conference_id: str,
    service: ConferenceSearchServiceDep,
    payload: Optional[StartSearchRequestSchema] = None,
):
    req = payload or StartSearchRequestSchema()
    return service.start_batch_search(
        conference_id,
        item_ids=req.item_ids,
        only_selected=req.only_selected,
        only_unsearched=req.only_unsearched,
        run_async=req.run_async,
    )


@conferences_router.get(
    "/{conference_id}/items", response_model=ConferenceItemListResponseSchema
)
def list_conference_items(
    conference_id: str,
    service: ConferenceServiceDep,
    filters: ConferenceItemFilterQuerySchema = Depends(),
):
    return service.list_items(
        conference_id,
        search_status=filters.search_status,
        review_status=filters.review_status,
        decision_type=filters.decision_type,
        only_quoted=filters.only_quoted,
        only_selected_for_search=filters.only_selected_for_search,
        pending_only=filters.pending_only,
        selected_only=filters.selected_only,
        no_candidates_only=filters.no_candidates_only,
        incomplete_only=filters.incomplete_only,
        item_number=filters.item_number,
        query_text=filters.q,
        page=filters.page,
        page_size=filters.page_size,
    )


@conferences_router.patch(
    "/{conference_id}/items/selection",
    response_model=UpdateSearchSelectionResponseSchema,
)
def update_conference_items_selection(
    conference_id: str,
    payload: UpdateSearchSelectionRequestSchema,
    service: ConferenceServiceDep,
):
    return service.update_search_selection(
        conference_id,
        item_ids=payload.item_ids,
        selected_for_search=payload.selected_for_search,
    )


@conferences_router.get(
    "/{conference_id}/items/{item_id}", response_model=ConferenceItemSchema
)
def get_conference_item(
    conference_id: str,
    item_id: str,
    service: ConferenceServiceDep,
):
    return service.get_item(conference_id, item_id)


@conferences_router.get(
    "/{conference_id}/items/{item_id}/candidates",
    response_model=CandidateListResponseSchema,
)
def list_conference_item_candidates(
    conference_id: str,
    item_id: str,
    service: ConferenceServiceDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.list_item_candidates(
        conference_id, item_id, page=page, page_size=page_size
    )


@conferences_router.get("/{conference_id}/items/{item_id}/history")
def get_conference_item_history(
    conference_id: str,
    item_id: str,
    service: ConferenceServiceDep,
):
    return service.get_item_history(conference_id, item_id)


@conferences_router.post(
    "/{conference_id}/items/{item_id}/research",
    response_model=ConferenceItemSchema,
)
def research_conference_item(
    conference_id: str,
    item_id: str,
    service: ConferenceSearchServiceDep,
    payload: Optional[ResearchItemRequestSchema] = None,
):
    req = payload or ResearchItemRequestSchema()
    return service.research_item(
        conference_id,
        item_id,
        query_text=req.q,
        commercial_name=req.commercial_name,
        technical_name=req.technical_name,
        registration_number=req.registration_number,
        holder=req.holder,
        holder_cnpj=req.holder_cnpj,
        manufacturer=req.manufacturer,
        brand=req.brand,
        model=req.model,
        search_domain=req.search_domain,
    )


@conferences_router.patch(
    "/{conference_id}/items/{item_id}/domain",
    response_model=ConferenceItemSchema,
)
def update_conference_item_domain(
    conference_id: str,
    item_id: str,
    payload: UpdateItemDomainRequestSchema,
    service: ConferenceServiceDep,
):
    return service.update_item_domain(
        conference_id,
        item_id,
        item_domain=payload.item_domain,
        notes=payload.notes,
    )


@conferences_router.put(
    "/{conference_id}/items/{item_id}/decision",
    response_model=ConferenceItemSchema,
)
def set_conference_item_decision(
    conference_id: str,
    item_id: str,
    payload: ItemDecisionRequestSchema,
    service: ConferenceServiceDep,
):
    return service.set_item_decision(
        conference_id,
        item_id,
        DecisionPayload(
            decision_type=payload.decision_type,
            candidate_id=payload.candidate_id,
            registration_number=payload.registration_number,
            model=payload.model,
            manufacturer_name=payload.manufacturer_name,
            holder_name=payload.holder_name,
            normative_act=payload.normative_act,
            normative_article=payload.normative_article,
            justification=payload.justification,
            supporting_link=payload.supporting_link,
            notes=payload.notes,
            custom_export_text=payload.custom_export_text,
            official_verified=payload.official_verified,
            confirm_in_operational_memory=payload.confirm_in_operational_memory,
            operational_memory_evidence=payload.operational_memory_evidence,
            presentation_registration_number=payload.presentation_registration_number,
            presentation_id=payload.presentation_id,
            presentation_description=payload.presentation_description,
        ),
    )


@conferences_router.delete(
    "/{conference_id}/items/{item_id}/decision",
    response_model=ConferenceItemSchema,
)
def remove_conference_item_decision(
    conference_id: str,
    item_id: str,
    service: ConferenceServiceDep,
):
    return service.remove_item_decision(conference_id, item_id)


@conferences_router.post(
    "/{conference_id}/items/{item_id}/mark-pending",
    response_model=ConferenceItemSchema,
)
def mark_conference_item_pending(
    conference_id: str,
    item_id: str,
    service: ConferenceServiceDep,
    payload: Optional[MarkPendingRevisionRequestSchema] = None,
):
    return service.mark_item_pending_revision(
        conference_id,
        item_id,
        notes=payload.notes if payload else None,
    )


@conferences_router.post(
    "/{conference_id}/items/{item_id}/resolve-brand",
    response_model=ConferenceItemSchema,
)
def resolve_conference_item_brand(
    conference_id: str,
    item_id: str,
    payload: ResolveBrandDivergenceRequestSchema,
    service: ConferenceServiceDep,
):
    return service.resolve_item_brand_divergence(
        conference_id,
        item_id,
        action=payload.action,
        target_brand=payload.target_brand,
    )


@conferences_router.post("/{conference_id}/finalize", response_model=ConferenceSchema)
def finalize_conference(
    conference_id: str,
    service: ConferenceServiceDep,
):
    return service.finalize_conference(conference_id)


@conferences_router.post("/{conference_id}/external-import/preview")
async def preview_external_results_import(
    conference_id: str,
    service: ExternalImportServiceDep,
    file: UploadFile = File(...),
):
    content = await file.read()
    return service.preview_external_import(
        conference_id,
        file_bytes=content,
        filename=file.filename or "resultados.xlsx",
    )


@conferences_router.post("/{conference_id}/external-import/apply")
async def apply_external_results_import(
    conference_id: str,
    service: ExternalImportServiceDep,
    file: UploadFile = File(...),
    resolutions_json: Optional[str] = Form(None),
):
    content = await file.read()
    if resolutions_json and resolutions_json.strip():
        try:
            raw_res = json.loads(resolutions_json)
            parsed_res = ExternalImportResolutionsSchema.model_validate(raw_res)
        except Exception as exc:
            raise InvalidExcelProposalError(
                "Configuração de resolução de conflitos inválida."
            ) from exc
    else:
        parsed_res = ExternalImportResolutionsSchema()

    return service.apply_external_import(
        conference_id,
        file_bytes=content,
        filename=file.filename or "resultados.xlsx",
        resolutions=ExternalImportResolutions(
            brand_divergence_policy=parsed_res.brand_divergence_policy,
            description_divergence_policy=parsed_res.description_divergence_policy,
            conflict_policy=parsed_res.conflict_policy,
            item_actions=parsed_res.item_actions,
        ),
    )


@conferences_router.get("/{conference_id}/external-imports")
def list_external_results_imports(
    conference_id: str,
    service: ExternalImportServiceDep,
):
    return service.list_external_imports(conference_id)


@conferences_router.get("/{conference_id}/export")
def export_conference(
    conference_id: str,
    service: ConferenceServiceDep,
    only_quoted: bool = False,
    require_complete: bool = Query(
        False,
        description=(
            "Parâmetro obsoleto mantido apenas por compatibilidade; sem efeito funcional "
            "(exportação livre inclusive para conferências incompletas)."
        ),
    ),
):
    filename, content = service.export_conference(
        conference_id,
        only_quoted=only_quoted,
        require_complete=require_complete,
    )
    safe_filename = (
        filename.encode("ascii", "ignore").decode("ascii") or "conferencia.xlsx"
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
    )
