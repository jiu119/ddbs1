from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import CurrentUser, DatabaseSession, IdempotencyKey, SystemAdmin
from app.api.write_response import API_ERRORS, idempotent_response
from app.schemas.auth import CampusId
from app.schemas.book import BookCreate, BookDetail, BookList, BookQuery, BookResult, BookUpdate
from app.schemas.common import SuccessResponse, success_response
from app.services import book_service


router = APIRouter(prefix="/books", tags=["books"], responses=API_ERRORS)
DUPLICATE_ISBN = ("ISBN_ALREADY_EXISTS", "ISBN 已存在")


@router.get("")
def list_books(
    request: Request, query: Annotated[BookQuery, Query()], _user: CurrentUser, session: DatabaseSession,
) -> SuccessResponse[BookList]:
    return success_response(request, book_service.list_books(session, query))


@router.get("/{book_id}")
def get_book(
    request: Request, book_id: UUID, _user: CurrentUser, session: DatabaseSession,
    campus_id: CampusId | None = None,
) -> SuccessResponse[BookDetail]:
    return success_response(request, book_service.get_book(session, book_id, campus_id))


@router.post("", status_code=201, response_model=SuccessResponse[BookResult])
def create_book(
    request: Request, response: Response, body: BookCreate,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="BOOK_CREATE", payload=body.model_dump(mode="json"),
        status_code=201, action=lambda db: book_service.create_book(db, body),
        duplicate_keys={"uk_book_isbn": DUPLICATE_ISBN, "book.isbn": DUPLICATE_ISBN},
    )


@router.patch("/{book_id}", response_model=SuccessResponse[BookResult])
def update_book(
    request: Request, response: Response, book_id: UUID, patch: BookUpdate,
    user: SystemAdmin, session: DatabaseSession, key: IdempotencyKey,
):
    return idempotent_response(
        request, response, session, user, key, operation="BOOK_UPDATE", target={"book_id": book_id},
        payload=patch.model_dump(mode="json", exclude_unset=True),
        action=lambda db: book_service.update_book(db, book_id, patch),
    )
