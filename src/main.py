from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.api.conference_routes import conferences_router
from src.api.drug_routes import router
from src.api.errors.error_handler import handle_errors
from src.api.medical_device_routes import medical_devices_router
from src.core.errors.domain_errors import (
    BadRequestDomainError,
    DrugNotFoundError,
    InvalidFilterError,
    NotFoundDomainError,
)
from src.utils.logging import setup_logging

setup_logging()

app = FastAPI(
    title="mslookup",
    description="API para consulta de registros sanitários da ANVISA e conferência de propostas para licitações.",
    version="1.1.0",
    swagger_ui_parameters={"syntaxHighlight": {"theme": "obsidian"}},
)


@app.exception_handler(InvalidFilterError)
@app.exception_handler(DrugNotFoundError)
@app.exception_handler(NotFoundDomainError)
@app.exception_handler(BadRequestDomainError)
@app.exception_handler(Exception)
async def custom_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return handle_errors(exc)


app.include_router(router)
app.include_router(medical_devices_router)
app.include_router(conferences_router)
