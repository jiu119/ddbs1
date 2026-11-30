from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.auth import (
    ChangePasswordData,
    ChangePasswordRequest,
    CurrentUserData,
    LoginRequest,
    TokenData,
)
from app.schemas.common import ErrorResponse, SuccessResponse, success_response
from app.services.auth_service import change_password, log_in


auth_errors = {code: {"model": ErrorResponse} for code in (401, 403, 503)}
validation_errors = {code: {"model": ErrorResponse} for code in (400, 422)}
router = APIRouter(prefix="/auth", tags=["auth"], responses=auth_errors)


@router.post("/login", responses=validation_errors)
def login(request: Request, credentials: LoginRequest, session: DatabaseSession) -> SuccessResponse[TokenData]:
    return success_response(request, log_in(session, credentials))


@router.get("/me")
def read_me(request: Request, user: CurrentUser) -> SuccessResponse[CurrentUserData]:
    return success_response(request, CurrentUserData(user=user))


@router.post("/change-password", responses=validation_errors)
def update_password(
    request: Request,
    credentials: ChangePasswordRequest,
    user: CurrentUser,
    session: DatabaseSession,
) -> SuccessResponse[ChangePasswordData]:
    return success_response(request, change_password(session, user.user_id, credentials))
