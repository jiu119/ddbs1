from datetime import datetime

from sqlalchemy import BigInteger, CHAR, DateTime, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        Index("idx_inventory_book_campus_status", "book_id", "campus_id", "status"),
        Index("idx_inventory_campus_status", "campus_id", "status"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_bin",
            "comment": "馆藏副本",
        },
    )

    copy_id: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    book_id: Mapped[str] = mapped_column(CHAR(36), nullable=False)
    campus_id: Mapped[str] = mapped_column(String(16), nullable=False)
    barcode: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'AVAILABLE'")
    )
    shelf_location: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    __mapper_args__ = {"version_id_col": version}
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
