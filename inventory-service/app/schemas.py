# inventory-service/app/schemas.py
from pydantic import BaseModel


class ProductCreate(BaseModel):
    name: str
    sku: str
    quantity: int = 0
    price: float = 0.0
    category: str = ""


class ProductUpdate(BaseModel):
    name: str | None = None
    quantity: int | None = None
    price: float | None = None
    category: str | None = None


class ProductOut(BaseModel):
    id: int
    name: str
    sku: str
    quantity: int
    price: float
    category: str

    model_config = {"from_attributes": True}


class StockAdjust(BaseModel):
    quantity: int
