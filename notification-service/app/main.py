import logging
import os
import threading

from fastapi import FastAPI

from core.messaging.consumer import MessageConsumer, ConsumerConfig
from core.messaging.retry import FAST_RETRY
from .config import REST_HOST, REST_PORT
from .consumer import handle_notification_event
from .grpc_server import start_grpc_server
from .routes import router as notification_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
)
logger = logging.getLogger("erp.notification")

app = FastAPI(
    title="Notification Service",
    description="Event-driven notification worker with gRPC interface",
    version="1.0.0",
)

app.include_router(notification_router)

config = ConsumerConfig(
    queue=os.getenv("NOTIFICATION_QUEUE", "notification_events"),
    handler=handle_notification_event,
    max_workers=5,
    rate_limit=50,
    retry_policy=FAST_RETRY,
)
consumer = MessageConsumer(config, service_name="notification")


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "notification-service"}

@app.on_event("startup")
async def startup():
    consumer.start()

@app.on_event("startup")
def startup():
    grpc_server = start_grpc_server()
    app.state.grpc_server = grpc_server
    logger.info("Notification service startup complete")


@app.on_event("shutdown")
def shutdown():
    consumer.stop()
    if hasattr(app.state, "grpc_server"):
        app.state.grpc_server.stop(0)
    logger.info("Notification service shutdown complete")