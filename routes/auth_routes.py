from fastapi import APIRouter, Depends, Form, HTTPException, status
from sqlalchemy.orm import Session

from auth import (
    create_access_token,
    get_current_user,
    pwd_context,
    require_admin,
    serialize_auth_user,
)
from database import get_db
from models import AdminUser
from schemas import LoginRequest

router = APIRouter(prefix="/api", tags=["Authentication"])


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()

    user = (
        db.query(AdminUser)
        .filter(AdminUser.email == email)
        .first()
    )

    if not user or not pwd_context.verify(
        payload.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This login account is disabled",
        )

    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": serialize_auth_user(user),
    }


@router.get("/auth/me")
def auth_me(
    current_user: AdminUser = Depends(get_current_user),
):
    return serialize_auth_user(current_user)


@router.get("/auth-users")
def list_auth_users(
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = (
        db.query(AdminUser)
        .order_by(AdminUser.id.desc())
        .all()
    )

    return [
        serialize_auth_user(user)
        for user in users
    ]


@router.post("/auth-users")
def create_auth_user(
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form("user"),
    is_active: str = Form("true"),
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = name.strip()
    email = email.strip().lower()
    password = password.strip()
    role = role.strip().lower()

    if not name or not email or not password:
        raise HTTPException(
            status_code=422,
            detail="Name, email, and password are required",
        )

    if (
        db.query(AdminUser)
        .filter(AdminUser.email == email)
        .first()
    ):
        raise HTTPException(
            status_code=400,
            detail="Email already exists",
        )

    if role not in {"admin", "user"}:
        raise HTTPException(
            status_code=400,
            detail="Role must be admin or user",
        )

    item = AdminUser(
        name=name,
        email=email,
        password_hash=pwd_context.hash(password),
        role=role,
        is_active=is_active.lower()
        in {"1", "true", "yes", "on"},
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return {
        "message": "Login user added successfully",
        "item": serialize_auth_user(item),
    }


@router.put("/auth-users/{item_id}")
def update_auth_user(
    item_id: int,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(""),
    role: str = Form("user"),
    is_active: str = Form("true"),
    current_user: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = (
        db.query(AdminUser)
        .filter(AdminUser.id == item_id)
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Login user not found",
        )

    name = name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    duplicate = (
        db.query(AdminUser)
        .filter(
            AdminUser.email == email,
            AdminUser.id != item_id,
        )
        .first()
    )

    if duplicate:
        raise HTTPException(
            status_code=400,
            detail="Email already exists",
        )

    if role not in {"admin", "user"}:
        raise HTTPException(
            status_code=400,
            detail="Role must be admin or user",
        )

    active_value = (
        is_active.lower()
        in {"1", "true", "yes", "on"}
    )

    if item.id == current_user.id and (
        role != "admin"
        or not active_value
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "You cannot remove or disable "
                "your own administrator access"
            ),
        )

    item.name = name
    item.email = email
    item.role = role
    item.is_active = active_value

    if password.strip():
        item.password_hash = pwd_context.hash(
            password.strip()
        )

    db.commit()
    db.refresh(item)

    return {
        "message": "Login user updated successfully",
        "item": serialize_auth_user(item),
    }


@router.delete("/auth-users/{item_id}")
def delete_auth_user(
    item_id: int,
    current_user: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if item_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You cannot delete your own login account",
        )

    item = (
        db.query(AdminUser)
        .filter(AdminUser.id == item_id)
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Login user not found",
        )

    db.delete(item)
    db.commit()

    return {
        "message": "Login user deleted successfully"
    }
