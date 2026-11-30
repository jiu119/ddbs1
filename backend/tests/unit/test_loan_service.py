from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select

from app.models.inventory import Inventory
from app.models.loan import Loan
from app.services import loan_service
from tests.business_cases import create_loan, error, new_book, new_copy, register_reader


def race_borrows(case, monkeypatch, function_name, jobs):
    gate = Barrier(2, timeout=10)
    original = getattr(loan_service, function_name)

    def wait_then_lock(*args):
        gate.wait()
        return original(*args)

    def borrow(job):
        campus, reader_id, copy_id = job
        return create_loan(case, campus, reader_id, copy_id, actor=campus)

    with monkeypatch.context() as patch:
        patch.setattr(loan_service, function_name, wait_then_lock)
        with ThreadPoolExecutor(max_workers=2) as workers:
            return list(workers.map(borrow, jobs))


@pytest.mark.tidb
def test_two_readers_contend_for_same_copy(tidb_sessions, build_catalog_case, monkeypatch):
    case = build_catalog_case(tidb_sessions)
    try:
        readers = [register_reader(case, f"reader-{index}")["reader"]["reader_id"] for index in (1, 2)]
        _, book = new_book(case)
        _, copy = new_copy(case, "NORTH", book["book_id"], "contested")
        copy_id = copy["copy_id"]
        results = race_borrows(
            case, monkeypatch, "lock_copy_at_campus", [("NORTH", reader, copy_id) for reader in readers]
        )
        assert sorted(result.status_code for result in results) == [201, 409]
        error(next(result for result in results if result.status_code == 409), 409, "INVALID_STATE")
        with tidb_sessions() as session:
            row = session.scalars(select(Loan).where(Loan.copy_id == copy_id)).one()
            assert row.active_flag == 1
            assert session.get(Inventory, copy_id).status == "BORROWED"
    finally:
        case.clean()


@pytest.mark.tidb
def test_same_reader_quota_uses_current_reads_across_campuses(tidb_sessions, build_catalog_case, monkeypatch):
    case = build_catalog_case(tidb_sessions)
    try:
        reader_id = register_reader(case, "one-loan-only", max_loans=1)["reader"]["reader_id"]
        _, book = new_book(case)
        jobs = [
            (campus, reader_id, new_copy(case, campus, book["book_id"], f"copy-{campus}")[1]["copy_id"])
            for campus in ("NORTH", "EAST")
        ]
        results = race_borrows(case, monkeypatch, "lock_eligible_reader", jobs)
        assert sorted(result.status_code for result in results) == [201, 422]
        error(next(result for result in results if result.status_code == 422), 422, "READER_NOT_ELIGIBLE")
        with tidb_sessions() as session:
            row = session.scalars(select(Loan).where(Loan.reader_id == reader_id)).one()
            assert row.active_flag == 1
            assert sorted(session.get(Inventory, copy_id).status for _, _, copy_id in jobs) == [
                "AVAILABLE", "BORROWED",
            ]
    finally:
        case.clean()
