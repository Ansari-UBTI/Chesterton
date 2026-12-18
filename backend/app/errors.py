"""RFC 7807 problem+json errors."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("chesterton.errors")

PROBLEM_JSON = "application/problem+json"


class ProblemError(Exception):
    """Raise anywhere to return a problem+json response."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    title: str = "Bad request"
    type_: str = "about:blank"

    def __init__(self, detail: str, *, title: str | None = None, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if title:
            self.title = title
        self.extra = extra or {}


class Unauthorized(ProblemError):
    status_code = status.HTTP_401_UNAUTHORIZED
    title = "Not signed in"
    type_ = "/problems/unauthorized"


class Forbidden(ProblemError):
    status_code = status.HTTP_403_FORBIDDEN
    title = "Not allowed"
    type_ = "/problems/forbidden"


class NotFound(ProblemError):
    status_code = status.HTTP_404_NOT_FOUND
    title = "Not found"
    type_ = "/problems/not-found"


class Conflict(ProblemError):
    status_code = status.HTTP_409_CONFLICT
    title = "Conflict"
    type_ = "/problems/conflict"


class UnprocessableRule(ProblemError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    title = "Not possible"
    type_ = "/problems/business-rule"


class ServiceUnavailable(ProblemError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    title = "Service unavailable"
    type_ = "/problems/unavailable"


def problem(status_code: int, title: str, detail: str, type_: str = "about:blank", **extra: Any) -> JSONResponse:
    body: dict[str, Any] = {"type": type_, "title": title, "status": status_code, "detail": detail, **extra}
    return JSONResponse(body, status_code=status_code, media_type=PROBLEM_JSON)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem(_: Request, exc: ProblemError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        resp = problem(exc.status_code, exc.title, exc.detail, exc.type_, **exc.extra)
        if headers:
            resp.headers.update(headers)
        return resp

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(exc.status_code, _title_for(exc.status_code), str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": [str(p) for p in e.get("loc", ())], "msg": e.get("msg", "")} for e in exc.errors()]
        first = errors[0]["msg"] if errors else "Invalid input"
        return problem(422, "Invalid input", first, "/problems/validation", errors=errors)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled error", exc_info=exc)
        return problem(500, "Something went wrong", "An unexpected error occurred. Please try again.")


def _title_for(code: int) -> str:
    return {
        400: "Bad request",
        401: "Not signed in",
        403: "Not allowed",
        404: "Not found",
        405: "Method not allowed",
        409: "Conflict",
        422: "Invalid input",
        429: "Too many requests",
    }.get(code, "Error")
