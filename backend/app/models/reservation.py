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


class Reservation(Base):
    __tablename__ = "reservation"
    __table_args__ = (
        UniqueConstraint(
            "reader_id",
            "target_campus_id",
            "book_id",
            "active_flag",
            name="uk_reservation_active",
        ),
        Index(
            "idx_reservation_queue",
            "target_campus_id",
            "book_id",
            "status",
            "created_at",
        ),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_bin",
            "comment": "预约记录",
        },
    )

    reservation_id: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    target_campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    book_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    reader_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    reader_home_campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    copy_id: Mapped[str | None] = mapped_column(CHAR(36))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'WAITING'")
    )
    ready_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    active_flag: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        comment="有效预约为 1，结束为 NULL",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
