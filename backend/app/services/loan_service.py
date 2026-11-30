from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.core.security import require_reader_self
from app.core.time import utc_db_now
from app.db.query import paginate
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.models.reader import Reader
from app.schemas.auth import Role, UserContext
from app.schemas.inventory import InventoryData, InventoryStatus
from app.schemas.loan import CampusLoanQuery, LoanCreate, LoanData, LoanList, LoanResult, LoanStatus, PersonalLoanQuery
from app.schemas.reader import ReaderStatus
from app.services.campus_service import require_enabled_campus
from app.services.reservation_expiry import expire_reserved_copy


ACTIVE_STATUSES = (LoanStatus.OPEN, LoanStatus.OVERDUE)
ACTIVE_COPY_CONFLICT = ("INVALID_STATE", "副本已有活动借阅")
ACTIVE_COPY_DUPLICATE_KEYS = {
    "uk_loan_active_copy": ACTIVE_COPY_CONFLICT,
    "loan.copy_id, loan.active_flag": ACTIVE_COPY_CONFLICT,
}


def active_loan_filter():
    return and_(Loan.status.in_(ACTIVE_STATUSES), Loan.returned_at.is_(None))


def lock_eligible_reader(session: Session, reader_id: UUID) -> Reader:
    """锁定读者，再以当前读校验其在所有校区的借阅额度。"""
    reader = session.get(Reader, str(reader_id), with_for_update=True, populate_existing=True)
    if reader is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "读者不存在")
    if reader.status != ReaderStatus.ACTIVE or reader.max_loans <= 0:
        raise ApiError(422, "READER_NOT_ELIGIBLE", "读者当前不可借阅")

    # 鉴权可能已建立快照，普通查询看不到刚由并发事务提交的借阅。
    active_ids = session.scalars(
        select(Loan.loan_id)
        .where(Loan.reader_id == reader.reader_id, active_loan_filter())
        .limit(reader.max_loans)
        .with_for_update()
    ).all()
    if len(active_ids) >= reader.max_loans:
        raise ApiError(422, "READER_NOT_ELIGIBLE", "读者已达到借阅额度")
    return reader


def lock_copy_at_campus(session: Session, campus_id: str, copy_id: UUID) -> Inventory:
    copy = session.get(Inventory, str(copy_id), with_for_update=True, populate_existing=True)
    if copy is None or copy.campus_id != campus_id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "校区馆藏副本不存在")
    return copy


def open_loan(session: Session, reader: Reader, copy: Inventory) -> LoanResult:
    """用已锁定并校验的读者和副本建单。事务由调用方提交。"""
    now = utc_db_now()
    loan = Loan(
        loan_id=str(uuid4()),
        campus_id=copy.campus_id,
        copy_id=copy.copy_id,
        reader_id=reader.reader_id,
        reader_home_campus_id=reader.home_campus_id,
        reader_name_snapshot=reader.name,
        reader_version=reader.version,
        borrowed_at=now,
        due_at=now + timedelta(days=settings.loan_days),
        status=LoanStatus.OPEN,
        active_flag=1,
    )
    copy.status = InventoryStatus.BORROWED
    copy.updated_at = now
    session.add(loan)
    session.flush()
    return LoanResult(loan=LoanData.model_validate(loan), inventory=InventoryData.model_validate(copy))


def create_loan(session: Session, campus_id: str, body: LoanCreate) -> LoanResult:
    reader = lock_eligible_reader(session, body.reader_id)
    copy = lock_copy_at_campus(session, campus_id, body.copy_id)
    expire_reserved_copy(session, copy, utc_db_now())
    if copy.status != InventoryStatus.AVAILABLE:
        raise ApiError(409, "INVALID_STATE", "副本当前不可借阅")
    require_enabled_campus(session, campus_id)
    return open_loan(session, reader, copy)


def _get_loan(session: Session, campus_id: str, loan_id: UUID, *, lock: bool = False) -> Loan:
    loan = session.get(Loan, str(loan_id), with_for_update=lock, populate_existing=lock)
    if loan is None or loan.campus_id != campus_id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "校区借阅记录不存在")
    return loan


def require_return_access(session: Session, campus_id: str, loan_id: UUID, user: UserContext) -> None:
    if user.role == Role.READER:
        # 所有人校验要先于幂等重放。借阅记录的读者和校区在建单后固定。
        loan = _get_loan(session, campus_id, loan_id)
        require_reader_self(user, UUID(loan.reader_id))


def return_loan(session: Session, campus_id: str, loan_id: UUID, operator_id: UUID) -> LoanResult:
    loan = _get_loan(session, campus_id, loan_id, lock=True)
    if loan.status == LoanStatus.RETURNED or loan.returned_at is not None:
        raise ApiError(409, "LOAN_ALREADY_RETURNED", "该借阅已归还")
    if loan.status not in ACTIVE_STATUSES:
        raise ApiError(409, "INVALID_STATE", "当前借阅状态不可归还")
    copy = lock_copy_at_campus(session, campus_id, UUID(loan.copy_id))
    if copy.status != InventoryStatus.BORROWED:
        raise ApiError(409, "INVALID_STATE", "副本当前不是借出状态")

    now = utc_db_now()
    loan.status = LoanStatus.RETURNED
    loan.returned_at = now
    loan.return_operator_id = str(operator_id)
    loan.active_flag = None
    copy.status = InventoryStatus.AVAILABLE
    copy.updated_at = now
    session.flush()
    return LoanResult(loan=LoanData.model_validate(loan), inventory=InventoryData.model_validate(copy))


def _listed_loan(row: Loan, now: datetime) -> LoanData:
    loan = LoanData.model_validate(row)
    if row.status == LoanStatus.RETURNED or row.returned_at is not None:
        loan.status = LoanStatus.RETURNED
    elif row.due_at <= now:
        loan.status = LoanStatus.OVERDUE
    else:
        loan.status = LoanStatus.OPEN
    return loan


def _list_loans(session: Session, statement: Select[tuple[Loan]], query: PersonalLoanQuery) -> LoanList:
    now = utc_db_now()
    if query.status == LoanStatus.OPEN:
        statement = statement.where(active_loan_filter(), Loan.due_at > now)
    elif query.status == LoanStatus.OVERDUE:
        statement = statement.where(active_loan_filter(), Loan.due_at <= now)
    elif query.status == LoanStatus.RETURNED:
        statement = statement.where(or_(Loan.status == LoanStatus.RETURNED, Loan.returned_at.is_not(None)))

    rows, page = paginate(session, statement.order_by(Loan.borrowed_at.desc(), Loan.loan_id.desc()), query)
    return LoanList(items=[_listed_loan(row, now) for row in rows], page_info=page)


def list_campus_loans(session: Session, campus_id: str, query: CampusLoanQuery) -> LoanList:
    statement = select(Loan).where(Loan.campus_id == campus_id)
    if query.reader_id is not None:
        statement = statement.where(Loan.reader_id == str(query.reader_id))
    if query.from_at is not None:
        statement = statement.where(Loan.borrowed_at >= query.from_at.astimezone(timezone.utc).replace(tzinfo=None))
    if query.to_at is not None:
        statement = statement.where(Loan.borrowed_at < query.to_at.astimezone(timezone.utc).replace(tzinfo=None))
    return _list_loans(session, statement, query)


def list_personal_loans(session: Session, reader_id: UUID, query: PersonalLoanQuery) -> LoanList:
    return _list_loans(session, select(Loan).where(Loan.reader_id == str(reader_id)), query)
