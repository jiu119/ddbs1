from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.loan import Loan
from app.services import loan_service
from tests.business_cases import create_loan, data, error, new_book, new_copy, reader_token, register_reader


def test_cross_campus_borrow_and_return_respect_ownership_and_replay(catalog):
    registered = register_reader(catalog, "borrower", "SOUTH")
    reader_id = registered["reader"]["reader_id"]
    token = reader_token(catalog, registered["account"], "SOUTH")
    other = register_reader(catalog, "other")
    other_id = other["reader"]["reader_id"]
    other_token = reader_token(catalog, other["account"], "NORTH")
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "copy1")
    _, second = new_copy(catalog, "NORTH", book["book_id"], "copy2")
    copy_id = copy["copy_id"]

    error(create_loan(catalog, "NORTH", other_id, copy_id, actor=token), 403, "FORBIDDEN")
    error(create_loan(catalog, "NORTH", reader_id, copy_id, actor="EAST"), 403, "FORBIDDEN")
    error(create_loan(catalog, "NORTH", reader_id, copy_id, actor="admin"), 403, "FORBIDDEN")
    error(create_loan(catalog, "EAST", reader_id, copy_id, actor=token), 404, "RESOURCE_NOT_FOUND")

    reader = data(catalog.send("PATCH", f"/readers/{reader_id}", json={"version": 1, "max_loans": 4}))["reader"]
    borrowed = data(create_loan(catalog, "NORTH", reader_id, copy_id, actor=token, key="borrow-repeat"), 201)
    loan = borrowed["loan"]
    assert loan["campus_id"] == "NORTH" and loan["reader_home_campus_id"] == "SOUTH"
    assert loan["reader_version"] == reader["version"] == 2
    assert loan["reader_name_snapshot"] == registered["reader"]["name"]
    assert loan["status"] == "OPEN" and loan["returned_at"] is None
    assert datetime.fromisoformat(loan["due_at"]) - datetime.fromisoformat(loan["borrowed_at"]) == timedelta(days=loan_service.settings.loan_days)
    assert borrowed["inventory"]["status"] == "BORROWED" and borrowed["inventory"]["version"] == 2
    assert borrowed == data(create_loan(catalog, "NORTH", reader_id, copy_id, actor=token, key="borrow-repeat"), 201)
    error(
        create_loan(catalog, "NORTH", reader_id, second["copy_id"], actor=token, key="borrow-repeat"),
        409, "IDEMPOTENCY_KEY_REUSED",
    )

    personal = data(catalog.send("GET", "/readers/me/loans", actor=token))
    assert personal["page_info"]["total"] == 1 and personal["items"] == [loan]
    assert data(catalog.send("GET", "/readers/me/loans", actor=other_token))["items"] == []
    error(catalog.send("GET", "/readers/me/loans", actor="NORTH"), 403, "FORBIDDEN")
    error(catalog.send("GET", "/campuses/NORTH/loans", actor="EAST"), 403, "FORBIDDEN")
    assert data(catalog.send("GET", "/campuses/NORTH/loans", actor="NORTH", params={"reader_id": reader_id}))["items"] == [loan]

    route = f"/campuses/NORTH/loans/{loan['loan_id']}/return"
    error(catalog.send("POST", route, actor=other_token), 403, "FORBIDDEN")
    error(catalog.send("POST", route, actor="EAST"), 403, "FORBIDDEN")
    error(catalog.send("POST", route.replace("/NORTH/", "/EAST/"), actor=token), 404, "RESOURCE_NOT_FOUND")
    returned = data(catalog.send("POST", route, actor=token, key="return-repeat"))
    assert returned["loan"]["status"] == "RETURNED" and returned["loan"]["returned_at"]
    assert returned["loan"]["return_operator_id"] == registered["account"]["user_id"]
    assert returned["inventory"]["status"] == "AVAILABLE" and returned["inventory"]["version"] == 3
    assert returned == data(catalog.send("POST", route, actor=token, key="return-repeat"))
    error(catalog.send("POST", route, actor=token), 409, "LOAN_ALREADY_RETURNED")

    data(create_loan(catalog, "NORTH", other_id, copy_id, actor=other_token), 201)
    assert returned == data(catalog.send("POST", route, actor=token, key="return-repeat"))
    with catalog.sessions() as session:
        records = session.scalars(select(Loan).where(Loan.copy_id == copy_id)).all()
        assert len(records) == 2
        assert sum(record.active_flag == 1 for record in records) == 1
        assert session.get(Inventory, copy_id).status == "BORROWED"


