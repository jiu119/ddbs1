from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

from app.schemas.auth import CampusId
from app.schemas.common import ORMData, UTCDatetime, WriteBody
from app.schemas.inventory import InventoryData


class TransferStatus(StrEnum):
    IN_TRANSIT = "IN_TRANSIT"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TransferCreate(WriteBody):
    copy_id: UUID
    target_campus_id: CampusId


class TransferData(ORMData):
    transfer_id: UUID
    source_campus_id: CampusId
    target_campus_id: CampusId
    copy_id: UUID
    book_id: UUID
    status: TransferStatus
    requested_by: UUID
    created_at: UTCDatetime
    completed_at: UTCDatetime | None
    cancelled_at: UTCDatetime | None
    version: int


class TransferResult(BaseModel):
    transfer: TransferData
    inventory: InventoryData
