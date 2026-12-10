from typing import List, Optional
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: str
    password: str


class FolderRequest(BaseModel):
    name: str


class ConversationRequest(BaseModel):
    folder_id: Optional[int] = None
    title: str = "New Chat"


class ConversationUpdateRequest(BaseModel):
    title: Optional[str] = None
    folder_id: Optional[int] = None
    remove_from_folder: bool = False


class ChatRequest(BaseModel):
    message: str


class ContactRequest(BaseModel):
    name: str
    email: EmailStr
    subject: str
    message: str


class OrderItemRequest(BaseModel):
    product_id: int
    quantity: int


class OrderRequest(BaseModel):
    customer_name: str
    customer_email: EmailStr
    customer_phone: Optional[str] = None
    address: str
    city: str
    state: str
    postal_code: str
    items: List[OrderItemRequest]


class PaymentIntentRequest(OrderRequest):
    pass


class ConfirmPaymentRequest(BaseModel):
    payment_intent_id: str


class OrderStatusRequest(BaseModel):
    status: str
