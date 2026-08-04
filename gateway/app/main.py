import os
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from .docs import router as docs_router
from .rate_limiter import RateLimiter
from .service_registry import registry
from .auth_middleware import auth_middleware

app = FastAPI(title="ERP API Gateway")
app.include_router(docs_router)

app.middleware("http")(auth_middleware)

rate_limiter = RateLimiter(
    requests_per_minute=int(os.getenv("RATE_LIMIT", "60"))
)

SERVICE_MAP = {
    "inventory": os.getenv("INVENTORY_URL", "http://inventory-service:8001"),
    "commerce": os.getenv("COMMERCE_URL", "http://commerce-service:5000"),
    "orders": os.getenv("ORDERS_URL", "http://order-service:8002"),
    "orchestrator": os.getenv("ORCHESTRATOR_URL", "http://orchestrator-service:8003"),
    "payment": os.getenv("PAYMENT_URL", "http://payment-service:8004"),
    "auth": os.getenv("AUTH_URL", "http://auth-service:8005"),
    "notifications": os.getenv("NOTIFICATION_URL", "http://notification-service:8006"),
}

for name, url in SERVICE_MAP.items():
    registry.register(name, url)

@app.get("/health")
async def health():
    statuses = {}
    for name in registry.list_services():
        statuses[name] = (
            "healthy" if await registry.health_check(name) else "unhealthy"
        )
    return {"gateway": "healthy", "services": statuses}

@app.get("/services")
async def list_services():
    return registry.list_services()


@app.post("/api/v1/orders")
async def create_order(request: Request):
    orchestrator_url = registry.get_url("orchestrator")
    if not orchestrator_url:
        raise HTTPException(status_code=404, detail="Orchestrator service not registered")

    client_host = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(client_host):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    headers = dict(request.headers)
    headers.pop("host", None)

    async with httpx.AsyncClient(timeout=60) as client:
        try:
            resp = await client.post(
                f"{orchestrator_url}/api/v1/orders",
                headers=headers,
                content=await request.body(),
            )
            return Response(
                content=resp.content,
                status_code=resp.status_code,
                headers=dict(resp.headers),
            )
        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=str(e))

@app.api_route(
    "/{service_name}/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
)
async def proxy(request: Request, service_name: str, path: str):
    client_host = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(client_host):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    target_url = registry.get_url(service_name)
    if not target_url:
        available = list(registry.list_services().keys())
        raise HTTPException(
            status_code=404,
            detail=f"Service '{service_name}' not found. Available: {available}",
        )

    full_url = f"{target_url}/{path}"
    if request.url.query:
        full_url += f"?{request.url.query}"

    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("accept-encoding", None)

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.request(
                method=request.method,
                url=full_url,
                headers=headers,
                content=await request.body(),
            )

            response_headers = {
                k: v
                for k, v in resp.headers.items()
                if k.lower() not in (
                    "content-length",
                    "transfer-encoding",
                    "connection",
                )
            }

            return Response(
                content=resp.content,
                status_code=resp.status_code,
                headers=response_headers,
            )

        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=str(e))