from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import DatabaseSession, IdempotencyKey, Librarian, require_roles
from app.api.write_response import API_ERRORS, idempotent_response
from app.core.security import require_campus_access
from app.schemas.auth import Role, UserContext
from app.schemas.common import SuccessResponse, success_response
from app.schemas.transfer import TransferCreate, TransferResult, TransferStatus
from app.services import transfer_service


router = APIRouter(prefix="/transfers", tags=["transfers"], responses=API_ERRORS)
TransferViewer = Annotated[UserContext, Depends(require_roles(Role.LIBRARIAN, Role.SYS_ADMIN))]


@router.post("", status_code=201, response_model=SuccessResponse[TransferResult])
def create_transfer(
    request: Request, response: Response, body: TransferCreate,
    user: Librarian, session: DatabaseSession, key: IdempotencyKey,
):
    result = idempotent_response(
        request, response, session, user, key,
        operation="TRANSFER_CREATE", target={"copy_id": body.copy_id}, payload=body.model_dump(mode="json"),
        action=lambda db: transfer_service.create_transfer(db, body, user), status_code=201,
        duplicate_keys=transfer_service.ACTIVE_TRANSFER_DUPLICATE_KEYS,
    )
    # 重放以调拨发起时记录的源校区为准，副本可能已经迁到目标校区。
    require_campus_access(user, result.data["transfer"]["source_campus_id"])
    return result


@router.get("/{transfer_id}")
def get_transfer(
    request: Request, transfer_id: UUID, user: TransferViewer, session: DatabaseSession,
) -> SuccessResponse[TransferResult]:
    return success_response(request, transfer_service.get_transfer(session, transfer_id, user))


@router.post("/{transfer_id}/receive", response_model=SuccessResponse[TransferResult])
def receive_transfer(
    request: Request, response: Response, transfer_id: UUID,
    user: Librarian, session: DatabaseSession, key: IdempotencyKey,
):
    transfer_service.require_transfer_access(session, transfer_id, user, "target")
    return idempotent_response(
        request, response, session, user, key,
        operation="TRANSFER_RECEIVE", target={"transfer_id": transfer_id}, payload={},
        action=lambda db: transfer_service.finish_transfer(db, transfer_id, TransferStatus.COMPLETED),
    )


@router.post("/{transfer_id}/cancel", response_model=SuccessResponse[TransferResult])
def cancel_transfer(
    request: Request, response: Response, transfer_id: UUID,
    user: Librarian, session: DatabaseSession, key: IdempotencyKey,
):
    transfer_service.require_transfer_access(session, transfer_id, user, "source")
    return idempotent_response(
        request, response, session, user, key,
        operation="TRANSFER_CANCEL", target={"transfer_id": transfer_id}, payload={},
        action=lambda db: transfer_service.finish_transfer(db, transfer_id, TransferStatus.CANCELLED),
    )
