from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import CAMPUSES
from app.core.errors import ApiError
from app.core.time import utc_db_now
from app.models.book import Book
from app.models.campus import Campus
from app.models.hot_rank_batch import HotRankBatch
from app.models.hot_rank_item import HotRankItem
from app.schemas.hot_rank import HotRankData, HotRankItemData, HotRankQuery, HotRankRebuild, HotRankRebuildResult
from app.services.stats_service import loans_by_book


def _current_batch_query():
    return select(HotRankBatch).where(HotRankBatch.current_flag == 1)


def get_current_hot_rank(session: Session, query: HotRankQuery) -> HotRankData:
    batch = session.scalar(_current_batch_query())
    if batch is None:
        return HotRankData(rank_version=None, period_start=None, period_end=None, items=[])

    if query.campus_id is None:
        rows = session.execute(
            select(HotRankItem, Book.title, Book.author)
            .join(Book, Book.book_id == HotRankItem.book_id)
            .where(HotRankItem.rank_version == batch.rank_version)
            .order_by(HotRankItem.rank_no)
            .limit(query.limit)
        )
        items = [
            HotRankItemData(
                rank_no=item.rank_no, book_id=item.book_id, title=title, author=author,
                loan_count=item.loan_count, score=item.score,
            )
            for item, title, author in rows
        ]
    else:
        rows = loans_by_book(session, batch.period_start, batch.period_end, query.limit, query.campus_id)
        items = [
            HotRankItemData(
                rank_no=rank, book_id=book_id, title=title, author=author, loan_count=count, score=count
            )
            for rank, (book_id, title, author, count) in enumerate(rows, 1)
        ]
    return HotRankData(
        rank_version=batch.rank_version,
        period_start=batch.period_start,
        period_end=batch.period_end,
        items=items,
    )


def _lock_publication(session: Session) -> None:
    # 固定校区字典行在首次发布前就存在，协调所有重建请求。
    if session.get(Campus, CAMPUSES[0], with_for_update=True, populate_existing=True) is None:
        raise ApiError(503, "DB_UNAVAILABLE", "请先初始化校区字典")


def rebuild_hot_rank(session: Session, body: HotRankRebuild) -> HotRankRebuildResult:
    start = body.period_start.replace(tzinfo=None)
    end = body.period_end.replace(tzinfo=None)
    rows = loans_by_book(session, start, end, body.limit)

    _lock_publication(session)
    # 鉴权和统计可能已建立快照，以当前读找到前一个发布者的批次。
    previous = session.scalar(_current_batch_query().with_for_update().execution_options(populate_existing=True))
    if previous is not None:
        previous.current_flag = None
        session.flush()

    batch = HotRankBatch(
        rank_version=str(uuid4()), period_start=start, period_end=end,
        generated_at=utc_db_now(), current_flag=1,
    )
    session.add(batch)
    session.add_all([
        HotRankItem(
            rank_version=batch.rank_version, rank_no=rank, book_id=book_id,
            loan_count=count, score=Decimal(count),
        )
        for rank, (book_id, _, _, count) in enumerate(rows, 1)
    ])
    session.flush()
    return HotRankRebuildResult(
        rank_version=batch.rank_version, item_count=len(rows), generated_at=batch.generated_at
    )
