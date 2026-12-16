from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.directory import (
    CompanyCreateRequest,
    CompanyResponse,
    ContactDiscoveryRequest,
    ContactDiscoveryResponse,
    RecruiterContactCreateRequest,
    RecruiterContactResponse,
)
from app.services.directory_service import (
    DirectoryNotFoundError,
    DuplicateContactError,
    create_company,
    create_contact,
    discover_contacts_from_website,
    list_companies,
    list_contacts,
)

router = APIRouter(tags=["directory"])


@router.get("/companies", response_model=list[CompanyResponse])
def read_companies(
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CompanyResponse]:
    """List companies in the authenticated user's directory."""
    return [CompanyResponse.model_validate(c) for c in list_companies(db, current_user.id, query=q)]


@router.post("/companies", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def upsert_company(
    payload: CompanyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Create or normalize-match a company in the directory."""
    company = create_company(db, current_user.id, payload)
    return CompanyResponse.model_validate(company)


@router.get("/contacts", response_model=list[RecruiterContactResponse])
def read_contacts(
    company_id: str | None = Query(default=None),
    job_listing_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecruiterContactResponse]:
    """Search and filter recruiter/HR contacts."""
    contacts = list_contacts(
        db,
        user_id=current_user.id,
        company_id=company_id,
        job_listing_id=job_listing_id,
        query=q,
    )
    return [RecruiterContactResponse.model_validate(c) for c in contacts]


@router.post(
    "/contacts",
    response_model=RecruiterContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_contact(
    payload: RecruiterContactCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecruiterContactResponse:
    """Add a recruiter or HR contact with explicit verification status."""
    try:
        contact = create_contact(db, current_user.id, payload)
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateContactError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return RecruiterContactResponse.model_validate(contact)


@router.post("/companies/{company_id}/discover-contacts", response_model=ContactDiscoveryResponse)
def discover_company_contacts(
    company_id: str,
    payload: ContactDiscoveryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactDiscoveryResponse:
    """Discover published HR/career contact details from a company's official website."""
    try:
        checked_urls, contacts, message = discover_contacts_from_website(
            db,
            user_id=current_user.id,
            company_id=company_id,
            target_url=payload.target_url,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ContactDiscoveryResponse(
        company_id=company_id,
        urls_checked=checked_urls,
        contacts_found=[RecruiterContactResponse.model_validate(c) for c in contacts],
        message=message,
    )