def test_status_date_range_and_pagination_agree_at_due_boundary(catalog, monkeypatch):
    registered = register_reader(catalog, "due", max_loans=2)
    reader_id = registered["reader"]["reader_id"]
    token = reader_token(catalog, registered["account"], "NORTH")
    _, book = new_book(catalog)
    copies = [new_copy(catalog, "NORTH", book["book_id"], f"time-{index}")[1] for index in range(3)]
    records = [
        data(create_loan(catalog, "NORTH", reader_id, copy["copy_id"], actor=token), 201)["loan"]
        for copy in copies[:2]
    ]
    now = datetime(2026, 11, 28, 1)
    monkeypatch.setattr(loan_service, "utc_db_now", lambda: now)
    with catalog.sessions.begin() as session:
        first, second = (session.get(Loan, record["loan_id"]) for record in records)
        first.borrowed_at = datetime(2026, 11, 11)
        first.due_at = now
        # 历史借阅可能只填写状态，额度仍按真实未归还记录计算。
        first.active_flag = None
        second.borrowed_at = datetime(2026, 11, 12)
        second.due_at = now + timedelta(days=1)

    personal_params = {"page_size": 1}
    page = data(catalog.send("GET", "/readers/me/loans", actor=token, params=personal_params))
    assert page["page_info"] == {"page": 1, "page_size": 1, "total": 2, "has_more": True}
    assert page["items"][0]["loan_id"] == records[1]["loan_id"]
    assert page["items"][0]["status"] == "OPEN"
    overdue = data(catalog.send("GET", "/readers/me/loans", actor=token, params={"status": "OVERDUE"}))
    assert overdue["page_info"]["total"] == 1
    assert overdue["items"][0]["loan_id"] == records[0]["loan_id"]
    assert overdue["items"][0]["status"] == "OVERDUE"
    first_id = records[0]["loan_id"]
    with catalog.sessions() as session:
        assert session.get(Loan, first_id).status == "OPEN"

    route = "/campuses/NORTH/loans"
    filters = {
        "reader_id": reader_id,
        "from": "2026-11-11T08:00:00+08:00",
        "to": "2026-11-12T08:00:00+08:00",
        "status": "OVERDUE",
    }
    assert data(catalog.send("GET", route, actor="NORTH", params=filters))["items"] == overdue["items"]
    window = {key: value for key, value in filters.items() if key != "status"}
    assert data(catalog.send("GET", route, actor="NORTH", params=window))["items"] == overdue["items"]
    error(catalog.send("GET", route, actor="NORTH", params={"from": "2026-11-10T00:00:00"}), 422, "VALIDATION_ERROR")
    error(catalog.send("GET", route, actor="NORTH", params={**filters, "to": filters["from"]}), 422, "VALIDATION_ERROR")
    error(create_loan(catalog, "NORTH", reader_id, copies[2]["copy_id"], actor=token), 422, "READER_NOT_ELIGIBLE")
    returned = data(catalog.send("POST", f"{route}/{first_id}/return", actor=token))
    assert returned["loan"]["status"] == "RETURNED"
    data(create_loan(catalog, "NORTH", reader_id, copies[2]["copy_id"], actor=token), 201)


def test_disabled_campus_and_ineligible_readers_block_new_loans(catalog):
    active = register_reader(catalog, "active")
    ineligible = [
        register_reader(catalog, "suspended", status="SUSPENDED"),
        register_reader(catalog, "no-limit", max_loans=0),
    ]
    reader_id = active["reader"]["reader_id"]
    _, book = new_book(catalog)
    _, available = new_copy(catalog, "NORTH", book["book_id"], "available")
    _, spare = new_copy(catalog, "NORTH", book["book_id"], "spare")
    _, maintenance = new_copy(catalog, "NORTH", book["book_id"], "maintenance", status="MAINTENANCE")
    for reader in ineligible:
        error(create_loan(catalog, "NORTH", reader["reader"]["reader_id"], available["copy_id"], actor="NORTH"), 422, "READER_NOT_ELIGIBLE")
    error(create_loan(catalog, "NORTH", reader_id, maintenance["copy_id"], actor="NORTH"), 409, "INVALID_STATE")
    error(create_loan(catalog, "NORTH", reader_id, str(uuid4()), actor="NORTH"), 404, "RESOURCE_NOT_FOUND")
    borrowed = data(create_loan(catalog, "NORTH", reader_id, available["copy_id"], actor="NORTH"), 201)
    data(catalog.send("PATCH", "/campuses/NORTH", json={"status": "DISABLED"}))
    error(create_loan(catalog, "NORTH", reader_id, spare["copy_id"], actor="NORTH"), 409, "CAMPUS_DISABLED")
    data(catalog.send("PATCH", f"/readers/{reader_id}", json={"version": 1, "status": "CLOSED"}))
    loan_id = borrowed["loan"]["loan_id"]
    returned = data(catalog.send("POST", f"/campuses/NORTH/loans/{loan_id}/return", actor="NORTH"))
    assert returned["inventory"]["status"] == "AVAILABLE"
    assert returned["loan"]["status"] == "RETURNED"
    assert returned["loan"]["return_operator_id"] != active["account"]["user_id"]


def test_failure_after_flush_rolls_back_loan_inventory_and_idempotency(catalog, monkeypatch):
    reader_id = register_reader(catalog, "rollback")["reader"]["reader_id"]
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "rollback-copy")
    copy_id = copy["copy_id"]
    original = loan_service.open_loan

    def flush_then_fail(*args):
        original(*args)
        raise RuntimeError("test failure after writing loan and inventory")

    monkeypatch.setattr(loan_service, "open_loan", flush_then_fail)
    key = "create-rollback"
    error(create_loan(catalog, "NORTH", reader_id, copy_id, actor="NORTH", key=key), 500, "INTERNAL_ERROR")
    with catalog.sessions() as session:
        stock = session.get(Inventory, copy_id)
        assert (stock.status, stock.version) == ("AVAILABLE", 1)
        assert session.scalar(select(Loan).where(Loan.copy_id == copy_id)) is None
        assert session.get(IdempotencyRecord, ("LOAN_CREATE", f"{catalog.prefix}-{key}")) is None
    monkeypatch.setattr(loan_service, "open_loan", original)
    data(create_loan(catalog, "NORTH", reader_id, copy_id, actor="NORTH", key=key), 201)
