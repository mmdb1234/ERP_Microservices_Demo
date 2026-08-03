# ERP Microservices Demo

A sample **Microservices** architecture project that implements the following patterns:

- **API Gateway** (single entry point, Rate Limiting, Service Registry)
- **Orchestrator Service** (Orchestration-based Saga pattern)
- **Message Broker** (RabbitMQ for async communication between services)
- **Compensation / Rollback** (automatic compensation on failure)
- Independent services: Inventory (FastAPI), Commerce (.NET 8), Order (FastAPI), Payment (FastAPI), Auth (FastAPI), Notification (FastAPI)

---

## Architecture

```
User
  │
  ▼
┌─────────────────────────┐
│      API Gateway        │  (:8000)  routing + rate limit + auth gRPC
│  + Auth gRPC Middleware │
└───────────┬─────────────┘
            │ HTTP POST /api/v1/orders
            ▼
┌─────────────────────────┐
│   Orchestrator Service  │  (:8003)  Saga Coordinator
└───────────┬─────────────┘
            │ publish commands (RabbitMQ)
            ▼
      ┌──────────────┐
      │   RabbitMQ   │  (queues: inventory/payment/order/commerce/notification_requests)
      └──────┬───────┘
    publish    │    publish responses → orchestrator_responses
    ┌──────┴───────┬──────────┬──────────┐
    ▼              ▼           ▼          ▼
Inventory    Payment       Order      Commerce
(:8001)      (:8004)       (:8002)    (:5000)

┌─────────────────────────┐
│   Auth Service          │  (:8005 REST, :50051 gRPC)
│   JWT + Session Mgmt    │
└─────────────────────────┘

┌─────────────────────────┐
│   Notification Service  │  (:8006 REST, :50052 gRPC)
│   Event-driven Worker   │
└─────────────────────────┘
```

---

## Running the project

```bash
docker compose up --build
```

Once everything is up, services are available on the following ports:

| Service | Port | Description |
|-------|------|-------|
| Gateway | `8000` | Main entry point + unified Swagger |
| Orchestrator | `8003` | Saga coordinator |
| Inventory | `8001` | Inventory management (FastAPI) |
| Payment | `8004` | Payment (FastAPI - Mock) |
| Order | `8002` | Orders (FastAPI) |
| Commerce | `5000` | Commerce (.NET 8) |
| RabbitMQ | `5672` / `15672` | Message broker / management panel |
| Auth Service | `8005` / `50051` | JWT validation, session mgmt, login/logout (REST + gRPC) |
| Notification Service | `8006` / `50052` | Event-driven notifications (REST + gRPC) |

RabbitMQ management panel: http://localhost:15672 (admin / admin123)

---

## Scenario: Placing an order (Saga Workflow)

### 1. User request → Gateway
```bash
curl -X POST "http://localhost:8000/api/v1/orders" \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-123",
    "customer_name": "Ali Rezaei",
    "customer_email": "ali@example.com",
    "items": [
      {"product_id":"PROD-001","product_name":"Asus Laptop","quantity":1,"unit_price":15000000,"total_price":15000000},
      {"product_id":"PROD-002","product_name":"Wireless Mouse","quantity":2,"unit_price":500000,"total_price":1000000}
    ],
    "total_amount": 16000000,
    "payment_method": "credit_card",
    "shipping_address": "Tehran, Valiasr St. 123"
  }'
```

### 2. Gateway → Orchestrator
The Gateway forwards the request to `POST http://orchestrator:8003/api/v1/orders`.

### 3. Orchestrator runs the workflow
The Orchestrator generates a `workflow_id` and sends the steps **in order** via RabbitMQ:

| Step | Queue | Operation |
|-------|-----|--------|
| 1 | `inventory_requests` | `reserve` — reserve stock |
| 2 | `payment_requests` | `charge` — charge payment |
| 3 | `order_requests` | `create` — create order |
| 4 | `commerce_requests` | `update_order` — register in commerce |

