from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import AdminUser, ContactMessage
from schemas import ContactRequest
from utils.email import send_contact_email

router = APIRouter(prefix="/api", tags=["Contact"])


@router.post("/contact")
def submit_contact_form(
    payload: ContactRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    email = payload.email.strip()
    subject = payload.subject.strip()
    message = payload.message.strip()

    if not name:
        raise HTTPException(
            status_code=422,
            detail="Name is required",
        )

    if not subject:
        raise HTTPException(
            status_code=422,
            detail="Subject is required",
        )

    if not message:
        raise HTTPException(
            status_code=422,
            detail="Message is required",
        )

    contact = ContactMessage(
        user_id=current_user.id,
        name=name,
        email=email,
        subject=subject,
        message=message,
    )

    db.add(contact)
    db.commit()
    db.refresh(contact)

    email_sent = False
    email_error = None

    try:
        send_contact_email(
            name=name,
            email=email,
            subject=subject,
            message=message,
        )

        email_sent = True

    except Exception as exc:
        print(f"Contact email error: {exc}")
        email_error = str(exc)

    return {
        "message": "Contact form submitted successfully",
        "id": contact.id,
        "email_sent": email_sent,
        "email_error": email_error,
    }
