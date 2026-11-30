from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier, Event, Lock
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import OperationalError

from app.models.hot_rank_batch import HotRankBatch
from app.models.hot_rank_item import HotRankItem
from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.models.reservation import Reservation
from app.services import hot_rank_service, stats_service
from tests.business_cases import (
    build_catalog_case,
    catalog,
    catalog_sessions,
    data,
    error,
    new_book,
    new_copy,
    reader_token,
    register_reader,
    sqlite_catalog_sessions,
)


OVERVIEW = "/stats/overview"
NORTH_FLOW = "/campuses/NORTH/stats/circulation"
CURRENT = "/hot-ranks/current"
REBUILD = "/admin/hot-ranks/rebuild"
WINDOW = {"from": "2026-11-01T08:00:00+08:00", "to": "2026-11-04T08:00:00+08:00"}
START = datetime(2026, 11, 1)
END = datetime(2026, 11, 4)
BEFORE = START - timedelta(microseconds=1)
INSIDE = START + timedelta(days=1)
PERIOD = {"period_start": "2026-11-01T00:00:00Z", "period_end": "2026-11-04T00:00:00Z"}
EMPTY_PERIOD = {"period_start": "2026-10-01T00:00:00Z", "period_end": "2026-10-04T00:00:00Z"}


def loan(copy_id, reader_id, borrowed, returned=None, campus="NORTH"):
    return Loan(
        loan_id=str(uuid4()), campus_id=campus, copy_id=copy_id, reader_id=reader_id,
        reader_home_campus_id="NORTH", reader_name_snapshot="测试读者", reader_version=1,
        borrowed_at=borrowed, due_at=borrowed + timedelta(days=30), returned_at=returned,
        status="RETURNED" if returned else "OPEN", active_flag=None if returned else 1,
    )


def reservation(book_id, reader_id, created, *, campus="NORTH", expires=None):
    return Reservation(
        reservation_id=str(uuid4()), target_campus_id=campus, book_id=book_id, reader_id=reader_id,
        reader_home_campus_id="NORTH", created_at=created, expires_at=expires,
        status="READY" if expires else "WAITING", active_flag=1,
    )


