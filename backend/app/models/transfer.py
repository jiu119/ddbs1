from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CHAR,
    DateTime,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Transfer(Base):
    __tablename__ = "transfer"
    __table_args__ = (
        UniqueConstraint("copy_id", "active_flag", name="uk_transfer_active_copy"),
        Index("idx_transfer_source_status", "source_campus_id", "status"),
        Index("idx_transfer_target_status", "target_campus_id", "status"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_bin",
            "comment": "跨校区调拨",
        },
    )

    transfer_id: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    source_campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    target_campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    copy_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    book_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'IN_TRANSIT'")
    )
    requested_by: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    active_flag: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        comment="在途为 1，结束为 NULL",
    )
