from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentUser, DatabaseSession
from app.api.write_response import API_ERRORS
from app.schemas.common import SuccessResponse, success_response
from app.schemas.hot_rank import HotRankData, HotRankQuery
from app.services import hot_rank_service


router = APIRouter(prefix="/hot-ranks", tags=["hot-ranks"], responses=API_ERRORS)


@router.get("/current")
def get_current_hot_rank(
    request: Request, query: Annotated[HotRankQuery, Query()],
    _user: CurrentUser, session: DatabaseSession,
) -> SuccessResponse[HotRankData]:
    return success_response(request, hot_rank_service.get_current_hot_rank(session, query))
