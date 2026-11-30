from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import authentication_error, require_campus_access, token_subject
from app.db.session import get_db
from app.schemas.auth import CampusId, Role, UserContext
from app.services.auth_service import load_current_user


DatabaseSession = Annotated[Session, Depends(get_db)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=80)]
bearer = HTTPBearer(auto_error=False, scheme_name="BearerAuth", bearerFormat="JWT")


def get_current_user(
    session: DatabaseSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> UserContext:
    if credentials is None:
        raise authentication_error()
    return load_current_user(session, token_subject(credentials.credentials))


CurrentUser = Annotated[UserContext, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[UserContext], UserContext]:
    def authorize(user: CurrentUser) -> UserContext:
        if user.role not in roles:
            raise ApiError(403, "FORBIDDEN", "当前角色无权执行此操作")
        return user

    return authorize


SystemAdmin = Annotated[UserContext, Depends(require_roles(Role.SYS_ADMIN))]
Librarian = Annotated[UserContext, Depends(require_roles(Role.LIBRARIAN))]
ReaderUser = Annotated[UserContext, Depends(require_roles(Role.READER))]


def get_campus_librarian(campus_id: CampusId, user: Librarian) -> UserContext:
    require_campus_access(user, campus_id)
    return user


CampusLibrarian = Annotated[UserContext, Depends(get_campus_librarian)]
