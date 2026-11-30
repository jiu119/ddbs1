from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import Select, and_, func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.core.security import require_reader_self
from app.core.time import utc_db_now
from app.db.query import paginate
from app.db.session import write_transaction
from app.models.book import Book
from app.models.reader import Reader
from app.models.reservation import Reservation
from app.schemas.auth import Role, UserContext
from app.schemas.inventory import InventoryData, InventoryStatus
from app.schemas.reader import ReaderStatus
from app.schemas.reservation import (
    CampusReservationQuery,
    PersonalReservationQuery,
    ReservationCancelResult,
    ReservationCreate,
    ReservationData,
    ReservationFulfillResult,
    ReservationList,
    ReservationReady,
    ReservationReadyResult,
    ReservationResult,
    ReservationStatus,
)
from app.services import loan_service
from app.services.campus_service import require_enabled_campus
from app.services.reservation_expiry import (
    expire_reservation_if_due,
    expire_reserved_copy,
    expired_ready,
    is_expired_ready,
    matches_reserved_copy,
    release_reserved_copy,
    unexpired_ready,
)


ACTIVE_CONFLICT = ("ACTIVE_RESERVATION_EXISTS", "此校区已有该书目的有效预约")
ACTIVE_RESERVATION_DUPLICATE_KEYS = {
    "uk_reservation_active": ACTIVE_CONFLICT,
    "reservation.reader_id, reservation.target_campus_id, reservation.book_id, reservation.active_flag": ACTIVE_CONFLICT,
}


def _waiters(campus_id: str, book_id: str):
    return (
        Reservation.target_campus_id == campus_id,
        Reservation.book_id == book_id,
        Reservation.status == ReservationStatus.WAITING,
    )


def _lock_book_queue(session: Session, book_id: str) -> None:
    # 创建和分配使用同一书目行作队列协调锁。
    if session.get(Book, book_id, with_for_update=True, populate_existing=True) is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "书目不存在")


def _reservation(session: Session, campus_id: str, reservation_id: UUID, *, lock: bool = False) -> Reservation:
    row = session.get(Reservation, str(reservation_id), with_for_update=lock, populate_existing=lock)
    if row is None or row.target_campus_id != campus_id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "目标校区预约不存在")
    return row


def _render(row: Reservation, now: datetime, position: int | None = None) -> ReservationData:
    result = ReservationData.model_validate(row)
    if is_expired_ready(row, now):
        result.status = ReservationStatus.EXPIRED
    if result.status == ReservationStatus.WAITING:
        result.queue_position = position
    return result


def create_reservation(session: Session, campus_id: str, body: ReservationCreate) -> ReservationResult:
    reader = session.get(Reader, str(body.reader_id), with_for_update=True, populate_existing=True)
    if reader is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "读者不存在")
    if reader.status != ReaderStatus.ACTIVE:
        raise ApiError(422, "READER_NOT_ELIGIBLE", "读者当前不可预约")

    book_id = str(body.book_id)
    now = utc_db_now()
    active_scope = (
        Reservation.reader_id == reader.reader_id,
        Reservation.target_campus_id == campus_id,
        Reservation.book_id == book_id,
        Reservation.active_flag == 1,
    )
    expired_id = session.scalar(
        select(Reservation.reservation_id).where(*active_scope, expired_ready(now))
    )
    if expired_id is not None:
        expire_reservation_if_due(session, expired_id, now)
    if session.scalar(
        select(Reservation.reservation_id).where(*active_scope).with_for_update()
    ) is not None:
        raise ApiError(409, *ACTIVE_CONFLICT)

    _lock_book_queue(session, book_id)
    require_enabled_campus(session, campus_id)
    row = Reservation(
        reservation_id=str(uuid4()),
        target_campus_id=campus_id,
        book_id=book_id,
        reader_id=reader.reader_id,
        reader_home_campus_id=reader.home_campus_id,
        status=ReservationStatus.WAITING,
        active_flag=1,
        created_at=utc_db_now(),
    )
    session.add(row)
    session.flush()
    preceding = session.scalars(
        select(Reservation.reservation_id)
        .where(
            *_waiters(campus_id, book_id),
            or_(
                Reservation.created_at < row.created_at,
                and_(Reservation.created_at == row.created_at, Reservation.reservation_id < row.reservation_id),
            ),
        )
        .with_for_update()
    ).all()
    return ReservationResult(reservation=_render(row, row.created_at, len(preceding) + 1))


