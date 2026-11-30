from uuid import UUID, uuid4

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import CAMPUSES
from app.core.errors import ApiError
from app.db.query import paginate, update_versioned
from app.models.book import Book
from app.models.inventory import Inventory
from app.schemas.inventory import (
    BookHolding,
    InventoryCreate,
    InventoryData,
    InventoryList,
    InventoryQuery,
    InventoryResult,
    InventorySearchItem,
    InventorySearchQuery,
    InventorySearchResult,
    InventoryStatus,
    InventoryUpdate,
)
from app.services.campus_service import require_enabled_campus


FLOW_STATUSES = {
    InventoryStatus.BORROWED, InventoryStatus.RESERVED, InventoryStatus.IN_TRANSIT
}


def holdings_by_book(
    session: Session, book_ids: list[str], campus_id: str | None
) -> dict[str, list[BookHolding]]:
    campuses = (campus_id,) if campus_id is not None else CAMPUSES
    summaries = {
        book_id: {campus: BookHolding(campus_id=campus) for campus in campuses}
        for book_id in book_ids
    }
    if not summaries:
        return {}

    # 按架位再分组可以保留完整架位值，无须拼接、截断或逐个书目查询。
    statement = (
        select(
            Inventory.book_id,
            Inventory.campus_id,
            Inventory.shelf_location,
            func.count(),
            func.sum(case((Inventory.status == InventoryStatus.AVAILABLE, 1), else_=0)),
            func.sum(case((Inventory.status == InventoryStatus.IN_TRANSIT, 1), else_=0)),
        )
        .where(
            Inventory.book_id.in_(book_ids),
            Inventory.campus_id.in_(campuses),
            Inventory.status != InventoryStatus.LOST,
        )
        .group_by(Inventory.book_id, Inventory.campus_id, Inventory.shelf_location)
    )
    for book_id, campus, shelf, total, available, in_transit in session.execute(statement):
        summary = summaries[book_id][campus]
        summary.total += total
        summary.available += int(available)
        summary.in_transit += int(in_transit)
        if shelf:
            summary.shelf_locations.append(shelf)

    for by_campus in summaries.values():
        for summary in by_campus.values():
            summary.shelf_locations.sort()
    return {book_id: list(by_campus.values()) for book_id, by_campus in summaries.items()}


def search_inventory(session: Session, query: InventorySearchQuery) -> InventorySearchResult:
    statement = select(Book)
    if query.book_id is not None:
        statement = statement.where(Book.book_id == str(query.book_id))
    if query.q is not None:
        statement = statement.where(
            or_(Book.title.icontains(query.q, autoescape=True), Book.author.icontains(query.q, autoescape=True))
        )
    books, page = paginate(session, statement.order_by(Book.title, Book.book_id), query)
    holdings = holdings_by_book(session, [book.book_id for book in books], query.campus_id)
    return InventorySearchResult(
        items=[
            InventorySearchItem(
                book_id=book.book_id, title=book.title, author=book.author, campuses=holdings[book.book_id]
            )
            for book in books
        ],
        page_info=page,
    )


def list_inventory(session: Session, campus_id: str, query: InventoryQuery) -> InventoryList:
    statement = select(Inventory).where(Inventory.campus_id == campus_id)
    if query.book_id is not None:
        statement = statement.where(Inventory.book_id == str(query.book_id))
    if query.status is not None:
        statement = statement.where(Inventory.status == query.status)
    rows, page = paginate(session, statement.order_by(Inventory.barcode, Inventory.copy_id), query)
    return InventoryList(items=[InventoryData.model_validate(row) for row in rows], page_info=page)


def create_inventory(session: Session, campus_id: str, body: InventoryCreate) -> InventoryResult:
    require_enabled_campus(session, campus_id)
    if session.get(Book, str(body.book_id)) is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "书目不存在")
    copy = Inventory(copy_id=str(uuid4()), campus_id=campus_id, **body.model_dump(mode="json"))
    session.add(copy)
    session.flush()
    return InventoryResult(inventory=InventoryData.model_validate(copy))


def update_inventory(
    session: Session, campus_id: str, copy_id: UUID, patch: InventoryUpdate
) -> InventoryResult:
    copy = session.get(Inventory, str(copy_id))
    if copy is None or copy.campus_id != campus_id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "校区馆藏副本不存在")
    if patch.status is not None and copy.status in FLOW_STATUSES:
        raise ApiError(409, "INVALID_STATE", "流通中的副本不能直接修改状态")
    update_versioned(session, copy, patch)
    return InventoryResult(inventory=InventoryData.model_validate(copy))
