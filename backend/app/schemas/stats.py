from datetime import datetime, timedelta, timezone
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.core.config import settings
from app.schemas.auth import CampusId


def _parse_report_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    raise ValueError("请提供带时区的日期时间")


def _as_report_utc(value: datetime) -> datetime:
    try:
        utc = value.astimezone(timezone.utc)
    except OverflowError:
        raise ValueError("时间超出可存储范围") from None
    if utc.year < 1000:
        raise ValueError("时间超出可存储范围")
    return utc


ReportInstant = Annotated[AwareDatetime, BeforeValidator(_parse_report_datetime), AfterValidator(_as_report_utc)]


def validate_window(start: datetime, end: datetime) -> None:
    if end <= start:
        raise ValueError("统计开始时间必须早于结束时间")
    if end - start > timedelta(days=settings.stats_max_days):
        raise ValueError(f"统计时间范围不能超过 {settings.stats_max_days} 天")


class StatsWindow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_at: ReportInstant = Field(alias="from")
    to_at: ReportInstant = Field(alias="to")

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        validate_window(self.from_at, self.to_at)
        return self


class StatsOverviewQuery(StatsWindow):
    campus_id: CampusId | None = None


class CampusOverview(BaseModel):
    campus_id: CampusId
    total_copies: int
    available_copies: int
    open_loans: int


class StatsOverview(BaseModel):
    total_books: int
    total_copies: int
    available_copies: int
    open_loans: int
    active_reservations: int
    campuses: list[CampusOverview]


class PopularBook(BaseModel):
    book_id: UUID
    title: str
    loan_count: int


class CirculationStats(BaseModel):
    loan_count: int
    return_count: int
    unique_readers: int
    active_loans: int
    hot_books: list[PopularBook]
