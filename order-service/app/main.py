# order-service/app/main.py
from fastapi import FastAPI
from core.messaging.consumer import MessageConsumer, ConsumerConfig
from .database import Base, engine
from .routes import router
from .consumer import handle_order_request

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Order Service")
app.include_router(router)

config = ConsumerConfig(
    queue="order_requests",
    handler=handle_order_request,
    max_workers=5,
    rate_limit=30,
)
consumer = MessageConsumer(config, service_name="order")


@app.get("/health")
async def root_health():
    return {"status": "healthy"}

@app.on_event("startup")
async def startup():
    consumer.start()

@app.on_event("shutdown")
def shutdown():
    consumer.stop()
