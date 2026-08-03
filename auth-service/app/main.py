import logging
import os
import threading

from fastapi import FastAPI

from .config import REST_HOST, REST_PORT
from .database import engine, Base
from .session_store import store
from .grpc_server import start_grpc_server
from .routes import router as auth_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
)
logger = logging.getLogger("erp.auth")

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Auth Service",
    description="JWT authentication, session management, and token verification via gRPC",
    version="1.0.0",
)

app.include_router(auth_router)


@app.get("/health")
async def health():
    redis_ok = store.ping()
    return {
        "status": "healthy",
        "service": "auth-service",
        "redis": "connected" if redis_ok else "disconnected",
    }


@app.on_event("startup")
def startup():
    store.start_cleanup_loop()
    grpc_server = start_grpc_server()
    app.state.grpc_server = grpc_server
    logger.info("Auth service startup complete")


@app.on_event("shutdown")
def shutdown():
    store.stop_cleanup_loop()
    store.close()
    if hasattr(app.state, "grpc_server"):
        app.state.grpc_server.stop(0)
    logger.info("Auth service shutdown complete")