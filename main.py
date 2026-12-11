import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from fastapi.middleware.cors import CORSMiddleware

from config import UPLOAD_DIR
from database import Base, engine
from routes.ai_routes import router as ai_router
from routes.auth_routes import router as auth_router
from routes.contact_routes import router as contact_router
from routes.admin.crud_routes import router as admin_crud_router
from routes.public.product_routes import router as public_product_router
from routes.csv_routes import router as csv_router
from routes.ecommerce_routes import router as ecommerce_router
from seed import seed_login_users

os.makedirs(
    UPLOAD_DIR,
    exist_ok=True,
)

Base.metadata.create_all(
    bind=engine
)


def ensure_checkout_schema():
    inspector = inspect(engine)
    if "orders" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("orders")}

    if "stripe_payment_intent_id" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE orders "
                    "ADD COLUMN stripe_payment_intent_id VARCHAR(100) NULL"
                )
            )


ensure_checkout_schema()

seed_login_users()

app = FastAPI(
    title="NovaStore API"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://novastore.akramwebdev.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/uploads",
    StaticFiles(
        directory=UPLOAD_DIR
    ),
    name="uploads",
)

app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(contact_router)
app.include_router(csv_router)
app.include_router(public_product_router)
# Register ecommerce routes before the generic /api/admin/{module}
# CRUD routes so /api/admin/orders is handled by ecommerce_routes.
app.include_router(ecommerce_router)
app.include_router(admin_crud_router)


@app.get("/")
def home():
    return {
        "message": (
            "FastAPI React authentication "
            "dashboard is running"
        )
    }
