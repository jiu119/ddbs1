import base64
import hashlib
import hmac
from datetime import timedelta
from secrets import token_bytes
from uuid import UUID

import jwt

from app.core.config import settings
from app.core.errors import ApiError
from app.core.time import utc_now
from app.schemas.auth import Role, TokenData, UserContext


PASSWORD_SCHEME = "pbkdf2_sha256"
PASSWORD_ITERATIONS = 600_000
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "ddbs"
JWT_AUDIENCE = "ddbs-api"


def _password_digest(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    digest = _password_digest(password, salt, PASSWORD_ITERATIONS)
    salt_b64 = base64.b64encode(salt).decode("ascii")
    digest_b64 = base64.b64encode(digest).decode("ascii")
    return f"{PASSWORD_SCHEME}${PASSWORD_ITERATIONS}${salt_b64}${digest_b64}"


def verify_password(password: str, encoded: str | None) -> bool:
    if encoded is None:
        # 缺失账户也做一次派生，避免不存在账户时走近乎无成本的分支。
        _password_digest(password, bytes(16), PASSWORD_ITERATIONS)
        return False

    try:
        scheme, rounds, salt_b64, digest_b64 = encoded.split("$")
        iterations = int(rounds)
        salt = base64.b64decode(salt_b64, validate=True)
        digest = base64.b64decode(digest_b64, validate=True)
    except ValueError:
        return False

    if (
        scheme != PASSWORD_SCHEME
        or not 1 <= iterations <= 2_000_000
        or not salt
        or len(digest) != 32
    ):
        return False
    return hmac.compare_digest(_password_digest(password, salt, iterations), digest)


def authentication_error(code: str = "UNAUTHENTICATED", message: str = "请提供有效的登录令牌") -> ApiError:
    return ApiError(401, code, message, headers={"WWW-Authenticate": "Bearer"})


def require_campus_access(user: UserContext, campus_id: str) -> None:
    if campus_id not in user.campus_scope:
        raise ApiError(403, "FORBIDDEN", "无权管理该校区")


def require_reader_self(user: UserContext, reader_id: UUID) -> None:
    if user.role != Role.READER or user.reader_id != reader_id:
        raise ApiError(403, "FORBIDDEN", "只能操作本人读者记录")


def _jwt_key() -> str:
    secret = settings.jwt_secret
    if secret is None or len(secret.strip().encode("utf-8")) < 32:
        raise ApiError(503, "AUTH_UNAVAILABLE", "认证服务暂不可用")
    return secret


def initial_password_fingerprint(password: str) -> str:
    message = b"ddbs:idempotency:initial-password\0" + password.encode("utf-8")
    return hmac.new(_jwt_key().encode("utf-8"), message, hashlib.sha256).hexdigest()


def issue_access_token(user: UserContext) -> TokenData:
    now = utc_now().replace(microsecond=0)
    expires_at = now + timedelta(minutes=settings.jwt_expire_minutes)
    claims = {
        "sub": str(user.user_id),
        "role": user.role.value,
        "home_campus_id": user.home_campus_id,
        "campus_scope": user.campus_scope,
        "iat": now,
        "exp": expires_at,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }
    token = jwt.encode(claims, _jwt_key(), algorithm=JWT_ALGORITHM)
    return TokenData(access_token=token, expires_at=expires_at, user=user)


def token_subject(token: str) -> UUID:
    key = _jwt_key()
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise authentication_error() from None
