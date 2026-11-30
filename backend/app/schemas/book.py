from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field

from app.schemas.auth import CampusId
from app.schemas.common import NonBlank, ORMData, PageInfo, PageParams, UTCDatetime, VersionedPatch, WriteBody
from app.schemas.inventory import BookHolding


def _keywords_fit_column(value: str) -> str:
    if len(value.encode("utf-8")) > 65535:
        raise ValueError("关键词超出 TEXT 字段可存储的 UTF-8 字节数")
    return value


Keywords = Annotated[str, AfterValidator(_keywords_fit_column)]


class BookCreate(WriteBody):
    isbn: NonBlank = Field(max_length=20)
    title: NonBlank = Field(max_length=200)
    author: str | None = Field(default=None, max_length=200)
    publisher: str | None = Field(default=None, max_length=200)
    published_on: date | None = None
    category: str | None = Field(default=None, max_length=64)
    keywords: Keywords | None = None


class BookUpdate(VersionedPatch):
    non_nullable = frozenset({"title"})
    title: NonBlank | None = Field(default=None, max_length=200)
    author: str | None = Field(default=None, max_length=200)
    publisher: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=64)
    keywords: Keywords | None = None


class BookData(ORMData):
    book_id: UUID
    isbn: str
    title: str
    author: str | None
    publisher: str | None
    published_on: date | None
    category: str | None
    keywords: str | None
    version: int
    created_at: UTCDatetime
    updated_at: UTCDatetime


class BookResult(BaseModel):
    book: BookData


class BookDetail(BookResult):
    holdings: list[BookHolding]


class BookQuery(PageParams):
    q: NonBlank | None = Field(default=None, max_length=200)
    isbn: NonBlank | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=64)
    campus_id: CampusId | None = None


class BookListItem(BookResult):
    total_copies: int
    available_copies: int


class BookList(BaseModel):
    items: list[BookListItem]
    page_info: PageInfo
