# order-service/app/models.py
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, JSON

from .database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, nullable=False)
    customer_name = Column(String, default="")
    items = Column(JSON, default=list)
    total_amount = Column(Float, default=0.0)
    status = Column(String, default="pending")
    created_at = Column(DateTime, default=datetime.utcnow)
