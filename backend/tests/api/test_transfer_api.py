from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.time import utc_db_now
from app.models.app_user import AppUser
from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.models.transfer import Transfer
from app.services import transfer_service
from tests.business_cases import data, error, new_book, new_copy, reader_token, register_reader


def dispatch(case, copy_id, target="EAST", actor="NORTH", **kwargs):
    return case.send(
        "POST", "/transfers", actor=actor,
        json={"copy_id": copy_id, "target_campus_id": target}, **kwargs,
    )


def test_receive_moves_the_same_copy_and_replay_keeps_original_scope(catalog):
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "move", shelf_location="N-A8")
    copy_id = copy["copy_id"]
    error(dispatch(catalog, copy_id, actor="admin"), 403, "FORBIDDEN")
    error(dispatch(catalog, copy_id, actor="SOUTH"), 403, "FORBIDDEN")
    started = data(dispatch(catalog, copy_id, key="dispatch-replay"), 201)
    transfer = started["transfer"]
    assert transfer["status"] == "IN_TRANSIT" and transfer["version"] == 1
    assert transfer["created_at"].endswith("Z")
    requested_by = data(catalog.send("GET", "/auth/me", actor="NORTH"))["user"]["user_id"]
    assert transfer["requested_by"] == requested_by
    assert started["inventory"]["campus_id"] == "NORTH"
    assert started["inventory"]["shelf_location"] == "N-A8"
    assert started["inventory"]["status"] == "IN_TRANSIT"
    assert started["inventory"]["version"] == 2
    error(dispatch(catalog, copy_id, target="SOUTH", key="dispatch-replay"), 409, "IDEMPOTENCY_KEY_REUSED")
    error(dispatch(catalog, copy_id, target="SOUTH"), 409, "INVALID_STATE")

    route = f"/transfers/{transfer['transfer_id']}"
    for viewer in ("NORTH", "EAST", "admin"):
        assert data(catalog.send("GET", route, actor=viewer)) == started
    error(catalog.send("GET", route, actor="SOUTH"), 403, "FORBIDDEN")
    error(catalog.send("GET", f"/transfers/{uuid4()}"), 404, "RESOURCE_NOT_FOUND")

    result = data(catalog.send("GET", "/inventory/search", params={"book_id": book["book_id"]}))
    counts = {stock["campus_id"]: stock for stock in result["items"][0]["campuses"]}
    assert counts["NORTH"]["in_transit"] == 1 and counts["NORTH"]["total"] == 1
    assert counts["EAST"]["total"] == 0
    for wrong_actor in ("NORTH", "admin"):
        error(catalog.send("POST", f"{route}/receive", actor=wrong_actor), 403, "FORBIDDEN")
    completed = data(catalog.send("POST", f"{route}/receive", actor="EAST", key="receive-replay"))
    assert completed["transfer"]["status"] == "COMPLETED"
    assert completed["transfer"]["version"] == 2
    assert completed["transfer"]["completed_at"].endswith("Z")
    assert completed["transfer"]["cancelled_at"] is None
    assert completed["inventory"]["copy_id"] == copy_id
    assert completed["inventory"]["barcode"] == copy["barcode"]
    assert completed["inventory"]["campus_id"] == "EAST"
    assert completed["inventory"]["status"] == "AVAILABLE"
    assert completed["inventory"]["shelf_location"] is None
    assert completed["inventory"]["version"] == 3
    for campus, expected in (("NORTH", []), ("EAST", [copy_id])):
        items = data(catalog.send(
            "GET", f"/campuses/{campus}/inventory", actor=campus,
            params={"book_id": book["book_id"]},
        ))["items"]
        assert [item["copy_id"] for item in items] == expected
    assert completed == data(catalog.send("POST", f"{route}/receive", actor="EAST", key="receive-replay"))
    assert started == data(dispatch(catalog, copy_id, key="dispatch-replay"), 201)
    error(dispatch(catalog, copy_id, target="SOUTH"), 403, "FORBIDDEN")
    error(catalog.send("POST", f"{route}/cancel", actor="NORTH"), 409, "INVALID_STATE")
    with catalog.sessions.begin() as session:
        actor = session.scalar(select(AppUser).where(AppUser.username == f"{catalog.prefix}-NORTH"))
        actor.home_campus_id = "SOUTH"
    error(dispatch(catalog, copy_id, key="dispatch-replay"), 403, "FORBIDDEN")


