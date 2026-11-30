from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.models.app_user import AppUser
from app.models.inventory import Inventory
from app.models.reader import Reader
from tests.business_cases import PASSWORD, data, error, new_book, new_copy, reader_body


def test_reader_account_permission_idempotency_and_atomic_duplicate_rollback(catalog):
    send = catalog.send
    body = reader_body(catalog)
    error(send("POST", "/readers", actor="NORTH", json=body), 403, "FORBIDDEN")
    error(send("POST", "/readers", key=False, json=body), 422, "VALIDATION_ERROR")
    first = data(send("POST", "/readers", key="reader-repeat", json=body), 201)
    assert first == data(send("POST", "/readers", key="reader-repeat", json=body), 201)
    assert str(first).find(PASSWORD) < 0
    error(
        send("POST", "/readers", key="reader-repeat", json={**body, "initial_password": "different-password"}),
        409, "IDEMPOTENCY_KEY_REUSED",
    )
    duplicate_card = {**body, "username": f"{catalog.prefix}-failed-card"}
    error(send("POST", "/readers", json=duplicate_card), 409, "CARD_NO_ALREADY_EXISTS")
    duplicate_username = {**body, "card_no": f"{catalog.prefix}-failed-user"}
    error(send("POST", "/readers", json=duplicate_username), 409, "USERNAME_ALREADY_EXISTS")
    with catalog.sessions() as session:
        assert session.scalar(select(func.count()).select_from(Reader).where(Reader.card_no.startswith(catalog.prefix))) == 1
        assert session.scalar(select(func.count()).select_from(AppUser).where(AppUser.username == duplicate_card["username"])) == 0

    login = data(send("POST", "/auth/login", actor=None, json={
        "home_campus_id": "NORTH", "username": body["username"], "password": PASSWORD,
    }))
    token = login["access_token"]
    reader_id = first["reader"]["reader_id"]
    assert login["user"]["reader_id"] == reader_id
    path = f"/readers/{reader_id}"
    assert data(send("GET", path, actor=token)) == data(send("GET", path, actor="NORTH"))
    error(send("GET", path, actor="EAST"), 403, "FORBIDDEN")
    error(send("GET", f"/readers/{uuid4()}", actor=token), 403, "FORBIDDEN")
    updated = data(send("PATCH", path, json={"version": 1, "max_loans": 4, "email": None}))["reader"]
    assert (updated["version"], updated["max_loans"], updated["email"]) == (2, 4, None)
    assert updated["updated_at"].endswith("Z")
    error(send("PATCH", path, json={"version": 1, "max_loans": 5}), 409, "VERSION_CONFLICT")


def test_books_pagination_literal_search_zero_holdings_and_versions(catalog):
    send = catalog.send
    body, book = new_book(catalog, keywords=f"tag-{catalog.prefix}")
    new_book(catalog, "2", title=f"{catalog.prefix}X2")
    error(send("POST", "/books", json=body), 409, "ISBN_ALREADY_EXISTS")
    page = data(send("GET", "/books", params={"category": catalog.prefix, "page_size": 1}))
    assert page["page_info"] == {"page": 1, "page_size": 1, "total": 2, "has_more": True}
    assert len(page["items"]) == 1
    escaped = data(send("GET", "/books", params={"q": f"{catalog.prefix}_"}))
    assert [item["book"]["book_id"] for item in escaped["items"]] == [book["book_id"]]
    isbn = data(send("GET", "/books", params={"isbn": body["isbn"], "campus_id": "SOUTH"}))
    assert (isbn["items"][0]["total_copies"], isbn["items"][0]["available_copies"]) == (0, 0)
    assert data(send("GET", "/books", params={"q": f"TAG-{catalog.prefix.upper()}"}))["page_info"]["total"] == 1

    path = f"/books/{book['book_id']}"
    details = data(send("GET", path))
    assert len(details["holdings"]) == 3 and all(item["total"] == 0 for item in details["holdings"])
    assert details["book"]["published_on"] == "2024-09-01"
    error(send("PATCH", path, json={"version": 1}), 422, "VALIDATION_ERROR")
    error(send("PATCH", path, json={"version": 1, "title": None}), 422, "VALIDATION_ERROR")
    patch = {"version": 1, "author": None, "title": "新版书目"}
    result = data(send("PATCH", path, key="book-patch", json=patch))["book"]
    assert result == data(send("PATCH", path, key="book-patch", json=patch))["book"]
    assert (result["version"], result["author"]) == (2, None)
    error(send("PATCH", path, json=patch), 409, "VERSION_CONFLICT")


