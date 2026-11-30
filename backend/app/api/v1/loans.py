from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import CampusLibrarian, DatabaseSession, IdempotencyKey, ReaderUser, require_roles
from app.api.write_response import API_ERRORS, idempotent_response
from app.core.errors import ApiError
from app.core.security import require_campus_access, require_reader_self
from app.schemas.auth import CampusId, Role, UserContext
from app.schemas.common import SuccessResponse, success_response
from app.schemas.loan import CampusLoanQuery, LoanCreate, LoanList, LoanResult, PersonalLoanQuery
from app.services import loan_service


router = APIRouter(tags=["loans"], responses=API_ERRORS)
LoanActor = Annotated[UserContext, Depends(require_roles(Role.READER, Role.LIBRARIAN))]


def get_loan_operator(campus_id: CampusId, user: LoanActor) -> UserContext:
    if user.role == Role.LIBRARIAN:
        require_campus_access(user, campus_id)
    return user


LoanOperator = Annotated[UserContext, Depends(get_loan_operator)]


@router.post("/campuses/{campus_id}/loans", status_code=201, response_model=SuccessResponse[LoanResult])
def create_loan(
    request: Request, response: Response, campus_id: CampusId, body: LoanCreate,
    user: LoanOperator, session: DatabaseSession, key: IdempotencyKey,
):
    if user.role == Role.READER:
        require_reader_self(user, body.reader_id)
    return idempotent_response(
        request, response, session, user, key,
        operation="LOAN_CREATE", target={"campus_id": campus_id},
        payload=body.model_dump(mode="json"), status_code=201,
        action=lambda db: loan_service.create_loan(db, campus_id, body),
        duplicate_keys=loan_service.ACTIVE_COPY_DUPLICATE_KEYS,
    )


@router.get("/campuses/{campus_id}/loans")
def list_campus_loans(
    request: Request, campus_id: CampusId, query: Annotated[CampusLoanQuery, Query()],
    _user: CampusLibrarian, session: DatabaseSession,
) -> SuccessResponse[LoanList]:
    return success_response(request, loan_service.list_campus_loans(session, campus_id, query))


@router.post("/campuses/{campus_id}/loans/{loan_id}/return", response_model=SuccessResponse[LoanResult])
def return_loan(
    request: Request, response: Response, campus_id: CampusId, loan_id: UUID,
    user: LoanOperator, session: DatabaseSession, key: IdempotencyKey,
):
    loan_service.require_return_access(session, campus_id, loan_id, user)
    return idempotent_response(
        request, response, session, user, key,
        operation="LOAN_RETURN", target={"campus_id": campus_id, "loan_id": loan_id}, payload={},
        action=lambda db: loan_service.return_loan(db, campus_id, loan_id, user.user_id),
    )


@router.get("/readers/me/loans")
def list_personal_loans(
    request: Request, query: Annotated[PersonalLoanQuery, Query()],
    user: ReaderUser, session: DatabaseSession,
) -> SuccessResponse[LoanList]:
    if user.reader_id is None:
        raise ApiError(403, "FORBIDDEN", "账户未关联读者")
    return success_response(request, loan_service.list_personal_loans(session, user.reader_id, query))