Each service publishes its result to the `orchestrator_responses` queue. The Orchestrator waits for the response (via `correlation_id`) and, on success, moves on to the next step.

### 4. Final response
```json
{
  "workflow_id": "wf_...",
  "status": "completed",
  "order_data": { ... },
  "completed_steps": ["reserve_inventory","process_payment","create_order","update_commerce"],
  "result": null,
  "compensation_status": null
}
```

---

## Scenario: Failure and Compensation (rollback)

If an error occurs at step 3 (create order):

1. The Orchestrator detects the failure
2. It compensates the completed steps **in reverse order**:

| Compensation | Queue | Operation |
|-----------|-----|--------|
| Cancel order | `order_requests` | `cancel` |
| Refund | `payment_requests` | `refund` |
| Release stock | `inventory_requests` | `release` |

3. The final response includes a `failed` status and `compensation_status: completed`.

This pattern guarantees that either **all steps succeed**, or the system returns to a **consistent initial state** (Atomicity).

---

## Data flow diagram

```
User → Gateway → Orchestrator
                            ├─ reserve  ─→ Inventory  ─→ response
                            ├─ charge   ─→ Payment    ─→ response
                            ├─ create   ─→ Order      ─→ response
                            └─ update   ─→ Commerce   ─→ response
                                          ↓
                                    Final response to user

On failure:
   Error in Order Service → Orchestrator
                            ├─ cancel  ─→ Order
                            ├─ refund  ─→ Payment
                            └─ release ─→ Inventory
                                          ↓
                                    Error response + compensation=completed
```

---

## API documentation (Swagger)

| URL | Description |
|------|-------|
| `http://localhost:8000/docs` | Unified Swagger (all services) |
| `http://localhost:8000/docs/inventory` | Inventory only |
| `http://localhost:8000/docs/commerce` | Commerce only |
| `http://localhost:8000/docs/orders` | Orders only |
| `http://localhost:8000/docs/orchestrator` | Orchestrator only |
| `http://localhost:8005/docs` | Auth Service |
| `http://localhost:8006/docs` | Notification Service |

---

## Project structure

```
ERPDEMO/
├── gateway/                 # API Gateway (FastAPI)
│   └── app/{main,rate_limiter,service_registry,docs}.py
├── orchestrator-service/    # Saga Coordinator (FastAPI + RabbitMQ)
│   └── app/main.py
├── inventory-service/       # Inventory management (FastAPI + SQLite + RabbitMQ)
│   └── app/{main,routes,models,consumer}.py
├── order-service/           # Orders (FastAPI + SQLite + RabbitMQ)
│   └── app/{main,routes,models,consumer}.py
├── payment-service/         # Mock payment (FastAPI + RabbitMQ)
│   └── app/{main,consumer}.py
├── core/                     # Shared module (used by all services)
│   ├── messaging/
│   │   ├── base.py            # BaseMessaging (connection, heartbeat, reconnection)
│   │   ├── consumer.py        # MessageConsumer (workers, DLQ, dedup, rate limit)
│   │   ├── producer.py        # MessageProducer (async publish, compression, tracking)
│   │   ├── retry.py           # RetryPolicy (exponential backoff, jitter)
│   │   ├── circuit_breaker.py # CircuitBreaker (fault tolerance, HALF_OPEN)
│   │   └── metrics.py         # Prometheus metrics (p50/p95/p99, counters)
│   └── saga/
│       ├── workflow.py        # Workflow state machine + Redis persistence
│       ├── compensation.py    # CompensationManager (idempotent rollback)
│       └── orchestrator.py    # SagaOrchestrator (coordinates distributed tx)
├── commerce-service/        # Commerce (.NET 8 + EF Core + RabbitMQ)
│   └── src/CommerceService.Api/
│       ├── Controllers/ CustomersController.cs, PriceListController.cs
│       ├── Messaging/   CommerceConsumer.cs
│       ├── Models/      Customer.cs, PriceList.cs, OrderSummary.cs
│       └── Data/        AppDbContext.cs
├── docker-compose.yml
└── README.md
```

