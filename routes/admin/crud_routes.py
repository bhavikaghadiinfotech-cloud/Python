from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from auth import get_current_user, require_admin
from database import get_db
from models import AdminUser, Document, Employee, OrderItem, Product, User
from utils.files import save_file, serialize

router = APIRouter(prefix="/api/admin", tags=["Admin CRUD"])

CONFIG = {
    "users": {
        "model": User,
        "fields": ["name", "email", "age", "city"],
    },
    "products": {
        "model": Product,
        "fields": ["name", "sku", "price", "category"],
    },
    "employees": {
        "model": Employee,
        "fields": ["name", "email", "phone", "department"],
    },
    "documents": {
        "model": Document,
        "fields": ["title", "type", "description", "status"],
    },
}


def validated_item_data(
    module: str,
    values: dict,
):
    data = {}
    missing = []

    for field in CONFIG[module]["fields"]:
        value = values.get(field)

        if isinstance(value, str):
            value = value.strip()

        if value is None or value == "":
            missing.append(
                field.replace("_", " ").title()
            )

        data[field] = value

    if missing:
        raise HTTPException(
            status_code=422,
            detail=(
                "Required fields cannot be empty: "
                + ", ".join(missing)
            ),
        )

    return data


@router.get("/{module}")
def list_items(
    module: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
):
    if module not in CONFIG:
        raise HTTPException(
            status_code=404,
            detail="Invalid module",
        )

    model = CONFIG[module]["model"]

    return [
        serialize(item)
        for item in (
            db.query(model)
            .order_by(model.id.desc())
            .all()
        )
    ]


@router.post("/{module}")
def create_item(
    module: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
    file: UploadFile = File(None),
    name: str = Form(None),
    email: str = Form(None),
    age: int = Form(None),
    city: str = Form(None),
    sku: str = Form(None),
    price: str = Form(None),
    category: str = Form(None),
    phone: str = Form(None),
    department: str = Form(None),
    title: str = Form(None),
    type: str = Form(None),
    description: str = Form(None),
    status: str = Form(None),
):
    if module not in CONFIG:
        raise HTTPException(
            status_code=404,
            detail="Invalid module",
        )

    values = locals()
    model = CONFIG[module]["model"]

    data = validated_item_data(
        module,
        values,
    )

    data["file"] = save_file(file)

    item = model(**data)

    db.add(item)
    db.commit()
    db.refresh(item)

    return {
        "message": "Added successfully",
        "item": serialize(item),
    }


@router.put("/{module}/{item_id}")
def update_item(
    module: str,
    item_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
    file: UploadFile = File(None),
    name: str = Form(None),
    email: str = Form(None),
    age: int = Form(None),
    city: str = Form(None),
    sku: str = Form(None),
    price: str = Form(None),
    category: str = Form(None),
    phone: str = Form(None),
    department: str = Form(None),
    title: str = Form(None),
    type: str = Form(None),
    description: str = Form(None),
    status: str = Form(None),
):
    if module not in CONFIG:
        raise HTTPException(
            status_code=404,
            detail="Invalid module",
        )

    model = CONFIG[module]["model"]

    item = (
        db.query(model)
        .filter(model.id == item_id)
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Item not found",
        )

    data = validated_item_data(
        module,
        locals(),
    )

    for field, value in data.items():
        setattr(item, field, value)

    new_file = save_file(file)

    if new_file:
        item.file = new_file

    db.commit()
    db.refresh(item)

    return {
        "message": "Updated successfully",
        "item": serialize(item),
    }


@router.delete("/{module}/{item_id}")
def delete_item(
    module: str,
    item_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
):
    if module not in CONFIG:
        raise HTTPException(
            status_code=404,
            detail="Invalid module",
        )

    model = CONFIG[module]["model"]

    item = (
        db.query(model)
        .filter(model.id == item_id)
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Item not found",
        )

    try:
        if module == "products":
            # Keep historical order details while removing the catalog link.
            db.query(OrderItem).filter(
                OrderItem.product_id == item_id
            ).update({OrderItem.product_id: None}, synchronize_session="fetch")

        db.delete(item)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Deleted successfully"
    }
