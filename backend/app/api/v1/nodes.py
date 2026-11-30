from fastapi import APIRouter, Request

from app.api.deps import DatabaseSession, SystemAdmin
from app.core.errors import ApiError
from app.schemas.common import ErrorResponse, SuccessResponse, success_response
from app.schemas.node import ClusterStatus
from app.services.node_service import get_cluster_status

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.get("", responses={code: {"model": ErrorResponse} for code in (401, 403, 503)})
def get_nodes(request: Request, _admin: SystemAdmin, session: DatabaseSession) -> SuccessResponse[ClusterStatus]:
    status = get_cluster_status(session, request_id=request.state.request_id)
    if status.status == "DOWN":
        raise ApiError(503, "DB_UNAVAILABLE", "TiDB 暂不可用", as_of=status.checked_at)
    return success_response(request, status, as_of=status.checked_at)