---

## RabbitMQ queues

| Queue | Producer | Consumer |
|----|-----------|------------|
| `inventory_requests` | Orchestrator | Inventory Service |
| `payment_requests` | Orchestrator | Payment Service |
| `order_requests` | Orchestrator | Order Service |
| `commerce_requests` | Orchestrator | Commerce Service |
| `orchestrator_responses` | All services | Orchestrator |
| `notification_events` | All services | Notification Service |

---

## Running a single service (without Docker)

Inventory Service example:
```bash
cd inventory-service
pip install -r requirements.txt
RABBITMQ_HOST=localhost uvicorn app.main:app --port 8001
```

Requires a local RabbitMQ instance:
```bash
docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 \
  -e RABBITMQ_DEFAULT_USER=admin -e RABBITMQ_DEFAULT_PASS=admin123 \
  rabbitmq:3.12-management-alpine
```

---

## Messaging infrastructure (Core Messaging)

All Python services use the shared `core/messaging/` module:

| Module | Description |
|-------|-------|
| `base.py` | Connection management, heartbeat (60s), reconnection with exponential backoff (5 attempts) |
| `consumer.py` | Consumer with ThreadPoolExecutor (up to 10 workers), Dead Letter Queue, rate limiting, dedup |
| `producer.py` | Async publishing with correlation tracking, automatic compression (payload > 10KB) |
| `retry.py` | Retry policy: 1s ← 2s ← 4s ← 8s ← 16s, max 3 attempts |
| `circuit_breaker.py` | Circuit Breaker with a 5-error threshold, 30s recovery timeout |
| `metrics.py` | Prometheus metrics: p50/p95/p99 latency, error rates, queue depth |

## Technical notes

- **Saga pattern**: Orchestration-based (a single coordinator manages the steps)
- **Messages**: JSON with `workflow_id`, `correlation_id`, `action` fields
- **Durability**: queues are defined with `durable=true` (messages are not lost)
- **Resilience**: each service is independent; the failure of one does not stop the others
- **Compensation**: a reverse operation is defined for every step
- **Idempotency**: compensations use deduplication and are not executed multiple times
- **Metrics**: each service exposes monitoring metrics for message counts, errors, and latency
- **Redis**: used for workflow state persistence (optional — falls back to in-memory if unavailable)

---

## Technologies

- Python 3.12, FastAPI, SQLAlchemy, Pika (RabbitMQ)
- C# / .NET 8, ASP.NET Core, EF Core, RabbitMQ.Client
- RabbitMQ 3.12
- Redis 7
- Docker & Docker Compose

---

## Additional services

### Auth Service

The Auth service handles JWT token validation and session management:

- **Login**: issues an access token + refresh token while creating a session in Redis
- **Logout**: revokes the active session
- **Logout from all devices**: increments `token_version` in Redis → all previous tokens become invalid
- **gRPC endpoint** (`VerifyToken`): checks JWT signature + expiration + token_version + active session
- **Gateway middleware**: every HTTP request from the Gateway is first verified through gRPC against the Auth Service

| Port | Type | Description |
|------|-----|-------|
| `8005` | REST | Login, registration, token verification |
| `50051` | gRPC | VerifyToken, Logout, RevokeAllSessions, GetUser |

### Notification Service

The Notification service is an event-driven worker that consumes messages from RabbitMQ:

- **Queue**: `notification_events` — any service can publish a notification message
- **Channels**: email, sms, push, in_app (mock)
- **gRPC endpoint** (`SendNotification`): sends a notification directly via gRPC
- **Uses `core/messaging/notifier.py`**: `NotificationProducer` for sending events from any other service

| Port | Type | Description |
|------|-----|-------|
| `8006` | REST | Send notification, status, list |
| `50052` | gRPC | SendNotification, GetNotificationStatus, ListNotifications |