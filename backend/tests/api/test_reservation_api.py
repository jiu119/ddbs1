from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select

from app import expire_reservations
from app.core.time import utc_db_now
from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.models.reservation import Reservation
from app.services import loan_service, reservation_service
from tests.business_cases import create_loan, data, error, new_book, new_copy, reader_token, register_reader


CAMPUS_QUEUE = "/campuses/NORTH/reservations"


def borrower(case, suffix):
    registered = register_reader(case, suffix, "SOUTH", max_loans=1)
    return registered["reader"]["reader_id"], reader_token(case, registered["account"], "SOUTH")


def enqueue(case, reader, book_id, **kwargs):
    reader_id, token = reader
    return case.send(
        "POST", CAMPUS_QUEUE, actor=token, json={"reader_id": reader_id, "book_id": book_id}, **kwargs
    )


def ready(case, row, copy, **body):
    return case.send(
        "POST", f"{CAMPUS_QUEUE}/{row['reservation_id']}/ready", actor="NORTH",
        json={"copy_id": copy["copy_id"], **body},
    )


def test_fifo_tie_break_positions_roles_and_cancellation(catalog):
    first = borrower(catalog, "first")
    second = borrower(catalog, "second")
    _, book = new_book(catalog)
    book_id = book["book_id"]
    _, copy = new_copy(catalog, "NORTH", book_id, "copy")
    error(catalog.send("POST", CAMPUS_QUEUE, actor=first[1], json={
        "reader_id": second[0], "book_id": book_id,
    }), 403, "FORBIDDEN")
    error(enqueue(catalog, first, str(uuid4())), 404, "RESOURCE_NOT_FOUND")
    row_a = data(enqueue(catalog, first, book_id, key="enqueue-replay"), 201)["reservation"]
    assert row_a["queue_position"] == 1 and row_a["reader_home_campus_id"] == "SOUTH"
    assert row_a == data(enqueue(catalog, first, book_id, key="enqueue-replay"), 201)["reservation"]
    error(enqueue(catalog, first, book_id), 409, "ACTIVE_RESERVATION_EXISTS")
    row_b = data(enqueue(catalog, second, book_id), 201)["reservation"]
    assert row_b["queue_position"] == 2
    with catalog.sessions.begin() as session:
        for row in (row_a, row_b):
            session.get(Reservation, row["reservation_id"]).created_at = datetime(2026, 11, 30)

    head, tail = sorted([row_a, row_b], key=lambda row: row["reservation_id"])
    page = data(catalog.send("GET", CAMPUS_QUEUE, actor="NORTH", params={
        "book_id": book_id, "status": "WAITING", "page": 2, "page_size": 1,
    }))
    assert page["page_info"]["total"] == 2 and page["items"][0]["reservation_id"] == tail["reservation_id"]
    tail_owner = second[1] if tail["reader_id"] == second[0] else first[1]
    own = data(catalog.send("GET", "/readers/me/reservations", actor=tail_owner))["items"]
    assert len(own) == 1 and own[0]["queue_position"] == 2
    error(catalog.send("GET", CAMPUS_QUEUE, actor="EAST"), 403, "FORBIDDEN")
    error(catalog.send("GET", "/readers/me/reservations", actor="NORTH"), 403, "FORBIDDEN")
    error(ready(catalog, tail, copy), 409, "INVALID_STATE")
    error(catalog.send("POST", f"{CAMPUS_QUEUE}/{head['reservation_id']}/ready",
                       actor="EAST", json={"copy_id": copy["copy_id"]}), 403, "FORBIDDEN")
    _, other_book = new_book(catalog, "otherbook")
    _, wrong_book = new_copy(catalog, "NORTH", other_book["book_id"], "wrongbook")
    error(ready(catalog, head, wrong_book), 409, "NO_AVAILABLE_COPY")
    error(ready(catalog, head, copy, expires_at="2000-01-01T00:00:00Z"), 422, "VALIDATION_ERROR")
    allocated = data(ready(catalog, head, copy))
    assert allocated["inventory"]["status"] == "RESERVED" and allocated["reservation"]["queue_position"] is None
    assert datetime.fromisoformat(allocated["reservation"]["expires_at"]) - datetime.fromisoformat(
        allocated["reservation"]["ready_at"]
    ) == timedelta(hours=reservation_service.settings.reservation_hold_hours)
    tail_cancel = f"{CAMPUS_QUEUE}/{tail['reservation_id']}/cancel"
    head_owner = first[1] if tail_owner == second[1] else second[1]
    error(catalog.send("POST", tail_cancel, actor=head_owner), 403, "FORBIDDEN")
    assert data(catalog.send("GET", "/readers/me/reservations", actor=tail_owner))["items"][0]["queue_position"] == 1
    waiting_cancelled = data(catalog.send("POST", tail_cancel, actor=tail_owner))
    assert waiting_cancelled["inventory"] is None and waiting_cancelled["reservation"]["status"] == "CANCELLED"
    cancel_route = f"{CAMPUS_QUEUE}/{head['reservation_id']}/cancel"
    cancelled = data(catalog.send("POST", cancel_route, actor="NORTH", key="cancel-replay"))
    assert cancelled["inventory"]["status"] == "AVAILABLE"
    assert cancelled["reservation"]["status"] == "CANCELLED"
    assert cancelled == data(catalog.send("POST", cancel_route, actor="NORTH", key="cancel-replay"))
    assert data(enqueue(catalog, first, book_id), 201)["reservation"]["queue_position"] == 1