def test_cancel_releases_source_copy_and_allows_another_dispatch(catalog):
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "stay", shelf_location="N-B2")
    started = data(dispatch(catalog, copy["copy_id"]), 201)
    route = f"/transfers/{started['transfer']['transfer_id']}"
    error(catalog.send("POST", f"{route}/cancel", actor="EAST"), 403, "FORBIDDEN")
    data(catalog.send("PATCH", "/campuses/NORTH", json={"status": "DISABLED"}))
    cancelled = data(catalog.send("POST", f"{route}/cancel", actor="NORTH", key="cancel-replay"))
    assert cancelled["transfer"]["status"] == "CANCELLED"
    assert cancelled["transfer"]["cancelled_at"].endswith("Z")
    assert cancelled["transfer"]["completed_at"] is None
    assert cancelled["inventory"]["campus_id"] == "NORTH"
    assert cancelled["inventory"]["shelf_location"] == "N-B2"
    assert cancelled["inventory"]["status"] == "AVAILABLE"
    assert cancelled == data(catalog.send("POST", f"{route}/cancel", actor="NORTH", key="cancel-replay"))
    error(catalog.send("POST", f"{route}/receive", actor="EAST"), 409, "INVALID_STATE")
    with catalog.sessions() as session:
        assert session.get(Transfer, started["transfer"]["transfer_id"]).active_flag is None
    data(catalog.send("PATCH", "/campuses/NORTH", json={"status": "ENABLED"}))
    again = data(dispatch(catalog, copy["copy_id"], target="SOUTH"), 201)
    assert again["transfer"]["transfer_id"] != started["transfer"]["transfer_id"]


def test_new_dispatch_requires_available_copy_and_enabled_campuses(catalog):
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "available")
    _, maintenance = new_copy(catalog, "NORTH", book["book_id"], "maintenance", status="MAINTENANCE")
    error(dispatch(catalog, str(uuid4())), 404, "RESOURCE_NOT_FOUND")
    error(dispatch(catalog, copy["copy_id"], target="NORTH"), 422, "SAME_CAMPUS_TRANSFER")
    error(dispatch(catalog, maintenance["copy_id"]), 409, "INVALID_STATE")
    for campus in ("NORTH", "EAST"):
        path = f"/campuses/{campus}"
        data(catalog.send("PATCH", path, json={"status": "DISABLED"}))
        error(dispatch(catalog, copy["copy_id"]), 409, "CAMPUS_DISABLED")
        data(catalog.send("PATCH", path, json={"status": "ENABLED"}))
    started = data(dispatch(catalog, copy["copy_id"]), 201)
    data(catalog.send("PATCH", "/campuses/EAST", json={"status": "DISABLED"}))
    route = f"/transfers/{started['transfer']['transfer_id']}/receive"
    assert data(catalog.send("POST", route, actor="EAST"))["transfer"]["status"] == "COMPLETED"


def test_failed_receive_rolls_back_transfer_copy_and_idempotency(catalog, monkeypatch):
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "rollback", shelf_location="N-C1")
    started = data(dispatch(catalog, copy["copy_id"]), 201)
    transfer_id = started["transfer"]["transfer_id"]
    route = f"/transfers/{transfer_id}/receive"
    implementation = transfer_service._flush_result

    def flush_then_fail(*args):
        implementation(*args)
        raise RuntimeError("test failure after updating transfer and inventory")

    with monkeypatch.context() as patch:
        patch.setattr(transfer_service, "_flush_result", flush_then_fail)
        error(catalog.send("POST", route, actor="EAST", key="failed-receive"), 500, "INTERNAL_ERROR")
    with catalog.sessions() as session:
        row = session.get(Transfer, transfer_id)
        stock = session.get(Inventory, copy["copy_id"])
        assert (row.status, row.active_flag, row.version) == ("IN_TRANSIT", 1, 1)
        assert row.completed_at is None and row.cancelled_at is None
        assert (stock.campus_id, stock.status, stock.version) == ("NORTH", "IN_TRANSIT", 2)
        assert stock.shelf_location == "N-C1"
        assert session.get(IdempotencyRecord, ("TRANSFER_RECEIVE", f"{catalog.prefix}-failed-receive")) is None
    assert data(catalog.send("POST", route, actor="EAST", key="failed-receive"))["transfer"]["status"] == "COMPLETED"


