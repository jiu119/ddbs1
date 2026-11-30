import logging
from collections.abc import Mapping
from datetime import datetime
from sqlite3 import SQLITE_CONSTRAINT_PRIMARYKEY, SQLITE_CONSTRAINT_UNIQUE
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError, TimeoutError
from starlette.exceptions import HTTPException

from app.schemas.common import ErrorInfo, ErrorResponse, response_meta


logger = logging.getLogger("uvicorn.error")

HTTP_ERRORS = {
    400: ("VALIDATION_ERROR", "请求格式不正确"),
    401: ("UNAUTHENTICATED", "请先登录"),
    403: ("FORBIDDEN", "无权执行此操作"),
    404: ("RESOURCE_NOT_FOUND", "资源不存在"),
    405: ("METHOD_NOT_ALLOWED", "不支持此请求方法"),
    409: ("INVALID_STATE", "当前状态不允许此操作"),
    422: ("VALIDATION_ERROR", "请求参数校验失败"),
    500: ("INTERNAL_ERROR", "服务器内部错误"),
    503: ("DB_UNAVAILABLE", "TiDB 暂不可用"),
}

DB_CONNECTION_ERRORS = {1040, 1042, 1045, 1049, 1053, 1129, 1130, 1203, 2002, 2003, 2005, 2006, 2013, 2055}


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        as_of: datetime | str | None = None,
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers
        self.as_of = as_of


def render_error(request: Request, error: ApiError) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorInfo(code=error.code, message=error.message, details=error.details),
        meta=response_meta(request, error.as_of),
    )
    return JSONResponse(
        status_code=error.status_code,
        content=body.model_dump(mode="json", exclude_none=True),
        headers=error.headers,
    )


def database_error_number(error: DBAPIError) -> int | None:
    args = getattr(error.orig, "args", ())
    if args and isinstance(args[0], int):
        return args[0]
    return None


def is_duplicate_key(error: IntegrityError) -> bool:
    return database_error_number(error) == 1062 or getattr(error.orig, "sqlite_errorcode", None) in {
        SQLITE_CONSTRAINT_PRIMARYKEY,
        SQLITE_CONSTRAINT_UNIQUE,
    }


def is_database_unavailable(error: SQLAlchemyError) -> bool:
    return isinstance(error, TimeoutError) or (
        isinstance(error, DBAPIError)
        and (error.connection_invalidated or database_error_number(error) in DB_CONNECTION_ERRORS)
    )


def _database_api_error(error: DBAPIError | TimeoutError) -> ApiError:
    if is_database_unavailable(error):
        return ApiError(503, "DB_UNAVAILABLE", "TiDB 暂不可用")
    number = database_error_number(error) if isinstance(error, DBAPIError) else None
    if number == 1205:
        return ApiError(409, "DB_LOCK_TIMEOUT", "等待数据库锁超时，请重试")
    if number in {1213, 9007}:
        return ApiError(409, "DB_WRITE_CONFLICT", "写入与其他请求冲突，请重试")
    if isinstance(error, IntegrityError) and is_duplicate_key(error):
        return ApiError(409, "DB_DUPLICATE_KEY", "数据与已有记录冲突")
    return ApiError(500, "INTERNAL_ERROR", "服务器内部错误")


def render_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.error("request_id=%s error=%s", request.state.request_id, type(error).__name__)
    return render_error(request, ApiError(500, "INTERNAL_ERROR", "服务器内部错误"))


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return render_error(request, error)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        errors = error.errors()
        if any(item["type"] == "json_invalid" for item in errors):
            return render_error(request, ApiError(400, "VALIDATION_ERROR", "JSON 请求体格式不正确"))
        # 只返回字段路径与错误类别，避免回显密码、令牌和原始输入。
        fields = [{"loc": list(item["loc"]), "type": item["type"]} for item in errors]
        return render_error(
            request,
            ApiError(422, "VALIDATION_ERROR", "请求参数校验失败", details={"fields": fields}),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        status = error.status_code
        code, message = HTTP_ERRORS.get(status, ("HTTP_ERROR", "请求未成功"))
        return render_error(request, ApiError(status, code, message, headers=error.headers))

    @app.exception_handler(DBAPIError)
    @app.exception_handler(TimeoutError)
    async def handle_database_error(request: Request, error: DBAPIError | TimeoutError) -> JSONResponse:
        mapped = _database_api_error(error)
        if mapped.status_code >= 500:
            logger.error("request_id=%s error=%s", request.state.request_id, type(error).__name__)
        return render_error(request, mapped)
