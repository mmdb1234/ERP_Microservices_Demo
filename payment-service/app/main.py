# payment-service/app/main.py
from fastapi import FastAPI
from .messaging import MessageConsumer
from .consumer import handle_payment_request

app = FastAPI(title="Payment Service")

consumer = MessageConsumer("payment_requests", handle_payment_request)
consumer.start()


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.on_event("shutdown")
def shutdown():
    consumer.stop()
