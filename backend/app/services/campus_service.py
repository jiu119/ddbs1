from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.campus import Campus
from app.schemas.campus import CampusData, CampusList, CampusResult, CampusStatus, CampusUpdate


def list_campuses(session: Session) -> CampusList:
    rows = session.scalars(select(Campus).order_by(Campus.sort_order, Campus.campus_id))
    return CampusList(items=[CampusData.model_validate(row) for row in rows])


def _lock_campus(session: Session, campus_id: str) -> Campus:
    campus = session.get(Campus, campus_id, with_for_update=True, populate_existing=True)
    if campus is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "校区不存在")
    return campus


def require_enabled_campus(session: Session, campus_id: str) -> None:
    # 新办业务与停用校区争用同一行，直到所属事务提交。
    if _lock_campus(session, campus_id).status != CampusStatus.ENABLED:
        raise ApiError(409, "CAMPUS_DISABLED", "校区已停用，不能办理新业务")


def update_campus(session: Session, campus_id: str, patch: CampusUpdate) -> CampusResult:
    campus = _lock_campus(session, campus_id)
    for name, value in patch.changes().items():
        setattr(campus, name, value)
    session.flush()
    return CampusResult(campus=CampusData.model_validate(campus))
