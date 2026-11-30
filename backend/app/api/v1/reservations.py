from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import DatabaseSession, IdempotencyKey, Librarian, ReaderUser, require_roles
from app.api.write_response import API_ERRORS, idempotent_response
from app.core.errors import ApiError
from app.core.security import require_campus_access, require_reader_self
from app.schemas.auth import CampusId, Role, UserContext
from app.schemas.common import SuccessResponse, success_response
from app.schemas.reservation import (
    CampusReservationQuery,
    PersonalReservationQuery,
    ReservationCancelResult,
    ReservationCreate,
    ReservationFulfillResult,
    ReservationList,
    ReservationReady,
    ReservationReadyResult,
    ReservationResult,
)
from app.services import loan_service, reservation_service


router = APIRouter(tags=["reservations"], responses=API_ERRORS)
CancellationActor = Annotated[UserContext, Depends(require_roles(Role.READER, Role.LIBRARIAN, Role.SYS_ADMIN))]


def get_target_librarian(target_campus_id: CampusId, user: Librarian) -> UserContext:
    require_campus_access(user, target_campus_id)
    return user


TargetLibrarian = Annotated[UserContext, Depends(get_target_librarian)]


@router.post("/campuses/{target_campus_id}/reservations", status_code=201, response_model=SuccessResponse[ReservationResult])
def create_reservation(
    request: Request, response: Response, target_campus_id: CampusId, body: ReservationCreate,
    user: ReaderUser, session: DatabaseSession, key: IdempotencyKey,
):
    require_reader_self(user, body.reader_id)
    return idempotent_response(
        request, response, session, user, key,
        operation="RESERVATION_CREATE", target={"campus_id": target_campus_id},
        payload=body.model_dump(mode="json"), status_code=201,
        action=lambda db: reservation_service.create_reservation(db, target_campus_id, body),
        duplicate_keys=reservation_service.ACTIVE_RESERVATION_DUPLICATE_KEYS,
    )


@router.get("/campuses/{target_campus_id}/reservations")
def list_campus_reservations(
    request: Request, target_campus_id: CampusId, query: Annotated[CampusReservationQuery, Query()],
    _user: TargetLibrarian, session: DatabaseSession,
) -> SuccessResponse[ReservationList]:
    return success_response(request, reservation_service.list_campus_reservations(session, target_campus_id, query))


@router.post(
    "/campuses/{target_campus_id}/reservations/{reservation_id}/cancel",
    response_model=SuccessResponse[ReservationCancelResult],
)
def cancel_reservation(
    request: Request, response: Response, target_campus_id: CampusId, reservation_id: UUID,
    user: CancellationActor, session: DatabaseSession, key: IdempotencyKey,
):
    if user.role == Role.LIBRARIAN:
        require_campus_access(user, target_campus_id)
    reservation_service.require_cancel_access(session, target_campus_id, reservation_id, user)
    with reservation_service.settle_expired_rejection(session, reservation_id):
        return idempotent_response(
            request, response, session, user, key, operation="RESERVATION_CANCEL",
            target={"campus_id": target_campus_id, "reservation_id": reservation_id}, payload={},
            action=lambda db: reservation_service.cancel_reservation(db, target_campus_id, reservation_id),
        )


@router.post(
    "/campuses/{target_campus_id}/reservations/{reservation_id}/ready",
    response_model=SuccessResponse[ReservationReadyResult],
)
def ready_reservation(
    request: Request, response: Response, target_campus_id: CampusId, reservation_id: UUID, body: ReservationReady,
    user: TargetLibrarian, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="RESERVATION_READY",
        target={"campus_id": target_campus_id, "reservation_id": reservation_id},
        payload=body.model_dump(mode="json"),
        action=lambda db: reservation_service.ready_reservation(db, target_campus_id, reservation_id, body),
    )


@router.post(
    "/campuses/{target_campus_id}/reservations/{reservation_id}/fulfill",
    response_model=SuccessResponse[ReservationFulfillResult],
)
def fulfill_reservation(
    request: Request, response: Response, target_campus_id: CampusId, reservation_id: UUID,
    user: TargetLibrarian, session: DatabaseSession, key: IdempotencyKey,
):
    with reservation_service.settle_expired_rejection(session, reservation_id):
        return idempotent_response(
            request, response, session, user, key, operation="RESERVATION_FULFILL",
            target={"campus_id": target_campus_id, "reservation_id": reservation_id}, payload={},
            action=lambda db: reservation_service.fulfill_reservation(db, target_campus_id, reservation_id),
            duplicate_keys=loan_service.ACTIVE_COPY_DUPLICATE_KEYS,
        )


@router.get("/readers/me/reservations")
def list_personal_reservations(
    request: Request, query: Annotated[PersonalReservationQuery, Query()],
    user: ReaderUser, session: DatabaseSession,
) -> SuccessResponse[ReservationList]:
    if user.reader_id is None:
        raise ApiError(403, "FORBIDDEN", "账户未关联读者")
    return success_response(request, reservation_service.list_personal_reservations(session, user.reader_id, query))
