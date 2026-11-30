from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, DatabaseSession, IdempotencyKey, SystemAdmin
from app.api.write_response import API_ERRORS, idempotent_response
from app.schemas.auth import CampusId
from app.schemas.campus import CampusList, CampusResult, CampusUpdate
from app.schemas.common import SuccessResponse, success_response
from app.services import campus_service


router = APIRouter(prefix="/campuses", tags=["campuses"], responses=API_ERRORS)


@router.get("")
def list_campuses(request: Request, _user: CurrentUser, session: DatabaseSession) -> SuccessResponse[CampusList]:
    return success_response(request, campus_service.list_campuses(session))


@router.patch("/{campus_id}", response_model=SuccessResponse[CampusResult])
def update_campus(
    request: Request, response: Response, campus_id: CampusId, patch: CampusUpdate,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="CAMPUS_UPDATE", target={"campus_id": campus_id},
        payload=patch.model_dump(mode="json", exclude_unset=True),
        action=lambda db: campus_service.update_campus(db, campus_id, patch),
    )
