# ERP Microservices Demo

یک پروژهٔ نمونه (Demo) با معماری **Microservices** که الگوهای زیر را پیاده‌سازی می‌کند:

- **API Gateway** (ورودی واحد، Rate Limiting، Service Registry)
- **Orchestrator Service** (الگوی Saga بر پایه Orchestration)
- **Message Broker** (RabbitMQ برای ارتباط Async بین سرویس‌ها)
- **Compensation / Rollback** (جبران‌سازی خودکار در صورت خطا)
- سرویس‌های مستقل: Inventory (FastAPI)، Commerce (.NET 8)، Order (FastAPI)، Payment (FastAPI)

---

## معماری

```
User
  │
  ▼
┌─────────────────────────┐
│      API Gateway        │  (:8000)  routing + rate limit + docs
└───────────┬─────────────┘
            │ HTTP POST /api/v1/orders
            ▼
┌─────────────────────────┐
│   Orchestrator Service  │  (:8003)  Saga Coordinator
└───────────┬─────────────┘
            │ publish commands (RabbitMQ)
            ▼
      ┌──────────────┐
      │   RabbitMQ   │  (queues: inventory/payment/order/commerce_requests)
      └──────┬───────┘
   publish    │    publish responses → orchestrator_responses
   ┌──────┴───────┬──────────┬──────────┐
   ▼              ▼           ▼          ▼
Inventory    Payment       Order      Commerce
(:8001)      (:8004)       (:8002)    (:5000)
```

---

## اجرا

```bash
docker compose up --build
```

پس از بالا آمدن، سرویس‌ها در پورت‌های زیر در دسترس‌اند:

| سرویس | پورت | توضیح |
|-------|------|-------|
| Gateway | `8000` | ورودی اصلی + سواگر یکپارچه |
| Orchestrator | `8003` | هماهنگ‌کننده Saga |
| Inventory | `8001` | انبارداری (FastAPI) |
| Payment | `8004` | پرداخت (FastAPI - Mock) |
| Order | `8002` | سفارشات (FastAPI) |
| Commerce | `5000` | بازرگانی (.NET 8) |
| RabbitMQ | `5672` / `15672` | بروکر پیام / پنل مدیریت |

پنل مدیریت RabbitMQ: http://localhost:15672 (admin / admin123)

---

## سناریو: ثبت سفارش (Saga Workflow)

### ۱. درخواست کاربر → Gateway
```bash
curl -X POST "http://localhost:8000/api/v1/orders" \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-123",
    "customer_name": "علی رضایی",
    "customer_email": "ali@example.com",
    "items": [
      {"product_id":"PROD-001","product_name":"لپ‌تاپ ایسوس","quantity":1,"unit_price":15000000,"total_price":15000000},
      {"product_id":"PROD-002","product_name":"ماوس بی‌سیم","quantity":2,"unit_price":500000,"total_price":1000000}
    ],
    "total_amount": 16000000,
    "payment_method": "credit_card",
    "shipping_address": "تهران، ولیعصر ۱۲۳"
  }'
```

### ۲. Gateway → Orchestrator
Gateway درخواست را به `POST http://orchestrator:8003/api/v1/orders` هدایت می‌کند.

### ۳. Orchestrator گردش کار را اجرا می‌کند
Orchestrator یک `workflow_id` تولید کرده و مراحل را **به ترتیب** از طریق RabbitMQ ارسال می‌کند:

| مرحله | صف | عملیات |
|-------|-----|--------|
| ۱ | `inventory_requests` | `reserve` — رزرو موجودی |
| ۲ | `payment_requests` | `charge` — برداشت وجه |
| ۳ | `order_requests` | `create` — ایجاد سفارش |
| ۴ | `commerce_requests` | `update_order` — ثبت در بازرگانی |

هر سرویس نتیجه را در صف `orchestrator_responses` منتشر می‌کند. Orchestrator منتظر پاسخ (correlation_id) می‌ماند و در صورت موفقیت مرحلهٔ بعد را اجرا می‌کند.

### ۴. پاسخ نهایی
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

## سناریو: خطا و Compensation (جبران‌سازی)

اگر در مرحلهٔ ۳ (ایجاد سفارش) خطا رخ دهد:

1. Orchestrator خطا را تشخیص می‌دهد
2. مراحل انجام‌شده را **به ترتیب معکوس** جبران می‌کند:

| جبران‌سازی | صف | عملیات |
|-----------|-----|--------|
| لغو سفارش | `order_requests` | `cancel` |
| برگشت وجه | `payment_requests` | `refund` |
| آزادسازی موجودی | `inventory_requests` | `release` |

