from fastapi import FastAPI
from .database import Base, engine
from .routes import router

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Order Service")
app.include_router(router)

@app.get("/health")
async def root_health():
    return {"status": "healthy"}