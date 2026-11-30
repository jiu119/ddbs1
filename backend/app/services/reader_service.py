from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import hash_password, require_campus_access, require_reader_self
from app.db.query import update_versioned
from app.models.app_user import AppUser
from app.models.reader import Reader
from app.schemas.auth import Role, UserContext
from app.schemas.reader import (
    ReaderAccount,
    ReaderAccountResult,
    ReaderCreate,
    ReaderData,
    ReaderResult,
    ReaderUpdate,
)
from app.services.campus_service import require_enabled_campus


def _get_reader(session: Session, reader_id: UUID) -> Reader:
    reader = session.get(Reader, str(reader_id))
    if reader is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "读者不存在")
    return reader


def get_reader(session: Session, reader_id: UUID, user: UserContext) -> ReaderResult:
    if user.role == Role.READER:
        require_reader_self(user, reader_id)
    reader = _get_reader(session, reader_id)
    if user.role == Role.LIBRARIAN:
        require_campus_access(user, reader.home_campus_id)
    return ReaderResult(reader=ReaderData.model_validate(reader))


def create_reader(session: Session, body: ReaderCreate) -> ReaderAccountResult:
    require_enabled_campus(session, body.home_campus_id)
    reader = Reader(
        reader_id=str(uuid4()),
        **body.model_dump(mode="json", exclude={"username", "initial_password"}),
    )
    account = AppUser(
        user_id=str(uuid4()),
        home_campus_id=body.home_campus_id,
        username=body.username,
        password_hash=hash_password(body.initial_password.get_secret_value()),
        role=Role.READER,
        reader_id=reader.reader_id,
    )
    session.add_all((reader, account))
    session.flush()
    return ReaderAccountResult(
        reader=ReaderData.model_validate(reader),
        account=ReaderAccount(user_id=account.user_id, username=account.username),
    )


def update_reader(session: Session, reader_id: UUID, patch: ReaderUpdate) -> ReaderResult:
    reader = _get_reader(session, reader_id)
    update_versioned(session, reader, patch)
    return ReaderResult(reader=ReaderData.model_validate(reader))
