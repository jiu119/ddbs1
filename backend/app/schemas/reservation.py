from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, BaseModel

from app.schemas.auth import CampusId
from app.schemas.common import ORMData, PageInfo, PageParams, UTCDatetime, WriteBody
from app.schemas.inventory import InventoryData
from app.schemas.loan import LoanData


class ReservationStatus(StrEnum):
    WAITING = "WAITING"
    READY = "READY"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class ReservationCreate(WriteBody):
    reader_id: UUID
    book_id: UUID


class ReservationReady(WriteBody):
    copy_id: UUID
    expires_at: AwareDatetime | None = None


class ReservationData(ORMData):
    reservation_id: UUID
    target_campus_id: CampusId
    book_id: UUID
    reader_id: UUID
    reader_home_campus_id: CampusId
    copy_id: UUID | None
    status: ReservationStatus
    queue_position: int | None = None
    ready_at: UTCDatetime | None
    expires_at: UTCDatetime | None
    version: int
    created_at: UTCDatetime


class ReservationResult(BaseModel):
    reservation: ReservationData


class ReservationReadyResult(ReservationResult):
    inventory: InventoryData


class ReservationCancelResult(ReservationResult):
    inventory: InventoryData | None


class ReservationFulfillResult(ReservationReadyResult):
    loan: LoanData


class PersonalReservationQuery(PageParams):
    status: ReservationStatus | None = None


class CampusReservationQuery(PersonalReservationQuery):
    book_id: UUID | None = None


class ReservationList(BaseModel):
    items: list[ReservationData]
    page_info: PageInfo
