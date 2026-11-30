from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr

from app.schemas.auth import CampusId
from app.schemas.common import NonBlank, ORMData, UTCDatetime, VersionedPatch, WriteBody


class ReaderStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    CLOSED = "CLOSED"


class ReaderCreate(WriteBody):
    home_campus_id: CampusId
    card_no: NonBlank = Field(max_length=32)
    name: NonBlank = Field(max_length=64)
    username: NonBlank = Field(min_length=3, max_length=64)
    initial_password: SecretStr = Field(min_length=8, max_length=64)
    email: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    status: ReaderStatus = ReaderStatus.ACTIVE
    max_loans: int = Field(default=10, ge=0, le=2**31 - 1)


class ReaderUpdate(VersionedPatch):
    non_nullable = frozenset({"status", "max_loans"})
    email: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    status: ReaderStatus | None = None
    max_loans: int | None = Field(default=None, ge=0, le=2**31 - 1)


class ReaderData(ORMData):
    reader_id: UUID
    home_campus_id: CampusId
    card_no: str
    name: str
    email: str | None
    phone: str | None
    status: ReaderStatus
    max_loans: int
    version: int
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ReaderResult(BaseModel):
    reader: ReaderData


class ReaderAccount(BaseModel):
    user_id: UUID
    username: str
    role: Literal["READER"] = "READER"


class ReaderAccountResult(ReaderResult):
    account: ReaderAccount
