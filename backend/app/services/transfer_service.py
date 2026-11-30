from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import require_campus_access
from app.core.time import utc_db_now
from app.models.inventory import Inventory
from app.models.transfer import Transfer
from app.schemas.auth import Role, UserContext
from app.schemas.inventory import InventoryData, InventoryStatus
from app.schemas.transfer import TransferCreate, TransferData, TransferResult, TransferStatus
from app.services.campus_service import require_enabled_campus
from app.services.reservation_expiry import expire_reserved_copy


ACTIVE_COPY_CONFLICT = ("INVALID_STATE", "副本已有在途调拨")
ACTIVE_TRANSFER_DUPLICATE_KEYS = {
    "uk_transfer_active_copy": ACTIVE_COPY_CONFLICT,
    "transfer.copy_id, transfer.active_flag": ACTIVE_COPY_CONFLICT,
}


def _get_transfer(session: Session, transfer_id: UUID, *, lock: bool = False) -> Transfer:
    row = session.get(Transfer, str(transfer_id), with_for_update=lock, populate_existing=lock)
    if row is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "调拨记录不存在")
    return row


def _get_copy(session: Session, copy_id: str, *, lock: bool = False) -> Inventory:
    copy = session.get(Inventory, copy_id, with_for_update=lock, populate_existing=lock)
    if copy is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "馆藏副本不存在")
    return copy


def _result(row: Transfer, copy: Inventory) -> TransferResult:
    return TransferResult(
        transfer=TransferData.model_validate(row),
        inventory=InventoryData.model_validate(copy),
    )


def _flush_result(session: Session, row: Transfer, copy: Inventory) -> TransferResult:
    session.flush()
    return _result(row, copy)


def create_transfer(session: Session, body: TransferCreate, user: UserContext) -> TransferResult:
    copy = _get_copy(session, str(body.copy_id), lock=True)
    source = copy.campus_id
    target = body.target_campus_id
    require_campus_access(user, source)
    if source == target:
        raise ApiError(422, "SAME_CAMPUS_TRANSFER", "源校区与目标校区必须不同")

    expire_reserved_copy(session, copy, utc_db_now())
    if copy.status != InventoryStatus.AVAILABLE:
        raise ApiError(409, "INVALID_STATE", "只有可借副本可以发起调拨")
    # 对向调拨按固定顺序取得两端校区的锁，停用与新办调拨同步判定。
    for campus_id in sorted((source, target)):
        require_enabled_campus(session, campus_id)

    now = utc_db_now()
    row = Transfer(
        transfer_id=str(uuid4()),
        source_campus_id=source,
        target_campus_id=target,
        copy_id=copy.copy_id,
        book_id=copy.book_id,
        requested_by=str(user.user_id),
        created_at=now,
        status=TransferStatus.IN_TRANSIT,
        active_flag=1,
    )
    copy.status = InventoryStatus.IN_TRANSIT
    copy.updated_at = now
    session.add(row)
    return _flush_result(session, row, copy)


def get_transfer(session: Session, transfer_id: UUID, user: UserContext) -> TransferResult:
    row = _get_transfer(session, transfer_id)
    if user.role == Role.LIBRARIAN and not {row.source_campus_id, row.target_campus_id}.intersection(
        user.campus_scope
    ):
        raise ApiError(403, "FORBIDDEN", "只有调拨两端校区的馆员可以查看")
    return _result(row, _get_copy(session, row.copy_id))


def require_transfer_access(
    session: Session, transfer_id: UUID, user: UserContext, side: Literal["source", "target"]
) -> None:
    row = _get_transfer(session, transfer_id)
    campus_id = row.source_campus_id if side == "source" else row.target_campus_id
    require_campus_access(user, campus_id)


def finish_transfer(
    session: Session, transfer_id: UUID, outcome: Literal[TransferStatus.COMPLETED, TransferStatus.CANCELLED]
) -> TransferResult:
    snapshot = _get_transfer(session, transfer_id)
    # 副本绑定固定。先锁定副本，再以当前读核对调拨；同一调拨只有一个终态能提交。
    copy = _get_copy(session, snapshot.copy_id, lock=True)
    row = _get_transfer(session, transfer_id, lock=True)
    if row.status != TransferStatus.IN_TRANSIT:
        raise ApiError(409, "INVALID_STATE", "调拨已经结束")
    if (
        copy.status != InventoryStatus.IN_TRANSIT
        or copy.campus_id != row.source_campus_id
        or copy.book_id != row.book_id
    ):
        raise ApiError(409, "INVALID_STATE", "调拨与副本状态不一致")

    now = utc_db_now()
    if outcome == TransferStatus.COMPLETED:
        copy.campus_id = row.target_campus_id
        copy.shelf_location = None
        row.completed_at = now
    else:
        row.cancelled_at = now
    row.status = outcome
    row.active_flag = None
    row.version += 1
    copy.status = InventoryStatus.AVAILABLE
    copy.updated_at = now
    return _flush_result(session, row, copy)
