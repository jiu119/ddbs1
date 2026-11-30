from typing import TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.errors import ApiError
from app.core.time import utc_db_now
from app.models.book import Book
from app.models.inventory import Inventory
from app.models.reader import Reader
from app.schemas.common import PageInfo, PageParams, VersionedPatch


T = TypeVar("T")


def paginate(session: Session, statement: Select[tuple[T]], params: PageParams) -> tuple[list[T], PageInfo]:
    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    offset = (params.page - 1) * params.page_size
    items = []
    if offset < total:
        items = list(session.scalars(statement.offset(offset).limit(params.page_size)))
    return items, PageInfo.from_total(params, total)


def update_versioned(
    session: Session, row: Book | Reader | Inventory, patch: VersionedPatch
) -> None:
    if row.version != patch.version:
        raise ApiError(409, "VERSION_CONFLICT", "数据已更新，请刷新后重试")
    for name, value in patch.changes().items():
        setattr(row, name, value)
    row.version += 1
    row.updated_at = utc_db_now()
    try:
        # ORM 的版本列把旧版本加入 UPDATE 的 WHERE 条件。
        session.flush()
    except StaleDataError:
        raise ApiError(409, "VERSION_CONFLICT", "数据已更新，请刷新后重试") from None
