from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Row, case, distinct, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import CAMPUSES
from app.core.time import utc_db_now
from app.models.book import Book
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.models.reservation import Reservation
from app.schemas.inventory import InventoryStatus
from app.schemas.reservation import ReservationStatus
from app.schemas.stats import CampusOverview, CirculationStats, PopularBook, StatsOverview, StatsOverviewQuery, StatsWindow
from app.services.loan_service import active_loan_filter
from app.services.reservation_expiry import unexpired_ready


def loans_by_book(
    session: Session,
    start: datetime,
    end: datetime,
    limit: int,
    campus_id: str | None = None,
) -> Sequence[Row[tuple[str, str, str | None, int]]]:
    count = func.count().label("loan_count")
    # 调拨会改变副本当前校区，借出归属取借阅记录上的历史校区。
    query = (
        select(Book.book_id, Book.title, Book.author, count)
        .select_from(Loan)
        .join(Inventory, Inventory.copy_id == Loan.copy_id)
        .join(Book, Book.book_id == Inventory.book_id)
        .where(Loan.borrowed_at >= start, Loan.borrowed_at < end)
        .group_by(Book.book_id, Book.title, Book.author)
        .order_by(count.desc(), Book.book_id)
        .limit(limit)
    )
    if campus_id is not None:
        query = query.where(Loan.campus_id == campus_id)
    return session.execute(query).all()


def get_overview(session: Session, query: StatsOverviewQuery) -> StatsOverview:
    start = query.from_at.replace(tzinfo=None)
    end = query.to_at.replace(tzinfo=None)
    now = utc_db_now()
    campuses = (query.campus_id,) if query.campus_id is not None else CAMPUSES

    inventory = {
        campus: (total, available, books)
        for campus, total, available, books in session.execute(
            select(
                Inventory.campus_id,
                func.count(),
                func.count(case((Inventory.status == InventoryStatus.AVAILABLE, 1))),
                func.count(distinct(Inventory.book_id)),
            )
            .where(Inventory.campus_id.in_(campuses), Inventory.status != InventoryStatus.LOST)
            .group_by(Inventory.campus_id)
        )
    }
    loans = dict(session.execute(
        select(Loan.campus_id, func.count())
        .where(
            Loan.campus_id.in_(campuses),
            Loan.borrowed_at >= start,
            Loan.borrowed_at < end,
            active_loan_filter(),
        )
        .group_by(Loan.campus_id)
    ).tuples().all())
    active_reservations = session.execute(
        select(func.count()).select_from(Reservation).where(
            Reservation.target_campus_id.in_(campuses),
            Reservation.created_at >= start,
            Reservation.created_at < end,
            or_(Reservation.status == ReservationStatus.WAITING, unexpired_ready(now)),
        )
    ).scalar_one()

    if query.campus_id is None:
        total_books = session.execute(select(func.count()).select_from(Book)).scalar_one()
    else:
        total_books = inventory.get(query.campus_id, (0, 0, 0))[2]
    breakdown = [
        CampusOverview(
            campus_id=campus,
            total_copies=inventory.get(campus, (0, 0, 0))[0],
            available_copies=inventory.get(campus, (0, 0, 0))[1],
            open_loans=loans.get(campus, 0),
        )
        for campus in campuses
    ]
    return StatsOverview(
        total_books=total_books,
        total_copies=sum(row.total_copies for row in breakdown),
        available_copies=sum(row.available_copies for row in breakdown),
        open_loans=sum(row.open_loans for row in breakdown),
        active_reservations=active_reservations,
        campuses=breakdown,
    )


def get_circulation(session: Session, campus_id: str, query: StatsWindow) -> CirculationStats:
    start = query.from_at.replace(tzinfo=None)
    end = query.to_at.replace(tzinfo=None)
    loan_count, unique_readers = session.execute(
        select(func.count(), func.count(distinct(Loan.reader_id))).where(
            Loan.campus_id == campus_id, Loan.borrowed_at >= start, Loan.borrowed_at < end,
        )
    ).one()
    return_count = session.execute(
        select(func.count()).select_from(Loan).where(
            Loan.campus_id == campus_id, Loan.returned_at >= start, Loan.returned_at < end,
        )
    ).scalar_one()
    active_loans = session.execute(
        select(func.count()).select_from(Loan).where(Loan.campus_id == campus_id, active_loan_filter())
    ).scalar_one()
    return CirculationStats(
        loan_count=loan_count,
        return_count=return_count,
        unique_readers=unique_readers,
        active_loans=active_loans,
        hot_books=[
            PopularBook(book_id=book_id, title=title, loan_count=count)
            for book_id, title, _, count in loans_by_book(session, start, end, 10, campus_id)
        ],
    )
