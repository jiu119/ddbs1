from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.schemas.auth import CampusId
from app.schemas.common import ORMData, PageInfo, PageParams, UTCDatetime, WriteBody
from app.schemas.inventory import InventoryData


class LoanStatus(StrEnum):
    OPEN = "OPEN"
    OVERDUE = "OVERDUE"
    RETURNED = "RETURNED"


class LoanCreate(WriteBody):
    reader_id: UUID
    copy_id: UUID


class LoanData(ORMData):
    loan_id: UUID
    campus_id: CampusId
    copy_id: UUID
    reader_id: UUID
    reader_home_campus_id: CampusId
    reader_name_snapshot: str
    reader_version: int
    borrowed_at: UTCDatetime
    due_at: UTCDatetime
    returned_at: UTCDatetime | None
    status: LoanStatus
    return_operator_id: UUID | None


class LoanResult(BaseModel):
    loan: LoanData
    inventory: InventoryData


class PersonalLoanQuery(PageParams):
    status: LoanStatus | None = None


class CampusLoanQuery(PersonalLoanQuery):
    model_config = ConfigDict(populate_by_name=True)

    reader_id: UUID | None = None
    from_at: AwareDatetime | None = Field(default=None, alias="from")
    to_at: AwareDatetime | None = Field(default=None, alias="to")

    @model_validator(mode="after")
    def validate_time_range(self) -> Self:
        if self.from_at is not None and self.to_at is not None and self.from_at >= self.to_at:
            raise ValueError("from 必须早于 to")
        return self


class LoanList(BaseModel):
    items: list[LoanData]
    page_info: PageInfo
