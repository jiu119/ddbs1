from datetime import datetime, timezone
from typing import Annotated, Any, ClassVar, Generic, TypeVar

from fastapi import Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.time import utc_now


DataT = TypeVar("DataT")
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class WriteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PatchBody(WriteBody):
    non_nullable: ClassVar[frozenset[str]] = frozenset()

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True, exclude={"version"})

    @model_validator(mode="after")
    def validate_changes(self):
        changes = self.changes()
        if not changes:
            raise ValueError("至少提供一个可更新字段")
        for field in self.non_nullable.intersection(changes):
            if changes[field] is None:
                raise ValueError(f"{field} 不可为空")
        return self


class VersionedPatch(PatchBody):
    version: int = Field(ge=1, le=2**63 - 1)


class ORMData(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ResponseMeta(BaseModel):
    request_id: str
    as_of: datetime | None = None


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorInfo
    meta: ResponseMeta


class SuccessResponse(BaseModel, Generic[DataT]):
    data: DataT
    meta: ResponseMeta


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class PageInfo(BaseModel):
    page: int
    page_size: int
    total: int
    has_more: bool

    @classmethod
    def from_total(cls, params: PageParams, total: int) -> "PageInfo":
        return cls(
            page=params.page,
            page_size=params.page_size,
            total=total,
            has_more=params.page * params.page_size < total,
        )


def response_meta(request: Request, as_of: datetime | str | None = None) -> ResponseMeta:
    return ResponseMeta.model_validate({"request_id": request.state.request_id, "as_of": as_of})


def success_response(
    request: Request,
    data: DataT,
    *,
    as_of: datetime | str | None = None,
) -> SuccessResponse[DataT]:
    return SuccessResponse(data=data, meta=response_meta(request, as_of or utc_now()))
