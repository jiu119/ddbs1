from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import CampusLibrarian, CurrentUser, DatabaseSession, IdempotencyKey
from app.api.write_response import API_ERRORS, idempotent_response
from app.schemas.auth import CampusId
from app.schemas.common import SuccessResponse, success_response
from app.schemas.inventory import (
    InventoryCreate,
    InventoryList,
    InventoryQuery,
    InventoryResult,
    InventorySearchQuery,
    InventorySearchResult,
    InventoryUpdate,
)
from app.services import inventory_service


router = APIRouter(tags=["inventory"], responses=API_ERRORS)
DUPLICATE_BARCODE = ("BARCODE_ALREADY_EXISTS", "条码已存在")


@router.get("/inventory/search")
def search_inventory(
    request: Request, query: Annotated[InventorySearchQuery, Query()],
    _user: CurrentUser, session: DatabaseSession,
) -> SuccessResponse[InventorySearchResult]:
    return success_response(request, inventory_service.search_inventory(session, query))


@router.get("/campuses/{campus_id}/inventory")
def list_inventory(
    request: Request, campus_id: CampusId, query: Annotated[InventoryQuery, Query()],
    _user: CampusLibrarian, session: DatabaseSession,
) -> SuccessResponse[InventoryList]:
    return success_response(request, inventory_service.list_inventory(session, campus_id, query))


@router.post("/campuses/{campus_id}/inventory", status_code=201, response_model=SuccessResponse[InventoryResult])
def create_inventory(
    request: Request, response: Response, campus_id: CampusId, body: InventoryCreate,
    user: CampusLibrarian, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="INVENTORY_CREATE", target={"campus_id": campus_id},
        payload=body.model_dump(mode="json"), status_code=201,
        action=lambda db: inventory_service.create_inventory(db, campus_id, body),
        duplicate_keys={"uk_inventory_barcode": DUPLICATE_BARCODE, "inventory.barcode": DUPLICATE_BARCODE},
    )


@router.patch("/campuses/{campus_id}/inventory/{copy_id}", response_model=SuccessResponse[InventoryResult])
def update_inventory(
    request: Request, response: Response, campus_id: CampusId, copy_id: UUID, patch: InventoryUpdate,
    user: CampusLibrarian, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="INVENTORY_UPDATE",
        target={"campus_id": campus_id, "copy_id": copy_id},
        payload=patch.model_dump(mode="json", exclude_unset=True),
        action=lambda db: inventory_service.update_inventory(db, campus_id, copy_id, patch),
    )