def test_overview_and_circulation_use_half_open_utc_windows(catalog, monkeypatch):
    case = catalog
    monkeypatch.setattr(stats_service, "utc_db_now", lambda: END)
    baseline = data(case.send("GET", OVERVIEW, params=WINDOW))
    north_window = {**WINDOW, "campus_id": "NORTH"}
    north_baseline = data(case.send("GET", OVERVIEW, params=north_window))
    book, other, _ = [new_book(case, suffix)[1] for suffix in ("book", "other", "no-copy")]
    first, second = [register_reader(case, suffix)["reader"]["reader_id"] for suffix in ("first", "second")]
    a = new_copy(case, "EAST", book["book_id"], "moved")[1]["copy_id"]
    b = new_copy(case, "NORTH", book["book_id"], "borrowed")[1]["copy_id"]
    c = new_copy(case, "NORTH", book["book_id"], "transit")[1]["copy_id"]
    d = new_copy(case, "NORTH", other["book_id"], "lost")[1]["copy_id"]
    with case.sessions.begin() as session:
        session.get(Inventory, b).status = "BORROWED"
        session.get(Inventory, c).status = "IN_TRANSIT"
        session.get(Inventory, d).status = "LOST"
        session.add_all([
            loan(a, first, BEFORE, START),
            loan(a, first, START, INSIDE),
            loan(a, second, INSIDE, END),
            loan(a, first, END, END + timedelta(days=1)),
            loan(a, second, INSIDE, END, campus="EAST"),
            loan(b, second, INSIDE),
            loan(d, first, BEFORE),
            reservation(book["book_id"], first, START),
            reservation(other["book_id"], first, INSIDE, expires=END + timedelta(days=1)),
            reservation(book["book_id"], second, INSIDE, expires=END),
            reservation(other["book_id"], second, END),
            reservation(other["book_id"], second, INSIDE, campus="EAST"),
            reservation(other["book_id"], first, BEFORE, campus="EAST"),
        ])

    overview = data(case.send("GET", OVERVIEW, params=WINDOW))
    assert [row["campus_id"] for row in overview["campuses"]] == ["NORTH", "EAST", "SOUTH"]
    assert overview["total_books"] == baseline["total_books"] + 3
    assert overview["total_copies"] == baseline["total_copies"] + 3
    assert overview["available_copies"] == baseline["available_copies"] + 1
    assert overview["open_loans"] == baseline["open_loans"] + 1
    assert overview["active_reservations"] == baseline["active_reservations"] + 3
    for field in ("total_copies", "available_copies", "open_loans"):
        assert overview[field] == sum(row[field] for row in overview["campuses"])

    north = data(case.send("GET", OVERVIEW, params=north_window))
    assert north["total_books"] == north_baseline["total_books"] + 1
    assert north["total_copies"] == north_baseline["total_copies"] + 2
    assert north["available_copies"] == north_baseline["available_copies"]
    assert north["active_reservations"] == north_baseline["active_reservations"] + 2
    assert north["campuses"] == [overview["campuses"][0]]

    flow = data(case.send("GET", NORTH_FLOW, actor="NORTH", params=WINDOW))
    assert flow == {
        "loan_count": 3, "return_count": 2, "unique_readers": 2, "active_loans": 2,
        "hot_books": [{"book_id": book["book_id"], "title": book["title"], "loan_count": 3}],
    }
    east = data(case.send("GET", "/campuses/EAST/stats/circulation", actor="EAST", params=WINDOW))
    assert (east["loan_count"], east["return_count"], east["unique_readers"], east["active_loans"]) == (1, 0, 1, 0)
    assert data(case.send("GET", "/campuses/SOUTH/stats/circulation", actor="SOUTH", params=WINDOW)) == {
        "loan_count": 0, "return_count": 0, "unique_readers": 0, "active_loans": 0, "hot_books": [],
    }


def test_stats_and_rank_validation_and_roles(catalog, monkeypatch):
    case = catalog
    error(case.send("GET", OVERVIEW, actor="NORTH", params=WINDOW), 403, "FORBIDDEN")
    error(case.send("GET", NORTH_FLOW, actor="EAST", params=WINDOW), 403, "FORBIDDEN")
    error(case.send("GET", NORTH_FLOW, params=WINDOW), 403, "FORBIDDEN")
    error(case.send("GET", CURRENT, actor=None), 401, "UNAUTHENTICATED")
    error(case.send("POST", REBUILD, actor="NORTH", json=PERIOD), 403, "FORBIDDEN")
    error(case.send("POST", REBUILD, key=False, json=PERIOD), 422, "VALIDATION_ERROR")
    for window in (
        {"from": WINDOW["from"]},
        {**WINDOW, "from": "2026-11-01T00:00:00"},
        {**WINDOW, "from": "1793491200"},
        {**WINDOW, "from": WINDOW["to"]},
        {"from": WINDOW["to"], "to": WINDOW["from"]},
        {**WINDOW, "to": "2028-11-04T00:00:00Z"},
        {**WINDOW, "from": "1000-01-01T00:00:00+08:00"},
    ):
        error(case.send("GET", OVERVIEW, params=window), 422, "VALIDATION_ERROR")
        error(case.send("GET", NORTH_FLOW, actor="NORTH", params=window), 422, "VALIDATION_ERROR")
    for limit in (0, 51):
        error(case.send("GET", CURRENT, params={"limit": limit}), 422, "VALIDATION_ERROR")
        error(case.send("POST", REBUILD, json={**PERIOD, "limit": limit}), 422, "VALIDATION_ERROR")
    error(case.send("POST", REBUILD, json={**PERIOD, "period_end": PERIOD["period_start"]}), 422, "VALIDATION_ERROR")
    error(case.send("POST", REBUILD, json={**PERIOD, "period_start": 1793491200}), 422, "VALIDATION_ERROR")

    def unavailable(*args):
        raise OperationalError(None, None, Exception(2003, "test connection failure"))

    monkeypatch.setattr(stats_service, "get_overview", unavailable)
    error(case.send("GET", OVERVIEW, params=WINDOW), 503, "DB_UNAVAILABLE")


