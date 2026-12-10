from decimal import Decimal, ROUND_HALF_UP
from typing import Tuple
import uuid

import stripe
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user, require_admin
from config import STRIPE_CURRENCY, STRIPE_SECRET_KEY
from database import get_db
from models import AdminUser, Category, Order, OrderItem, Product
from schemas import ConfirmPaymentRequest, OrderRequest, OrderStatusRequest, PaymentIntentRequest
from utils.files import serialize

router = APIRouter(prefix="/api", tags=["Ecommerce"])

if STRIPE_SECRET_KEY and not STRIPE_SECRET_KEY.startswith("sk_test_replace"):
    stripe.api_key = STRIPE_SECRET_KEY


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_price(value):
    try:
        price = Decimal(str(value or "").replace(",", "").replace("$", "").strip())
    except Exception:
        raise HTTPException(422, "Product price is invalid")
    if price < 0:
        raise HTTPException(422, "Product price cannot be negative")
    return money(price)


def split_name(name: str) -> Tuple[str, str]:
    parts = name.strip().split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def build_order_totals(payload: OrderRequest, db: Session):
    if not payload.items:
        raise HTTPException(422, "Cart is empty")

    resolved = []
    subtotal = Decimal("0.00")

    for requested in payload.items:
        if requested.quantity < 1:
            raise HTTPException(422, "Quantity must be at least 1")

        product = db.query(Product).filter(Product.id == requested.product_id).first()
        if not product:
            raise HTTPException(404, f"Product {requested.product_id} not found")

        unit_price = parse_price(product.price)
        line_total = money(unit_price * requested.quantity)
        subtotal += line_total
        resolved.append((product, requested.quantity, unit_price, line_total))

    shipping = Decimal("0.00") if subtotal >= Decimal("100.00") else Decimal("9.99")
    discount = Decimal("0.00")
    tax = Decimal("0.00")
    total = money(subtotal + shipping + tax - discount)

    return resolved, money(subtotal), shipping, discount, tax, total


def serialize_order(order: Order, db: Session):
    data = serialize(order)
    data["customer_name"] = f"{order.shipping_first_name or ''} {order.shipping_last_name or ''}".strip()
    data["shipping"] = float(order.shipping_amount or 0)
    data["total"] = float(order.total_amount or 0)
    data["items"] = [
        serialize(item)
        for item in db.query(OrderItem)
        .filter(OrderItem.order_id == order.id)
        .order_by(OrderItem.id.asc())
        .all()
    ]
    return data


def create_pending_order(payload: OrderRequest, current: AdminUser, db: Session):
    resolved, subtotal, shipping, discount, tax, total = build_order_totals(payload, db)
    first_name, last_name = split_name(payload.customer_name)

    order = Order(
        order_number="NS-" + uuid.uuid4().hex[:12].upper(),
        user_id=current.id,
        status="pending",
        payment_status="pending",
        payment_method="stripe_card",
        currency=STRIPE_CURRENCY.upper(),
        subtotal=subtotal,
        discount_amount=discount,
        shipping_amount=shipping,
        tax_amount=tax,
        total_amount=total,
        customer_email=str(payload.customer_email).strip().lower(),
        customer_phone=payload.customer_phone.strip() if payload.customer_phone else None,
        shipping_first_name=first_name,
        shipping_last_name=last_name,
        shipping_address_line1=payload.address.strip(),
        shipping_city=payload.city.strip(),
        shipping_state=payload.state.strip(),
        shipping_postal_code=payload.postal_code.strip(),
        shipping_country="US",
        billing_first_name=first_name,
        billing_last_name=last_name,
        billing_address_line1=payload.address.strip(),
        billing_city=payload.city.strip(),
        billing_state=payload.state.strip(),
        billing_postal_code=payload.postal_code.strip(),
        billing_country="US",
    )

    db.add(order)
    db.flush()

    for product, quantity, unit_price, line_total in resolved:
        db.add(OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name=product.name,
            sku=product.sku,
            quantity=quantity,
            unit_price=unit_price,
            line_total=line_total,
        ))

    return order, total


