from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, SecretStr


CampusId = Literal["NORTH", "EAST", "SOUTH"]


class Role(StrEnum):
    READER = "READER"
    LIBRARIAN = "LIBRARIAN"
    SYS_ADMIN = "SYS_ADMIN"


class UserContext(BaseModel):
    user_id: UUID
    username: str
    role: Role
    home_campus_id: CampusId
    campus_scope: list[CampusId]
    reader_id: UUID | None


class LoginRequest(BaseModel):
    home_campus_id: CampusId
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=64)


class TokenData(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_at: AwareDatetime
    user: UserContext


class CurrentUserData(BaseModel):
    user: UserContext


class ChangePasswordRequest(BaseModel):
    current_password: SecretStr = Field(min_length=8, max_length=64)
    new_password: SecretStr = Field(min_length=8, max_length=64)


class ChangePasswordData(BaseModel):
    user_id: UUID
    password_changed: Literal[True] = True
    requires_relogin: Literal[True] = True