@pytest.fixture
def rank_case(catalog):
    case = catalog
    with case.sessions.begin() as session:
        original = session.scalar(select(HotRankBatch).where(HotRankBatch.current_flag == 1))
        original_version = original.rank_version if original else None
        if original is not None:
            original.current_flag = None
    versions = set()
    guard = Lock()

    def publish(*, key=None, **changes):
        result = case.send("POST", REBUILD, key=key, json={**PERIOD, **changes})
        if result.status_code == 201:
            with guard:
                versions.add(data(result, 201)["rank_version"])
        return result

    try:
        yield case, publish
    finally:
        with case.sessions.begin() as session:
            session.execute(delete(HotRankItem).where(HotRankItem.rank_version.in_(versions)))
            session.execute(delete(HotRankBatch).where(HotRankBatch.rank_version.in_(versions)))
            if original_version is not None:
                session.get(HotRankBatch, original_version).current_flag = 1


def test_current_rank_ties_campus_filter_empty_and_replay(rank_case):
    case, publish = rank_case
    assert data(case.send("GET", CURRENT)) == {
        "rank_version": None, "period_start": None, "period_end": None, "items": [],
    }
    borrower = register_reader(case, "borrower")
    token = reader_token(case, borrower["account"], "NORTH")
    reader_id = borrower["reader"]["reader_id"]
    first, second, east = [new_book(case, suffix, author=None)[1] for suffix in ("first", "second", "east")]
    copies = [
        new_copy(case, campus, book["book_id"], f"copy-{index}")[1]
        for index, (campus, book) in enumerate(zip(("NORTH", "NORTH", "EAST"), (first, second, east)))
    ]
    with case.sessions.begin() as session:
        for copy, campus in zip(copies, ("NORTH", "NORTH", "EAST")):
            session.add(loan(copy["copy_id"], reader_id, START, INSIDE, campus=campus))
            if campus == "NORTH":
                session.add(loan(copy["copy_id"], reader_id, INSIDE, END, campus=campus))

    published = data(publish(key="publish", limit=2), 201)
    assert published["item_count"] == 2
    current = data(case.send("GET", CURRENT, actor=token))
    assert current["rank_version"] == published["rank_version"]
    assert (current["period_start"], current["period_end"]) == tuple(PERIOD.values())
    book_ids = sorted([first["book_id"], second["book_id"]])
    assert [item["book_id"] for item in current["items"]] == book_ids
    assert [item["rank_no"] for item in current["items"]] == [1, 2]
    assert all(item["author"] is None and item["loan_count"] == item["score"] == 2 for item in current["items"])
    assert isinstance(current["items"][0]["score"], (int, float))
    assert data(case.send("GET", CURRENT, params={"limit": 1}))["items"] == current["items"][:1]
    east_rank = data(case.send("GET", CURRENT, actor=token, params={"campus_id": "EAST"}))
    assert east_rank["rank_version"] == current["rank_version"]
    assert [(item["rank_no"], item["book_id"], item["loan_count"]) for item in east_rank["items"]] == [
        (1, east["book_id"], 1),
    ]

    empty = data(publish(**EMPTY_PERIOD), 201)
    assert empty["item_count"] == 0
    assert data(case.send("GET", CURRENT)) == {
        "rank_version": empty["rank_version"], **EMPTY_PERIOD, "items": [],
    }
    assert data(publish(
        key="publish", limit=2, period_start=WINDOW["from"], period_end=WINDOW["to"],
    ), 201) == published
    error(publish(key="publish", limit=1), 409, "IDEMPOTENCY_KEY_REUSED")
    with case.sessions() as session:
        assert session.get(HotRankBatch, published["rank_version"]).current_flag is None
        assert session.get(HotRankItem, (published["rank_version"], 2)).book_id == book_ids[1]
        assert session.get(HotRankBatch, empty["rank_version"]).current_flag == 1


