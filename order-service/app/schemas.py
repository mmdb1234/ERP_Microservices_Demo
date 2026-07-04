# order-service/app/schemas.py
from datetime import datetime
from pydantic import BaseModel


class OrderItem(BaseModel):
    sku: str
    name: str
    quantity: int
    unit_price: float


class OrderCreate(BaseModel):
    customer_id: int
    customer_name: str = ""
    items: list[OrderItem]


class OrderUpdate(BaseModel):
    status: str


class OrderOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    items: list
    total_amount: float
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