def test_inventory_scopes_aggregation_and_protected_flow_states(catalog):
    send = catalog.send
    _, book = new_book(catalog)
    book_id = book["book_id"]
    north_body, north = new_copy(catalog, "NORTH", book_id, "north", shelf_location="A,01")
    new_copy(catalog, "NORTH", book_id, "north2", shelf_location="A,01")
    _, east = new_copy(catalog, "EAST", book_id, "east", shelf_location="E-01")
    _, south = new_copy(catalog, "SOUTH", book_id, "south", shelf_location="S-01")
    north_path = "/campuses/NORTH/inventory"
    error(send("GET", north_path, actor="EAST"), 403, "FORBIDDEN")
    error(send("POST", north_path, actor="admin", json=north_body), 403, "FORBIDDEN")
    error(send("POST", "/campuses/SOUTH/inventory", actor="SOUTH", json=north_body), 409, "BARCODE_ALREADY_EXISTS")
    error(send("POST", north_path, actor="NORTH", json={**north_body, "book_id": str(uuid4())}), 404, "RESOURCE_NOT_FOUND")
    error(send("PATCH", f"{north_path}/{south['copy_id']}", actor="NORTH", json={"version": 1, "status": "LOST"}), 404, "RESOURCE_NOT_FOUND")

    lost = data(send(
        "PATCH", f"/campuses/SOUTH/inventory/{south['copy_id']}", actor="SOUTH",
        json={"version": 1, "status": "LOST"},
    ))["inventory"]
    assert lost["version"] == 2
    error(send("PATCH", f"/campuses/SOUTH/inventory/{south['copy_id']}", actor="SOUTH", json={"version": 1, "status": "AVAILABLE"}), 409, "VERSION_CONFLICT")
    with catalog.sessions.begin() as session:
        session.get(Inventory, east["copy_id"]).status = "IN_TRANSIT"
    error(send("PATCH", f"/campuses/EAST/inventory/{east['copy_id']}", actor="EAST", json={"version": 2, "status": "AVAILABLE"}), 409, "INVALID_STATE")
    listing = data(send("GET", north_path, actor="NORTH", params={"book_id": book_id, "status": "AVAILABLE", "page_size": 1}))
    assert listing["page_info"]["total"] == 2 and listing["page_info"]["has_more"]
    assert north["copy_id"] == listing["items"][0]["copy_id"]

    result = data(send("GET", "/inventory/search", params={"book_id": book_id}))
    holdings = {item["campus_id"]: item for item in result["items"][0]["campuses"]}
    assert holdings["NORTH"] == {"campus_id": "NORTH", "total": 2, "available": 2, "in_transit": 0, "shelf_locations": ["A,01"]}
    assert holdings["EAST"]["in_transit"] == 1 and holdings["EAST"]["available"] == 0
    assert holdings["SOUTH"]["total"] == 0 and not holdings["SOUTH"]["shelf_locations"]
    selected = data(send("GET", f"/books/{book_id}", params={"campus_id": "EAST"}))
    assert selected["holdings"] == [holdings["EAST"]]


def test_campus_stop_takes_effect_for_new_business_and_keeps_existing_reads(catalog):
    send = catalog.send
    _, book = new_book(catalog)
    _, existing = new_copy(catalog, "EAST", book["book_id"], "east")
    path = "/campuses/EAST"
    changes = {"status": "DISABLED", "campus_name": "东校区维护中", "sort_order": -100}
    error(send("PATCH", path, actor="EAST", json=changes), 403, "FORBIDDEN")
    modified = data(send("PATCH", path, key="campus-stop", json=changes))
    assert modified == data(send("PATCH", path, key="campus-stop", json=changes))
    assert data(send("GET", "/campuses", actor="EAST"))["items"][0] == modified["campus"]
    error(send("POST", "/readers", json=reader_body(catalog, campus="EAST")), 409, "CAMPUS_DISABLED")
    error(send("POST", f"{path}/inventory", actor="EAST", json={"book_id": book["book_id"], "barcode": f"{catalog.prefix}-blocked"}), 409, "CAMPUS_DISABLED")
    inventory = data(send("GET", f"{path}/inventory", actor="EAST", params={"book_id": book["book_id"]}))
    assert inventory["items"][0]["copy_id"] == existing["copy_id"]
    assert data(send("PATCH", path, json={"status": "ENABLED"}))["campus"]["status"] == "ENABLED"
    new_copy(catalog, "EAST", book["book_id"], "enabled-again")


@pytest.mark.tidb
def test_concurrent_updates_and_duplicate_reader_creates_on_tidb(tidb_sessions, build_catalog_case):
    case = build_catalog_case(tidb_sessions)
    try:
        _, book = new_book(case)
        ready = Barrier(2, timeout=10)

        def patch(suffix):
            ready.wait()
            return case.send("PATCH", f"/books/{book['book_id']}", json={"version": 1, "title": f"修订-{suffix}"})

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(patch, (1, 2)))
        assert sorted(result.status_code for result in results) == [200, 409]
        for result in results:
            if result.status_code == 409:
                error(result, 409, "VERSION_CONFLICT")
        assert data(case.send("GET", f"/books/{book['book_id']}"))["book"]["version"] == 2

        bodies = [reader_body(case, suffix="race"), reader_body(case, suffix="race", campus="EAST")]
        bodies[1]["username"] += "-east"
        ready = Barrier(2, timeout=10)

        def create(body):
            ready.wait()
            return case.send("POST", "/readers", json=body)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, bodies))
        assert sorted(result.status_code for result in results) == [201, 409]
        for result in results:
            if result.status_code == 409:
                error(result, 409, "CARD_NO_ALREADY_EXISTS")
        with tidb_sessions() as session:
            assert session.scalar(select(func.count()).select_from(Reader).where(Reader.card_no == bodies[0]["card_no"])) == 1
            usernames = [body["username"] for body in bodies]
            assert session.scalar(select(func.count()).select_from(AppUser).where(AppUser.username.in_(usernames))) == 1
    finally:
        case.clean()