def test_failed_rank_rebuild_rolls_back_batch_and_idempotency(rank_case, monkeypatch):
    case, publish = rank_case
    published = data(publish(**EMPTY_PERIOD), 201)
    book = new_book(case, "rollback")[1]
    copy = new_copy(case, "NORTH", book["book_id"], "rollback-copy")[1]
    reader_id = register_reader(case, "rollback-reader")["reader"]["reader_id"]
    with case.sessions.begin() as session:
        session.add(loan(copy["copy_id"], reader_id, START, INSIDE))

    rebuild = hot_rank_service.rebuild_hot_rank
    failed_version = None

    def fail_after_flush(session, body):
        nonlocal failed_version
        failed_version = str(rebuild(session, body).rank_version)
        raise RuntimeError("test failure after rank and item writes")

    with monkeypatch.context() as patch:
        patch.setattr(hot_rank_service, "rebuild_hot_rank", fail_after_flush)
        error(publish(key="recover"), 500, "INTERNAL_ERROR")

    assert failed_version is not None
    with case.sessions() as session:
        assert session.get(HotRankBatch, failed_version) is None
        assert session.get(HotRankItem, (failed_version, 1)) is None
        assert session.scalar(select(IdempotencyRecord).where(
            IdempotencyRecord.idempotency_key == f"{case.prefix}-recover",
        )) is None
    assert data(case.send("GET", CURRENT))["rank_version"] == published["rank_version"]
    assert data(publish(key="recover"), 201)["item_count"] == 1


@pytest.mark.parametrize("catalog_sessions", [pytest.param("tidb", marks=pytest.mark.tidb)], indirect=True)
def test_concurrent_rank_publication_is_atomic(rank_case, monkeypatch):
    case, publish = rank_case
    book = new_book(case, "parallel")[1]
    copy = new_copy(case, "NORTH", book["book_id"], "concurrent-copy")[1]
    reader_id = register_reader(case, "concurrent-reader")["reader"]["reader_id"]
    with case.sessions.begin() as session:
        session.add(loan(copy["copy_id"], reader_id, START, INSIDE))
    before_lock = Barrier(2, timeout=15)
    staged = Event()
    allow_commit = Event()
    lock = hot_rank_service._lock_publication
    rebuild = hot_rank_service.rebuild_hot_rank

    def concurrent_lock(session):
        before_lock.wait()
        lock(session)

    def inspect_before_commit(session, body):
        result = rebuild(session, body)
        if not staged.is_set():
            staged.set()
            assert allow_commit.wait(15)
        return result

    monkeypatch.setattr(hot_rank_service, "_lock_publication", concurrent_lock)
    monkeypatch.setattr(hot_rank_service, "rebuild_hot_rank", inspect_before_commit)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(publish, key=f"parallel-{index}") for index in range(2)]
        try:
            assert staged.wait(15)
            assert data(case.send("GET", CURRENT))["rank_version"] is None
        finally:
            allow_commit.set()
        published = [data(result.result(timeout=20), 201) for result in results]
    versions = {result["rank_version"] for result in published}
    assert len(versions) == 2
    with case.sessions() as session:
        current = list(session.scalars(select(HotRankBatch).where(HotRankBatch.current_flag == 1)))
        assert len(current) == 1 and current[0].rank_version in versions
        for version in versions:
            item = session.get(HotRankItem, (version, 1))
            assert item.book_id == book["book_id"] and item.loan_count == 1
    assert [item["book_id"] for item in data(case.send("GET", CURRENT))["items"]] == [book["book_id"]]
