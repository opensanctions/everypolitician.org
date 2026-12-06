"""The application factory: routers, error mapping, request logging and lifespan."""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bind_contextvars, clear_contextvars

from cadre import settings
from cadre.api import PREFIXES, router
from cadre.auth import jwt_key
from cadre.db import get_engine
from cadre.exc import CadreError, Merged
from cadre.logs import get_logger
from cadre.shapes.common import ErrorItem, ErrorResponse

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if jwt_key() is None:
        log.warning("JWTs are refused: CADRE_SECRET_KEY is unset or too short")
    yield
    await get_engine().dispose()


def error_response(status: int, detail: str, errors: list[ErrorItem]) -> Response:
    body = ErrorResponse(detail=detail, errors=errors)
    return JSONResponse(status_code=status, content=body.model_dump())


async def handle_cadre_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, CadreError)
    errors: list[ErrorItem] = []
    if exc.loc is not None:
        errors.append(ErrorItem(loc=list(exc.loc), msg=exc.detail, type=exc.type))
    return error_response(exc.status, exc.detail, errors)


async def handle_merged(request: Request, exc: Exception) -> Response:
    """Send a GET on a tombstone to the survivor; anything else is refused."""
    assert isinstance(exc, Merged)
    if request.method == "GET":
        url = f"{PREFIXES[exc.resource]}/{exc.survivor_id}"
        return RedirectResponse(url, status_code=301)
    return error_response(exc.status, exc.detail, [])


async def handle_validation_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, RequestValidationError)
    errors = [
        ErrorItem(loc=list(e["loc"]), msg=e["msg"], type=e["type"])
        for e in exc.errors()
    ]
    return error_response(400, "Request validation failed", errors)


async def handle_http_exception(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, HTTPException)
    return error_response(exc.status_code, str(exc.detail), [])


async def handle_unexpected(request: Request, exc: Exception) -> Response:
    log.exception("Unhandled error", exc_info=exc)
    return error_response(500, "Internal server error", [])


HANDLERS: dict[int | type[Exception], Any] = {
    Merged: handle_merged,
    CadreError: handle_cadre_error,
    RequestValidationError: handle_validation_error,
    HTTPException: handle_http_exception,
    Exception: handle_unexpected,
}


class RequestLogMiddleware:
    """Bind method and path to the log context and log every completed request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method, path = scope["method"], scope["path"]
        status = 500
        start = time.perf_counter()
        bind_contextvars(method=method, path=path)

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = round(time.perf_counter() - start, 4)
            log.info(f"{method} {path}", status=status, duration=duration)
            clear_contextvars()


def create_app() -> FastAPI:
    """Build the application; one instance serves one process."""
    app = FastAPI(
        title=settings.TITLE,
        description=settings.DESCRIPTION,
        lifespan=lifespan,
        exception_handlers=HANDLERS,
    )
    app.add_middleware(RequestLogMiddleware)
    app.include_router(router)
    return app
