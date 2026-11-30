from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.auth import CampusId
from app.schemas.common import UTCDatetime, WriteBody
from app.schemas.stats import PopularBook, ReportInstant, validate_window


class HotRankQuery(BaseModel):
    campus_id: CampusId | None = None
    limit: int = Field(default=10, ge=1, le=50)


class HotRankItemData(PopularBook):
    rank_no: int
    author: str | None
    score: float


class HotRankData(BaseModel):
    rank_version: UUID | None
    period_start: UTCDatetime | None
    period_end: UTCDatetime | None
    items: list[HotRankItemData]


class HotRankRebuild(WriteBody):
    period_start: ReportInstant
    period_end: ReportInstant
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        validate_window(self.period_start, self.period_end)
        return self


class HotRankRebuildResult(BaseModel):
    rank_version: UUID
    item_count: int
    generated_at: UTCDatetime
