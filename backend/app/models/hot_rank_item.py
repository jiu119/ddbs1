from decimal import Decimal

from sqlalchemy import CHAR, Index, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class HotRankItem(Base):
    __tablename__ = "hot_rank_item"
    __table_args__ = (
        Index("idx_hot_rank_item_book", "book_id"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_bin",
            "comment": "热门榜单条目",
        },
    )

    rank_version: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    rank_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    loan_count: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