def test_dispatch_reclaims_an_expired_hold_and_blocks_a_valid_hold(catalog):
    reader = register_reader(catalog, "hold")
    token = reader_token(catalog, reader["account"], "NORTH")
    _, book = new_book(catalog)
    _, copy = new_copy(catalog, "NORTH", book["book_id"], "held")
    hold = data(catalog.send(
        "POST", "/campuses/NORTH/reservations", actor=token,
        json={"reader_id": reader["reader"]["reader_id"], "book_id": book["book_id"]},
    ), 201)["reservation"]
    data(catalog.send(
        "POST", f"/campuses/NORTH/reservations/{hold['reservation_id']}/ready",
        actor="NORTH", json={"copy_id": copy["copy_id"]},
    ))
    error(dispatch(catalog, copy["copy_id"]), 409, "INVALID_STATE")
    with catalog.sessions.begin() as session:
        session.get(Reservation, hold["reservation_id"]).expires_at = utc_db_now() - timedelta(seconds=1)
    started = data(dispatch(catalog, copy["copy_id"]), 201)
    assert started["inventory"]["status"] == "IN_TRANSIT"
    with catalog.sessions() as session:
        row = session.get(Reservation, hold["reservation_id"])
        assert row.status == "EXPIRED" and row.active_flag is None


@pytest.mark.tidb
def test_competing_dispatch_and_receive_cancel_race(tidb_sessions, build_catalog_case, monkeypatch):
    case = build_catalog_case(tidb_sessions)
    try:
        _, book = new_book(case)
        _, copy = new_copy(case, "NORTH", book["book_id"], "contested")
        copy_id = copy["copy_id"]
        gate = Barrier(2, timeout=10)
        real_get = transfer_service._get_copy

        def contend(session, stock_id, *, lock=False):
            if lock:
                gate.wait()
            return real_get(session, stock_id, lock=lock)

        with monkeypatch.context() as patch:
            patch.setattr(transfer_service, "_get_copy", contend)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(dispatch, case, copy_id, campus) for campus in ("EAST", "SOUTH")]
                results = [future.result(timeout=30) for future in futures]
            assert sorted(result.status_code for result in results) == [201, 409]
            error(next(result for result in results if result.status_code == 409), 409, "INVALID_STATE")
            active = data(next(result for result in results if result.status_code == 201), 201)["transfer"]
            with tidb_sessions() as session:
                row = session.scalars(select(Transfer).where(Transfer.copy_id == copy_id)).one()
                assert row.active_flag == 1 and row.transfer_id == active["transfer_id"]

            route = f"/transfers/{active['transfer_id']}"
            target = active["target_campus_id"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                receive = pool.submit(case.send, "POST", f"{route}/receive", actor=target)
                cancel = pool.submit(case.send, "POST", f"{route}/cancel", actor="NORTH")
                results = [future.result(timeout=30) for future in (receive, cancel)]
        assert sorted(result.status_code for result in results) == [200, 409]
        error(next(result for result in results if result.status_code == 409), 409, "INVALID_STATE")
        won = data(next(result for result in results if result.status_code == 200))
        with tidb_sessions() as session:
            row = session.get(Transfer, active["transfer_id"])
            stock = session.get(Inventory, copy_id)
            assert row.active_flag is None and row.version == 2
            assert row.status == won["transfer"]["status"]
            assert (row.completed_at is not None) == (row.status == "COMPLETED")
            assert (row.cancelled_at is not None) == (row.status == "CANCELLED")
            assert stock.campus_id == (target if row.status == "COMPLETED" else "NORTH")
            assert stock.status == "AVAILABLE" and stock.version == 3
    finally:
        case.clean()
