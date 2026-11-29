"""Consistent JSON errors for validation, HTTP, and unexpected failures."""
import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI):
    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exception: RequestValidationError
    ):
        logger.info(
            "Rejected invalid request: %s %s",
            _request.method,
            _request.url.path,
        )
        return JSONResponse(
            status_code=422,
            content=jsonable_encoder({
                "error": "validation_error",
                "detail": exception.errors(),
            }),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(_request: Request, exception: StarletteHTTPException):
        logger.info(
            "HTTP error %s for %s %s",
            exception.status_code,
            _request.method,
            _request.url.path,
        )
        return JSONResponse(
            status_code=exception.status_code,
            content=jsonable_encoder({
                "error": "http_error",
                "detail": exception.detail,
            }),
            headers=exception.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_request: Request, exception: Exception):
        logger.error(
            "Unhandled request error for %s %s",
            _request.method,
            _request.url.path,
            exc_info=exception,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_error",
                "detail": "Une erreur interne est survenue.",
            },
        )
