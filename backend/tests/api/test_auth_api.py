from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import create_app
from app.api.v1 import nodes
from app.core import security
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import require_campus_access, require_reader_self
from app.core.time import utc_now
from app.db.session import get_db
from app.models.app_user import AppUser
from app.schemas.auth import UserContext


TEST_PASSWORD = "test-first-password"
NEW_PASSWORD = "test-second-password"
TEST_SECRET = "stage-02-test-secret-for-jwt-with-at-least-thirty-two-bytes"
ACCOUNT_ID = "10000000-0000-4000-8000-000000000001"
READER_ID = "20000000-0000-4000-8000-000000000010"


@pytest.fixture
def jwt_settings(monkeypatch):
    config = Settings.from_env({"DDBS_JWT_SECRET": TEST_SECRET})
    monkeypatch.setattr(security, "settings", config)
    return config


@pytest.fixture(scope="module")
def password_hash():
    return security.hash_password(TEST_PASSWORD)


@pytest.fixture
def account_sessions(password_hash):
    engine = create_engine(
        "sqlite+pysqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE TABLE app_user (
                    user_id CHAR(36) PRIMARY KEY, home_campus_id VARCHAR(16) NOT NULL,
                    username VARCHAR(64) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(20) NOT NULL, reader_id CHAR(36), status VARCHAR(16) NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with sessions.begin() as session:
            for index, (username, role, status) in enumerate(
                [
                    ("admin", "SYS_ADMIN", "ACTIVE"),
                    ("librarian", "LIBRARIAN", "ACTIVE"),
                    ("reader", "READER", "ACTIVE"),
                    ("disabled", "LIBRARIAN", "DISABLED"),
                ],
                start=1,
            ):
                session.add(
                    AppUser(
                        user_id=f"10000000-0000-4000-8000-{index:012d}",
                        home_campus_id="NORTH",
                        username=username,
                        password_hash=password_hash,
                        role=role,
                        reader_id=READER_ID if role == "READER" else None,
                        status=status,
                    )
                )
        yield sessions
    finally:
        engine.dispose()


def make_request(request_asgi, sessions):
    app = create_app()

    def session_dependency():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = session_dependency

    def send(method, path, *, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token is not None:
            headers = {**headers, "Authorization": f"Bearer {token}"}
        return request_asgi(app, method, f"/api/v1{path}", headers=headers, **kwargs)

    return send


@pytest.fixture
def auth_request(request_asgi, account_sessions, jwt_settings):
    return make_request(request_asgi, account_sessions)


def login(request, username="admin", password=TEST_PASSWORD, campus="NORTH"):
    return request(
        "POST", "/auth/login",
        json={"home_campus_id": campus, "username": username, "password": password},
    )


def signed_in(request, username="admin", password=TEST_PASSWORD, campus="NORTH"):
    result = login(request, username, password, campus)
    assert result.status_code == 200, result.text
    return result.json()["data"]


@pytest.mark.parametrize(
    "username, role, scope, reader_id",
    [
        ("admin", "SYS_ADMIN", ["NORTH", "EAST", "SOUTH"], None),
        ("librarian", "LIBRARIAN", ["NORTH"], None),
        ("reader", "READER", [], READER_ID),
    ],
)
def test_login_and_me_return_database_context(auth_request, username, role, scope, reader_id):
    data = signed_in(auth_request, username)
    user = data["user"]
    assert (user["role"], user["campus_scope"], user["reader_id"]) == (role, scope, reader_id)
    assert "password_hash" not in user
    assert data["token_type"] == "Bearer"
    response = auth_request("GET", "/auth/me", token=data["access_token"])
    assert response.status_code == 200
    assert response.json()["data"]["user"] == user


@pytest.mark.parametrize(
    "username, password, campus, status, code",
    [
        ("admin", "bad-password", "NORTH", 401, "INVALID_CREDENTIALS"),
        ("missing", TEST_PASSWORD, "NORTH", 401, "INVALID_CREDENTIALS"),
        ("admin", TEST_PASSWORD, "EAST", 401, "INVALID_CREDENTIALS"),
        ("disabled", TEST_PASSWORD, "NORTH", 403, "ACCOUNT_DISABLED"),
        ("disabled", "bad-password", "NORTH", 401, "INVALID_CREDENTIALS"),
    ],
)
def test_login_refuses_invalid_or_disabled_accounts(auth_request, username, password, campus, status, code):
    response = login(auth_request, username, password, campus)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_missing_expired_wrong_signature_and_malformed_tokens(auth_request):
    now = utc_now()
    claims = {
        "sub": ACCOUNT_ID, "iss": security.JWT_ISSUER, "aud": security.JWT_AUDIENCE,
        "exp": now + timedelta(minutes=15), "iat": now - timedelta(hours=1),
    }
    expired = jwt.encode({**claims, "exp": now - timedelta(seconds=1)}, TEST_SECRET, algorithm="HS256")
    forged = jwt.encode(claims, "another-signing-key-with-more-than-thirty-two-bytes", algorithm="HS256")
    wrong_audience = jwt.encode({**claims, "aud": "other-api"}, TEST_SECRET, algorithm="HS256")
    for token in (None, "invalid-token", expired, forged, wrong_audience):
        response = auth_request("GET", "/auth/me", token=token)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_missing_signing_key_fails_closed(auth_request, monkeypatch):
    monkeypatch.setattr(security, "settings", Settings.from_env({}))
    response = login(auth_request)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_UNAVAILABLE"


def test_change_password_rehashes_and_keeps_existing_token_valid(auth_request, account_sessions):
    token = signed_in(auth_request)["access_token"]
    for current, new, status, code in [
        ("incorrect-password", NEW_PASSWORD, 401, "INVALID_CURRENT_PASSWORD"),
        (TEST_PASSWORD, TEST_PASSWORD, 422, "PASSWORD_NOT_CHANGED"),
    ]:
        response = auth_request(
            "POST", "/auth/change-password", token=token,
            json={"current_password": current, "new_password": new},
        )
        assert response.status_code == status
        assert response.json()["error"]["code"] == code

    response = auth_request(
        "POST", "/auth/change-password", token=token,
        json={"current_password": TEST_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["data"] == {
        "user_id": ACCOUNT_ID, "password_changed": True, "requires_relogin": True,
    }
    assert auth_request("GET", "/auth/me", token=token).status_code == 200
    assert login(auth_request).status_code == 401
    assert login(auth_request, password=NEW_PASSWORD).status_code == 200
    with account_sessions() as session:
        assert security.verify_password(NEW_PASSWORD, session.get(AppUser, ACCOUNT_ID).password_hash)


def test_nodes_requires_current_admin_and_checks_disabled_accounts(auth_request, account_sessions, monkeypatch):
    def must_not_probe(*_, **__):
        pytest.fail("未授权请求触发了节点探测")

    monkeypatch.setattr(nodes, "get_cluster_status", must_not_probe)
    for username, status, code in [
        (None, 401, "UNAUTHENTICATED"),
        ("reader", 403, "FORBIDDEN"),
        ("librarian", 403, "FORBIDDEN"),
    ]:
        token = signed_in(auth_request, username)["access_token"] if username else None
        response = auth_request("GET", "/nodes", token=token)
        assert response.status_code == status
        assert response.json()["error"]["code"] == code

    admin = signed_in(auth_request)["access_token"]
    with account_sessions.begin() as session:
        session.get(AppUser, ACCOUNT_ID).role = "LIBRARIAN"
    assert auth_request("GET", "/nodes", token=admin).status_code == 403
    with account_sessions.begin() as session:
        session.get(AppUser, ACCOUNT_ID).status = "DISABLED"
    disabled = auth_request("GET", "/auth/me", token=admin)
    assert disabled.status_code == 403
    assert disabled.json()["error"]["code"] == "ACCOUNT_DISABLED"


def test_campus_and_reader_guards_use_authenticated_context(auth_request):
    librarian = UserContext.model_validate(signed_in(auth_request, "librarian")["user"])
    require_campus_access(librarian, "NORTH")
    with pytest.raises(ApiError, match="FORBIDDEN"):
        require_campus_access(librarian, "SOUTH")
    reader = UserContext.model_validate(signed_in(auth_request, "reader")["user"])
    require_reader_self(reader, UUID(READER_ID))
    with pytest.raises(ApiError, match="FORBIDDEN"):
        require_reader_self(reader, uuid4())


@pytest.mark.tidb
def test_seed_accounts_and_cluster_metadata_on_tidb(request_asgi, tidb_sessions, jwt_settings):
    request = make_request(request_asgi, tidb_sessions)
    admin = signed_in(request, "admin", "Admin@12345")
    librarian = signed_in(request, "lib_east", "Lib@12345", "EAST")
    reader = signed_in(request, "reader_south", "Reader@12345", "SOUTH")
    assert admin["user"]["role"] == "SYS_ADMIN"
    assert librarian["user"]["campus_scope"] == ["EAST"]
    assert reader["user"]["role"] == "READER" and reader["user"]["reader_id"]
    assert request("GET", "/nodes", token=librarian["access_token"]).status_code == 403
    response = request("GET", "/nodes", token=admin["access_token"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "UP" and "TiDB" in data["tidb_version"]
    assert data["store_count"] == len(data["stores"]) >= 1
    with tidb_sessions() as session:
        count = session.scalar(text("SELECT COUNT(DISTINCT REGION_ID) FROM information_schema.tikv_region_status"))
    assert data["region_count"] == count > 0


@pytest.mark.tidb
def test_concurrent_password_changes_use_latest_hash_on_tidb(
    request_asgi, tidb_sessions, jwt_settings, password_hash
):
    user_id = str(uuid4())
    username = f"stage02-{user_id}"
    with tidb_sessions.begin() as session:
        session.add(
            AppUser(
                user_id=user_id, username=username, home_campus_id="NORTH", role="LIBRARIAN",
                status="ACTIVE", password_hash=password_hash,
            )
        )
    try:
        request = make_request(request_asgi, tidb_sessions)
        token = signed_in(request, username)["access_token"]
        ready = Barrier(2, timeout=10)

        def change(new_password):
            ready.wait()
            result = request(
                "POST", "/auth/change-password", token=token,
                json={"current_password": TEST_PASSWORD, "new_password": new_password},
            )
            return new_password, result

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(change, (NEW_PASSWORD, "test-third-password")))
        assert sorted(result.status_code for _, result in results) == [200, 401]
        for password, result in results:
            attempt = login(request, username, password)
            if result.status_code == 200:
                assert attempt.status_code == 200
            else:
                assert result.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"
                assert attempt.status_code == 401
        assert login(request, username).status_code == 401
        assert request("GET", "/auth/me", token=token).status_code == 200
    finally:
        with tidb_sessions.begin() as session:
            session.delete(session.get(AppUser, user_id))
