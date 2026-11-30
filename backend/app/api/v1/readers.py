from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, DatabaseSession, IdempotencyKey, SystemAdmin
from app.api.write_response import API_ERRORS, idempotent_response
from app.core.security import initial_password_fingerprint
from app.schemas.common import SuccessResponse, success_response
from app.schemas.reader import ReaderAccountResult, ReaderCreate, ReaderResult, ReaderUpdate
from app.services import reader_service


router = APIRouter(prefix="/readers", tags=["readers"], responses=API_ERRORS)
DUPLICATE_CARD = ("CARD_NO_ALREADY_EXISTS", "借阅证号已存在")
DUPLICATE_USERNAME = ("USERNAME_ALREADY_EXISTS", "登录名已存在")
READER_DUPLICATES = {
    "uk_reader_card_no": DUPLICATE_CARD,
    "reader.card_no": DUPLICATE_CARD,
    "uk_app_user_username": DUPLICATE_USERNAME,
    "app_user.username": DUPLICATE_USERNAME,
}


@router.post("", status_code=201, response_model=SuccessResponse[ReaderAccountResult])
def create_reader(
    request: Request, response: Response, body: ReaderCreate,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    payload = body.model_dump(mode="json", exclude={"initial_password"})
    payload["initial_password"] = initial_password_fingerprint(body.initial_password.get_secret_value())
    return idempotent_response(
        request, response, session, user, key, operation="READER_CREATE", payload=payload,
        status_code=201, action=lambda db: reader_service.create_reader(db, body),
        duplicate_keys=READER_DUPLICATES,
    )


@router.get("/{reader_id}")
def get_reader(
    request: Request, reader_id: UUID, user: CurrentUser, session: DatabaseSession,
) -> SuccessResponse[ReaderResult]:
    return success_response(request, reader_service.get_reader(session, reader_id, user))


@router.patch("/{reader_id}", response_model=SuccessResponse[ReaderResult])
def update_reader(
    request: Request, response: Response, reader_id: UUID, patch: ReaderUpdate,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="READER_UPDATE", target={"reader_id": reader_id},
        payload=patch.model_dump(mode="json", exclude_unset=True),
        action=lambda db: reader_service.update_reader(db, reader_id, patch),
    )