def ready_reservation(
    session: Session, campus_id: str, reservation_id: UUID, body: ReservationReady
) -> ReservationReadyResult:
    snapshot = _reservation(session, campus_id, reservation_id)
    book_id = snapshot.book_id
    copy = loan_service.lock_copy_at_campus(session, campus_id, body.copy_id)
    if copy.book_id != book_id:
        raise ApiError(409, "NO_AVAILABLE_COPY", "副本与预约书目不匹配")
    expire_reserved_copy(session, copy, utc_db_now())
    if copy.status != InventoryStatus.AVAILABLE:
        raise ApiError(409, "NO_AVAILABLE_COPY", "副本当前不可分配")

    _lock_book_queue(session, book_id)
    head = session.scalar(
        select(Reservation)
        .where(*_waiters(campus_id, book_id))
        .order_by(Reservation.created_at, Reservation.reservation_id)
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if head is None or head.reservation_id != str(reservation_id):
        raise ApiError(409, "INVALID_STATE", "只能就绪该校区该书目的队首等待预约")

    now = utc_db_now()
    deadline = now + timedelta(hours=settings.reservation_hold_hours)
    if body.expires_at is not None:
        deadline = body.expires_at.astimezone(timezone.utc).replace(tzinfo=None)
    if deadline <= now:
        raise ApiError(422, "VALIDATION_ERROR", "取书截止时间必须晚于当前时间")

    head.status = ReservationStatus.READY
    head.copy_id = copy.copy_id
    head.ready_at = now
    head.expires_at = deadline
    head.version += 1
    copy.status = InventoryStatus.RESERVED
    copy.updated_at = now
    session.flush()
    return ReservationReadyResult(reservation=_render(head, now), inventory=InventoryData.model_validate(copy))


def require_cancel_access(session: Session, campus_id: str, reservation_id: UUID, user: UserContext) -> None:
    if user.role == Role.READER:
        row = _reservation(session, campus_id, reservation_id)
        require_reader_self(user, UUID(row.reader_id))


def _reject_expired(row: Reservation, now: datetime) -> None:
    if row.status == ReservationStatus.EXPIRED or is_expired_ready(row, now):
        raise ApiError(409, "RESERVATION_EXPIRED", "预约取书期限已过")


@contextmanager
def settle_expired_rejection(session: Session, reservation_id: UUID):
    try:
        yield
    except ApiError as error:
        if error.code == "RESERVATION_EXPIRED":
            # 失败的履约或取消已回滚。独立提交确实到期的库存释放。
            with write_transaction(session):
                expire_reservation_if_due(session, str(reservation_id), utc_db_now())
        raise


def cancel_reservation(session: Session, campus_id: str, reservation_id: UUID) -> ReservationCancelResult:
    snapshot = _reservation(session, campus_id, reservation_id)
    copy = None
    if snapshot.status == ReservationStatus.READY and snapshot.copy_id is not None:
        copy = loan_service.lock_copy_at_campus(session, campus_id, UUID(snapshot.copy_id))

    row = _reservation(session, campus_id, reservation_id, lock=True)
    now = utc_db_now()
    _reject_expired(row, now)
    inventory = None
    if row.status == ReservationStatus.READY:
        if copy is None or not matches_reserved_copy(row, copy):
            raise ApiError(409, "INVALID_STATE", "预约绑定已变化，请刷新后重试")
        release_reserved_copy(copy, now)
    elif row.status != ReservationStatus.WAITING:
        raise ApiError(409, "INVALID_STATE", "当前预约不可取消")

    row.status = ReservationStatus.CANCELLED
    row.active_flag = None
    row.version += 1
    session.flush()
    if copy is not None:
        inventory = InventoryData.model_validate(copy)
    return ReservationCancelResult(reservation=_render(row, now), inventory=inventory)


def fulfill_reservation(session: Session, campus_id: str, reservation_id: UUID) -> ReservationFulfillResult:
    snapshot = _reservation(session, campus_id, reservation_id)
    _reject_expired(snapshot, utc_db_now())
    if snapshot.status != ReservationStatus.READY or snapshot.copy_id is None:
        raise ApiError(409, "INVALID_STATE", "只有就绪预约可以履约")

    reader = loan_service.lock_eligible_reader(session, UUID(snapshot.reader_id))
    copy = loan_service.lock_copy_at_campus(session, campus_id, UUID(snapshot.copy_id))
    row = _reservation(session, campus_id, reservation_id, lock=True)
    now = utc_db_now()
    _reject_expired(row, now)
    if row.status != ReservationStatus.READY or not matches_reserved_copy(row, copy):
        raise ApiError(409, "INVALID_STATE", "预约已处理或副本状态已变化")

    row.status = ReservationStatus.FULFILLED
    row.active_flag = None
    row.version += 1
    result = loan_service.open_loan(session, reader, copy)
    return ReservationFulfillResult(reservation=_render(row, now), loan=result.loan, inventory=result.inventory)


def _queue_positions(session: Session, rows: list[Reservation]) -> dict[str, int]:
    waiting = [row for row in rows if row.status == ReservationStatus.WAITING]
    if not waiting:
        return {}
    scopes = {(row.target_campus_id, row.book_id) for row in waiting}
    ranked = (
        select(
            Reservation.reservation_id,
            func.row_number().over(
                partition_by=(Reservation.target_campus_id, Reservation.book_id),
                order_by=(Reservation.created_at, Reservation.reservation_id),
            ).label("position"),
        )
        .where(
            Reservation.status == ReservationStatus.WAITING,
            tuple_(Reservation.target_campus_id, Reservation.book_id).in_(sorted(scopes)),
        )
        .subquery()
    )
    return dict(session.execute(
        select(ranked.c.reservation_id, ranked.c.position)
        .where(ranked.c.reservation_id.in_([row.reservation_id for row in waiting]))
    ).tuples().all())


def _list_reservations(
    session: Session, statement: Select[tuple[Reservation]], query: PersonalReservationQuery
) -> ReservationList:
    now = utc_db_now()
    if query.status == ReservationStatus.EXPIRED:
        statement = statement.where(or_(Reservation.status == ReservationStatus.EXPIRED, expired_ready(now)))
    elif query.status == ReservationStatus.READY:
        statement = statement.where(unexpired_ready(now))
    elif query.status is not None:
        statement = statement.where(Reservation.status == query.status)
    rows, page = paginate(session, statement, query)
    positions = _queue_positions(session, rows)
    return ReservationList(
        items=[_render(row, now, positions.get(row.reservation_id)) for row in rows], page_info=page
    )


def list_campus_reservations(session: Session, campus_id: str, query: CampusReservationQuery) -> ReservationList:
    statement = select(Reservation).where(Reservation.target_campus_id == campus_id)
    if query.book_id is not None:
        statement = statement.where(Reservation.book_id == str(query.book_id))
    return _list_reservations(session, statement.order_by(Reservation.created_at, Reservation.reservation_id), query)


def list_personal_reservations(session: Session, reader_id: UUID, query: PersonalReservationQuery) -> ReservationList:
    statement = (
        select(Reservation).where(Reservation.reader_id == str(reader_id))
        .order_by(Reservation.created_at.desc(), Reservation.reservation_id.desc())
    )
    return _list_reservations(session, statement, query)