def test_fulfill_reuses_quota_and_rollback_is_atomic(catalog, monkeypatch):
    reader = borrower(catalog, "quota")
    _, book = new_book(catalog)
    _, held = new_copy(catalog, "NORTH", book["book_id"], "held")
    _, other = new_copy(catalog, "EAST", book["book_id"], "other")
    previous = data(create_loan(catalog, "EAST", reader[0], other["copy_id"], actor=reader[1]), 201)["loan"]
    row = data(enqueue(catalog, reader, book["book_id"]), 201)["reservation"]
    data(ready(catalog, row, held))
    fulfill = f"{CAMPUS_QUEUE}/{row['reservation_id']}/fulfill"
    error(catalog.send("POST", fulfill, actor="NORTH", key="fulfill-retry"), 422, "READER_NOT_ELIGIBLE")
    with catalog.sessions() as session:
        assert session.get(Reservation, row["reservation_id"]).status == "READY"
        assert session.get(Inventory, held["copy_id"]).status == "RESERVED"
    data(catalog.send("POST", f"/campuses/EAST/loans/{previous['loan_id']}/return", actor=reader[1]))

    implementation = loan_service.open_loan

    def flush_then_fail(*args):
        implementation(*args)
        raise RuntimeError("test failure after reservation and loan writes")

    with monkeypatch.context() as patch:
        patch.setattr(loan_service, "open_loan", flush_then_fail)
        error(catalog.send("POST", fulfill, actor="NORTH", key="fulfill-retry"), 500, "INTERNAL_ERROR")
    with catalog.sessions() as session:
        assert session.get(Reservation, row["reservation_id"]).active_flag == 1
        assert session.get(Inventory, held["copy_id"]).status == "RESERVED"
        assert session.scalar(select(Loan).where(Loan.copy_id == held["copy_id"])) is None
        assert session.get(IdempotencyRecord, ("RESERVATION_FULFILL", f"{catalog.prefix}-fulfill-retry")) is None
    done = data(catalog.send("POST", fulfill, actor="NORTH", key="fulfill-retry"))
    assert done["reservation"]["status"] == "FULFILLED"
    assert done["loan"]["reader_id"] == reader[0] and done["inventory"]["status"] == "BORROWED"
    assert done == data(catalog.send("POST", fulfill, actor="NORTH", key="fulfill-retry"))
    error(catalog.send("POST", fulfill, actor="NORTH"), 409, "INVALID_STATE")


