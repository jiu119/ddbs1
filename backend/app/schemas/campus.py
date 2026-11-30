from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.auth import CampusId
from app.schemas.common import NonBlank, ORMData, PatchBody


class CampusStatus(StrEnum):
    ENABLED = "ENABLED"
    DISABLED = "DISABLED"


class CampusUpdate(PatchBody):
    non_nullable = frozenset({"campus_name", "sort_order", "status"})
    campus_name: NonBlank | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=-(2**31), le=2**31 - 1)
    status: CampusStatus | None = None


class CampusData(ORMData):
    campus_id: CampusId
    campus_name: str
    status: CampusStatus
    sort_order: int


class CampusList(BaseModel):
    items: list[CampusData]


class CampusResult(BaseModel):
    campus: CampusData
