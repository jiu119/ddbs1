from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.auth import CampusId
from app.schemas.common import NonBlank, ORMData, PageInfo, PageParams, UTCDatetime, VersionedPatch, WriteBody


class InventoryStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    BORROWED = "BORROWED"
    RESERVED = "RESERVED"
    IN_TRANSIT = "IN_TRANSIT"
    MAINTENANCE = "MAINTENANCE"
    LOST = "LOST"


class BookHolding(BaseModel):
    campus_id: CampusId
    total: int = 0
    available: int = 0
    in_transit: int = 0
    shelf_locations: list[str] = Field(default_factory=list)


class InventoryCreate(WriteBody):
    book_id: UUID
    barcode: NonBlank = Field(max_length=32)
    shelf_location: str | None = Field(default=None, max_length=64)
    status: Literal["AVAILABLE", "MAINTENANCE"] = "AVAILABLE"


class InventoryUpdate(VersionedPatch):
    non_nullable = frozenset({"status"})
    shelf_location: str | None = Field(default=None, max_length=64)
    status: Literal["MAINTENANCE", "LOST", "AVAILABLE"] | None = None


class InventoryData(ORMData):
    copy_id: UUID
    book_id: UUID
    campus_id: CampusId
    barcode: str
    status: InventoryStatus
    shelf_location: str | None
    version: int
    created_at: UTCDatetime
    updated_at: UTCDatetime


class InventoryResult(BaseModel):
    inventory: InventoryData


class InventoryQuery(PageParams):
    book_id: UUID | None = None
    status: InventoryStatus | None = None


class InventoryList(BaseModel):
    items: list[InventoryData]
    page_info: PageInfo


class InventorySearchQuery(PageParams):
    book_id: UUID | None = None
    q: NonBlank | None = Field(default=None, max_length=200)
    campus_id: CampusId | None = None


class InventorySearchItem(BaseModel):
    book_id: UUID
    title: str
    author: str | None
    campuses: list[BookHolding]


class InventorySearchResult(BaseModel):
    items: list[InventorySearchItem]
    page_info: PageInfo
