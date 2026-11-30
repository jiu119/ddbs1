from datetime import datetime

from sqlalchemy import CHAR, DateTime, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class HotRankBatch(Base):
    __tablename__ = "hot_rank_batch"
    __table_args__ = {
        "mysql_engine": "InnoDB",
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_bin",
        "comment": "热门榜单批次",
    }

    rank_version: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    current_flag: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        unique=True,
        comment="当前榜单为 1，否则 NULL",
    )
