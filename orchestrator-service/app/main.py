# orchestrator-service/app/main.py
from fastapi import FastAPI
from pydantic import BaseModel

from .orchestrator import start_order_workflow

app = FastAPI(title="Orchestrator Service")


class OrderItem(BaseModel):
    product_id: str
    product_name: str
    quantity: int
    unit_price: float
    total_price: float


class OrderRequest(BaseModel):
    customer_id: str
    customer_name: str
    customer_email: str = ""
    items: list[OrderItem]
    total_amount: float
    payment_method: str = "credit_card"
    shipping_address: str = ""


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/api/v1/orders")
async def create_order(payload: OrderRequest):
    wf = start_order_workflow(payload.model_dump())
    return wf


@app.get("/api/v1/workflows/{workflow_id}")
async def get_workflow(workflow_id: str):
    from .orchestrator import _get_workflow

    wf = _get_workflow(workflow_id)
    if not wf:
        return {"error": "Workflow not found"}, 404
    return wf
