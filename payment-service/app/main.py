# payment-service/app/main.py
from fastapi import FastAPI
from core.messaging.consumer import MessageConsumer, ConsumerConfig
from .consumer import handle_payment_request

app = FastAPI(title="Payment Service")

config = ConsumerConfig(
    queue="payment_requests",
    handler=handle_payment_request,
    max_workers=5,
    rate_limit=30,
)
consumer = MessageConsumer(config, service_name="payment")


@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.on_event("startup")
async def startup():
    consumer.start()

@app.on_event("shutdown")
def shutdown():
    consumer.stop()
