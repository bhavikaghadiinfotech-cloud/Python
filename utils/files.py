import os
import shutil
import uuid
from typing import Optional

from fastapi import UploadFile

from config import BASE_URL, UPLOAD_DIR

os.makedirs(UPLOAD_DIR, exist_ok=True)


def save_file(file: Optional[UploadFile]):
    if not file or not file.filename:
        return None

    ext = os.path.splitext(file.filename)[1]
    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)

    with open(path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return f"/uploads/{filename}"


def file_url(path):
    return f"{BASE_URL}{path}" if path else None


def serialize(item):
    data = {
        column.name: getattr(item, column.name)
        for column in item.__table__.columns
    }

    if "file" in data:
        data["file_url"] = file_url(data.get("file"))

    return data
