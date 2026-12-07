import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.commercial_knowledge_routes import commercial_knowledge_router
from src.api.conference_routes import conferences_router
from src.api.drug_routes import router
from src.api.errors.error_handler import handle_errors
from src.api.medical_device_routes import medical_devices_router
from src.api.operational_memory_routes import operational_memory_router
from src.core.errors.domain_errors import (
    BadRequestDomainError,
    CommercialKnowledgeUnavailableError,
    DrugNotFoundError,
    InvalidFilterError,
    NotFoundDomainError,
    OperationalMemoryUnavailableError,
)
from src.utils.logging import setup_logging

load_dotenv()
setup_logging()

logger = logging.getLogger(__name__)

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def get_cors_allowed_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOWED_ORIGINS", "")
    if not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)

    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            logger.warning(
                "Wildcard '*' ignored in CORS_ALLOWED_ORIGINS for security reasons."
            )
            continue
        if origin not in origins:
            origins.append(origin)

    return origins or list(DEFAULT_CORS_ORIGINS)


app = FastAPI(
    title="mslookup",
    description="API para consulta de registros sanitários da ANVISA e conferência de propostas para licitações.",
    version="1.1.0",
    swagger_ui_parameters={"syntaxHighlight": {"theme": "obsidian"}},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization", "X-Requested-With"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(InvalidFilterError)
@app.exception_handler(DrugNotFoundError)
@app.exception_handler(NotFoundDomainError)
@app.exception_handler(CommercialKnowledgeUnavailableError)
@app.exception_handler(OperationalMemoryUnavailableError)
@app.exception_handler(BadRequestDomainError)
@app.exception_handler(Exception)
async def custom_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return handle_errors(exc)


app.include_router(router)
app.include_router(medical_devices_router)
app.include_router(conferences_router)
app.include_router(commercial_knowledge_router)
app.include_router(operational_memory_router)
