from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


TIDB_SESSION_INIT = "SET SESSION time_zone = '+00:00', tidb_txn_mode = 'pessimistic'"


engine: Engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=settings.db_pool_recycle,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=30,
    hide_parameters=True,
    connect_args={
        "connect_timeout": settings.db_connect_timeout,
        "init_command": TIDB_SESSION_INIT,
    },
)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
)


def get_db() -> Iterator[Session]:
    """FastAPI 请求会话，关闭时回滚尚未提交的事务。"""
    with SessionLocal() as session:
        yield session


@contextmanager
def write_transaction(session: Session) -> Iterator[Session]:
    """提交调用方的用例事务，允许其会话已因鉴权查询开启事务。"""
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise


@contextmanager
def session_scope() -> Iterator[Session]:
    """为独立脚本或任务分配会话及写入边界。"""
    with SessionLocal() as session, write_transaction(session):
        yield session


def check_connection() -> dict:
    started_at = perf_counter()
    try:
        with engine.connect() as connection:
            version = connection.execute(text("SELECT VERSION()")).scalar_one()
        return {
            "status": "UP",
            "tidb_version": str(version),
            "latency_ms": round((perf_counter() - started_at) * 1000, 2),
            "error": None,
        }
    except SQLAlchemyError as exc:
        return {
            "status": "DOWN",
            "tidb_version": None,
            "latency_ms": round((perf_counter() - started_at) * 1000, 2),
            "error": type(exc).__name__,
        }


def dispose_engine() -> None:
    engine.dispose()
