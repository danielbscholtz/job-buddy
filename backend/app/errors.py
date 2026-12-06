"""One error format for the whole API, with messages in Portuguese:

    {"detail": [{"field": "url", "message": "Link inválido"}]}

The frontend shows each message next to its field and validates nothing itself.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_LOCATIONS = {"body", "query", "path", "header"}


class ApiError(Exception):
    status_code = 422

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.message = message
        self.field = field


class NotFoundError(ApiError):
    status_code = 404


class ConflictError(ApiError):
    status_code = 409


def _field_name(loc: tuple[Any, ...]) -> str | None:
    # loc starts with where the value came from ("body", "query"...), then the field path.
    if loc and loc[0] in _LOCATIONS:
        loc = loc[1:]
    return ".".join(str(part) for part in loc) or None


def _message(error: dict[str, Any]) -> str:
    kind = error["type"]
    ctx = error.get("ctx") or {}
    match kind:
        case "missing":
            return "Campo obrigatório"
        case "string_too_short":
            return "Não pode ficar vazio"
        case "string_too_long":
            return f"Máximo de {ctx.get('max_length')} caracteres"
        case "string_type":
            return "Deve ser texto"
        case "enum" | "literal_error":
            return f"Valor inválido. Use: {ctx.get('expected')}"
        case "int_parsing" | "int_type" | "int_from_float":
            return "Deve ser um número inteiro"
        case "greater_than_equal":
            return f"Deve ser no mínimo {ctx.get('ge')}"
        case "less_than_equal":
            return f"Deve ser no máximo {ctx.get('le')}"
        case "extra_forbidden":
            return "Campo não permitido"
        case "json_invalid":
            return "JSON inválido"
        case "value_error":
            return str(ctx.get("error") or error["msg"]).removeprefix("Value error, ")
        case _:
            return "Valor inválido"


def _body(errors: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {"detail": errors}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"field": _field_name(tuple(err["loc"])), "message": _message(err)}
            for err in exc.errors()
        ]
        return JSONResponse(status_code=422, content=_body(errors))

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body([{"field": exc.field, "message": exc.message}]),
        )
