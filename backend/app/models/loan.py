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


class Loan(Base):
    __tablename__ = "loan"
    __table_args__ = (
        UniqueConstraint("copy_id", "active_flag", name="uk_loan_active_copy"),
        Index(
            "idx_loan_campus_reader_status",
            "campus_id",
            "reader_id",
            "status",
            "borrowed_at",
        ),
        Index("idx_loan_reader_borrowed", "reader_id", "borrowed_at"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_bin",
            "comment": "借阅记录",
        },
    )

    loan_id: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    copy_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    reader_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    reader_home_campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    reader_name_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    reader_version: Mapped[int] = mapped_column(BigInteger, nullable=False)
    borrowed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'OPEN'")
    )
    return_operator_id: Mapped[str | None] = mapped_column(CHAR(36))
    active_flag: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        comment="活动借阅为 1，结束为 NULL",
    )
