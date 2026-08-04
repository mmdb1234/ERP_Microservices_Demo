# inventory-service/app/main.py
from fastapi import FastAPI
from core.messaging.consumer import MessageConsumer, ConsumerConfig
from core.messaging.retry import FAST_RETRY
from .database import Base, engine
from .routes import router
from .consumer import handle_inventory_request

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Inventory Service")
app.include_router(router)

config = ConsumerConfig(
    queue="inventory_requests",
    handler=handle_inventory_request,
    max_workers=5,
    rate_limit=30,
    retry_policy=FAST_RETRY,
)
consumer = MessageConsumer(config, service_name="inventory")

@app.on_event("startup")
async def startup():
    consumer.start()

@app.get("/health")
async def root_health():
    return {"status": "healthy"}


@app.on_event("shutdown")
def shutdown():
    consumer.stop()
