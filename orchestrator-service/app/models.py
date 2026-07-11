from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

class OrderStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    PAYPAL = "paypal"
    BANK_TRANSFER = "bank_transfer"

class OrderItem(BaseModel):
    product_id: str
    product_name: str
    quantity: int
    unit_price: float
    total_price: float

class OrderRequest(BaseModel):
    customer_id: str
    customer_name: str
    customer_email: str
    items: List[OrderItem]
    total_amount: float
    payment_method: PaymentMethod
    shipping_address: str
    notes: Optional[str] = None

class OrderResponse(BaseModel):
    workflow_id: str
    status: str
    order_id: Optional[str] = None
    message: str
    timestamp: str
    details: Optional[Dict[str, Any]] = None

class WorkflowStep(BaseModel):
    step_id: str
    service: str
    action: str
    status: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None

class WorkflowStatus(BaseModel):
    workflow_id: str
    status: str
    started_at: str
    completed_at: Optional[str] = None
    steps: List[WorkflowStep]
    error: Optional[str] = None