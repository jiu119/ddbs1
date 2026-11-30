from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.query import paginate, update_versioned
from app.models.book import Book
from app.schemas.book import (
    BookCreate,
    BookData,
    BookDetail,
    BookList,
    BookListItem,
    BookQuery,
    BookResult,
    BookUpdate,
)
from app.services.inventory_service import holdings_by_book


def _get_book(session: Session, book_id: UUID) -> Book:
    book = session.get(Book, str(book_id))
    if book is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "书目不存在")
    return book


def list_books(session: Session, query: BookQuery) -> BookList:
    statement = select(Book)
    if query.q is not None:
        statement = statement.where(
            or_(
                Book.title.icontains(query.q, autoescape=True),
                Book.author.icontains(query.q, autoescape=True),
                Book.keywords.icontains(query.q, autoescape=True),
            )
        )
    if query.isbn is not None:
        statement = statement.where(Book.isbn == query.isbn)
    if query.category is not None:
        statement = statement.where(Book.category == query.category)

    books, page = paginate(session, statement.order_by(Book.title, Book.book_id), query)
    holdings = holdings_by_book(session, [book.book_id for book in books], query.campus_id)
    return BookList(
        items=[
            BookListItem(
                book=BookData.model_validate(book),
                total_copies=sum(campus.total for campus in holdings[book.book_id]),
                available_copies=sum(campus.available for campus in holdings[book.book_id]),
            )
            for book in books
        ],
        page_info=page,
    )


def get_book(session: Session, book_id: UUID, campus_id: str | None) -> BookDetail:
    book = _get_book(session, book_id)
    holdings = holdings_by_book(session, [book.book_id], campus_id)
    return BookDetail(book=BookData.model_validate(book), holdings=holdings[book.book_id])


def create_book(session: Session, body: BookCreate) -> BookResult:
    book = Book(book_id=str(uuid4()), **body.model_dump())
    session.add(book)
    session.flush()
    return BookResult(book=BookData.model_validate(book))


def update_book(session: Session, book_id: UUID, patch: BookUpdate) -> BookResult:
    book = _get_book(session, book_id)
    update_versioned(session, book, patch)
    return BookResult(book=BookData.model_validate(book))
