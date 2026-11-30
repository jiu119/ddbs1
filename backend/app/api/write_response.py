from collections.abc import Callable, Mapping
from typing import Any

from fastapi import Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError, is_duplicate_key
from app.schemas.auth import UserContext
from app.schemas.common import ErrorResponse, SuccessResponse, success_response
from app.services.idempotency_service import execute_idempotent


API_ERRORS = {code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 503)}


def idempotent_response(
    request: Request,
    response: Response,
    session: Session,
    user: UserContext,
    key: str,
    *,
    operation: str,
    payload: dict[str, Any],
    action: Callable[[Session], Any],
    target: Mapping[str, Any] | None = None,
    status_code: int = 200,
    duplicate_keys: Mapping[str, tuple[str, str]] | None = None,
) -> SuccessResponse:
    try:
        result = execute_idempotent(
            session, operation=operation, key=key, actor_id=str(user.user_id),
            target=target or {}, payload=payload, status_code=status_code, action=action,
        )
    except IntegrityError as error:
        if duplicate_keys and is_duplicate_key(error):
            message = str(error.orig.args[-1])
            constraint = message.rpartition(" for key ")[2].strip("'\"\x60").rsplit(".", 1)[-1]
            if message.startswith("UNIQUE constraint failed: "):
                constraint = message.removeprefix("UNIQUE constraint failed: ")
            if constraint in duplicate_keys:
                code, detail = duplicate_keys[constraint]
                raise ApiError(409, code, detail) from None
        raise

    response.status_code = result.status_code
    return success_response(request, result.data)
