import io

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import AdminUser, User
from utils.files import file_url

router = APIRouter(prefix="/api/users", tags=["CSV"])


@router.post("/import-csv")
async def import_users_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
):
    content = await file.read()

    try:
        df = pd.read_csv(
            io.BytesIO(content)
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to read CSV file",
        )

    required_columns = [
        "name",
        "email",
        "age",
        "city",
    ]

    for column in required_columns:
        if column not in df.columns:
            raise HTTPException(
                status_code=400,
                detail=f"Missing column: {column}",
            )

    inserted_rows = 0

    for _, row in df.iterrows():
        try:
            age_value = int(row["age"])
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=422,
                detail="CSV contains an invalid age value",
            )

        db.add(
            User(
                name=str(row["name"]).strip(),
                email=str(row["email"]).strip(),
                age=age_value,
                city=str(row["city"]).strip(),
            )
        )

        inserted_rows += 1

    db.commit()

    return {
        "message": "CSV imported successfully",
        "inserted_rows": inserted_rows,
    }


@router.get("/export-csv")
def export_users_csv(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
):
    users = db.query(User).all()

    rows = [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "age": user.age,
            "city": user.city,
            "file": user.file,
            "file_url": file_url(user.file),
        }
        for user in users
    ]

    df = pd.DataFrame(rows)

    stream = io.StringIO()
    df.to_csv(stream, index=False)
    stream.seek(0)

    response = StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv",
    )

    response.headers[
        "Content-Disposition"
    ] = "attachment; filename=users_export.csv"

    return response
