import smtplib
from email.message import EmailMessage

from config import (
    CONTACT_FROM_EMAIL,
    CONTACT_TO_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USERNAME,
)


def send_contact_email(
    name: str,
    email: str,
    subject: str,
    message: str,
):
    if not SMTP_USERNAME:
        raise RuntimeError(
            "SMTP_USERNAME is not configured"
        )

    if not SMTP_PASSWORD:
        raise RuntimeError(
            "SMTP_PASSWORD is not configured"
        )

    if not CONTACT_TO_EMAIL:
        raise RuntimeError(
            "CONTACT_TO_EMAIL is not configured"
        )

    mail = EmailMessage()

    mail["Subject"] = f"New Contact Form: {subject}"
    mail["From"] = CONTACT_FROM_EMAIL or SMTP_USERNAME
    mail["To"] = CONTACT_TO_EMAIL
    mail["Reply-To"] = email

    mail.set_content(
        f"""New contact form submission

Name:
{name}

Email:
{email}

Subject:
{subject}

Message:
{message}
"""
    )

    with smtplib.SMTP(
        SMTP_HOST,
        SMTP_PORT,
        timeout=20,
    ) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()

        server.login(
            SMTP_USERNAME,
            SMTP_PASSWORD,
        )

        server.send_message(mail)
