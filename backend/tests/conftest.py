import asyncio
import os

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import TIDB_SESSION_INIT
from tests.business_cases import build_catalog_case, catalog, catalog_sessions, sqlite_catalog_sessions


@pytest.fixture
def request_asgi():
    def request(app, method, path, **kwargs):
        async def run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(run())

    return request


@pytest.fixture
def sqlite_sessions():
    engine = create_engine("sqlite+pysqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE TABLE idempotency_record (
                    operation VARCHAR(64) NOT NULL,
                    idempotency_key VARCHAR(80) NOT NULL,
                    request_hash CHAR(64) NOT NULL,
                    status VARCHAR(16) NOT NULL,
                    response_json JSON,
                    created_at DATETIME NOT NULL,
                    expires_at DATETIME NOT NULL,
                    PRIMARY KEY (operation, idempotency_key)
                )
                """
            )
            connection.exec_driver_sql("CREATE TABLE test_effect (value VARCHAR(80) NOT NULL UNIQUE)")
        yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def tidb_sessions():
    raw_url = os.getenv("DDBS_TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("需要配置独立的 DDBS_TEST_DATABASE_URL")

    url = make_url(raw_url)
    if not url.database or url.database == make_url(settings.database_url).database:
        pytest.fail("DDBS_TEST_DATABASE_URL 必须指向独立于业务数据库的测试库")

    engine = create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 5,
            "read_timeout": 15,
            "write_timeout": 15,
            "init_command": TIDB_SESSION_INIT,
        },
    )
    try:
        with engine.connect() as connection:
            version = connection.execute(text("SELECT VERSION()")).scalar_one()
            assert "tidb" in version.lower(), "集成测试要求连接真实 TiDB"
            connection.execute(text("SELECT 1 FROM idempotency_record LIMIT 1"))
        yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    finally:
        engine.dispose()
