from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.schemas.inventory import InventoryStatus
from app.schemas.reservation import ReservationStatus


def expired_ready(now: datetime):
    return and_(Reservation.status == ReservationStatus.READY, Reservation.expires_at <= now)


def unexpired_ready(now: datetime):
    return and_(
        Reservation.status == ReservationStatus.READY,
        or_(Reservation.expires_at.is_(None), Reservation.expires_at > now),
    )


def is_expired_ready(row: Reservation, now: datetime) -> bool:
    return row.status == ReservationStatus.READY and row.expires_at is not None and row.expires_at <= now


def matches_reserved_copy(row: Reservation, copy: Inventory | None) -> bool:
    return (
        copy is not None
        and copy.copy_id == row.copy_id
        and copy.book_id == row.book_id
        and copy.campus_id == row.target_campus_id
        and copy.status == InventoryStatus.RESERVED
    )


def release_reserved_copy(copy: Inventory, now: datetime) -> None:
    copy.status = InventoryStatus.AVAILABLE
    copy.updated_at = now


def _expire(session: Session, row: Reservation, copy: Inventory | None, now: datetime) -> None:
    row.status = ReservationStatus.EXPIRED
    row.active_flag = None
    row.version += 1
    if copy is not None and matches_reserved_copy(row, copy):
        release_reserved_copy(copy, now)
    session.flush()


def expire_reservation_if_due(
    session: Session, reservation_id: str, now: datetime
) -> bool:
    snapshot = session.get(Reservation, reservation_id)
    if snapshot is None or not is_expired_ready(snapshot, now):
        return False
    copy = None
    if snapshot.copy_id is not None:
        copy = session.get(Inventory, snapshot.copy_id, with_for_update=True, populate_existing=True)
    # READY 的副本绑定固定。涉及两张表的转换先锁副本，再锁预约。
    row = session.get(Reservation, reservation_id, with_for_update=True, populate_existing=True)
    if row is None or not is_expired_ready(row, now):
        return False
    _expire(session, row, copy, now)
    return True


def expire_reserved_copy(session: Session, copy: Inventory, now: datetime) -> None:
    """调用方持有副本锁。释放到期占用可以和下一次借出或分配一同提交。"""
    if copy.status != InventoryStatus.RESERVED:
        return
    row = session.scalars(
        select(Reservation)
        .where(
            Reservation.copy_id == copy.copy_id,
            Reservation.book_id == copy.book_id,
            Reservation.target_campus_id == copy.campus_id,
            expired_ready(now),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is not None:
        _expire(session, row, copy, now)