def test_due_holds_are_reclaimed_by_critical_operations_and_runner(catalog, monkeypatch):
    owner = borrower(catalog, "expiryowner")
    newcomer = borrower(catalog, "newcomer")
    holds = []
    deadline = utc_db_now().replace(tzinfo=timezone.utc) + timedelta(minutes=10)
    for index in range(6):
        _, book = new_book(catalog, str(index))
        _, copy = new_copy(catalog, "NORTH", book["book_id"], f"expires-{index}")
        row = data(enqueue(catalog, owner, book["book_id"]), 201)["reservation"]
        decided = data(ready(catalog, row, copy, expires_at=deadline.isoformat()))["reservation"]
        assert datetime.fromisoformat(decided["expires_at"]) == deadline
        holds.append((book, copy, row))
    queued = data(enqueue(catalog, newcomer, holds[2][0]["book_id"]), 201)["reservation"]
    cutoff = deadline.replace(tzinfo=None)
    monkeypatch.setattr(reservation_service, "utc_db_now", lambda: cutoff)
    monkeypatch.setattr(loan_service, "utc_db_now", lambda: cutoff)
    monkeypatch.setattr(expire_reservations, "utc_db_now", lambda: cutoff)

    history = data(catalog.send("GET", "/readers/me/reservations", actor=owner[1], params={"status": "EXPIRED"}))
    assert history["page_info"]["total"] == 6
    assert data(catalog.send("GET", CAMPUS_QUEUE, actor="NORTH", params={"status": "READY"}))["items"] == []
    expired_id = holds[0][2]["reservation_id"]
    error(catalog.send("POST", f"{CAMPUS_QUEUE}/{expired_id}/fulfill", actor="NORTH"), 409, "RESERVATION_EXPIRED")
    with catalog.sessions() as session:
        assert session.get(Reservation, expired_id).status == "EXPIRED"
        assert session.get(Inventory, holds[0][1]["copy_id"]).status == "AVAILABLE"

    assert data(enqueue(catalog, owner, holds[1][0]["book_id"]), 201)["reservation"]["status"] == "WAITING"
    assert data(ready(catalog, queued, holds[2][1]))["reservation"]["status"] == "READY"
    borrowed = data(create_loan(catalog, "NORTH", newcomer[0], holds[3][1]["copy_id"], actor=newcomer[1]), 201)
    assert borrowed["inventory"]["status"] == "BORROWED"
    assert expire_reservations.expire_due_reservations(catalog.sessions, batch_size=1) == 2
    assert expire_reservations.expire_due_reservations(catalog.sessions, batch_size=1) == 0
    with catalog.sessions() as session:
        for _, _, old in holds:
            persisted = session.get(Reservation, old["reservation_id"])
            assert persisted.status == "EXPIRED" and persisted.active_flag is None
        assert session.get(Reservation, queued["reservation_id"]).status == "READY"
        assert session.get(Inventory, holds[3][1]["copy_id"]).status == "BORROWED"
        assert session.get(Inventory, holds[4][1]["copy_id"]).status == "AVAILABLE"
        assert session.get(Inventory, holds[5][1]["copy_id"]).status == "AVAILABLE"


def test_disabled_campus_blocks_new_reservations_and_allows_existing_work(catalog):
    reader = borrower(catalog, "closedcampus")
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "closedcampus")
    row = data(enqueue(catalog, reader, book["book_id"]), 201)["reservation"]
    data(catalog.send("PATCH", "/campuses/NORTH", json={"status": "DISABLED"}))
    error(enqueue(catalog, reader, book["book_id"]), 409, "ACTIVE_RESERVATION_EXISTS")
    _, new = new_book(catalog, "new")
    error(enqueue(catalog, reader, new["book_id"]), 409, "CAMPUS_DISABLED")
    data(ready(catalog, row, copy))
    assert data(catalog.send(
        "POST", f"{CAMPUS_QUEUE}/{row['reservation_id']}/fulfill", actor="NORTH"
    ))["reservation"]["status"] == "FULFILLED"


@pytest.mark.tidb
def test_concurrent_duplicate_enqueue_and_same_copy_allocation(tidb_sessions, build_catalog_case, monkeypatch):
    case = build_catalog_case(tidb_sessions)
    try:
        first = borrower(case, "racehead")
        second = borrower(case, "racetail")
        _, book = new_book(case)
        _, copy = new_copy(case, "NORTH", book["book_id"], "racecopy")
        gate = Barrier(2, timeout=10)
        real_create = reservation_service.create_reservation

        def start_creation(*args):
            gate.wait()
            return real_create(*args)

        with monkeypatch.context() as patch:
            patch.setattr(reservation_service, "create_reservation", start_creation)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(enqueue, case, first, book["book_id"]) for _ in range(2)]
                results = [future.result(timeout=30) for future in futures]
        assert sorted(result.status_code for result in results) == [201, 409]
        error(next(result for result in results if result.status_code == 409), 409, "ACTIVE_RESERVATION_EXISTS")
        head = data(next(result for result in results if result.status_code == 201), 201)["reservation"]
        tail = data(enqueue(case, second, book["book_id"]), 201)["reservation"]

        gate = Barrier(2, timeout=10)
        real_lock = loan_service.lock_copy_at_campus

        def start_allocation(*args):
            gate.wait()
            return real_lock(*args)

        with monkeypatch.context() as patch:
            patch.setattr(loan_service, "lock_copy_at_campus", start_allocation)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first_ready = pool.submit(ready, case, head, copy)
                second_ready = pool.submit(ready, case, tail, copy)
                assert data(first_ready.result(timeout=30))["reservation"]["reservation_id"] == head["reservation_id"]
                assert second_ready.result(timeout=30).status_code == 409
        with tidb_sessions() as session:
            assert session.get(Reservation, tail["reservation_id"]).status == "WAITING"
            assert session.scalars(select(Reservation).where(Reservation.copy_id == copy["copy_id"])).one().reservation_id == head["reservation_id"]
    finally:
        case.clean()
