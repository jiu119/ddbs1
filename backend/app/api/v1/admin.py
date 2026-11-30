from fastapi import APIRouter, Request, Response

from app.api.deps import DatabaseSession, IdempotencyKey, SystemAdmin
from app.api.write_response import API_ERRORS, idempotent_response
from app.schemas.common import SuccessResponse
from app.schemas.hot_rank import HotRankRebuild, HotRankRebuildResult
from app.services import hot_rank_service


router = APIRouter(prefix="/admin", tags=["admin"], responses=API_ERRORS)


@router.post("/hot-ranks/rebuild", status_code=201, response_model=SuccessResponse[HotRankRebuildResult])
def rebuild_hot_rank(
    request: Request, response: Response, body: HotRankRebuild,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="HOT_RANK_REBUILD",
        payload=body.model_dump(mode="json"), status_code=201,
        action=lambda db: hot_rank_service.rebuild_hot_rank(db, body),
    )
