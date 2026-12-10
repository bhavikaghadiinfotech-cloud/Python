from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Product
from utils.files import serialize
router = APIRouter(prefix="/api/store-products", tags=["Public Products"])
@router.get("")
def list_products(db: Session = Depends(get_db)):
    return [serialize(x) for x in db.query(Product).order_by(Product.id.desc()).all()]
@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    item=db.query(Product).filter(Product.id==product_id).first()
    if not item: raise HTTPException(404,"Product not found")
    return serialize(item)
