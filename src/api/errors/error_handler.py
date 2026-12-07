import logging

from fastapi.responses import JSONResponse

from src.core.errors.domain_errors import (
    BadRequestDomainError,
    CommercialKnowledgeUnavailableError,
    DrugNotFoundError,
    InvalidFilterError,
    NotFoundDomainError,
    OperationalMemoryUnavailableError,
)

logger = logging.getLogger(__name__)


def handle_errors(error: Exception) -> JSONResponse:
    if isinstance(error, (DrugNotFoundError, NotFoundDomainError)):
        return JSONResponse(
            status_code=404,
            content={
                "errors": [
                    {
                        "title": "NotFound",
                        "detail": str(error),
                    }
                ]
            },
        )

    if isinstance(error, CommercialKnowledgeUnavailableError):
        return JSONResponse(
            status_code=503,
            content={
                "errors": [
                    {
                        "title": "CommercialKnowledgeUnavailable",
                        "detail": str(error),
                    }
                ]
            },
        )

    if isinstance(error, OperationalMemoryUnavailableError):
        return JSONResponse(
            status_code=503,
            content={
                "errors": [
                    {
                        "title": "OperationalMemoryUnavailable",
                        "detail": str(error),
                    }
                ]
            },
        )

    if isinstance(error, (InvalidFilterError, BadRequestDomainError)):
        return JSONResponse(
            status_code=400,
            content={
                "errors": [
                    {
                        "title": "BadRequest",
                        "detail": str(error),
                    }
                ]
            },
        )

    logger.error("Internal Server Error: %s", error, exc_info=True)

    return JSONResponse(
        status_code=500,
        content={
            "errors": [
                {
                    "title": "Internal Server Error",
                    "detail": "Ocorreu um erro interno no servidor. Tente novamente mais tarde.",
                }
            ]
        },
    )
