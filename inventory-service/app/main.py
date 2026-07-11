# inventory-service/app/main.py
from fastapi import FastAPI
from .database import Base, engine
from .routes import router
from .messaging import MessageConsumer
from .consumer import handle_inventory_request

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Inventory Service")
app.include_router(router)

consumer = MessageConsumer("inventory_requests", handle_inventory_request)
consumer.start()


@app.get("/health")
async def root_health():
    return {"status": "healthy"}


@app.on_event("shutdown")
def shutdown():
    consumer.stop()