from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CampusLibrarian, DatabaseSession, SystemAdmin
from app.api.write_response import API_ERRORS
from app.schemas.auth import CampusId
from app.schemas.common import SuccessResponse, success_response
from app.schemas.stats import CirculationStats, StatsOverview, StatsOverviewQuery, StatsWindow
from app.services import stats_service


router = APIRouter(tags=["stats"], responses=API_ERRORS)


@router.get("/stats/overview")
def get_overview(
    request: Request, query: Annotated[StatsOverviewQuery, Query()],
    _user: SystemAdmin, session: DatabaseSession,
) -> SuccessResponse[StatsOverview]:
    return success_response(request, stats_service.get_overview(session, query))


@router.get("/campuses/{campus_id}/stats/circulation")
def get_circulation(
    request: Request, campus_id: CampusId, query: Annotated[StatsWindow, Query()],
    _user: CampusLibrarian, session: DatabaseSession,
) -> SuccessResponse[CirculationStats]:
    return success_response(request, stats_service.get_circulation(session, campus_id, query))
