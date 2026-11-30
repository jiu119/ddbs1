from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import DefaultClause, MetaData, create_engine, delete, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import security
from app.core.config import CAMPUSES, Settings
from app.db.session import get_db
from app.models.app_user import AppUser
from app.models.book import Book
from app.models.campus import Campus
from app.models.hot_rank_batch import HotRankBatch
from app.models.hot_rank_item import HotRankItem
from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.models.reader import Reader
from app.models.reservation import Reservation
from app.models.transfer import Transfer
from app.schemas.auth import UserContext
from main import create_app


PASSWORD = "stage-three-test-password"
ACTORS = {
    "admin": ("SYS_ADMIN", "NORTH", list(CAMPUSES)),
    "NORTH": ("LIBRARIAN", "NORTH", ["NORTH"]),
    "EAST": ("LIBRARIAN", "EAST", ["EAST"]),
    "SOUTH": ("LIBRARIAN", "SOUTH", ["SOUTH"]),
}


@pytest.fixture
def sqlite_catalog_sessions():
    engine = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata = MetaData()
    for model in (
        AppUser, Book, Campus, HotRankBatch, HotRankItem, IdempotencyRecord, Inventory,
        Loan, Reader, Reservation, Transfer,
    ):
        table = model.__table__.to_metadata(metadata)
        for column in table.columns:
            default = column.server_default
            if default is not None and str(default.arg) == "CURRENT_TIMESTAMP(6)":
                column.server_default = DefaultClause(text("CURRENT_TIMESTAMP"))
    try:
        metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False, expire_on_commit=False)
        with sessions.begin() as session:
            for index, campus in enumerate(CAMPUSES):
                session.add(Campus(campus_id=campus, campus_name=campus, sort_order=index))
        yield sessions
    finally:
        engine.dispose()


@pytest.fixture(params=["sqlite", pytest.param("tidb", marks=pytest.mark.tidb)])
def catalog_sessions(request):
    fixture = "tidb_sessions" if request.param == "tidb" else "sqlite_catalog_sessions"
    return request.getfixturevalue(fixture)


@pytest.fixture
def build_catalog_case(request_asgi, monkeypatch):
    monkeypatch.setattr(
        security, "settings",
        Settings.from_env({"DDBS_JWT_SECRET": "test-signing-key-for-stage-three-with-over-thirty-two-bytes"}),
    )

    def build(sessions):
        prefix = f"p3{uuid4().hex[:8]}"
        tokens = {}
        with sessions.begin() as session:
            old_campuses = {
                row.campus_id: (row.campus_name, row.sort_order, row.status)
                for row in session.scalars(select(Campus))
            }
            for actor, (role, campus, scope) in ACTORS.items():
                user_id = str(uuid4())
                username = f"{prefix}-{actor}"
                session.add(
                    AppUser(
                        user_id=user_id, home_campus_id=campus, role=role,
                        username=username, password_hash="unused-in-fixture",
                    )
                )
                tokens[actor] = security.issue_access_token(
                    UserContext(
                        user_id=user_id, username=username, home_campus_id=campus,
                        role=role, campus_scope=scope, reader_id=None,
                    )
                ).access_token

        app = create_app()

        def session_dependency():
            with sessions() as session:
                yield session

        app.dependency_overrides[get_db] = session_dependency

        def send(method, path, *, actor="admin", key=None, **kwargs):
            headers = {"Authorization": f"Bearer {tokens.get(actor, actor)}"} if actor else {}
            if key is not False and method in {"PATCH", "POST"}:
                headers["Idempotency-Key"] = f"{prefix}-{key or uuid4().hex}"
            return request_asgi(app, method, f"/api/v1{path}", headers=headers, **kwargs)

        def clean():
            with sessions.begin() as session:
                copy_ids = select(Inventory.copy_id).where(Inventory.barcode.startswith(prefix))
                session.execute(delete(Loan).where(Loan.copy_id.in_(copy_ids)))
                session.execute(delete(Transfer).where(Transfer.copy_id.in_(copy_ids)))
                book_ids = select(Book.book_id).where(Book.isbn.startswith(prefix))
                session.execute(delete(Reservation).where(Reservation.book_id.in_(book_ids)))
                for column in (Inventory.barcode, Book.isbn, AppUser.username, Reader.card_no):
                    session.execute(delete(column.class_).where(column.startswith(prefix)))
                session.execute(
                    delete(IdempotencyRecord).where(IdempotencyRecord.idempotency_key.startswith(prefix))
                )
                for campus_id, (name, order, status) in old_campuses.items():
                    row = session.get(Campus, campus_id)
                    row.campus_name, row.sort_order, row.status = name, order, status

        return SimpleNamespace(prefix=prefix, send=send, sessions=sessions, clean=clean)

    return build


@pytest.fixture
def catalog(catalog_sessions, build_catalog_case):
    case = build_catalog_case(catalog_sessions)
    try:
        yield case
    finally:
        case.clean()


def data(response, status=200):
    assert response.status_code == status, response.text
    return response.json()["data"]


def error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code


def reader_body(case, suffix="reader", campus="NORTH"):
    return {
        "home_campus_id": campus,
        "card_no": f"{case.prefix}-{suffix}",
        "username": f"{case.prefix}-{suffix}",
        "initial_password": PASSWORD,
        "name": "阶段三读者",
        "email": "reader@example.test",
    }


def new_book(case, suffix="1", **changes):
    body = {
        "isbn": f"{case.prefix}-{suffix}",
        "title": f"{case.prefix}_{suffix}",
        "author": "阶段三作者",
        "published_on": "2024-09-01",
        "category": case.prefix,
        **changes,
    }
    return body, data(case.send("POST", "/books", json=body), 201)["book"]


def new_copy(case, campus, book_id, suffix, **changes):
    body = {"book_id": book_id, "barcode": f"{case.prefix}-{suffix}", **changes}
    result = case.send("POST", f"/campuses/{campus}/inventory", actor=campus, json=body)
    return body, data(result, 201)["inventory"]


def register_reader(case, suffix, campus="NORTH", **changes):
    body = {**reader_body(case, suffix, campus), **changes}
    return data(case.send("POST", "/readers", json=body), 201)


def reader_token(case, account, campus):
    return data(case.send("POST", "/auth/login", actor=None, json={
        "home_campus_id": campus, "username": account["username"], "password": PASSWORD,
    }))["access_token"]


def create_loan(case, campus, reader_id, copy_id, **options):
    return case.send("POST", f"/campuses/{campus}/loans", json={
        "reader_id": reader_id, "copy_id": copy_id,
    }, **options)
