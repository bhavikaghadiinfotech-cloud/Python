import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:@localhost/fastapi_demo1",
)

BASE_URL = os.getenv(
    "BASE_URL",
    "https://python-0zf9.onrender.com/",
)

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "change-this-secret-key-in-production",
)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480

OPENAI_API_KEY = os.getenv(
    "OPENAI_API_KEY",
    "",
).strip()

OPENAI_MODEL = (
    os.getenv(
        "OPENAI_MODEL",
        "gpt-5.6-luna",
    ).strip()
    or "gpt-5.6-luna"
)

SMTP_HOST = os.getenv(
    "SMTP_HOST",
    "smtp.gmail.com",
)

SMTP_PORT = int(
    os.getenv(
        "SMTP_PORT",
        "587",
    )
)

SMTP_USERNAME = os.getenv(
    "SMTP_USERNAME",
    "",
)

SMTP_PASSWORD = os.getenv(
    "SMTP_PASSWORD",
    "",
)

CONTACT_TO_EMAIL = os.getenv(
    "CONTACT_TO_EMAIL",
    "",
)

CONTACT_FROM_EMAIL = os.getenv(
    "CONTACT_FROM_EMAIL",
    SMTP_USERNAME,
)

UPLOAD_DIR = os.getenv(
    "UPLOAD_DIR",
    "uploads",
)

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "").strip()
STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY", "").strip()
STRIPE_CURRENCY = os.getenv("STRIPE_CURRENCY", "usd").strip().lower() or "usd"