3. پاسخ نهایی شامل وضعیت `failed` و `compensation_status: completed` برگردانده می‌شود.

این الگو تضمین می‌کند که یا **همه مراحل موفق** می‌شوند یا سیستم به **حالت سازگار اولیه** برمی‌گردد (Atomicity).

---

## دیاگرام جریان داده

```
کاربر → Gateway → Orchestrator
                            ├─ reserve  ─→ Inventory  ─→ response
                            ├─ charge   ─→ Payment    ─→ response
                            ├─ create   ─→ Order      ─→ response
                            └─ update   ─→ Commerce   ─→ response
                                          ↓
                                    پاسخ نهایی به کاربر

در صورت خطا:
   خطا در Order Service → Orchestrator
                            ├─ cancel  ─→ Order
                            ├─ refund  ─→ Payment
                            └─ release ─→ Inventory
                                          ↓
                                    پاسخ خطا + compensation=completed
```

---

## مستندات API (Swagger)

| آدرس | توضیح |
|------|-------|
| `http://localhost:8000/docs` | سواگر یکپارچه (همه سرویس‌ها) |
| `http://localhost:8000/docs/inventory` | فقط انبارداری |
| `http://localhost:8000/docs/commerce` | فقط بازرگانی |
| `http://localhost:8000/docs/orders` | فقط سفارشات |
| `http://localhost:8000/docs/orchestrator` | فقط ارکستریتور |

---

## ساختار پروژه

```
ERPDEMO/
├── gateway/                 # API Gateway (FastAPI)
│   └── app/{main,rate_limiter,service_registry,docs}.py
├── orchestrator-service/    # Saga Coordinator (FastAPI + RabbitMQ)
│   └── app/{main,orchestrator,messaging}.py
├── inventory-service/       # انبارداری (FastAPI + SQLite + RabbitMQ)
│   └── app/{main,routes,models,consumer,messaging}.py
├── order-service/           # سفارشات (FastAPI + SQLite + RabbitMQ)
│   └── app/{main,routes,models,consumer,messaging}.py
├── payment-service/         # پرداخت Mock (FastAPI + RabbitMQ)
│   └── app/{main,consumer,messaging}.py
├── commerce-service/        # بازرگانی (.NET 8 + EF Core + RabbitMQ)
│   └── src/CommerceService.Api/
│       ├── Controllers/ CustomersController.cs, PriceListController.cs
│       ├── Messaging/   CommerceConsumer.cs
│       ├── Models/      Customer.cs, PriceList.cs, OrderSummary.cs
│       └── Data/        AppDbContext.cs
├── docker-compose.yml
└── README.md
```

---

## صف‌های RabbitMQ

| صف | تولیدکننده | مصرف‌کننده |
|----|-----------|------------|
| `inventory_requests` | Orchestrator | Inventory Service |
| `payment_requests` | Orchestrator | Payment Service |
| `order_requests` | Orchestrator | Order Service |
| `commerce_requests` | Orchestrator | Commerce Service |
| `orchestrator_responses` | همه سرویس‌ها | Orchestrator |

---

## نحوهٔ اجرای فقط یک سرویس (بدون Docker)

مثال Inventory Service:
```bash
cd inventory-service
pip install -r requirements.txt
RABBITMQ_HOST=localhost uvicorn app.main:app --port 8001
```

نیاز به RabbitMQ محلی:
```bash
docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 \
  -e RABBITMQ_DEFAULT_USER=admin -e RABBITMQ_DEFAULT_PASS=admin123 \
  rabbitmq:3.12-management-alpine
```

---

## نکات فنی

- **الگوی Saga**: Orchestration-based (یک هماهنگ‌کننده مراحل را مدیریت می‌کند)
- **پیام‌ها**: JSON با فیلدهای `workflow_id`، `correlation_id`، `action`
- **Durability**: صف‌ها با `durable=true` تعریف شده‌اند (پیام‌ها از بین نمی‌روند)
- **Resilience**: هر سرویس مستقل است؛ خرابی یکی بقیه را متوقف نمی‌کند
- **Compensation**: برای هر مرحله یک عملیات معکوس تعریف شده است

---

## تکنولوژی‌ها

- Python 3.12, FastAPI, SQLAlchemy, Pika (RabbitMQ)
- C# / .NET 8, ASP.NET Core, EF Core, RabbitMQ.Client
- RabbitMQ 3.12
- Docker & Docker Compose
