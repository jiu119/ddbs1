from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.models.book import Book
from app.models.idempotency import IdempotencyRecord
from app.services.idempotency_service import execute_idempotent


pytestmark = pytest.mark.tidb


@pytest.fixture
def isolated_write(tidb_sessions):
    nonce = uuid4()
    book_id = str(nonce)
    key = f"pytest-{nonce.hex}"

    def run(session, *, fail=False):
        def create_book(db):
            db.add(Book(book_id=book_id, isbn=nonce.hex[:20], title="阶段 01 事务测试"))
            db.flush()
            if fail:
                raise RuntimeError("rollback after business write")
            return {"book_id": book_id}

        return execute_idempotent(
            session,
            operation="TEST_PHASE01_BOOK",
            key=key,
            actor_id="pytest",
            target={"book_id": book_id},
            payload={"title": "阶段 01 事务测试"},
            status_code=201,
            action=create_book,
        )

    try:
        yield run, book_id, key
    finally:
        with tidb_sessions.begin() as session:
            session.execute(delete(Book).where(Book.book_id == book_id))
            session.execute(
                delete(IdempotencyRecord)
                .where(IdempotencyRecord.operation == "TEST_PHASE01_BOOK")
                .where(IdempotencyRecord.idempotency_key == key)
            )


def test_tidb_atomic_rollback_and_replay(tidb_sessions, isolated_write):
    run, book_id, key = isolated_write
    with tidb_sessions() as session, pytest.raises(RuntimeError, match="rollback after business write"):
        run(session, fail=True)
    with tidb_sessions() as session:
        assert session.get(Book, book_id) is None
        assert session.get(IdempotencyRecord, ("TEST_PHASE01_BOOK", key)) is None
        assert not run(session).replayed
    with tidb_sessions() as session:
        replay = run(session)
        assert replay.replayed and replay.status_code == 201
        assert replay.data == {"book_id": book_id}


def test_tidb_concurrent_requests_use_one_business_write(tidb_sessions, isolated_write):
    run, book_id, _ = isolated_write
    ready = Barrier(2, timeout=10)

    def worker():
        with tidb_sessions() as session:
            ready.wait()
            return run(session)

    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(worker) for _ in range(2)]
        results = [future.result(timeout=25) for future in futures]

    assert sorted(result.replayed for result in results) == [False, True]
    assert all(result.status_code == 201 for result in results)
    assert all(result.data == {"book_id": book_id} for result in results)
    with tidb_sessions() as session:
        assert session.scalars(select(Book).where(Book.book_id == book_id)).one().book_id == book_id