def require_stripe():
    if not STRIPE_SECRET_KEY or STRIPE_SECRET_KEY.startswith("sk_test_replace"):
        raise HTTPException(
            500,
            "Stripe test secret key is not configured. Set STRIPE_SECRET_KEY in backend/.env and restart FastAPI.",
        )


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    return [serialize(x) for x in db.query(Category).order_by(Category.name).all()]


@router.get("/products")
def products(search: str = "", category: str = "", db: Session = Depends(get_db)):
    q = db.query(Product)
    if search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            (Product.name.ilike(term))
            | (Product.sku.ilike(term))
            | (Product.category.ilike(term))
        )
    if category.strip():
        q = q.filter(Product.category == category.strip())
    return [serialize(x) for x in q.order_by(Product.id.desc()).all()]


@router.get("/products/{product_id}")
def product(product_id: int, db: Session = Depends(get_db)):
    item = db.query(Product).filter(Product.id == product_id).first()
    if not item:
        raise HTTPException(404, "Product not found")
    return serialize(item)


@router.post("/checkout/payment-intent")
def create_payment_intent(
    payload: PaymentIntentRequest,
    current: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_stripe()

    try:
        order, total = create_pending_order(payload, current, db)
        amount_cents = int((total * 100).to_integral_value(rounding=ROUND_HALF_UP))

        if amount_cents < 50:
            raise HTTPException(422, "Order total must be at least $0.50")

        intent = stripe.PaymentIntent.create(
            amount=amount_cents,
            currency=STRIPE_CURRENCY,
            metadata={
                "order_id": str(order.id),
                "order_number": order.order_number,
                "user_id": str(current.id),
            },
            description=f"NovaStore {order.order_number}",
        )

        order.stripe_payment_intent_id = intent.id
        db.commit()
        db.refresh(order)

        return {
            "client_secret": intent.client_secret,
            "payment_intent_id": intent.id,
            "order": serialize_order(order, db),
        }

    except HTTPException:
        db.rollback()
        raise
    except stripe.error.StripeError as exc:
        db.rollback()
        raise HTTPException(502, f"Stripe error: {str(exc)}")
    except Exception as exc:
        db.rollback()
        print(f"Checkout payment-intent error: {exc!r}")
        raise HTTPException(500, "Unable to start checkout. Check the FastAPI console for the exact error.")


@router.post("/orders/{order_id}/confirm-payment")
def confirm_payment(
    order_id: int,
    payload: ConfirmPaymentRequest,
    current: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_stripe()

    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == current.id,
    ).first()

    if not order:
        raise HTTPException(404, "Order not found")

    if not order.stripe_payment_intent_id:
        raise HTTPException(400, "This order has no Stripe payment intent")

    if payload.payment_intent_id != order.stripe_payment_intent_id:
        raise HTTPException(400, "Payment intent does not match the order")

    try:
        intent = stripe.PaymentIntent.retrieve(payload.payment_intent_id)

        metadata = intent.metadata.to_dict() if intent.metadata else {}

        if str(metadata.get("order_id")) != str(order.id):
            raise HTTPException(400, "Stripe payment intent is not linked to this order")

        if intent.status == "succeeded":
            order.payment_status = "paid"
            order.status = "processing"
            db.commit()
            db.refresh(order)
            return {
                "message": "Payment confirmed and order created successfully",
                "order": serialize_order(order, db),
            }

        if intent.status in {"processing", "requires_capture"}:
            order.payment_status = "processing"
            db.commit()
            return {
                "message": "Payment is still processing",
                "order": serialize_order(order, db),
            }

        order.payment_status = "failed"
        order.status = "cancelled"
        db.commit()
        raise HTTPException(402, f"Stripe payment was not completed. Status: {intent.status}")

    except HTTPException:
        raise
    except stripe.error.StripeError as exc:
        raise HTTPException(502, f"Stripe verification error: {str(exc)}")
    except Exception as exc:
        db.rollback()
        print(f"Checkout confirm-payment error: {exc!r}")
        raise HTTPException(500, "Unable to verify payment. Check the FastAPI console for the exact error.")


@router.post("/checkout/cod")
def create_cod_order(
    payload: OrderRequest,
    current: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Cash on Delivery order without Stripe."""
    try:
        resolved, subtotal, shipping, discount, tax, total = build_order_totals(payload, db)
        first_name, last_name = split_name(payload.customer_name)

        order = Order(
            order_number="NS-" + uuid.uuid4().hex[:12].upper(),
            user_id=current.id,
            status="pending",
            payment_status="pending",
            payment_method="cod",
            stripe_payment_intent_id=None,
            currency=STRIPE_CURRENCY.upper(),
            subtotal=subtotal,
            discount_amount=discount,
            shipping_amount=shipping,
            tax_amount=tax,
            total_amount=total,
            customer_email=str(payload.customer_email).strip().lower(),
            customer_phone=payload.customer_phone.strip() if payload.customer_phone else None,
            shipping_first_name=first_name,
            shipping_last_name=last_name,
            shipping_address_line1=payload.address.strip(),
            shipping_city=payload.city.strip(),
            shipping_state=payload.state.strip(),
            shipping_postal_code=payload.postal_code.strip(),
            shipping_country="US",
            billing_first_name=first_name,
            billing_last_name=last_name,
            billing_address_line1=payload.address.strip(),
            billing_city=payload.city.strip(),
            billing_state=payload.state.strip(),
            billing_postal_code=payload.postal_code.strip(),
            billing_country="US",
        )

        db.add(order)
        db.flush()

        for product, quantity, unit_price, line_total in resolved:
            db.add(OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                sku=product.sku,
                quantity=quantity,
                unit_price=unit_price,
                line_total=line_total,
            ))

        db.commit()
        db.refresh(order)

        return {
            "success": True,
            "message": "Cash on Delivery order placed successfully.",
            "order": serialize_order(order, db),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        import traceback
        print("\n========== COD ORDER ERROR ==========")
        print("ERROR:", repr(exc))
        traceback.print_exc()
        print("=====================================\n")
        raise HTTPException(
            status_code=500,
            detail="Unable to place COD order. Check the FastAPI console.",
        )


@router.post("/orders")
def create_order(
    payload: OrderRequest,
    current: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raise HTTPException(
        status_code=400,
        detail="Select Cash on Delivery or Stripe checkout.",
    )


@router.get("/orders/my")
def my_orders(current: AdminUser = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = db.query(Order).filter(Order.user_id == current.id).order_by(Order.id.desc()).all()
    return [serialize_order(o, db) for o in orders]


@router.get("/orders/{order_id}")
def my_order(order_id: int, current: AdminUser = Depends(get_current_user), db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or (order.user_id != current.id and current.role != "admin"):
        raise HTTPException(404, "Order not found")
    return serialize_order(order, db)


@router.get("/admin/orders")
def admin_orders(_: AdminUser = Depends(require_admin), db: Session = Depends(get_db)):
    return [serialize_order(x, db) for x in db.query(Order).order_by(Order.id.desc()).all()]


@router.put("/admin/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: OrderStatusRequest,
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    allowed = {"pending", "processing", "shipped", "completed", "cancelled"}
    if payload.status not in allowed:
        raise HTTPException(422, "Invalid order status")

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(404, "Order not found")

    order.status = payload.status
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)


@router.post("/admin/categories")
def create_category(
    name: str,
    slug: str,
    description: str = "",
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Category).filter((Category.name == name) | (Category.slug == slug)).first():
        raise HTTPException(400, "Category already exists")
    item = Category(name=name.strip(), slug=slug.strip().lower(), description=description.strip())
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize(item)


@router.put("/admin/categories/{category_id}")
def update_category(
    category_id: int,
    name: str,
    slug: str,
    description: str = "",
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = db.query(Category).filter(Category.id == category_id).first()
    if not item:
        raise HTTPException(404, "Category not found")
    item.name = name.strip()
    item.slug = slug.strip().lower()
    item.description = description.strip()
    db.commit()
    db.refresh(item)
    return serialize(item)


@router.delete("/admin/categories/{category_id}")
def delete_category(
    category_id: int,
    _: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = db.query(Category).filter(Category.id == category_id).first()
    if not item:
        raise HTTPException(404, "Category not found")
    db.delete(item)
    db.commit()
    return {"message": "Category deleted"}
