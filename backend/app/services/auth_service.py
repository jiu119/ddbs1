from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import CAMPUSES
from app.core.errors import ApiError
from app.core.security import authentication_error, hash_password, issue_access_token, verify_password
from app.db.session import write_transaction
from app.models.app_user import AppUser
from app.schemas.auth import (
    ChangePasswordData,
    ChangePasswordRequest,
    LoginRequest,
    Role,
    TokenData,
    UserContext,
)


def _account_context(account: AppUser) -> UserContext:
    if account.status != "ACTIVE":
        raise ApiError(403, "ACCOUNT_DISABLED", "账户已停用")

    role = Role(account.role)
    campus_scope = []
    if role == Role.SYS_ADMIN:
        campus_scope = list(CAMPUSES)
    elif role == Role.LIBRARIAN:
        campus_scope = [account.home_campus_id]

    return UserContext(
        user_id=account.user_id,
        username=account.username,
        role=role,
        home_campus_id=account.home_campus_id,
        campus_scope=campus_scope,
        reader_id=account.reader_id if role == Role.READER else None,
    )


def log_in(session: Session, credentials: LoginRequest) -> TokenData:
    account = session.scalar(
        select(AppUser).where(
            AppUser.home_campus_id == credentials.home_campus_id,
            AppUser.username == credentials.username,
        )
    )
    encoded = account.password_hash if account is not None else None
    if not verify_password(credentials.password.get_secret_value(), encoded) or account is None:
        raise authentication_error("INVALID_CREDENTIALS", "用户名、密码或所属校区错误")
    return issue_access_token(_account_context(account))


def load_current_user(session: Session, user_id: UUID) -> UserContext:
    # JWT 主体标识账户，权限与账户有效性始终读取数据库的当前值。
    account = session.get(AppUser, str(user_id))
    if account is None:
        raise authentication_error()
    return _account_context(account)


def change_password(
    session: Session, user_id: UUID, credentials: ChangePasswordRequest
) -> ChangePasswordData:
    current_password = credentials.current_password.get_secret_value()
    new_password = credentials.new_password.get_secret_value()
    with write_transaction(session):
        account = session.get(AppUser, str(user_id), with_for_update=True, populate_existing=True)
        if account is None:
            raise authentication_error()
        _account_context(account)
        if not verify_password(current_password, account.password_hash):
            raise authentication_error("INVALID_CURRENT_PASSWORD", "当前密码错误")
        if current_password == new_password:
            raise ApiError(422, "PASSWORD_NOT_CHANGED", "新密码必须与当前密码不同")
        account.password_hash = hash_password(new_password)
    return ChangePasswordData(user_id=user_id)
